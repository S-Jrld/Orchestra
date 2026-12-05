"""Deterministic content-hash cache for parsed manifests, indexes, and evaluation results."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Union


@dataclass
class CacheCapabilities:
    provider: str
    supports_prefix_caching: bool
    min_tokens_threshold: int
    supports_explicit_cache: bool
    notes: str = ""


class CacheCapabilityDetector:
    """Inspects backend LLM providers to detect prompt cache capabilities."""

    CAPABILITIES_MAP = {
        "gemini": CacheCapabilities(
            provider="gemini",
            supports_prefix_caching=True,
            min_tokens_threshold=32768,
            supports_explicit_cache=True,
            notes="Gemini supports implicit prefix caching and explicit context caching via API",
        ),
        "antigravity": CacheCapabilities(
            provider="antigravity",
            supports_prefix_caching=True,
            min_tokens_threshold=1000,
            supports_explicit_cache=False,
            notes="Antigravity CLI optimizes prompts locally with stable instruction prefixes",
        ),
        "claude": CacheCapabilities(
            provider="claude",
            supports_prefix_caching=True,
            min_tokens_threshold=1024,
            supports_explicit_cache=True,
            notes="Anthropic prompt caching via cache_control breakpoints",
        ),
        "opencode": CacheCapabilities(
            provider="opencode",
            supports_prefix_caching=False,
            min_tokens_threshold=0,
            supports_explicit_cache=False,
            notes="OpenCode relies on local deterministic prompt assembly",
        ),
        "mock": CacheCapabilities(
            provider="mock",
            supports_prefix_caching=True,
            min_tokens_threshold=100,
            supports_explicit_cache=False,
            notes="Deterministic simulated cache",
        ),
    }

    @classmethod
    def detect(cls, provider: str) -> CacheCapabilities:
        p_lower = provider.lower()
        return cls.CAPABILITIES_MAP.get(
            p_lower,
            CacheCapabilities(
                provider=p_lower,
                supports_prefix_caching=False,
                min_tokens_threshold=0,
                supports_explicit_cache=False,
                notes="Generic provider without verified prompt caching",
            ),
        )


class ContentCache:
    """Manages file-backed deterministic caching with SHA256 invalidation and metrics."""

    def __init__(self, cache_dir: Union[str, Path]):
        self.cache_dir = Path(cache_dir).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0
        self.misses = 0

    def _get_key_hash(self, key: str) -> str:
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    def get(self, key: str, expected_content_hash: Optional[str] = None) -> Optional[Any]:
        cache_file = self.cache_dir / f"{self._get_key_hash(key)}.json"
        if not cache_file.is_file():
            self.misses += 1
            return None

        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                entry = json.load(f)

            if expected_content_hash is not None:
                if entry.get("content_hash") != expected_content_hash:
                    # Stale entry
                    self.misses += 1
                    return None

            self.hits += 1
            return entry.get("data")
        except Exception:
            self.misses += 1
            return None

    def set(self, key: str, data: Any, content_hash: Optional[str] = None) -> None:
        cache_file = self.cache_dir / f"{self._get_key_hash(key)}.json"
        entry = {
            "key": key,
            "content_hash": content_hash,
            "data": data,
        }
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(entry, f, indent=2)

    def invalidate(self, key: str) -> bool:
        cache_file = self.cache_dir / f"{self._get_key_hash(key)}.json"
        if cache_file.is_file():
            cache_file.unlink()
            return True
        return False

    def clear(self) -> int:
        count = 0
        for f in self.cache_dir.glob("*.json"):
            f.unlink()
            count += 1
        return count

    def get_metrics(self) -> Dict[str, Any]:
        total = self.hits + self.misses
        hit_rate = (self.hits / total * 100.0) if total > 0 else 0.0
        return {
            "hits": self.hits,
            "misses": self.misses,
            "total_queries": total,
            "hit_rate_percent": round(hit_rate, 1),
        }
