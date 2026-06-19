"""Comprehensive test suite for the evidence review system."""

import asyncio
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
from PIL import Image

from advanced_metrics import AdvancedImageMetrics, EnsemblePredictor, PerceptualHasher, SemanticSimilarity
from batch_orchestrator import BatchOrchestrator, ConfidenceScorer, RateLimiter
from cache_manager import ResponseCache


class TestAdvancedImageMetrics(unittest.TestCase):
    """Test suite for advanced image quality metrics."""

    def setUp(self):
        """Create test images."""
        # High quality image
        self.good_image = Image.new("RGB", (256, 256), color=(100, 150, 200))

        # Low contrast image
        self.low_contrast = Image.new("RGB", (256, 256), color=(128, 128, 128))

        # Small image
        self.small_image = Image.new("RGB", (32, 32), color=(50, 100, 150))

    def test_compute_sharpness(self):
        """Test sharpness computation."""
        sharpness = AdvancedImageMetrics.compute_sharpness(self.good_image)
        self.assertGreaterEqual(sharpness, 0)
        self.assertLessEqual(sharpness, 1)

    def test_compute_contrast(self):
        """Test contrast computation."""
        contrast = AdvancedImageMetrics.compute_contrast(self.good_image)
        self.assertGreaterEqual(contrast, 0)
        self.assertLessEqual(contrast, 1)

    def test_compute_saturation(self):
        """Test saturation computation."""
        saturation = AdvancedImageMetrics.compute_saturation(self.good_image)
        self.assertGreaterEqual(saturation, 0)
        self.assertLessEqual(saturation, 1)

    def test_compute_noise_level(self):
        """Test noise level computation."""
        noise = AdvancedImageMetrics.compute_noise_level(self.good_image)
        self.assertGreaterEqual(noise, 0)
        self.assertLessEqual(noise, 1)

    def test_compute_texture_complexity(self):
        """Test texture complexity computation."""
        complexity = AdvancedImageMetrics.compute_texture_complexity(self.good_image)
        self.assertGreaterEqual(complexity, 0)
        self.assertLessEqual(complexity, 1)

    def test_detect_watermark_likelihood(self):
        """Test watermark detection."""
        likelihood = AdvancedImageMetrics.detect_watermark_likelihood(self.good_image)
        self.assertGreaterEqual(likelihood, 0)
        self.assertLessEqual(likelihood, 1)

    def test_compute_overall_quality_score(self):
        """Test overall quality score."""
        score = AdvancedImageMetrics.compute_overall_quality_score(self.good_image)
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 1)


class TestSemanticSimilarity(unittest.TestCase):
    """Test suite for semantic similarity."""

    def test_extract_claim_keywords(self):
        """Test keyword extraction."""
        claim = "My car has a dent on the bumper from the accident."
        keywords = SemanticSimilarity.extract_claim_keywords(claim)
        self.assertIn("car", keywords)
        self.assertIn("dent", keywords)
        self.assertNotIn("the", keywords)  # Stop word

    def test_compute_claim_object_alignment(self):
        """Test claim-object alignment."""
        claim = "My laptop screen is cracked"
        alignment = SemanticSimilarity.compute_claim_object_alignment(claim, "laptop")
        self.assertGreater(alignment, 0.5)

        misaligned = SemanticSimilarity.compute_claim_object_alignment("Package damaged", "car")
        self.assertLess(misaligned, 0.5)


class TestPerceptualHasher(unittest.TestCase):
    """Test suite for perceptual hashing."""

    def setUp(self):
        """Create test images."""
        self.image1 = Image.new("RGB", (128, 128), color=(100, 100, 100))
        self.image2 = Image.new("RGB", (128, 128), color=(100, 100, 100))
        self.image3 = Image.new("RGB", (128, 128), color=(255, 0, 0))

    def test_compute_phash(self):
        """Test perceptual hash computation."""
        hash1 = PerceptualHasher.compute_phash(self.image1)
        self.assertIsInstance(hash1, str)
        self.assertGreater(len(hash1), 0)

    def test_hamming_distance(self):
        """Test Hamming distance computation."""
        hash1 = "10101010"
        hash2 = "10101011"
        distance = PerceptualHasher.hamming_distance(hash1, hash2)
        self.assertEqual(distance, 1)

    def test_similarity_percentage(self):
        """Test similarity percentage."""
        hash1 = "10101010"
        hash2 = "10101010"
        sim = PerceptualHasher.similarity_percentage(hash1, hash2)
        self.assertEqual(sim, 1.0)

        hash3 = "00000000"
        sim2 = PerceptualHasher.similarity_percentage(hash1, hash3)
        self.assertEqual(sim2, 0.0)


class TestRateLimiter(unittest.TestCase):
    """Test suite for rate limiter."""

    def test_rate_limiter_initialization(self):
        """Test rate limiter creation."""
        limiter = RateLimiter(requests_per_second=10)
        self.assertEqual(limiter.requests_per_second, 10)
        self.assertEqual(limiter.tokens, 10)

    def test_rate_limiting_async(self):
        """Test async rate limiting."""

        async def test_async():
            limiter = RateLimiter(requests_per_second=5)
            start = asyncio.get_event_loop().time()

            for _ in range(3):
                await limiter.acquire()

            elapsed = asyncio.get_event_loop().time() - start
            # Should be fast since we have 5 tokens initially
            self.assertLess(elapsed, 1.0)

        asyncio.run(test_async())


class TestBatchOrchestrator(unittest.TestCase):
    """Test suite for batch orchestration."""

    def setUp(self):
        """Create orchestrator."""
        self.orchestrator = BatchOrchestrator(batch_size=3, requests_per_second=100)

    def test_batch_orchestrator_initialization(self):
        """Test orchestrator creation."""
        self.assertEqual(self.orchestrator.batch_size, 3)
        self.assertIsNotNone(self.orchestrator.rate_limiter)

    def test_process_batch_async(self):
        """Test batch processing."""

        async def dummy_async_func(item):
            await asyncio.sleep(0.01)
            return item * 2

        async def run_test():
            items = [1, 2, 3, 4, 5]
            results = await self.orchestrator.process_batch(items, dummy_async_func)
            return results

        results = asyncio.run(run_test())
        self.assertEqual(len(results), 5)
        self.assertEqual(results, [2, 4, 6, 8, 10])

    def test_process_with_retries(self):
        """Test retry logic."""
        call_count = {"count": 0}

        async def failing_func(item):
            call_count["count"] += 1
            if call_count["count"] < 3:
                raise ValueError("Temporary error")
            return item

        async def run_test():
            items = [1]
            results = await self.orchestrator.process_with_retries(items, failing_func, max_retries=3)
            return results

        # This should retry and eventually succeed
        asyncio.run(run_test())
        self.assertGreaterEqual(call_count["count"], 2)


class TestConfidenceScorer(unittest.TestCase):
    """Test suite for confidence scoring."""

    def test_compute_confidence(self):
        """Test confidence computation."""
        confidence = ConfidenceScorer.compute_confidence(
            image_quality_score=0.9, evidence_alignment=0.85, user_history_risk=0.1, model_certainty=0.9
        )
        self.assertGreaterEqual(confidence, 0)
        self.assertLessEqual(confidence, 1)

    def test_get_confidence_tier(self):
        """Test confidence tier mapping."""
        self.assertEqual(ConfidenceScorer.get_confidence_tier(0.9), "high")
        self.assertEqual(ConfidenceScorer.get_confidence_tier(0.7), "medium")
        self.assertEqual(ConfidenceScorer.get_confidence_tier(0.5), "low")
        self.assertEqual(ConfidenceScorer.get_confidence_tier(0.2), "very_low")


class TestResponseCache(unittest.TestCase):
    """Test suite for response caching."""

    def setUp(self):
        """Create cache."""
        self.cache_dir = Path.home() / ".hackerrank_test_cache"
        self.cache = ResponseCache(self.cache_dir)

    def tearDown(self):
        """Clean up cache."""
        if self.cache_dir.exists():
            import shutil

            shutil.rmtree(self.cache_dir, ignore_errors=True)

    def test_cache_initialization(self):
        """Test cache creation."""
        self.assertTrue(self.cache_dir.exists())
        self.assertTrue(self.cache.db_path.exists())

    def test_cache_set_and_get(self):
        """Test setting and retrieving from cache."""
        user_id = "user_123"
        image_paths = "image1.jpg;image2.jpg"
        claim = "My car is damaged"
        response = {"status": "supported", "confidence": 0.95}

        self.cache.set(user_id, image_paths, claim, response)

        retrieved = self.cache.get(user_id, image_paths, claim)
        self.assertEqual(retrieved, response)

    def test_cache_expiration(self):
        """Test cache expiration."""
        user_id = "user_123"
        image_paths = "image1.jpg"
        claim = "Damaged"
        response = {"status": "supported"}

        # Set with 0 TTL (expires immediately)
        self.cache.set(user_id, image_paths, claim, response, ttl_seconds=0)

        # Try to retrieve (should be expired)
        import time

        time.sleep(0.1)
        retrieved = self.cache.get(user_id, image_paths, claim)
        self.assertIsNone(retrieved)

    def test_cache_stats(self):
        """Test cache statistics."""
        stats = self.cache.get_stats()
        self.assertIn("total_cached", stats)
        self.assertIn("expired_entries", stats)
        self.assertIn("db_size_bytes", stats)


class TestEnsemblePredictor(unittest.TestCase):
    """Test suite for ensemble prediction."""

    def test_combine_predictions_equal_weights(self):
        """Test combining predictions with equal weights."""
        pred1 = {"car": 0.8, "damage": 0.9}
        pred2 = {"car": 0.9, "damage": 0.7}

        combined = EnsemblePredictor.combine_predictions([pred1, pred2])

        self.assertAlmostEqual(combined["car"], 0.85)
        self.assertAlmostEqual(combined["damage"], 0.8)

    def test_combine_predictions_custom_weights(self):
        """Test combining with custom weights."""
        pred1 = {"score": 0.8}
        pred2 = {"score": 0.6}

        combined = EnsemblePredictor.combine_predictions([pred1, pred2], weights=[0.7, 0.3])

        expected = 0.8 * 0.7 + 0.6 * 0.3
        self.assertAlmostEqual(combined["score"], expected)

    def test_compute_prediction_variance(self):
        """Test prediction variance."""
        pred1 = {"score": 0.9}
        pred2 = {"score": 0.9}

        variance = EnsemblePredictor.compute_prediction_variance([pred1, pred2])
        self.assertEqual(variance, 0.0)

        pred3 = {"score": 0.5}
        variance2 = EnsemblePredictor.compute_prediction_variance([pred1, pred3])
        self.assertGreater(variance2, 0.0)


if __name__ == "__main__":
    unittest.main()
