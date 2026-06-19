"""Evaluation harness for the HackerRank Orchestrate evidence-review agent.

The script evaluates predictions against ``dataset/sample_claims.csv``.  By
default it imports the local agent and runs it in deterministic fallback mode
against the sample file.  A prediction CSV can also be supplied with
``--predictions`` for offline comparison.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, MutableMapping, Sequence, Tuple


EVALUATED_LABELS: Tuple[str, ...] = ("issue_type", "object_part", "claim_status")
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


def repo_root() -> Path:
    """Return the repository root from this file location."""

    return Path(__file__).resolve().parents[2]


def read_csv(path: Path) -> List[Dict[str, str]]:
    """Read a CSV file into dictionaries, tolerating UTF-8 BOMs."""

    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {path}")
        return [{key: (value or "") for key, value in row.items()} for row in reader]


def normalize_label(value: object) -> str:
    """Normalize a label for comparison."""

    return str(value or "").strip().lower()


def validate_prediction_rows(rows: Sequence[Mapping[str, str]]) -> List[str]:
    """Return validation warnings for missing columns or malformed labels."""

    warnings: List[str] = []
    for index, row in enumerate(rows, start=1):
        missing = [column for column in OUTPUT_COLUMNS if column not in row]
        if missing:
            warnings.append(f"row {index}: missing columns {', '.join(missing)}")
        for label in EVALUATED_LABELS:
            if not normalize_label(row.get(label)):
                warnings.append(f"row {index}: empty {label}")
    return warnings


def confusion_matrix(
    expected_rows: Sequence[Mapping[str, str]],
    predicted_rows: Sequence[Mapping[str, str]],
    label: str,
) -> Dict[str, Counter]:
    """Build a confusion matrix as actual label -> predicted label counts."""

    matrix: Dict[str, Counter] = defaultdict(Counter)
    for expected, predicted in zip(expected_rows, predicted_rows):
        actual_value = normalize_label(expected.get(label))
        predicted_value = normalize_label(predicted.get(label))
        if not predicted_value:
            predicted_value = "__missing__"
        matrix[actual_value][predicted_value] += 1
    return dict(matrix)


def macro_f1(
    expected_rows: Sequence[Mapping[str, str]],
    predicted_rows: Sequence[Mapping[str, str]],
    label: str,
) -> float:
    """Calculate unweighted macro F1 for one categorical column."""

    labels = sorted({normalize_label(row.get(label)) for row in expected_rows})
    if not labels:
        return 0.0

    scores: List[float] = []
    for value in labels:
        true_positive = false_positive = false_negative = 0
        for expected, predicted in zip(expected_rows, predicted_rows):
            actual_value = normalize_label(expected.get(label))
            predicted_value = normalize_label(predicted.get(label))
            if actual_value == value and predicted_value == value:
                true_positive += 1
            elif actual_value != value and predicted_value == value:
                false_positive += 1
            elif actual_value == value and predicted_value != value:
                false_negative += 1

        precision_denominator = true_positive + false_positive
        recall_denominator = true_positive + false_negative
        precision = true_positive / precision_denominator if precision_denominator else 0.0
        recall = true_positive / recall_denominator if recall_denominator else 0.0
        score = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
        scores.append(score)

    return sum(scores) / len(scores)


def exact_match_accuracy(
    expected_rows: Sequence[Mapping[str, str]],
    predicted_rows: Sequence[Mapping[str, str]],
    labels: Iterable[str] = EVALUATED_LABELS,
) -> float:
    """Calculate exact match across the evaluated categorical labels."""

    total = min(len(expected_rows), len(predicted_rows))
    if total == 0:
        return 0.0

    correct = 0
    label_tuple = tuple(labels)
    for expected, predicted in zip(expected_rows, predicted_rows):
        if all(normalize_label(expected.get(label)) == normalize_label(predicted.get(label)) for label in label_tuple):
            correct += 1
    return correct / total


def print_matrix(label: str, matrix: Mapping[str, Counter]) -> None:
    """Print a compact per-label confusion summary."""

    print(f"\nConfusion summary for {label}:")
    for actual in sorted(matrix):
        parts = ", ".join(f"{predicted}={count}" for predicted, count in sorted(matrix[actual].items()))
        print(f"  actual {actual}: {parts}")


async def run_agent_on_sample(root: Path, sample_path: Path) -> List[Dict[str, str]]:
    """Run the local agent on the sample claims without writing output.csv."""

    sys.path.insert(0, str(root / "code"))
    import main as agent_main  # pylint: disable=import-error,import-outside-toplevel

    contexts = agent_main.load_contexts(root)
    claims = read_csv(sample_path)
    return await agent_main.process_claims(claims, contexts, root, use_vlm=False)


def load_predictions(root: Path, prediction_path: Path | None) -> List[Dict[str, str]]:
    """Load predictions from a CSV path when provided."""

    if prediction_path is None:
        raise ValueError("prediction_path cannot be None in load_predictions")
    path = prediction_path if prediction_path.is_absolute() else root / prediction_path
    return read_csv(path)


def align_lengths(
    expected_rows: Sequence[Mapping[str, str]],
    predicted_rows: Sequence[Mapping[str, str]],
) -> Tuple[List[Mapping[str, str]], List[Mapping[str, str]], List[str]]:
    """Trim or pad malformed prediction sets so metrics still print."""

    warnings: List[str] = []
    expected = list(expected_rows)
    predicted = list(predicted_rows)
    if len(predicted) != len(expected):
        warnings.append(f"row count mismatch: expected {len(expected)}, predicted {len(predicted)}")
    if len(predicted) < len(expected):
        missing_count = len(expected) - len(predicted)
        predicted.extend({label: "" for label in OUTPUT_COLUMNS} for _ in range(missing_count))
    return expected, predicted[: len(expected)], warnings


async def async_main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point."""

    parser = argparse.ArgumentParser(description="Evaluate sample claim predictions.")
    parser.add_argument(
        "--predictions",
        type=Path,
        default=None,
        help="Optional prediction CSV. If omitted, runs code/main.py on sample_claims.csv.",
    )
    parser.add_argument(
        "--sample",
        type=Path,
        default=Path("dataset") / "sample_claims.csv",
        help="Sample CSV containing expected labels. Defaults to dataset/sample_claims.csv.",
    )
    args = parser.parse_args(argv)

    root = repo_root()
    sample_path = args.sample if args.sample.is_absolute() else root / args.sample
    expected_rows = read_csv(sample_path)
    if args.predictions is None:
        predicted_rows = await run_agent_on_sample(root, sample_path)
        source = f"local agent deterministic sample run over {sample_path}"
    else:
        predicted_rows = load_predictions(root, args.predictions)
        source = str(args.predictions)

    expected_rows, predicted_rows, length_warnings = align_lengths(expected_rows, predicted_rows)
    validation_warnings = length_warnings + validate_prediction_rows(predicted_rows)

    print("HackerRank Orchestrate Sample Evaluation")
    print(f"Prediction source: {source}")
    print(f"Rows evaluated: {len(expected_rows)}")

    if validation_warnings:
        print("\nValidation warnings:")
        for warning in validation_warnings:
            print(f"  - {warning}")

    print("\nScore report:")
    for label in EVALUATED_LABELS:
        print(f"  Macro F1 {label}: {macro_f1(expected_rows, predicted_rows, label):.4f}")
    print(f"  Exact Match Accuracy ({', '.join(EVALUATED_LABELS)}): {exact_match_accuracy(expected_rows, predicted_rows):.4f}")

    for label in EVALUATED_LABELS:
        print_matrix(label, confusion_matrix(expected_rows, predicted_rows, label))

    return 0


def main() -> None:
    """Synchronous wrapper for console execution."""

    raise SystemExit(asyncio.run(async_main()))


if __name__ == "__main__":
    main()
