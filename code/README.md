# HackerRank Orchestrate Solution

## Entry Points

- Main run: `python code/main.py`
- Evaluation: `python code/evaluation/main.py`

The main entry point reads `dataset/claims.csv` and writes root-level `output.csv` with the exact schema from `problem_statement.md`.

## Optional VLM Use

If `OPENAI_API_KEY` is set, `code/main.py` calls the OpenAI Responses API with `gpt-4o` by default. Override the model with:

```bash
set OPENAI_VISION_MODEL=gpt-4o
```

On Unix-like shells:

```bash
export OPENAI_VISION_MODEL=gpt-4o
```

No secrets are stored in the repository. If no API key is available, the system uses deterministic local fallback logic.

## Local Deterministic Mode

To force deterministic fallback mode:

```bash
python code/main.py --no-vlm
```

The fallback still reads the CSVs and images, hydrates user history, applies risk rules, validates schema, and produces a complete CSV.

## Evaluation

Run:

```bash
python code/evaluation/main.py
```

The evaluation harness loads `dataset/sample_claims.csv`, runs the local agent on those rows, reports Macro F1 for `issue_type`, `object_part`, and `claim_status`, prints exact match accuracy, and includes per-label confusion summaries.

To evaluate an existing prediction CSV:

```bash
python code/evaluation/main.py --predictions output.csv
```

## Files

- `code/main.py`: async batch pipeline, context hydration, optional VLM calls, caching, strict guardrails, and CSV export.
- `code/prompts.py`: taxonomy constants and VLM prompt builder.
- `code/evaluation/main.py`: sample evaluation harness.
- `evaluation/evaluation_report.md`: operational analysis for cost, latency, caching, throttling, and reliability.
