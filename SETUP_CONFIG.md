# Quick Configuration Guide

## Environment Setup

### 1. Create Virtual Environment (Recommended)

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure API Keys (Optional)

For Vision-Language Model support, set your OpenAI API key:

**Windows (PowerShell):**
```powershell
$env:OPENAI_API_KEY="sk-your-key-here"
```

**Windows (Command Prompt):**
```cmd
setx OPENAI_API_KEY sk-your-key-here
```

**macOS/Linux:**
```bash
export OPENAI_API_KEY="sk-your-key-here"
```

Or create a `.env` file in the repo root:
```
OPENAI_API_KEY=sk-your-key-here
OPENAI_VISION_MODEL=gpt-4o
BATCH_SIZE=10
REQUESTS_PER_SECOND=5
```

### 4. Verify Installation

```bash
python -c "import pandas; import PIL; import pydantic; print('✓ All dependencies installed')"
```

## Configuration Options

### Cache Configuration

Cache directory location (default: `~/.hackerrank_cache`):

```python
from cache_manager import ResponseCache
cache = ResponseCache(cache_dir="/custom/path")
```

### Batch Processing Configuration

**Batch size** (default: 10 claims):
```bash
set BATCH_SIZE=20  # Windows
export BATCH_SIZE=20  # Unix
```

**Rate limiting** (default: 5 requests/second):
```bash
set REQUESTS_PER_SECOND=3  # Windows
export REQUESTS_PER_SECOND=3  # Unix
```

### VLM Configuration

**Model selection** (default: `gpt-4o`):
```bash
set OPENAI_VISION_MODEL=gpt-4o-mini  # Cheaper alternative
```

**Disable VLM** (use local analysis only):
```bash
python code/main.py --no-vlm
```

## Project Structure

```
hackerrank-orchestrate-june26-main/
├── AGENTS.md                      # Hackathon agreement & rules
├── CLAUDE.md                      # Claude-specific config
├── RUN_AND_EVALUATE.md           # Complete guide (THIS FILE)
├── SETUP_CONFIG.md               # Configuration help
├── requirements.txt              # Python dependencies
├── problem_statement.md          # Task description
├── README.md                     # Original README
│
├── code/
│   ├── main.py                   # Main pipeline entry point
│   ├── prompts.py                # VLM prompt templates
│   ├── cache_manager.py          # Response caching layer
│   ├── batch_orchestrator.py     # Async batch processing
│   ├── advanced_metrics.py       # Image quality & similarity
│   ├── README.md                 # Original code README
│   │
│   ├── evaluation/
│   │   └── main.py               # Evaluation harness
│   │
│   └── tests/
│       ├── __init__.py
│       ├── test_advanced_features.py    # Feature tests
│       ├── test_integration.py          # Pipeline tests
│       ├── test_benchmarks.py           # Performance tests
│       └── test_data_validation.py      # Schema tests
│
├── dataset/
│   ├── claims.csv                # Input claims to process
│   ├── sample_claims.csv         # Labeled samples for evaluation
│   ├── user_history.csv          # User risk profiles
│   ├── evidence_requirements.csv  # Evidence standards by claim type
│   │
│   └── images/
│       ├── sample/               # Sample images (for evaluation)
│       │   └── case_001/, case_002/, ...
│       │
│       └── test/                 # Test images (claims to process)
│           └── case_001/, case_003/, ...
│
├── evaluation/
│   └── evaluation_report.md      # Generated evaluation report
│
└── output.csv                    # Generated predictions (production output)
```

## Quick Commands

| Task | Command |
|---|---|
| Install dependencies | `pip install -r requirements.txt` |
| Generate predictions | `python code/main.py` |
| Evaluate performance | `python code/evaluation/main.py` |
| Run all tests | `python -m unittest discover -s code/tests -p "test_*.py" -v` |
| Run specific test | `python -m unittest code.tests.test_advanced_features -v` |
| Deterministic mode | `python code/main.py --no-vlm` |
| Custom output file | `python code/main.py --output my_predictions.csv` |

## Troubleshooting

### ImportError: No module named 'pandas'

```bash
pip install pandas pillow numpy pydantic aiohttp
```

### API Key not recognized

Check that your API key is correctly set:

```python
import os
print(os.getenv('OPENAI_API_KEY'))  # Should print your key
```

### Slow image processing

- Images are cached in memory during batch processing
- For images >5MB, consider resizing
- Use `--no-vlm` to skip VLM calls (fastest mode)

### Cache disk space issues

Clear cache:
```python
from pathlib import Path
import shutil
cache_dir = Path.home() / ".hackerrank_cache"
shutil.rmtree(cache_dir)  # Removes cache database
```

## Advanced Usage

### Monitor Processing

```python
from pathlib import Path
import pandas as pd

# Check progress
output_df = pd.read_csv('output.csv')
print(f"Claims processed: {len(output_df)}")

# Check prediction distribution
print(output_df['claim_status'].value_counts())
```

### Access Cache Statistics

```python
from cache_manager import ResponseCache

cache = ResponseCache()
stats = cache.get_stats()
print(f"Total cached: {stats['total_cached']}")
print(f"Expired entries: {stats['expired_entries']}")
print(f"Cache size: {stats['db_size_bytes'] / (1024*1024):.1f} MB")

# Clear expired entries
cleared = cache.clear_expired()
print(f"Removed {cleared} expired entries")
```

### Performance Profiling

```bash
# Time the main pipeline
python -m timeit -n 1 -r 1 "exec(open('code/main.py').read())"

# Run performance benchmarks
python -m unittest code.tests.test_benchmarks.PerformanceBenchmarks -v
```

## Need Help?

1. Read `RUN_AND_EVALUATE.md` for complete instructions
2. Check `problem_statement.md` for task details
3. Run tests to identify issues: `python -m unittest discover -s code/tests`
4. Review code comments in `main.py` and feature modules
5. Check evaluation report: `evaluation/evaluation_report.md`
