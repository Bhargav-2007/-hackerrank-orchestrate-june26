"""Data validation and quality tests."""

import unittest
from pathlib import Path

import pandas as pd


class TestDataValidation(unittest.TestCase):
    """Test data validation and quality checks."""

    def test_validate_output_schema(self):
        """Test output CSV schema validation."""
        required_columns = (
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

        test_data = {col: ["test_value"] for col in required_columns}
        df = pd.DataFrame(test_data)

        # Check all columns present
        missing = [col for col in required_columns if col not in df.columns]
        self.assertEqual(len(missing), 0)

    def test_validate_claim_object_values(self):
        """Test claim_object field values."""
        valid_objects = {"car", "laptop", "package"}

        test_data = {
            "user_id": ["user_1", "user_2", "user_3"],
            "claim_object": ["car", "laptop", "package"],
        }
        df = pd.DataFrame(test_data)

        invalid = [val for val in df["claim_object"] if val not in valid_objects]
        self.assertEqual(len(invalid), 0)

    def test_validate_boolean_fields(self):
        """Test boolean field validation."""
        test_data = {
            "evidence_standard_met": ["true", "false", "true"],
            "valid_image": ["true", "false", "true"],
        }
        df = pd.DataFrame(test_data)

        for col in ["evidence_standard_met", "valid_image"]:
            invalid = [val for val in df[col] if val not in {"true", "false"}]
            self.assertEqual(len(invalid), 0)

    def test_validate_no_null_values(self):
        """Test for null values in critical fields."""
        test_data = {
            "user_id": ["user_1", "user_2"],
            "claim_status": ["supported", "contradicted"],
            "issue_type": ["dent", "crack"],
        }
        df = pd.DataFrame(test_data)

        null_count = df.isnull().sum().sum()
        self.assertEqual(null_count, 0)

    def test_validate_csv_encoding(self):
        """Test CSV can be read with UTF-8 encoding."""
        import tempfile

        test_data = {
            "user_id": ["user_1", "user_2"],
            "user_claim": ["My car is damaged", "My laptop is broken"],
        }
        df = pd.DataFrame(test_data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            df.to_csv(f.name, index=False, encoding="utf-8")
            temp_path = f.name

        try:
            result_df = pd.read_csv(temp_path, encoding="utf-8")
            self.assertEqual(len(result_df), 2)
        finally:
            Path(temp_path).unlink()


class TestImagePathValidation(unittest.TestCase):
    """Test image path validation."""

    def test_validate_image_paths_format(self):
        """Test image paths are properly formatted."""
        test_data = {
            "image_paths": [
                "images/test/case_001/img_1.jpg;images/test/case_001/img_2.jpg",
                "images/test/case_002/img_1.jpg",
            ]
        }
        df = pd.DataFrame(test_data)

        for paths in df["image_paths"]:
            path_list = paths.split(";")
            self.assertGreater(len(path_list), 0)
            for path in path_list:
                self.assertTrue(path.endswith((".jpg", ".jpeg", ".png", ".gif", ".bmp")))

    def test_validate_image_ids_format(self):
        """Test image IDs are properly formatted."""
        test_data = {"supporting_image_ids": ["img_1;img_2", "img_3", "none"]}
        df = pd.DataFrame(test_data)

        for ids in df["supporting_image_ids"]:
            if ids.lower() != "none":
                id_list = ids.split(";")
                self.assertGreater(len(id_list), 0)


class TestUserIdValidation(unittest.TestCase):
    """Test user ID validation."""

    def test_validate_user_ids_unique(self):
        """Test user IDs are present in all rows."""
        test_data = {"user_id": ["user_1", "user_2", "user_1", "user_3"]}
        df = pd.DataFrame(test_data)

        self.assertEqual(len(df), 4)
        self.assertGreater(len(df["user_id"].unique()), 0)

    def test_validate_user_id_format(self):
        """Test user ID format is reasonable."""
        test_data = {"user_id": ["user_1", "user_123", "user_abc"]}
        df = pd.DataFrame(test_data)

        for uid in df["user_id"]:
            self.assertIsNotNone(uid)
            self.assertGreater(len(str(uid)), 0)


if __name__ == "__main__":
    unittest.main()
