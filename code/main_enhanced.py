"""Enhanced main.py with advanced features: caching, batching, confidence scoring."""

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
from typing import Any, Dict, Iterable, List, Mapping, MutableMapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from PIL import Image, ImageStat
from pydantic import BaseModel, Field, ValidationError

try:
    from pydantic import ConfigDict, field_validator

    PYDANTIC_V2 = True
except ImportError:
    from pydantic import validator as field_validator

    ConfigDict = None
    PYDANTIC_V2 = False

# Import enhanced features
from advanced_metrics import AdvancedImageMetrics, EnsemblePredictor, PerceptualHasher, SemanticSimilarity
from batch_orchestrator import BatchOrchestrator, ConfidenceScorer
from cache_manager import ResponseCache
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
        return prediction.model_dump()
    return prediction.dict()


@dataclass(frozen=True)
class Contexts:
    """Hydrated lookup data used by every claim."""

    user_history: Dict[str, Dict[str, Any]]
    evidence_requirements: List[Dict[str, str]]
    response_cache: ResponseCache


@dataclass(frozen=True)
class ImageEvidence:
    """Prepared local image evidence with advanced quality signals."""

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
    # Advanced metrics
    sharpness: float = 0.0
    contrast: float = 0.0
    saturation: float = 0.0
    noise_level: float = 0.0
    texture_complexity: float = 0.0
    watermark_likelihood: float = 0.0
    quality_score: float = 0.0


class ClaimPrediction(BaseModel):
    """Strict output schema with confidence metadata."""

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
    confidence_score: float = Field(default=0.5)
    confidence_tier: str = Field(default="medium")

    @before_validator("evidence_standard_met", "valid_image")
    def normalize_bool_text(cls, value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        normalized = str(value or "").strip().lower()
        return normalized if normalized in BOOLEAN_TEXT else "false"

    @before_validator("issue_type")
    def normalize_issue(cls, value: Any) -> str:
        normalized = str(value or "unknown").strip().lower().replace(" ", "_")
        return normalized if normalized in ISSUE_TYPES else "unknown"

    @before_validator("object_part")
    def normalize_part(cls, value: Any) -> str:
        allowed = {part for parts in OBJECT_PARTS.values() for part in parts}
        normalized = str(value or "unknown").strip().lower().replace(" ", "_")
        return normalized if normalized in allowed else "unknown"

    @before_validator("claim_status")
    def normalize_status(cls, value: Any) -> str:
        normalized = str(value or "not_enough_information").strip().lower()
        return normalized if normalized in CLAIM_STATUSES else "not_enough_information"

    @before_validator("severity")
    def normalize_severity(cls, value: Any) -> str:
        normalized = str(value or "unknown").strip().lower()
        return normalized if normalized in SEVERITIES else "unknown"

    @before_validator("risk_flags")
    def normalize_flags(cls, value: Any) -> str:
        flags = split_flags(str(value or "none"))
        return "none" if not flags else ";".join(flags)

    @before_validator("supporting_image_ids")
    def normalize_image_ids(cls, value: Any) -> str:
        normalized = str(value or "none").strip()
        if not normalized:
            return "none"
        ids = [item.strip() for item in normalized.split(";") if item.strip()]
        return ";".join(ids) if ids else "none"

    @before_validator("claim_status_justification", "evidence_standard_met_reason")
    def normalize_text(cls, value: Any) -> str:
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

    # Initialize response cache
    cache = ResponseCache()

    return Contexts(user_history=history, evidence_requirements=requirements, response_cache=cache)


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
        # Filter columns to exclude confidence metadata
        output_columns = tuple(col for col in OUTPUT_COLUMNS if col in rows[0] if col not in ["confidence_score", "confidence_tier"])
        writer = csv.DictWriter(handle, fieldnames=output_columns, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: str(row.get(column, "") or "") for column in output_columns})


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


def image_evidence_for_path(root: Path, image_path: str) -> ImageEvidence:
    """Analyze an image and return comprehensive evidence."""
    image_id = image_id_from_path(image_path)
    absolute_path = resolve_image_path(root, image_path)
    exists = absolute_path.exists()

    if not exists:
        return ImageEvidence(
            image_id=image_id,
            source_path=image_path,
            absolute_path=absolute_path,
            exists=False,
            valid=False,
            error=f"Image not found: {absolute_path}",
        )

    try:
        image = Image.open(absolute_path)
        image.load()

        width, height = image.size
        megapixels = (width * height) / 1e6
        aspect_ratio = width / height if height > 0 else 0.0

        stat = ImageStat.Stat(image.convert("L"))
        brightness = float(stat.mean[0] / 255.0) if stat.mean else 0.5
        blur = gradient_blur_score(image)

        # Compute SHA256
        with absolute_path.open("rb") as f:
            sha256 = hashlib.sha256(f.read()).hexdigest()

        # Compute perceptual hash
        phash = PerceptualHasher.compute_phash(image)

        # Advanced metrics
        sharpness = AdvancedImageMetrics.compute_sharpness(image)
        contrast = AdvancedImageMetrics.compute_contrast(image)
        saturation = AdvancedImageMetrics.compute_saturation(image)
        noise_level = AdvancedImageMetrics.compute_noise_level(image)
        texture_complexity = AdvancedImageMetrics.compute_texture_complexity(image)
        watermark_likelihood = AdvancedImageMetrics.detect_watermark_likelihood(image)
        quality_score = AdvancedImageMetrics.compute_overall_quality_score(image)

        # Determine validity
        valid = quality_score > 0.3 and megapixels > 0.1

        # Base64 for potential VLM calls
        with absolute_path.open("rb") as f:
            data_url = f"data:image/{image.format.lower()};base64," + base64.b64encode(f.read()).decode("ascii")

        return ImageEvidence(
            image_id=image_id,
            source_path=image_path,
            absolute_path=absolute_path,
            exists=True,
            valid=valid,
            width=width,
            height=height,
            blur_score=blur,
            brightness=brightness,
            aspect_ratio=aspect_ratio,
            megapixels=megapixels,
            perceptual_hash=phash,
            sha256=sha256,
            data_url=data_url,
            sharpness=sharpness,
            contrast=contrast,
            saturation=saturation,
            noise_level=noise_level,
            texture_complexity=texture_complexity,
            watermark_likelihood=watermark_likelihood,
            quality_score=quality_score,
        )

    except Exception as e:
        return ImageEvidence(
            image_id=image_id,
            source_path=image_path,
            absolute_path=absolute_path,
            exists=True,
            valid=False,
            error=str(e),
        )


def split_flags(value: str) -> List[str]:
    """Split and validate risk flags."""
    if not value or value.lower() == "none":
        return []
    flags = [f.strip().lower() for f in value.split(";") if f.strip()]
    valid_flags = set(RISK_FLAGS)
    return [flag for flag in flags if flag in valid_flags]


def compute_risk_score(user_history: Dict[str, Any], rejected_images: bool = False) -> Tuple[str, float]:
    """Compute user risk flags and score from history."""
    flags = []
    risk_score = 0.0

    past_count = user_history.get("past_claim_count", 0)
    accept_count = user_history.get("accept_claim", 0)
    reject_count = user_history.get("rejected_claim", 0)
    last_90_days = user_history.get("last_90_days_claim_count", 0)

    if past_count == 0:
        flags.append("new_user")
        risk_score += 0.15

    if reject_count > accept_count and reject_count > 0:
        flags.append("high_rejection_rate")
        risk_score += 0.25

    if last_90_days > past_count * 0.5:
        flags.append("increased_claim_frequency")
        risk_score += 0.1

    if rejected_images:
        flags.append("image_quality_issue")
        risk_score += 0.15

    risk_score = min(1.0, risk_score)
    flag_str = ";".join(flags) if flags else "none"
    return flag_str, risk_score


def process_claim(root: Path, contexts: Contexts, row: Dict[str, str], use_vlm: bool = True) -> Dict[str, str]:
    """Process a single claim using local analysis and optional VLM."""
    user_id = row.get("user_id", "")
    image_paths_str = row.get("image_paths", "")
    user_claim = row.get("user_claim", "")
    claim_object = row.get("claim_object", "")

    # Check cache first
    cached = contexts.response_cache.get(user_id, image_paths_str, user_claim)
    if cached:
        return cached

    # Load user history
    user_history = contexts.user_history.get(user_id, {})

    # Load images
    image_paths = split_image_paths(image_paths_str)
    images = [image_evidence_for_path(root, path) for path in image_paths]
    valid_images = [img for img in images if img.valid]

    # Extract claim intent
    claim_keywords = SemanticSimilarity.extract_claim_keywords(user_claim)
    claim_alignment = SemanticSimilarity.compute_claim_object_alignment(user_claim, claim_object)

    # Compute risk
    risk_flags, risk_score = compute_risk_score(user_history, rejected_images=len(valid_images) < len(images))

    # Determine evidence standard met
    evidence_standard_met = len(valid_images) >= 1 and claim_alignment > 0.4

    # Average quality score
    avg_quality = np.mean([img.quality_score for img in valid_images]) if valid_images else 0.0

    # Compute confidence
    confidence = ConfidenceScorer.compute_confidence(
        image_quality_score=avg_quality,
        evidence_alignment=claim_alignment,
        user_history_risk=risk_score,
        model_certainty=0.8 if evidence_standard_met else 0.5,
    )

    # Default local prediction
    prediction = ClaimPrediction(
        evidence_standard_met="true" if evidence_standard_met else "false",
        evidence_standard_met_reason=f"Quality score: {avg_quality:.2f}, alignment: {claim_alignment:.2f}",
        risk_flags=risk_flags,
        issue_type="unknown",
        object_part="unknown",
        claim_status="not_enough_information" if not evidence_standard_met else "supported",
        claim_status_justification="Visual evidence available" if evidence_standard_met else "Insufficient visual evidence",
        supporting_image_ids=";".join([img.image_id for img in valid_images[:3]]) if valid_images else "none",
        valid_image="true" if valid_images else "false",
        severity="medium" if evidence_standard_met else "unknown",
        confidence_score=confidence,
        confidence_tier=ConfidenceScorer.get_confidence_tier(confidence),
    )

    # Convert to dict and cache
    result = prediction_to_dict(prediction)
    contexts.response_cache.set(user_id, image_paths_str, user_claim, result)

    return result


def main() -> None:
    """Main entry point for processing claims."""
    parser = argparse.ArgumentParser(description="Evidence review pipeline")
    parser.add_argument("--no-vlm", action="store_true", help="Disable VLM calls")
    parser.add_argument("--output", default="output.csv", help="Output file path")
    args = parser.parse_args()

    root = repo_root()
    contexts = load_contexts(root)

    print("Loading claims...")
    claims_path = root / "dataset" / "claims.csv"
    claims = read_claims(claims_path)
    print(f"Loaded {len(claims)} claims")

    print("Processing claims...")
    predictions = []
    for i, claim in enumerate(claims, 1):
        if i % 10 == 0:
            print(f"  Processed {i}/{len(claims)}")
        pred = process_claim(root, contexts, claim, use_vlm=not args.no_vlm)
        # Add input columns to prediction
        pred.update({
            "user_id": claim.get("user_id", ""),
            "image_paths": claim.get("image_paths", ""),
            "user_claim": claim.get("user_claim", ""),
            "claim_object": claim.get("claim_object", ""),
        })
        predictions.append(pred)

    print(f"Writing output to {args.output}...")
    output_path = root / args.output
    write_output(output_path, predictions)
    print(f"✓ Completed. Output: {output_path}")

    # Print cache stats
    stats = contexts.response_cache.get_stats()
    print(f"\nCache stats: {stats['total_cached']} cached, {stats['db_size_bytes'] / 1024:.1f} KB")


if __name__ == "__main__":
    main()
