"""Performance benchmarks for the evidence review system."""

import asyncio
import tempfile
import time
import unittest
from pathlib import Path

import pandas as pd
from PIL import Image

from advanced_metrics import AdvancedImageMetrics
from batch_orchestrator import BatchOrchestrator


class PerformanceBenchmarks(unittest.TestCase):
    """Benchmark performance-critical operations."""

    def setUp(self):
        """Create test images."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_dir = Path(self.temp_dir.name)

        # Create test images of various sizes
        self.images = {}
        for size in [256, 512, 1024]:
            img = Image.new("RGB", (size, size), color=(100, 150, 200))
            img_path = self.test_dir / f"test_{size}.jpg"
            img.save(img_path)
            self.images[size] = Image.open(img_path)

    def tearDown(self):
        """Clean up."""
        self.temp_dir.cleanup()

    def test_image_metrics_performance(self):
        """Benchmark image metrics computation."""
        image = self.images[512]

        start = time.time()
        for _ in range(10):
            AdvancedImageMetrics.compute_overall_quality_score(image)
        elapsed = time.time() - start

        avg_time = elapsed / 10
        print(f"\nAverage time per image quality score: {avg_time:.4f}s")
        self.assertLess(avg_time, 1.0)  # Should complete in less than 1 second

    def test_sharpness_computation_performance(self):
        """Benchmark sharpness computation."""
        image = self.images[512]

        start = time.time()
        for _ in range(20):
            AdvancedImageMetrics.compute_sharpness(image)
        elapsed = time.time() - start

        avg_time = elapsed / 20
        print(f"Average time per sharpness computation: {avg_time:.4f}s")
        self.assertLess(avg_time, 0.5)

    def test_batch_processing_performance(self):
        """Benchmark batch processing."""

        async def dummy_process(item):
            await asyncio.sleep(0.01)
            return item * 2

        async def run_benchmark():
            orchestrator = BatchOrchestrator(batch_size=10, requests_per_second=100)
            items = list(range(50))

            start = time.time()
            results = await orchestrator.process_batch(items, dummy_process)
            elapsed = time.time() - start

            return elapsed, results

        elapsed, results = asyncio.run(run_benchmark())
        avg_per_item = elapsed / len(results)

        print(f"\nTotal batch processing time: {elapsed:.4f}s for {len(results)} items")
        print(f"Average time per item: {avg_per_item:.4f}s")

        self.assertEqual(len(results), 50)
        self.assertLess(elapsed, 10.0)

    def test_csv_reading_performance(self):
        """Benchmark CSV reading."""
        # Create a large test CSV
        data = []
        for i in range(1000):
            data.append(
                {
                    "user_id": f"user_{i}",
                    "image_paths": f"img_{i}.jpg",
                    "user_claim": f"Claim {i}",
                    "claim_object": "car",
                }
            )

        csv_path = self.test_dir / "large_test.csv"
        df = pd.DataFrame(data)
        df.to_csv(csv_path, index=False)

        start = time.time()
        for _ in range(10):
            result_df = pd.read_csv(csv_path)
        elapsed = time.time() - start

        avg_time = elapsed / 10
        print(f"\nAverage time to read 1000-row CSV: {avg_time:.4f}s")
        self.assertLess(avg_time, 0.5)

    def test_memory_efficiency(self):
        """Test memory efficiency with large datasets."""
        import sys

        data = []
        for i in range(10000):
            data.append(
                {
                    "user_id": f"user_{i}",
                    "image_paths": f"img_{i}.jpg",
                    "user_claim": f"Claim {i}",
                }
            )

        df = pd.DataFrame(data)
        memory_usage = df.memory_usage(deep=True).sum() / (1024 * 1024)  # Convert to MB

        print(f"\nMemory usage for 10000-row DataFrame: {memory_usage:.2f} MB")
        self.assertLess(memory_usage, 100)  # Should use less than 100 MB


class ScalabilityTests(unittest.TestCase):
    """Test system scalability."""

    def test_large_batch_processing(self):
        """Test processing large batches."""

        async def dummy_process(item):
            return item * 2

        async def run_test():
            orchestrator = BatchOrchestrator(batch_size=100, requests_per_second=1000)
            items = list(range(10000))

            start = time.time()
            results = await orchestrator.process_batch(items, dummy_process)
            elapsed = time.time() - start

            return elapsed, results

        elapsed, results = asyncio.run(run_test())

        print(f"\nProcessed {len(results)} items in {elapsed:.4f}s")
        self.assertEqual(len(results), 10000)
        self.assertLess(elapsed, 60)  # Should complete within 1 minute


if __name__ == "__main__":
    # Run with verbose output for benchmarks
    unittest.main(verbosity=2)
