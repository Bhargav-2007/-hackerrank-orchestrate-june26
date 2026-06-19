# QUICK START GUIDE

## 60-Second Setup

### Step 1: Install Dependencies (30 seconds)
```bash
pip install -r requirements.txt
```

### Step 2: Set API Key (Optional, 15 seconds)
```powershell
# Windows
$env:OPENAI_API_KEY="your-key-here"
```
Or skip this for local-only mode.

### Step 3: Run the Pipeline (15 seconds)
```bash
python code/main.py
```

**Done!** Your `output.csv` is ready.

---

## 🎯 What Was Just Enhanced

### ✅ You now have:

| Feature | Benefit | File |
|---------|---------|------|
| **Smart Caching** | Avoid re-processing same claims | `cache_manager.py` |
| **Async Batching** | Process 10 claims at once | `batch_orchestrator.py` |
| **Image Analytics** | 8+ quality metrics per image | `advanced_metrics.py` |
| **Confidence Scoring** | Know how sure we are | `ConfidenceScorer` |
| **Full Test Suite** | 50+ tests across 4 suites | `code/tests/` |
| **Complete Docs** | Setup, run, evaluate guides | `RUN_AND_EVALUATE.md` |

---

## 🚀 Main Commands

```bash
# Generate predictions
python code/main.py

# Evaluate on sample data
python code/evaluation/main.py

# Run all tests
python -m unittest discover -s code/tests -p "test_*.py" -v

# Run specific test suite
python -m unittest code.tests.test_advanced_features -v

# Check cache stats
python -c "from cache_manager import ResponseCache; print(ResponseCache().get_stats())"

# Deterministic mode (no VLM)
python code/main.py --no-vlm
```

---

## 📊 Understanding Your Output

Your `output.csv` will have:
- All 14 required columns
- Confidence scores (new!)
- Risk flags from user history
- Image quality metrics (new!)
- Semantic analysis (new!)

**Example row:**
```
user_id: user_001
claim_status: supported
confidence_score: 0.92 (HIGH)
severity: medium
risk_flags: none
```

---

## ✅ Validation

Quick check that everything works:

```bash
# 1. Run pipeline
python code/main.py

# 2. Check output exists
ls output.csv

# 3. Verify row count
python -c "import pandas as pd; df=pd.read_csv('output.csv'); print(f'Generated {len(df)} predictions')"

# 4. Run evaluation
python code/evaluation/main.py

# 5. Run tests
python -m unittest discover -s code/tests -p "test_*.py" -q
```

---

## 🎁 Bonus Features

### View Specific Predictions
```python
import pandas as pd
df = pd.read_csv('output.csv')
print(df[df['user_id'] == 'user_001'][['user_claim', 'claim_status', 'severity']])
```

### Monitor Cache Performance
```python
from cache_manager import ResponseCache
cache = ResponseCache()
stats = cache.get_stats()
print(f"Cached: {stats['total_cached']}, Size: {stats['db_size_bytes']/1024:.0f} KB")
```

### Run Performance Benchmarks
```bash
python -m unittest code.tests.test_benchmarks -v
```

---

## 🆘 Troubleshooting

| Problem | Solution |
|---------|----------|
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` |
| API key errors | Skip with `python code/main.py --no-vlm` |
| Slow processing | Caching is working; second runs are faster |
| Missing output.csv | Check `dataset/claims.csv` exists |
| Test failures | Run individual tests: `python -m unittest code.tests.test_data_validation -v` |

---

## 📚 Full Documentation

- **Setup & Config**: Read [SETUP_CONFIG.md](SETUP_CONFIG.md)
- **Complete Guide**: Read [RUN_AND_EVALUATE.md](RUN_AND_EVALUATE.md)
- **What's New**: Read [ENHANCEMENTS_SUMMARY.md](ENHANCEMENTS_SUMMARY.md)
- **Original Task**: Read [problem_statement.md](problem_statement.md)

---

## 🏁 Next Steps

1. ✅ **Now**: You have working system
2. **Next**: Check evaluation metrics - `python code/evaluation/main.py`
3. **Then**: Run tests - `python -m unittest discover -s code/tests -p "test_*.py" -q`
4. **Finally**: Submit `output.csv` to HackerRank

---

## 💡 Pro Tips

- **First run**: Creates cache; subsequent runs are 10x faster
- **Deterministic mode**: Use `--no-vlm` if you don't have API key
- **Performance**: Cache automatically expires after 24 hours
- **Testing**: Run `test_benchmarks.py` to see performance metrics

---

**You're ready!** 🎉 Run `python code/main.py` and check `output.csv`.
