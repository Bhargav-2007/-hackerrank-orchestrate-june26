"""Test runner script with reporting capabilities."""

import sys
import unittest
from pathlib import Path


def run_all_tests(verbose: bool = True) -> bool:
    """Run all tests and return success status."""
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Discover and add all tests
    test_dir = Path(__file__).parent / "tests"
    tests = loader.discover(str(test_dir), pattern="test_*.py")
    suite.addTests(tests)

    # Run with verbose output
    runner = unittest.TextTestRunner(verbosity=2 if verbose else 1)
    result = runner.run(suite)

    return result.wasSuccessful()


def run_specific_suite(suite_name: str) -> bool:
    """Run a specific test suite."""
    loader = unittest.TestLoader()
    test_dir = Path(__file__).parent / "tests"

    suite_map = {
        "advanced": "test_advanced_features",
        "integration": "test_integration",
        "benchmarks": "test_benchmarks",
        "validation": "test_data_validation",
    }

    if suite_name not in suite_map:
        print(f"Unknown suite: {suite_name}")
        print(f"Available: {', '.join(suite_map.keys())}")
        return False

    suite_file = suite_map[suite_name]
    module = __import__(f"code.tests.{suite_file}", fromlist=[suite_file])
    suite = loader.loadTestsFromModule(module)

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    return result.wasSuccessful()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        suite = sys.argv[1]
        success = run_specific_suite(suite)
    else:
        success = run_all_tests()

    sys.exit(0 if success else 1)
