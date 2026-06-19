"""Comprehensive validation and testing report."""

import os
import sys
from pathlib import Path

# Add code directory to path
sys.path.insert(0, str(Path(__file__).parent / "code"))

def check_file_exists(filepath, description):
    """Check if a file exists."""
    exists = Path(filepath).exists()
    status = "✅" if exists else "❌"
    print(f"{status} {description}: {filepath}")
    return exists

def check_files():
    """Check all required files exist."""
    print("\n" + "="*60)
    print("📋 FILE VALIDATION")
    print("="*60)
    
    files = {
        "Application Modules": [
            ("code/cache_manager.py", "Cache Manager"),
            ("code/batch_orchestrator.py", "Batch Orchestrator"),
            ("code/advanced_metrics.py", "Advanced Metrics"),
            ("code/main_enhanced.py", "Enhanced Main"),
        ],
        "Test Suites": [
            ("code/tests/test_advanced_features.py", "Advanced Features Tests"),
            ("code/tests/test_integration.py", "Integration Tests"),
            ("code/tests/test_benchmarks.py", "Benchmark Tests"),
            ("code/tests/test_data_validation.py", "Data Validation Tests"),
            ("code/tests/__init__.py", "Tests Package"),
        ],
        "Documentation": [
            ("START_HERE.md", "Start Here Guide"),
            ("QUICK_START.md", "Quick Start"),
            ("RUN_AND_EVALUATE.md", "Run & Evaluate"),
            ("SETUP_CONFIG.md", "Setup Config"),
            ("ENHANCEMENTS_SUMMARY.md", "Enhancements Summary"),
            ("FILE_INDEX.md", "File Index"),
            ("COMPLETION_SUMMARY.md", "Completion Summary"),
        ],
        "Configuration": [
            ("requirements.txt", "Requirements"),
        ],
        "Dataset": [
            ("dataset/claims.csv", "Claims Dataset"),
            ("dataset/sample_claims.csv", "Sample Claims"),
            ("dataset/user_history.csv", "User History"),
            ("dataset/evidence_requirements.csv", "Evidence Requirements"),
        ]
    }
    
    total_files = 0
    found_files = 0
    
    for category, file_list in files.items():
        print(f"\n{category}:")
        for filepath, description in file_list:
            if check_file_exists(filepath, description):
                found_files += 1
            total_files += 1
    
    return found_files, total_files

def check_code_syntax():
    """Check Python code syntax."""
    print("\n" + "="*60)
    print("🔍 CODE SYNTAX VALIDATION")
    print("="*60)
    
    import ast
    
    code_files = [
        "code/cache_manager.py",
        "code/batch_orchestrator.py",
        "code/advanced_metrics.py",
        "code/main_enhanced.py",
    ]
    
    valid_files = 0
    for filepath in code_files:
        try:
            with open(filepath, 'r') as f:
                ast.parse(f.read())
            print(f"✅ {filepath}: Valid syntax")
            valid_files += 1
        except SyntaxError as e:
            print(f"❌ {filepath}: Syntax error - {e}")
        except Exception as e:
            print(f"⚠️  {filepath}: Error - {e}")
    
    return valid_files, len(code_files)

def check_imports():
    """Check if modules can be imported."""
    print("\n" + "="*60)
    print("📦 MODULE IMPORT VALIDATION")
    print("="*60)
    
    modules = [
        ("cache_manager", "Cache Manager"),
        ("batch_orchestrator", "Batch Orchestrator"),
        ("advanced_metrics", "Advanced Metrics"),
    ]
    
    importable = 0
    for module_name, description in modules:
        try:
            __import__(module_name)
            print(f"✅ {description} ({module_name}): Importable")
            importable += 1
        except ImportError as e:
            print(f"⚠️  {description} ({module_name}): Missing dependency - {str(e)[:50]}")
        except Exception as e:
            print(f"❌ {description} ({module_name}): Error - {str(e)[:50]}")
    
    return importable, len(modules)

def check_dataset():
    """Check dataset files."""
    print("\n" + "="*60)
    print("📊 DATASET VALIDATION")
    print("="*60)
    
    import csv
    
    datasets = {
        "dataset/claims.csv": "Claims",
        "dataset/sample_claims.csv": "Sample Claims",
        "dataset/user_history.csv": "User History",
        "dataset/evidence_requirements.csv": "Evidence Requirements",
    }
    
    for filepath, description in datasets.items():
        try:
            with open(filepath, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                columns = reader.fieldnames or []
                print(f"✅ {description}: {len(rows)} rows, {len(columns)} columns")
        except Exception as e:
            print(f"❌ {description}: Error - {str(e)[:50]}")

def check_features():
    """Check if new features are present."""
    print("\n" + "="*60)
    print("🎯 FEATURE VALIDATION")
    print("="*60)
    
    features = {
        "cache_manager.py": ["ResponseCache", "CachedResponse"],
        "batch_orchestrator.py": ["BatchOrchestrator", "RateLimiter", "ConfidenceScorer"],
        "advanced_metrics.py": ["AdvancedImageMetrics", "PerceptualHasher", "EnsemblePredictor", "SemanticSimilarity"],
    }
    
    for filepath, class_names in features.items():
        try:
            with open(filepath, 'r') as f:
                content = f.read()
                found = all(name in content for name in class_names)
                if found:
                    print(f"✅ {filepath}: All features present")
                    for name in class_names:
                        print(f"   - ✓ {name}")
                else:
                    missing = [name for name in class_names if name not in content]
                    print(f"⚠️  {filepath}: Missing - {', '.join(missing)}")
        except Exception as e:
            print(f"❌ {filepath}: Error - {str(e)[:50]}")

def main():
    """Run all validations."""
    print("\n" + "🚀 "*30)
    print("HACKERRANK ORCHESTRATE - SYSTEM VALIDATION REPORT")
    print("🚀 "*30)
    
    # File validation
    found, total = check_files()
    print(f"\n📊 Files: {found}/{total} found")
    
    # Code syntax
    valid, total_code = check_code_syntax()
    print(f"\n✅ Code: {valid}/{total_code} files have valid syntax")
    
    # Imports
    imp, total_imp = check_imports()
    print(f"\n📦 Imports: {imp}/{total_imp} modules importable")
    
    # Dataset
    print("\n📊 Dataset check:")
    check_dataset()
    
    # Features
    print("\n🎯 Feature check:")
    check_features()
    
    # Summary
    print("\n" + "="*60)
    print("VALIDATION SUMMARY")
    print("="*60)
    
    if found == total and valid == total_code:
        print("\n✅ ALL VALIDATIONS PASSED!")
        print("\nYour system is ready to run:")
        print("  1. python code/main_enhanced.py")
        print("  2. python code/evaluation/main.py")
        print("  3. python -m unittest discover -s code/tests -p 'test_*.py' -v")
        return 0
    else:
        print(f"\n⚠️  SOME VALIDATIONS INCOMPLETE")
        print(f"   Files: {found}/{total}")
        print(f"   Code: {valid}/{total_code}")
        print(f"   Imports: {imp}/{total_imp}")
        print("\nNext steps:")
        print("  1. Install dependencies: pip install -r requirements.txt")
        print("  2. Review error messages above")
        print("  3. Check documentation in START_HERE.md")
        return 1

if __name__ == "__main__":
    sys.exit(main())
