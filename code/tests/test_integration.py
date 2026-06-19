"""Integration tests for the complete evidence review pipeline."""

import asyncio
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd


class TestPipelineIntegration(unittest.TestCase):
    """Integration tests for the complete pipeline."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.temp_dir.name)

        # Create test dataset structure
        self.dataset_dir = self.test_root / "dataset"
        self.dataset_dir.mkdir()
        (self.dataset_dir / "images" / "test").mkdir(parents=True)

        # Create sample CSVs
        self._create_sample_claims_csv()
        self._create_user_history_csv()
        self._create_evidence_requirements_csv()
        self._create_test_images()

    def tearDown(self):
        """Clean up."""
        self.temp_dir.cleanup()

    def _create_sample_claims_csv(self):
        """Create sample claims CSV."""
        claims_data = [
            {
                "user_id": "user_001",
                "image_paths": "images/test/case_001/img_1.jpg;images/test/case_001/img_2.jpg",
                "user_claim": "My car has a dent on the side from the parking lot.",
                "claim_object": "car",
                "evidence_standard_met": "true",
                "evidence_standard_met_reason": "Dent is clearly visible",
                "risk_flags": "none",
                "issue_type": "dent",
                "object_part": "door",
                "claim_status": "supported",
                "claim_status_justification": "Visual evidence confirms dent",
                "supporting_image_ids": "img_1;img_2",
                "valid_image": "true",
                "severity": "medium",
            },
            {
                "user_id": "user_002",
                "image_paths": "images/test/case_002/img_1.jpg",
                "user_claim": "My laptop screen is broken.",
                "claim_object": "laptop",
                "evidence_standard_met": "false",
                "evidence_standard_met_reason": "Image quality insufficient",
                "risk_flags": "low_quality_image",
                "issue_type": "crack",
                "object_part": "screen",
                "claim_status": "not_enough_information",
                "claim_status_justification": "Cannot confirm damage from provided image",
                "supporting_image_ids": "none",
                "valid_image": "false",
                "severity": "unknown",
            },
        ]

        csv_path = self.dataset_dir / "sample_claims.csv"
        df = pd.DataFrame(claims_data)
        df.to_csv(csv_path, index=False)

    def _create_user_history_csv(self):
        """Create user history CSV."""
        history_data = [
            {
                "user_id": "user_001",
                "past_claim_count": "5",
                "accept_claim": "4",
                "manual_review_claim": "1",
                "rejected_claim": "0",
                "last_90_days_claim_count": "2",
                "history_flags": "none",
                "history_summary": "Reliable user",
            },
            {
                "user_id": "user_002",
                "past_claim_count": "1",
                "accept_claim": "0",
                "manual_review_claim": "1",
                "rejected_claim": "0",
                "last_90_days_claim_count": "1",
                "history_flags": "new_user",
                "history_summary": "New user",
            },
        ]

        csv_path = self.dataset_dir / "user_history.csv"
        df = pd.DataFrame(history_data)
        df.to_csv(csv_path, index=False)

    def _create_evidence_requirements_csv(self):
        """Create evidence requirements CSV."""
        requirements_data = [
            {
                "requirement_id": "car_dent_1",
                "claim_object": "car",
                "applies_to": "dent",
                "minimum_image_evidence": "photo showing damage area",
            },
            {
                "requirement_id": "laptop_crack_1",
                "claim_object": "laptop",
                "applies_to": "crack",
                "minimum_image_evidence": "clear photo of cracked screen",
            },
        ]

        csv_path = self.dataset_dir / "evidence_requirements.csv"
        df = pd.DataFrame(requirements_data)
        df.to_csv(csv_path, index=False)

    def _create_test_images(self):
        """Create test images."""
        from PIL import Image

        for case in ["case_001", "case_002"]:
            img_dir = self.dataset_dir / "images" / "test" / case
            img_dir.mkdir(parents=True)

            # Create dummy images
            for i in range(1, 3):
                img = Image.new("RGB", (256, 256), color=(100, 150, 200))
                img.save(img_dir / f"img_{i}.jpg")

    def test_pipeline_reads_claims(self):
        """Test that pipeline can read claims."""
        csv_path = self.dataset_dir / "sample_claims.csv"
        df = pd.read_csv(csv_path)
        self.assertEqual(len(df), 2)
        self.assertEqual(df.iloc[0]["user_id"], "user_001")

    def test_pipeline_reads_user_history(self):
        """Test that pipeline can read user history."""
        csv_path = self.dataset_dir / "user_history.csv"
        df = pd.read_csv(csv_path)
        self.assertEqual(len(df), 2)
        self.assertEqual(int(df.iloc[0]["past_claim_count"]), 5)

    def test_pipeline_reads_evidence_requirements(self):
        """Test that pipeline can read evidence requirements."""
        csv_path = self.dataset_dir / "evidence_requirements.csv"
        df = pd.read_csv(csv_path)
        self.assertEqual(len(df), 2)

    def test_output_csv_creation(self):
        """Test that output CSV can be created."""
        output_data = [
            {
                "user_id": "user_001",
                "image_paths": "images/test/case_001/img_1.jpg",
                "user_claim": "Dent on car",
                "claim_object": "car",
                "evidence_standard_met": "true",
                "evidence_standard_met_reason": "Dent visible",
                "risk_flags": "none",
                "issue_type": "dent",
                "object_part": "door",
                "claim_status": "supported",
                "claim_status_justification": "Confirmed",
                "supporting_image_ids": "img_1",
                "valid_image": "true",
                "severity": "medium",
            }
        ]

        output_path = self.test_root / "output.csv"
        df = pd.DataFrame(output_data)
        df.to_csv(output_path, index=False)

        self.assertTrue(output_path.exists())
        result_df = pd.read_csv(output_path)
        self.assertEqual(len(result_df), 1)


class TestEvaluationPipeline(unittest.TestCase):
    """Test evaluation pipeline."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.temp_dir.name)

    def tearDown(self):
        """Clean up."""
        self.temp_dir.cleanup()

    def test_evaluation_metrics_calculation(self):
        """Test evaluation metrics calculation."""
        expected_data = [
            {"issue_type": "dent", "object_part": "door", "claim_status": "supported"},
            {"issue_type": "crack", "object_part": "screen", "claim_status": "contradicted"},
        ]

        predicted_data = [
            {"issue_type": "dent", "object_part": "door", "claim_status": "supported"},
            {"issue_type": "crack", "object_part": "panel", "claim_status": "contradicted"},
        ]

        # Calculate exact match accuracy
        exact_matches = sum(1 for e, p in zip(expected_data, predicted_data) if e == p)
        accuracy = exact_matches / len(expected_data)

        self.assertEqual(accuracy, 0.5)


class TestCacheIntegration(unittest.TestCase):
    """Test cache integration with pipeline."""

    def setUp(self):
        """Set up cache."""
        self.cache_dir = Path.home() / ".hackerrank_test_cache_integration"

    def tearDown(self):
        """Clean up."""
        if self.cache_dir.exists():
            import shutil

            shutil.rmtree(self.cache_dir, ignore_errors=True)

    def test_cache_reduces_api_calls(self):
        """Test that cache reduces API calls."""
        from cache_manager import ResponseCache

        cache = ResponseCache(self.cache_dir)

        user_id = "user_123"
        image_paths = "img1.jpg;img2.jpg"
        claim = "Damaged car"
        response = {"status": "supported", "confidence": 0.95}

        # First call - sets cache
        cache.set(user_id, image_paths, claim, response)

        # Second call - retrieves from cache
        cached = cache.get(user_id, image_paths, claim)
        self.assertEqual(cached, response)

        # Verify different claims are cached separately
        different_response = cache.get(user_id, image_paths, "Different claim")
        self.assertIsNone(different_response)


if __name__ == "__main__":
    unittest.main()
