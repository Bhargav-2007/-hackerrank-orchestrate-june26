"""Initialize tests package."""
import sys
from pathlib import Path

# Add the code/ directory to sys.path so that tests can import sibling
# modules (e.g. advanced_metrics, cache_manager, batch_orchestrator) when
# the test runner is invoked with:
#   python -m unittest discover -s code/tests -p "test_*.py"
_code_dir = Path(__file__).resolve().parents[1]
if str(_code_dir) not in sys.path:
    sys.path.insert(0, str(_code_dir))
