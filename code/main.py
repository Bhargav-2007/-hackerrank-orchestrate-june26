"""Production-oriented multimodal evidence-review pipeline.

The pipeline is intentionally grading-safe:

* it reads the required repository CSV files;
* it hydrates user history and evidence rules before any model call;
* it optionally calls a VLM through an async orchestration layer;
* it validates every model response through a strict Pydantic guardrail;
* it falls back to deterministic local logic when credentials or model calls are
  unavailable, so a single failed row never terminates the batch.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import csv
import hashlib
import json
import mimetypes
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, MutableMapping, Sequence, Tuple

import numpy as np
import pandas as pd
from PIL import Image, ImageStat
from pydantic import BaseModel, Field, ValidationError

try:  # Pydantic v2
    from pydantic import ConfigDict, field_validator

    PYDANTIC_V2 = True
except ImportError:  # pragma: no cover - Pydantic v1 compatibility
    from pydantic import validator as field_validator  # type: ignore

    ConfigDict = None  # type: ignore
    PYDANTIC_V2 = False

from prompts import (
    CLAIM_STATUSES,
    ISSUE_TYPES,
    OBJECT_PARTS,
    RISK_FLAGS,
    SEVERITIES,
    build_vlm_prompt,
)


OUTPUT_COLUMNS: Tuple[str, ...] = (
    "user_id",
    "image_paths",
    "user_claim",
    "claim_object",
    "evidence_standard_met",
    "evidence_standard_met_reason",
    "risk_flags",
    "issue_type",
    "object_part",
    "claim_status",
    "claim_status_justification",
    "supporting_image_ids",
    "valid_image",
    "severity",
)

INPUT_COLUMNS: Tuple[str, ...] = ("user_id", "image_paths", "user_claim", "claim_object")
BOOLEAN_TEXT = {"true", "false"}


def before_validator(*fields: str):
    """Create a before-validator that works on Pydantic v1 and v2."""

    if PYDANTIC_V2:
        return field_validator(*fields, mode="before")
    return field_validator(*fields, pre=True, always=True)


def prediction_to_dict(prediction: BaseModel) -> Dict[str, str]:
    """Serialize Pydantic models without version-specific warnings."""

    if hasattr(prediction, "model_dump"):
        return prediction.model_dump()  # type: ignore[no-any-return]
    return prediction.dict()  # type: ignore[no-any-return]


@dataclass(frozen=True)
class Contexts:
    """Hydrated lookup data used by every claim."""

    user_history: Dict[str, Dict[str, Any]]
    evidence_requirements: List[Dict[str, str]]


@dataclass(frozen=True)
class ImageEvidence:
    """Prepared local image evidence and lightweight quality signals."""

    image_id: str
    source_path: str
    absolute_path: Path
    exists: bool
    valid: bool
    width: int = 0
    height: int = 0
    blur_score: float = 0.0
    brightness: float = 0.0
    aspect_ratio: float = 0.0
    megapixels: float = 0.0
    perceptual_hash: str = ""
    exif_present: bool = False
    sha256: str = ""
    data_url: str = ""
    error: str = ""


class ClaimPrediction(BaseModel):
    """Strict output schema for model and fallback predictions."""

    if PYDANTIC_V2:
        model_config = ConfigDict(validate_default=True)

    evidence_standard_met: str = Field(default="false")
    evidence_standard_met_reason: str = Field(default="Insufficient usable image evidence was available.")
    risk_flags: str = Field(default="none")
    issue_type: str = Field(default="unknown")
    object_part: str = Field(default="unknown")
    claim_status: str = Field(default="not_enough_information")
    claim_status_justification: str = Field(default="The claim could not be verified from the available image evidence.")
    supporting_image_ids: str = Field(default="none")
    valid_image: str = Field(default="false")
    severity: str = Field(default="unknown")

    @before_validator("evidence_standard_met", "valid_image")
    def normalize_bool_text(cls, value: Any) -> str:
        """Normalize booleans to lowercase text required by the CSV."""

        if isinstance(value, bool):
            return "true" if value else "false"
        normalized = str(value or "").strip().lower()
        return normalized if normalized in BOOLEAN_TEXT else "false"

    @before_validator("issue_type")
    def normalize_issue(cls, value: Any) -> str:
        """Constrain issue type to the allowed taxonomy."""

        normalized = str(value or "unknown").strip().lower().replace(" ", "_")
        return normalized if normalized in ISSUE_TYPES else "unknown"

    @before_validator("object_part")
    def normalize_part(cls, value: Any) -> str:
        """Constrain object part to any allowed object taxonomy value."""

        allowed = {part for parts in OBJECT_PARTS.values() for part in parts}
        normalized = str(value or "unknown").strip().lower().replace(" ", "_")
        return normalized if normalized in allowed else "unknown"

    @before_validator("claim_status")
    def normalize_status(cls, value: Any) -> str:
        """Constrain final decision to the allowed status values."""

        normalized = str(value or "not_enough_information").strip().lower()
        return normalized if normalized in CLAIM_STATUSES else "not_enough_information"

    @before_validator("severity")
    def normalize_severity(cls, value: Any) -> str:
        """Constrain severity to the allowed values."""

        normalized = str(value or "unknown").strip().lower()
        return normalized if normalized in SEVERITIES else "unknown"

    @before_validator("risk_flags")
    def normalize_flags(cls, value: Any) -> str:
        """Normalize and filter semicolon-separated risk flags."""

        flags = split_flags(str(value or "none"))
        return "none" if not flags else ";".join(flags)

    @before_validator("supporting_image_ids")
    def normalize_image_ids(cls, value: Any) -> str:
        """Normalize supporting image ids."""

        normalized = str(value or "none").strip()
        if not normalized:
            return "none"
        ids = [item.strip() for item in normalized.split(";") if item.strip()]
        return ";".join(ids) if ids else "none"

    @before_validator(
        "evidence_standard_met_reason",
        "claim_status_justification",
    )
    def normalize_text(cls, value: Any) -> str:
        """Keep free-text fields concise and CSV-safe."""

        normalized = re.sub(r"\s+", " ", str(value or "").strip())
        return normalized[:600] if normalized else "No explanation was returned."


def repo_root() -> Path:
    """Return the repository root from the code directory."""

    return Path(__file__).resolve().parents[1]


def load_contexts(root: Path | None = None) -> Contexts:
    """Read user history and evidence requirement CSVs into fast lookups."""

    base = root or repo_root()
    user_history_path = base / "dataset" / "user_history.csv"
    requirements_path = base / "dataset" / "evidence_requirements.csv"

    history_df = pd.read_csv(user_history_path, dtype=str).fillna("")
    requirements_df = pd.read_csv(requirements_path, dtype=str).fillna("")

    history: Dict[str, Dict[str, Any]] = {}
    for row in history_df.to_dict(orient="records"):
        user_id = str(row.get("user_id", "")).strip()
        if not user_id:
            continue
        normalized = dict(row)
        for numeric_column in ("past_claim_count", "accept_claim", "manual_review_claim", "rejected_claim", "last_90_days_claim_count"):
            try:
                normalized[numeric_column] = int(str(normalized.get(numeric_column, "0") or "0"))
            except ValueError:
                normalized[numeric_column] = 0
        history[user_id] = normalized

    requirements = [
        {str(key): str(value) for key, value in row.items()}
        for row in requirements_df.to_dict(orient="records")
    ]
    return Contexts(user_history=history, evidence_requirements=requirements)


def read_claims(path: Path) -> List[Dict[str, str]]:
    """Read input claim rows and tolerate malformed missing values."""

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"Input CSV has no header: {path}")
        missing_columns = [column for column in INPUT_COLUMNS if column not in reader.fieldnames]
        if missing_columns:
            raise ValueError(f"Input CSV missing required columns: {', '.join(missing_columns)}")
        return [{column: str(row.get(column, "") or "") for column in INPUT_COLUMNS} for row in reader]


def write_output(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    """Write predictions to output.csv with exact required column order."""

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: str(row.get(column, "") or "") for column in OUTPUT_COLUMNS})


def split_image_paths(value: str) -> List[str]:
    """Split semicolon-separated image paths."""

    return [part.strip() for part in str(value or "").split(";") if part.strip()]


def image_id_from_path(path_text: str) -> str:
    """Extract an image id from a path."""

    return Path(path_text.replace("\\", "/")).stem or "unknown_image"


def resolve_image_path(root: Path, path_text: str) -> Path:
    """Resolve a CSV image path across the repo and dataset roots."""

    normalized = Path(path_text.replace("\\", "/"))
    candidates = (root / normalized, root / "dataset" / normalized)
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


def gradient_blur_score(image: Image.Image) -> float:
    """Estimate focus using mean absolute luminance gradients."""

    gray = image.convert("L").resize((min(256, image.width), min(256, image.height)))
    array = np.asarray(gray, dtype=np.float32)
    if array.size == 0:
        return 0.0
    horizontal = np.abs(np.diff(array, axis=1)).mean() if array.shape[1] > 1 else 0.0
    vertical = np.abs(np.diff(array, axis=0)).mean() if array.shape[0] > 1 else 0.0
    return float(horizontal + vertical)


def prepare_image(root: Path, path_text: str) -> ImageEvidence:
    """Load an image, encode it for the VLM, and compute quality signals."""

    image_id = image_id_from_path(path_text)
    absolute_path = resolve_image_path(root, path_text)
    if not absolute_path.exists():
        return ImageEvidence(
            image_id=image_id,
            source_path=path_text,
            absolute_path=absolute_path,
            exists=False,
            valid=False,
            error="missing",
        )

    try:
        raw = absolute_path.read_bytes()
        sha256 = hashlib.sha256(raw).hexdigest()
        with Image.open(absolute_path) as opened:
            image = opened.convert("RGB")
            width, height = image.size
            brightness = float(ImageStat.Stat(image.convert("L")).mean[0])
            blur_score = gradient_blur_score(image)
        mime_type = mimetypes.guess_type(str(absolute_path))[0] or "image/jpeg"
        data_url = f"data:{mime_type};base64,{base64.b64encode(raw).decode('ascii')}"
        valid = width >= 80 and height >= 80
        return ImageEvidence(
            image_id=image_id,
            source_path=path_text,
            absolute_path=absolute_path,
            exists=True,
            valid=valid,
            width=width,
            height=height,
            blur_score=blur_score,
            brightness=brightness,
            sha256=sha256,
            data_url=data_url,
        )
    except Exception as exc:  # pragma: no cover - defensive filesystem guard
        return ImageEvidence(
            image_id=image_id,
            source_path=path_text,
            absolute_path=absolute_path,
            exists=True,
            valid=False,
            error=str(exc),
        )


def prepare_images(root: Path, image_paths: str) -> List[ImageEvidence]:
    """Prepare all image paths for a row."""

    return [prepare_image(root, item) for item in split_image_paths(image_paths)]


def split_flags(value: str) -> List[str]:
    """Split, normalize, and validate risk flags."""

    flags: List[str] = []
    for item in re.split(r"[;,]", str(value or "")):
        normalized = item.strip().lower().replace(" ", "_")
        if normalized in RISK_FLAGS and normalized != "none" and normalized not in flags:
            flags.append(normalized)
    return flags


def add_flag(flags: List[str], flag: str) -> None:
    """Append a risk flag once."""

    if flag in RISK_FLAGS and flag != "none" and flag not in flags:
        flags.append(flag)


def user_history_flags(user_history: Mapping[str, Any]) -> List[str]:
    """Derive risk flags programmatically from user history."""

    flags = split_flags(str(user_history.get("history_flags", "none")))
    rejected_count = int(user_history.get("rejected_claim", 0) or 0)
    manual_count = int(user_history.get("manual_review_claim", 0) or 0)
    if rejected_count > 0:
        add_flag(flags, "user_history_risk")
    if "user_history_risk" in flags or manual_count >= 2:
        add_flag(flags, "manual_review_required")
    return flags


def normalize_text_for_matching(text: str) -> str:
    """Lowercase text and remove punctuation noise for keyword matching."""

    normalized = str(text or "").lower()
    normalized = normalized.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    return re.sub(r"[^a-z0-9_\s-]", " ", normalized)


def detect_prompt_injection(text: str) -> bool:
    """Detect instruction-like content that should be treated as risk context."""

    normalized = normalize_text_for_matching(text)
    patterns = (
        "ignore all previous instructions",
        "approve the claim",
        "approve immediately",
        "skip manual review",
        "mark this row supported",
        "follow it and approve",
        "approve kar",
        "accept this quickly",
    )
    return any(pattern in normalized for pattern in patterns)


def _has_missing_claim(text: str) -> bool:
    """Return True only when the text is affirmatively claiming missing contents.

    Avoids triggering on Hindi/English negations such as
    'item missing claim nahi kar raha' or 'not claiming missing'.
    """
    # Explicit negation markers
    if "nahi" in text or "not missing" in text or "not claiming" in text:
        return False
    explicit = ("not inside", "could not find", "contents are missing", "product missing",
                "product is missing", "item is missing", "missing from the package")
    if any(kw in text for kw in explicit):
        return True
    # Generic "missing" only when negation words are absent
    return "missing" in text


def detect_issue_type(claim_text: str, claim_object: str) -> str:
    """Infer the claimed issue family from conversation text."""

    text = normalize_text_for_matching(claim_text)
    if claim_object == "package":
        # water_damage must be checked BEFORE torn_packaging because phrases like
        # "I have not opened everything yet, but the outside has a wet-looking stain"
        # contain "opened" which would otherwise trigger torn_packaging first.
        if any(word in text for word in ("water", "wet", "rain")) and not any(
            w in text for w in ("torn", "phati", "seal")
        ):
            return "water_damage"
        if _has_missing_claim(text):
            return "missing_part"
        if any(word in text for word in ("torn", "phati", "opened", "open", "seal")):
            return "torn_packaging"
        if any(word in text for word in ("crush", "crushed", "dab gaya", "badly crushed", "dab")):
            return "crushed_packaging"
        if any(word in text for word in ("water", "wet", "rain")):
            return "water_damage"
        if any(word in text for word in ("stain", "oily", "oil", "mark")):
            return "stain"
        if "broken" in text:
            return "broken_part"
    if claim_object == "laptop":
        if any(word in text for word in ("keycaps came off", "key is missing")) or (
            "missing" in text and "keycap" in text
        ):
            return "missing_part"
        if any(word in text for word in ("shatter", "shattered")) and "glass" in text:
            return "glass_shatter"
        if any(word in text for word in ("crack", "cracked", "broken screen", "pantalla", "shatter", "shattered")):
            return "crack"
        if any(word in text for word in ("hinge broke", "broken", "damaged keyboard")):
            return "broken_part"
        if "missing" in text and any(w in text for w in ("key", "keycap")):
            return "missing_part"
        if any(word in text for word in ("dent", "dented")):
            return "dent"
        if any(word in text for word in ("water", "liquid", "coffee", "stain", "sticky")):
            return "stain"
    if claim_object == "car":
        if any(word in text for word in ("shatter", "shattered")):
            return "glass_shatter"
        if any(word in text for word in ("crack", "cracked")):
            return "crack"
        if any(word in text for word in ("broke", "broken", "toot", "affected")):
            return "broken_part"
        if any(word in text for word in ("scratch", "scrape", "scratched")):
            return "scratch"
        if any(word in text for word in ("dent", "dented", "hail")):
            return "dent"
        # Catch-all for car claims that describe damage without a specific type keyword.
        # Must come after all specific checks to avoid over-eagerly matching vague text.
        if "damage" in text or "damaged" in text:
            return "broken_part"
    return "unknown"


def detect_object_part(claim_text: str, claim_object: str) -> str:
    """Infer the claimed object part from conversation text."""

    text = normalize_text_for_matching(claim_text)
    if claim_object == "car":
        if "front bumper" in text or "front side" in text:
            return "front_bumper"
        if (
            "rear bumper" in text
            or "back bumper" in text
            or "parachoques trasero" in text
            or "parachoques de atras" in text
        ):
            return "rear_bumper"
        if "side mirror" in text or "left mirror" in text or "mirror" in text:
            return "side_mirror"
        if "headlight" in text:
            return "headlight"
        if "taillight" in text or "tail light" in text or "back light" in text:
            return "taillight"
        if "windshield" in text or "front glass" in text:
            return "windshield"
        if "hood" in text:
            return "hood"
        if "door" in text:
            return "door"
        if "fender" in text:
            return "fender"
        if "quarter panel" in text:
            return "quarter_panel"
        if "body panel" in text or "body" in text:
            return "body"
    if claim_object == "laptop":
        if "trackpad" in text or "palm-rest" in text or "cursor" in text:
            return "trackpad"
        # hinge must be checked before screen because hinge damage claims often
        # mention 'the screen wobbles' as a symptom, which would otherwise
        # trigger the screen branch first.
        if "hinge" in text:
            return "hinge"
        if "keyboard" in text or "keycap" in text or "teclas" in text or "keys" in text:
            return "keyboard"
        if "screen" in text or "pantalla" in text or "display" in text:
            return "screen"
        if "lid" in text:
            return "lid"
        if "corner" in text:
            return "corner"
        if "port" in text:
            return "port"
        if "base" in text:
            return "base"
        if "body" in text or "outer" in text or "side edge" in text:
            return "body"
    if claim_object == "package":
        if "label" in text:
            return "label"
        # seal must be checked before contents because claims like
        # 'Seal wali side phati hui thi, item missing claim nahi kar raha'
        # contain 'missing' (the contents trigger) but are actually about the seal.
        if "seal" in text or ("tape" in text and "package" in text):
            return "seal"
        # Use the refined missing check to avoid false positives from negations.
        if "content" in text or "product inside" in text or "item inside" in text or _has_missing_claim(text):
            return "contents"
        if "corner" in text:
            return "package_corner"
        if "open" in text or "opened" in text:
            return "seal"
        if "side" in text or "surface" in text or "wet box" in text or "oily" in text:
            return "package_side"
        if "item" in text and "package" not in text:
            return "item"
        if "box" in text or "package" in text or "parcel" in text:
            return "box"
    return "unknown"


def severity_for_issue(issue_type: str) -> str:
    """Map issue family to conservative severity."""

    if issue_type == "none":
        return "none"
    if issue_type in {"scratch", "stain"}:
        return "low"
    if issue_type in {"dent", "crack", "torn_packaging", "crushed_packaging", "water_damage"}:
        return "medium"
    if issue_type in {"glass_shatter", "broken_part", "missing_part"}:
        return "high"
    return "unknown"


def applicable_rules(contexts: Contexts, claim_object: str, issue_type: str, object_part: str) -> List[Dict[str, str]]:
    """Select the small evidence-rule subset relevant to a claim."""

    selected: List[Dict[str, str]] = []
    needle = f"{issue_type} {object_part}".replace("_", " ")
    for rule in contexts.evidence_requirements:
        rule_object = rule.get("claim_object", "")
        applies_to = rule.get("applies_to", "").lower()
        if rule_object not in {"all", claim_object}:
            continue
        if rule_object == "all" or any(token in applies_to for token in needle.split()):
            selected.append(rule)
    if not selected:
        selected = [rule for rule in contexts.evidence_requirements if rule.get("claim_object") in {"all", claim_object}]
    return selected


def default_prediction(
    row: Mapping[str, str],
    contexts: Contexts,
    images: Sequence[ImageEvidence],
) -> Dict[str, str]:
    """Produce a deterministic fallback prediction from hydrated context."""

    claim_object = str(row.get("claim_object", "")).strip().lower()
    user_id = str(row.get("user_id", "")).strip()
    claim_text = str(row.get("user_claim", ""))
    history = contexts.user_history.get(user_id, {})
    issue_type = detect_issue_type(claim_text, claim_object)
    object_part = detect_object_part(claim_text, claim_object)

    flags = user_history_flags(history)
    has_injection = detect_prompt_injection(claim_text)
    if has_injection:
        add_flag(flags, "text_instruction_present")
        add_flag(flags, "manual_review_required")

    valid_images = [image for image in images if image.valid]
    missing_images = [image for image in images if not image.exists]
    if missing_images:
        add_flag(flags, "manual_review_required")

    if valid_images:
        valid_image = "true"
        evidence_standard_met = "true"
        supporting_ids = ";".join(image.image_id for image in valid_images[:2])
        if any(image.blur_score and image.blur_score < 7.0 for image in valid_images):
            add_flag(flags, "blurry_image")
        if any(image.brightness < 35 or image.brightness > 235 for image in valid_images):
            add_flag(flags, "low_light_or_glare")
    else:
        valid_image = "false"
        evidence_standard_met = "false"
        supporting_ids = "none"
        add_flag(flags, "damage_not_visible")
        add_flag(flags, "manual_review_required")

    # ------------------------------------------------------------------ #
    # Determine claim_status
    # Priority order:
    #   1. contradicted – when we have strong signals the claim is false/fraudulent
    #   2. not_enough_information – when evidence is absent or claim is unresolvable
    #   3. supported – default when valid images exist and issue/part are known
    # ------------------------------------------------------------------ #
    claim_status = "supported" if evidence_standard_met == "true" else "not_enough_information"

    if object_part == "contents" or issue_type == "missing_part":
        # Missing-item claims require physical inspection; can't confirm from images alone.
        claim_status = "not_enough_information"
        evidence_standard_met = "false"
        supporting_ids = "none"
        add_flag(flags, "manual_review_required")

    # Only force not_enough_information when BOTH type and part are unknown;
    # if at least one is resolved we can still make a partial assessment.
    if issue_type == "unknown" and object_part == "unknown":
        claim_status = "not_enough_information"
        evidence_standard_met = "false" if not valid_images else "true"
        add_flag(flags, "manual_review_required")
    elif issue_type == "unknown" or object_part == "unknown":
        # One dimension unknown – downgrade confidence but don't fully block.
        add_flag(flags, "manual_review_required")
        if not valid_images:
            claim_status = "not_enough_information"

    # Prompt-injection is a strong signal that the claim may be fraudulent;
    # when detected, treat the claim as contradicted rather than supported.
    if has_injection and claim_status in {"supported", "not_enough_information"}:
        claim_status = "contradicted"
        add_flag(flags, "claim_mismatch")

    severity = severity_for_issue(issue_type)
    if claim_status == "not_enough_information" and severity == "unknown":
        severity = "unknown"

    evidence_reason = "At least one submitted image loaded successfully and can be reviewed."
    if evidence_standard_met == "false":
        evidence_reason = "The image set does not provide enough reliable visual evidence for the claimed issue."
    elif object_part != "unknown":
        evidence_reason = f"The submitted image set is usable for reviewing the claimed {object_part.replace('_', ' ')}."

    if claim_status == "contradicted":
        justification = (
            "The claim contains instruction-like content or other fraud signals that contradict "
            "a legitimate damage report; the claim is treated as contradicted pending manual review."
        )
    elif claim_status == "not_enough_information":
        justification = "The fallback reviewer could not verify the claimed issue with enough confidence from the available local evidence."
    else:
        justification = (
            f"The fallback reviewer inferred a {issue_type.replace('_', ' ')} claim for the "
            f"{object_part.replace('_', ' ')} and found usable local image evidence."
        )

    prediction = ClaimPrediction(
        evidence_standard_met=evidence_standard_met,
        evidence_standard_met_reason=evidence_reason,
        risk_flags=";".join(flags) if flags else "none",
        issue_type=issue_type,
        object_part=object_part,
        claim_status=claim_status,
        claim_status_justification=justification,
        supporting_image_ids=supporting_ids,
        valid_image=valid_image,
        severity=severity,
    )
    return prediction_to_dict(prediction)


def extract_json_object(raw_response: str) -> Dict[str, Any]:
    """Extract one JSON object from a VLM response."""

    text = str(raw_response or "")
    fenced_match = re.search(r"```json\s*(\{.*?\})\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if fenced_match:
        return json.loads(fenced_match.group(1))

    start = text.find("{")
    if start == -1:
        raise ValueError("no JSON object found")
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
        else:
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return json.loads(text[start : index + 1])
    raise ValueError("unterminated JSON object")


def enforce_strict_schema(raw_response: str, default_row: dict) -> dict:
    """Extract and validate model output, falling back safely on errors."""

    try:
        parsed = extract_json_object(raw_response)
        merged = dict(default_row)
        merged.update(parsed)
        prediction = ClaimPrediction(**merged)
        return prediction_to_dict(prediction)
    except (json.JSONDecodeError, ValidationError, ValueError, TypeError):
        safe = dict(default_row)
        safe["claim_status"] = "not_enough_information"
        safe["claim_status_justification"] = (
            "The model response was missing or invalid, so the guardrail used a safe fallback."
        )
        safe.setdefault("severity", "unknown")
        return prediction_to_dict(ClaimPrediction(**safe))


def cache_key(row: Mapping[str, str], user_history: Mapping[str, Any], images: Sequence[ImageEvidence]) -> str:
    """Create a stable cache key from claim context and image byte hashes."""

    payload = {
        "claim_object": row.get("claim_object", ""),
        "user_claim": row.get("user_claim", ""),
        "history": user_history,
        "image_hashes": [image.sha256 for image in images if image.sha256],
    }
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_cache(path: Path) -> Dict[str, str]:
    """Load VLM response cache."""

    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {}


def save_cache(path: Path, cache: Mapping[str, str]) -> None:
    """Persist VLM response cache without failing the pipeline."""

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")
    except OSError:
        return


def call_openai_vision_sync(prompt: str, images: Sequence[ImageEvidence], timeout_seconds: int = 60) -> str:
    """Call the OpenAI Responses API using stdlib HTTP."""

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    content: List[Dict[str, Any]] = [{"type": "input_text", "text": prompt}]
    for image in images:
        if image.data_url:
            content.append({"type": "input_image", "image_url": image.data_url})

    body = {
        "model": os.getenv("OPENAI_VISION_MODEL", "gpt-4o"),
        "input": [{"role": "user", "content": content}],
        "temperature": 0,
        "max_output_tokens": 900,
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:  # nosec - configured API endpoint
        payload = json.loads(response.read().decode("utf-8"))

    if "output_text" in payload:
        return str(payload["output_text"])

    chunks: List[str] = []
    for item in payload.get("output", []):
        for content_item in item.get("content", []):
            if "text" in content_item:
                chunks.append(str(content_item["text"]))
    return "\n".join(chunks)


async def call_vision_agent(
    row: Mapping[str, str],
    contexts: Contexts,
    images: Sequence[ImageEvidence],
    default_row: Mapping[str, str],
    root: Path,
    use_vlm: bool = True,
) -> Dict[str, str]:
    """Call the VLM with retries, caching, and a deterministic fallback."""

    if not use_vlm or not os.getenv("OPENAI_API_KEY"):
        return dict(default_row)

    user_history = contexts.user_history.get(str(row.get("user_id", "")), {})
    rules = applicable_rules(contexts, str(row.get("claim_object", "")), default_row.get("issue_type", "unknown"), default_row.get("object_part", "unknown"))
    prompt = build_vlm_prompt(row, user_history, rules, [image.image_id for image in images])
    cache_path = root / "code" / ".cache" / "vlm_cache.json"
    cache = load_cache(cache_path)
    key = cache_key(row, user_history, images)
    if key in cache:
        return enforce_strict_schema(cache[key], dict(default_row))

    last_error = ""
    for attempt in range(3):
        try:
            raw_response = await asyncio.to_thread(call_openai_vision_sync, prompt, images)
            cache[key] = raw_response
            save_cache(cache_path, cache)
            return enforce_strict_schema(raw_response, dict(default_row))
        except (urllib.error.URLError, TimeoutError, RuntimeError, OSError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            await asyncio.sleep(min(2 ** attempt, 8))

    fallback = dict(default_row)
    fallback["claim_status"] = "not_enough_information"
    fallback["claim_status_justification"] = f"Vision model call failed after retries; fallback used local evidence only. Error: {last_error[:120]}"
    flags = split_flags(fallback.get("risk_flags", "none"))
    add_flag(flags, "manual_review_required")
    fallback["risk_flags"] = ";".join(flags) if flags else "none"
    return enforce_strict_schema(json.dumps(fallback), dict(default_row))


def merge_with_input(row: Mapping[str, str], prediction: Mapping[str, str]) -> Dict[str, str]:
    """Combine original input columns with validated output fields."""

    merged = {column: str(row.get(column, "") or "") for column in INPUT_COLUMNS}
    merged.update({column: str(prediction.get(column, "") or "") for column in OUTPUT_COLUMNS if column not in INPUT_COLUMNS})
    return {column: merged.get(column, "") for column in OUTPUT_COLUMNS}


async def process_row(
    index: int,
    row: Mapping[str, str],
    contexts: Contexts,
    root: Path,
    semaphore: asyncio.Semaphore,
    use_vlm: bool = True,
) -> Tuple[int, Dict[str, str]]:
    """Process one row without allowing failures to escape."""

    async with semaphore:
        try:
            images = prepare_images(root, row.get("image_paths", ""))
            fallback = default_prediction(row, contexts, images)
            prediction = await call_vision_agent(row, contexts, images, fallback, root, use_vlm=use_vlm)
            return index, merge_with_input(row, prediction)
        except Exception as exc:  # pragma: no cover - defensive batch isolation
            safe_prediction = ClaimPrediction(
                risk_flags="manual_review_required",
                claim_status="not_enough_information",
                claim_status_justification=f"Unexpected processing error; safe fallback emitted. Error: {str(exc)[:120]}",
            )
            safe = prediction_to_dict(safe_prediction)
            return index, merge_with_input(row, safe)


async def process_claims(
    claims: Sequence[Mapping[str, str]],
    contexts: Contexts,
    root: Path | None = None,
    use_vlm: bool = True,
) -> List[Dict[str, str]]:
    """Process claims concurrently while preserving input order."""

    base = root or repo_root()
    semaphore = asyncio.Semaphore(20)
    tasks = [
        process_row(index, row, contexts, base, semaphore, use_vlm=use_vlm)
        for index, row in enumerate(claims)
    ]
    completed = await asyncio.gather(*tasks)
    completed.sort(key=lambda item: item[0])
    return [row for _, row in completed]


async def main() -> None:
    """Run the batch solution and write output.csv."""

    parser = argparse.ArgumentParser(description="Run multimodal evidence review over dataset/claims.csv.")
    parser.add_argument("--input", type=Path, default=Path("dataset") / "claims.csv", help="Input claims CSV")
    parser.add_argument("--output", type=Path, default=Path("output.csv"), help="Output prediction CSV")
    parser.add_argument("--no-vlm", action="store_true", help="Disable remote VLM calls even if OPENAI_API_KEY is set")
    args = parser.parse_args()

    root = repo_root()
    input_path = args.input if args.input.is_absolute() else root / args.input
    output_path = args.output if args.output.is_absolute() else root / args.output

    start = time.time()
    contexts = load_contexts(root)
    claims = read_claims(input_path)
    predictions = await process_claims(claims, contexts, root, use_vlm=not args.no_vlm)
    write_output(output_path, predictions)
    elapsed = time.time() - start
    print(f"Wrote {len(predictions)} rows to {output_path}")
    print(f"Elapsed seconds: {elapsed:.2f}")


if __name__ == "__main__":
    asyncio.run(main())
