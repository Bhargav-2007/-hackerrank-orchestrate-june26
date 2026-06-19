"""Advanced image quality and semantic analysis metrics."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageFilter, ImageStat


class AdvancedImageMetrics:
    """Compute advanced image quality and authenticity metrics."""

    @staticmethod
    def compute_sharpness(image: Image.Image, sample_size: int = 64) -> float:
        """Estimate image sharpness using Laplacian variance."""
        try:
            gray = image.convert("L").resize((sample_size, sample_size))
            array = np.asarray(gray, dtype=np.float32)

            # Apply Laplacian filter for edge detection
            laplacian = np.array([[0, -1, 0], [-1, 4, -1], [0, -1, 0]], dtype=np.float32)
            edges = np.correlate(array.flatten(), laplacian.flatten(), mode="valid")
            variance = np.var(edges)
            return float(np.clip(variance / 500.0, 0, 1))
        except Exception:
            return 0.0

    @staticmethod
    def compute_contrast(image: Image.Image) -> float:
        """Compute image contrast using histogram spread."""
        try:
            gray = image.convert("L").resize((128, 128))
            stat = ImageStat.Stat(gray)
            if stat.mean[0] == 0:
                return 0.0
            contrast = stat.stddev[0] / (stat.mean[0] + 1e-6)
            return float(np.clip(contrast / 2.0, 0, 1))
        except Exception:
            return 0.0

    @staticmethod
    def compute_saturation(image: Image.Image) -> float:
        """Compute color saturation."""
        try:
            hsv = image.convert("HSV").resize((64, 64))
            pixels = np.asarray(hsv, dtype=np.float32)
            if pixels.size == 0:
                return 0.0
            # S channel is index 1 in HSV
            saturation = np.mean(pixels[:, :, 1]) / 255.0
            return float(np.clip(saturation, 0, 1))
        except Exception:
            return 0.0

    @staticmethod
    def compute_noise_level(image: Image.Image) -> float:
        """Estimate image noise using Laplacian variance."""
        try:
            gray = image.convert("L").resize((128, 128))
            array = np.asarray(gray, dtype=np.float32)

            # Apply high-pass filter to isolate noise
            blur = np.array(Image.fromarray((gray).astype("uint8")).filter(ImageFilter.BLUR))
            blur_float = blur.astype(np.float32)
            noise = array - blur_float
            noise_level = np.std(noise) / 255.0
            return float(np.clip(noise_level, 0, 1))
        except Exception:
            return 0.0

    @staticmethod
    def compute_texture_complexity(image: Image.Image) -> float:
        """Measure texture complexity using gradient magnitude."""
        try:
            gray = image.convert("L").resize((96, 96))
            array = np.asarray(gray, dtype=np.float32)

            gx = np.gradient(array, axis=0)
            gy = np.gradient(array, axis=1)
            magnitude = np.sqrt(gx**2 + gy**2)
            complexity = np.mean(magnitude) / 255.0
            return float(np.clip(complexity, 0, 1))
        except Exception:
            return 0.0

    @staticmethod
    def detect_watermark_likelihood(image: Image.Image) -> float:
        """Estimate likelihood of watermark presence."""
        try:
            gray = image.convert("L").resize((128, 128))
            array = np.asarray(gray, dtype=np.float32)

            # Watermarks typically have high frequency components
            fft = np.fft.fft2(array)
            fft_shift = np.fft.fftshift(fft)
            magnitude_spectrum = np.abs(fft_shift)

            # High frequency energy indicates watermark/noise
            h, w = magnitude_spectrum.shape
            center_h, center_w = h // 2, w // 2
            outer_region = magnitude_spectrum.copy()
            outer_region[center_h - 20 : center_h + 20, center_w - 20 : center_w + 20] = 0

            watermark_likelihood = np.mean(outer_region) / (np.mean(magnitude_spectrum) + 1e-6)
            return float(np.clip(watermark_likelihood / 5.0, 0, 1))
        except Exception:
            return 0.0

    @staticmethod
    def compute_overall_quality_score(image: Image.Image) -> float:
        """Compute composite image quality score."""
        sharpness = AdvancedImageMetrics.compute_sharpness(image)
        contrast = AdvancedImageMetrics.compute_contrast(image)
        saturation = AdvancedImageMetrics.compute_saturation(image)
        noise = AdvancedImageMetrics.compute_noise_level(image)

        # High quality: sharp, good contrast, moderate saturation, low noise
        quality_score = 0.3 * sharpness + 0.3 * contrast + 0.2 * saturation + 0.2 * (1 - noise)
        return float(np.clip(quality_score, 0, 1))


class SemanticSimilarity:
    """Compute semantic similarity between claims and image content."""

    @staticmethod
    def extract_claim_keywords(claim_text: str) -> set[str]:
        """Extract keywords from claim text."""
        # Simple keyword extraction - in production, use NLP library
        stop_words = {"the", "a", "an", "is", "are", "was", "were", "my", "your", "his", "her", "its"}
        tokens = claim_text.lower().split()
        keywords = {token.strip(".,!?;:") for token in tokens if token not in stop_words and len(token) > 2}
        return keywords

    @staticmethod
    def compute_claim_object_alignment(claim_text: str, claim_object: str) -> float:
        """Score how well claim text aligns with declared object."""
        object_keywords = {
            "car": {"car", "vehicle", "auto", "automobile", "bumper", "dent", "scratch", "mirror", "window", "tire"},
            "laptop": {"laptop", "computer", "screen", "keyboard", "display", "monitor", "hinge", "trackpad"},
            "package": {"package", "box", "parcel", "damaged", "torn", "crushed", "contents", "shipping"},
        }

        keywords = SemanticSimilarity.extract_claim_keywords(claim_text)
        object_set = object_keywords.get(claim_object.lower(), set())

        if not keywords or not object_set:
            return 0.5

        overlap = len(keywords & object_set)
        alignment = overlap / max(len(keywords), len(object_set))
        return float(alignment)


class PerceptualHasher:
    """Generate perceptual hashes for duplicate/manipulation detection."""

    @staticmethod
    def compute_phash(image: Image.Image, hash_size: int = 8) -> str:
        """Compute perceptual hash of image."""
        try:
            # Resize and convert to grayscale
            img = image.resize((hash_size + 1, hash_size))
            pixels = list(img.convert("L").getdata())

            # Compare pixels to average
            avg = sum(pixels) / len(pixels)
            hash_bits = "".join("1" if pixel > avg else "0" for pixel in pixels)
            return hash_bits
        except Exception:
            return "0" * (hash_size * hash_size)

    @staticmethod
    def hamming_distance(hash1: str, hash2: str) -> int:
        """Compute Hamming distance between two hashes."""
        if len(hash1) != len(hash2):
            return max(len(hash1), len(hash2))
        return sum(a != b for a, b in zip(hash1, hash2))

    @staticmethod
    def similarity_percentage(hash1: str, hash2: str) -> float:
        """Compute similarity percentage (0-1)."""
        max_distance = len(hash1)
        if max_distance == 0:
            return 1.0
        distance = PerceptualHasher.hamming_distance(hash1, hash2)
        return 1.0 - (distance / max_distance)


class EnsemblePredictor:
    """Ensemble prediction combining multiple evidence sources."""

    @staticmethod
    def combine_predictions(predictions: list[Dict[str, float]], weights: list[float] | None = None) -> Dict[str, float]:
        """Combine multiple predictions with optional weights."""
        if not predictions:
            return {}

        if weights is None:
            weights = [1.0 / len(predictions)] * len(predictions)

        combined = {}
        total_weight = 0

        for pred, weight in zip(predictions, weights):
            total_weight += weight
            for key, value in pred.items():
                combined[key] = combined.get(key, 0) + value * weight

        # Normalize
        if total_weight > 0:
            for key in combined:
                combined[key] /= total_weight

        return combined

    @staticmethod
    def compute_prediction_variance(predictions: list[Dict[str, float]]) -> float:
        """Measure agreement/disagreement between predictions."""
        if len(predictions) < 2:
            return 0.0

        variances = []
        all_keys = set()
        for pred in predictions:
            all_keys.update(pred.keys())

        for key in all_keys:
            values = [pred.get(key, 0) for pred in predictions]
            variances.append(np.var(values))

        return float(np.mean(variances)) if variances else 0.0
