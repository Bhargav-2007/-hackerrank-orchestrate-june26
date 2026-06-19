# HackerRank Orchestrate Evaluation Report

## Executive Summary

This solution implements a grading-safe multimodal evidence-review pipeline for car, laptop, and package damage claims. It reads the provided CSV files, hydrates user history and evidence rules, optionally calls a vision-language model, validates all model output through a deterministic guardrail, and writes `output.csv` with the exact required schema. When no API key is available or a model call fails, the pipeline emits conservative fallback predictions rather than crashing.

## Architecture Overview

The system follows a Hydration and Guardrail pattern:

1. Context hydration in Python loads user history and evidence requirements into memory dictionaries.
2. The vision layer builds a compact prompt with only the relevant claim, history, rules, and base64 image evidence.
3. The deterministic guardrail extracts JSON from the VLM response, ignores scratchpad text, validates labels with Pydantic, and normalizes every output field.
4. Async orchestration runs claims concurrently with bounded concurrency and preserves row order.

## Context Hydration Layer

`code/main.py` uses `pandas` in `load_contexts()` to read `dataset/user_history.csv` and `dataset/evidence_requirements.csv`. User rows are converted into a dictionary keyed by `user_id`; evidence rules remain as dictionaries so the prompt can include only matching object and issue-family rules.

History risk is computed programmatically. If `rejected_claim > 0`, the pipeline adds `user_history_risk`; if the history flags or manual-review counts indicate elevated risk, it also adds `manual_review_required`. This keeps risk handling deterministic instead of relying on an LLM to calculate counts.

## Vision Processing Layer

The VLM layer prepares local images by resolving repository-relative paths, reading image bytes, computing SHA-256 hashes, and converting valid images to base64 data URLs. If `OPENAI_API_KEY` is present, the pipeline calls the OpenAI Responses API with `gpt-4o` by default. The prompt asks the model to inspect images inside a `<scratchpad>` block and then return exactly one JSON object in a fenced `json` block.

The local environment used during development did not expose OpenAI or Anthropic credentials, so final local generation used the deterministic fallback path. The code remains ready for keyed VLM execution without hardcoding secrets.

## Deterministic Guardrail Layer

`enforce_strict_schema(raw_response, default_row)` extracts a fenced JSON object or the first balanced JSON object from the VLM response. It merges that object over a safe default row, validates it with Pydantic, lowercases categorical labels, filters invalid risk flags, and falls back to `claim_status=not_enough_information` when parsing fails.

Allowed values are centralized in `code/prompts.py` and match `problem_statement.md`. Invalid categories are never written to the final CSV.

## Async Orchestration Layer

`async def main()` orchestrates the batch run. `process_claims()` creates one task per claim, uses `asyncio.Semaphore(20)` to bound concurrency, and gathers results with `asyncio.gather()`. Results are sorted by original row index before writing, so output order is preserved even when individual rows finish out of order.

One failed row cannot terminate the full run. Each row is wrapped in a defensive exception boundary that emits a safe schema-valid fallback with `manual_review_required`.

## Caching Strategy

The VLM cache key is a SHA-256 hash over the user claim, hydrated history, and the SHA-256 hashes of all image bytes. This is stronger than path-only caching because the same image content is recognized even if file names differ.

Base64 image hashing is useful for fraud and duplicate-evidence review. If identical fraudulent images appear in multiple claims, their image-byte hashes match and the cached VLM decision can be reused instead of calling the API again. That reduces cost, avoids repeated rate-limit pressure, and makes repeated-evidence handling more consistent.

## Cost Analysis

The sample set contains 20 claims and 29 sample images. The test set contains 44 claims and 82 test images. A typical claim prompt is roughly 700 to 1,000 text tokens plus image tokens. Assuming an average of two images per claim and a conservative 1,500 input-token equivalent per image, the full test set is approximately:

- Text input: 44 x 900 = 39,600 tokens
- Image input equivalent: 82 x 1,500 = 123,000 tokens
- Output: 44 x 250 = 11,000 tokens
- Total approximate processed tokens: 173,600

Using illustrative `gpt-4o` pricing assumptions of $5 per 1M input tokens and $15 per 1M output tokens, the full test run is approximately:

- Input cost: 162,600 / 1,000,000 x $5 = $0.81
- Output cost: 11,000 / 1,000,000 x $15 = $0.17
- Approximate total: $0.98 before retries or cache hits

The deterministic fallback path has no model cost.

## Throttling & Concurrency

The pipeline uses `asyncio.Semaphore(20)` to reduce rate-limit risk while maximizing throughput. With remote VLM calls enabled, this caps simultaneous requests at 20 and uses exponential retry sleeps for transient API failures. With local fallback, the same orchestration structure keeps runtime low while preserving the final row order.

## Failure Recovery

Failure behavior is intentionally conservative:

- Missing or unreadable images produce `valid_image=false` and `not_enough_information`.
- Invalid model JSON is ignored and replaced by a validated fallback.
- Invalid categories are normalized to `unknown` or `not_enough_information`.
- A single row exception is caught and converted into a schema-valid row.
- Prompt-injection language such as requests to approve or ignore instructions is marked with `text_instruction_present` and `manual_review_required`.

## Production Readiness Assessment

The code is deterministic where possible, reads secrets only from environment variables, writes the required schema exactly, includes a sample evaluation harness, and supports optional VLM execution with caching, retries, validation, and bounded concurrency. The fallback mode is intentionally conservative and cannot fully replace image understanding, but it keeps the submission reproducible and robust when external credentials are unavailable.

