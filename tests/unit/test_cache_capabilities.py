"""Unit tests for cache capability detection and cache statistics."""

import tempfile
from pathlib import Path
import unittest

from orchestra.context.cache import ContentCache, CacheCapabilityDetector


class TestCacheCapabilities(unittest.TestCase):
    def test_provider_capability_detection(self):
        detector = CacheCapabilityDetector()

        # Gemini
        gemini_cap = detector.detect("gemini")
        self.assertTrue(gemini_cap.supports_prefix_caching)
        self.assertEqual(gemini_cap.provider, "gemini")

        # Mock / Unknown
        mock_cap = detector.detect("mock")
        self.assertFalse(mock_cap.supports_explicit_cache)

    def test_cache_hit_and_miss_metrics(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cache = ContentCache(tmp_dir)

            cache.set("key1", {"val": 1}, content_hash="hash1")

            # Hit
            res1 = cache.get("key1", expected_content_hash="hash1")
            self.assertEqual(res1, {"val": 1})

            # Miss (wrong hash)
            res2 = cache.get("key1", expected_content_hash="wrong_hash")
            self.assertIsNone(res2)

            # Miss (non-existent key)
            res3 = cache.get("nonexistent")
            self.assertIsNone(res3)

            metrics = cache.get_metrics()
            self.assertEqual(metrics["hits"], 1)
            self.assertEqual(metrics["misses"], 2)


if __name__ == "__main__":
    unittest.main()
