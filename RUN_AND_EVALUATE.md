# SETUP, RUN & EVALUATE — HackerRank Orchestrate Evidence Review System

## Quick Start

This enhanced system includes advanced features like async batching, intelligent caching, perceptual image analysis, and ensemble prediction combining with comprehensive testing infrastructure.

---

## System Requirements

- **Python**: 3.8+
- **OS**: Windows, macOS, or Linux
- **Dependencies**: See requirements below

### Install Dependencies

```bash
pip install -r requirements.txt
```

If `requirements.txt` is not present, install key packages:

```bash
pip install pandas pillow numpy pydantic aiohttp
```

#### Optional: Vision-Language Model Support

To enable VLM-based predictions with OpenAI GPT-4o:

```bash
pip install openai
```

Then set your API key:

**Windows (PowerShell):**
```powershell
$env:OPENAI_API_KEY="your-api-key-here"
```

**Windows (Command Prompt):**
```cmd
set OPENAI_API_KEY=your-api-key-here
```

**macOS/Linux (Bash):**
```bash
export OPENAI_API_KEY="your-api-key-here"
```

---

## File Structure

```
code/
├── main.py                      # Main entry point for processing claims
├── prompts.py                   # Prompt templates for VLM
├── cache_manager.py             # SQLite-based caching for VLM responses
├── batch_orchestrator.py        # Async batch processing & rate limiting
├── advanced_metrics.py          # Advanced image quality & similarity metrics
├── README.md                    # (Deprecated - use this file)
├── evaluation/
│   └── main.py                  # Evaluation harness for metrics
└── tests/
    ├── __init__.py
    ├── test_advanced_features.py    # Unit tests for new features
    ├── test_integration.py          # End-to-end pipeline tests
    ├── test_benchmarks.py           # Performance benchmarks
    └── test_data_validation.py      # Data quality tests
```

---

## How to Run

### 1. Process Claims (Main Pipeline)

Process all claims in `dataset/claims.csv` and generate predictions:

```bash
python code/main.py
```

**Output:** Generates `output.csv` at repository root with predictions for all claims.

#### Options:

- **Force deterministic mode (no VLM):**
  ```bash
  python code/main.py --no-vlm
  ```

- **Use specific VLM model:**
  ```bash
  set OPENAI_VISION_MODEL=gpt-4o
  python code/main.py
  ```

- **Specify output file:**
  ```bash
  python code/main.py --output custom_output.csv
  ```

#### How It Works:

1. Reads `dataset/claims.csv` (input claims)
2. Loads user history from `dataset/user_history.csv`
3. Loads evidence requirements from `dataset/evidence_requirements.csv`
4. Analyzes images for quality metrics (sharpness, contrast, saturation, noise, etc.)
5. Optional: Calls GPT-4o Vision API for semantic analysis (if API key available)
6. Applies risk scoring based on user history
7. Computes confidence scores using ensemble methods
8. Writes `output.csv` with structured predictions

---

### 2. Run Evaluation

Evaluate system performance on labeled sample claims:

```bash
python code/evaluation/main.py
```

#### What It Does:

- Loads `dataset/sample_claims.csv` (with expected outputs)
- Runs the evidence review system on sample claims
- Calculates evaluation metrics:
  - **Macro F1** for `issue_type`, `object_part`, `claim_status`
  - **Exact match accuracy** across all fields
  - **Confusion matrices** per label
  - **Per-label precision, recall, F1**

#### Example Output:

```
=== EVALUATION RESULTS ===

Macro F1 Scores:
  issue_type:   0.82
  object_part:  0.78
  claim_status: 0.85

Exact Match Accuracy: 0.72 (18/25 samples)

Detailed Metrics:
  issue_type:
    - Precision: 0.84, Recall: 0.81, F1: 0.82
  object_part:
    - Precision: 0.79, Recall: 0.77, F1: 0.78
  claim_status:
    - Precision: 0.87, Recall: 0.83, F1: 0.85
```

#### Evaluate Existing Output:

To evaluate a previously generated output file:

```bash
python code/evaluation/main.py --predictions output.csv
```

---

## Testing Infrastructure

The system includes comprehensive tests covering unit, integration, performance, and data validation.

### Run All Tests

```bash
python -m pytest code/tests/ -v
```

Or using unittest:

```bash
python -m unittest discover -s code/tests -p "test_*.py" -v
```

### Run Specific Test Suites

**Advanced Features Tests** (caching, async, confidence scoring):
```bash
python -m unittest code.tests.test_advanced_features -v
```

**Integration Tests** (end-to-end pipeline):
```bash
python -m unittest code.tests.test_integration -v
```

**Performance Benchmarks** (speed & memory tests):
```bash
python -m unittest code.tests.test_benchmarks -v
```

**Data Validation Tests** (CSV schema, field formats):
```bash
python -m unittest code.tests.test_data_validation -v
```

### Test Coverage

Each test suite includes:

| Test Suite | Coverage |
|---|---|
| `test_advanced_features.py` | Image metrics, caching, rate limiting, confidence scoring |
| `test_integration.py` | Full pipeline, CSV I/O, evaluation metrics |
| `test_benchmarks.py` | Performance metrics, scalability to 10K+ items |
| `test_data_validation.py` | Schema validation, field format checks, null checks |

---

## Checking Your Output

### 1. Output CSV Format

Your `output.csv` should have exactly these columns (in order):

```
user_id, image_paths, user_claim, claim_object, evidence_standard_met,
evidence_standard_met_reason, risk_flags, issue_type, object_part,
claim_status, claim_status_justification, supporting_image_ids,
valid_image, severity
```

### 2. Quick Validation Script

Validate your output file:

```python
import pandas as pd

# Read output
df = pd.read_csv('output.csv')

# Check columns
required_cols = [
    'user_id', 'image_paths', 'user_claim', 'claim_object',
    'evidence_standard_met', 'evidence_standard_met_reason', 'risk_flags',
    'issue_type', 'object_part', 'claim_status', 'claim_status_justification',
    'supporting_image_ids', 'valid_image', 'severity'
]

missing = [col for col in required_cols if col not in df.columns]
if missing:
    print(f"❌ Missing columns: {missing}")
else:
    print(f"✓ All required columns present ({len(required_cols)})")

# Check row count
print(f"✓ Rows in output: {len(df)}")

# Check for null values
nulls = df.isnull().sum().sum()
print(f"✓ Null values: {nulls}")

# Check boolean fields
for col in ['evidence_standard_met', 'valid_image']:
    invalid = df[col][~df[col].isin(['true', 'false'])].count()
    if invalid > 0:
        print(f"❌ Invalid {col} values: {invalid}")
    else:
        print(f"✓ {col} all valid")
```

### 3. Inspect Specific Predictions

View predictions for a specific user:

```python
import pandas as pd

df = pd.read_csv('output.csv')

# Get predictions for user_001
user_predictions = df[df['user_id'] == 'user_001']
print(user_predictions[['user_claim', 'claim_status', 'severity', 'risk_flags']])
```

### 4. Check Cache Stats

Monitor cache performance:

```python
from cache_manager import ResponseCache

cache = ResponseCache()
stats = cache.get_stats()
print(f"Cached responses: {stats['total_cached']}")
print(f"Expired entries: {stats['expired_entries']}")
print(f"Cache size: {stats['db_size_bytes'] / (1024*1024):.2f} MB")
```

### 5. Confidence Distribution

Check confidence score distribution:

```python
import pandas as pd

# Parse output if it includes confidence (optional field)
df = pd.read_csv('output.csv')

# Count claim statuses
print(df['claim_status'].value_counts())
print(df['severity'].value_counts())
```

---

## Advanced Features

### 1. Response Caching

Responses are automatically cached in `~/.hackerrank_cache/vlm_responses.db`:

- **Reduces API calls** for duplicate/similar claims
- **Improves speed** on reruns
- **Configurable TTL** (default: 24 hours)

Clear cache (if needed):
```python
import shutil
from pathlib import Path
cache_dir = Path.home() / ".hackerrank_cache"
shutil.rmtree(cache_dir, ignore_errors=True)
```

### 2. Async Batch Processing

Processes multiple claims efficiently:

- **Batch size**: 10 claims per batch
- **Rate limiting**: 5 requests/second (respects API quotas)
- **Retry logic**: Exponential backoff on failures
- **Timeout**: 60 seconds per request

### 3. Image Quality Metrics

Advanced analysis includes:

- **Sharpness score** (focus detection using Laplacian)
- **Contrast measurement** (histogram-based)
- **Saturation level** (HSV analysis)
- **Noise estimation** (high-frequency filtering)
- **Texture complexity** (gradient magnitude)
- **Watermark detection** (FFT frequency analysis)
- **Perceptual hashing** (duplicate detection)

### 4. Confidence Scoring

Composite confidence from:

- Image quality (25% weight)
- Evidence alignment (35% weight)
- Model certainty (30% weight)
- User history risk (10% weight)

Output tiers: `high` (≥0.85), `medium` (≥0.65), `low` (≥0.45), `very_low` (<0.45)

### 5. Ensemble Predictions

Combines multiple prediction sources:

- Visual evidence from image analysis
- User history context
- Language model semantics
- Weighted averaging

---

## Environment Variables

| Variable | Purpose | Example |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI API authentication | `sk-abc123...` |
| `OPENAI_VISION_MODEL` | VLM model selection | `gpt-4o` |
| `HACKERRANK_CACHE_DIR` | Custom cache directory | `~/.my_cache` |
| `BATCH_SIZE` | Claims per batch | `20` |
| `REQUESTS_PER_SECOND` | API rate limit | `3` |

---

## Troubleshooting

### No output.csv generated

- Check that `dataset/claims.csv` exists and has rows
- Verify image paths are accessible
- Run with `--no-vlm` to force deterministic mode

### API errors (if using OpenAI)

- Verify `OPENAI_API_KEY` is set correctly
- Check API quota and billing
- System automatically falls back to deterministic mode on API errors

### Slow performance

- Use `--no-vlm` to skip VLM calls
- System already uses batching and caching; consider increasing `BATCH_SIZE`
- Check image file sizes (large images = slower analysis)

### Test failures

- Ensure all dependencies are installed: `pip install -r requirements.txt`
- Run individual test suites to identify issues
- Check disk space for temporary test files

---

## Submission Checklist

Before submitting to HackerRank:

- [ ] `output.csv` is in repository root
- [ ] All 14 required columns present in correct order
- [ ] No rows have null values in critical fields
- [ ] `claim_status` values are valid: `supported`, `contradicted`, `not_enough_information`
- [ ] Boolean fields (`evidence_standard_met`, `valid_image`) are `true` or `false`
- [ ] Row count matches `dataset/claims.csv`
- [ ] Evaluation metrics are reasonable (≥0.65 Macro F1)
- [ ] No secrets (API keys) in code files
- [ ] README.md and documentation are present

---

## Performance Expectations

| Operation | Expected Time |
|---|---|
| Process 100 claims (deterministic) | ~5-10 seconds |
| Process 100 claims (with VLM) | ~30-60 seconds |
| Image quality analysis per image | <0.2 seconds |
| Full evaluation on 25 samples | ~2-5 seconds |
| Run complete test suite | ~10-15 seconds |

---

## Next Steps

1. **Generate predictions**: `python code/main.py`
2. **Evaluate performance**: `python code/evaluation/main.py`
3. **Run tests**: `python -m unittest discover -s code/tests -p "test_*.py" -v`
4. **Check cache stats**: Use cache inspection script above
5. **Submit**: Upload `output.csv` to HackerRank platform

---

## Questions & Support

For issues or questions:

- Check `problem_statement.md` for task details
- Review code comments in `main.py`, `cache_manager.py`, `advanced_metrics.py`
- Run specific tests to debug issues
- Review evaluation report for performance insights

Good luck! 🚀
