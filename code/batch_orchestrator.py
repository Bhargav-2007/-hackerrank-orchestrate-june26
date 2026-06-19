"""Async batch orchestration for VLM requests with rate limiting."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable, List, Optional

import aiohttp


class RateLimiter:
    """Token bucket rate limiter for API calls."""

    def __init__(self, requests_per_second: float = 5.0):
        """Initialize rate limiter."""
        self.requests_per_second = requests_per_second
        self.tokens = requests_per_second
        self.last_update = time.time()
        self.lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait until a token is available."""
        async with self.lock:
            now = time.time()
            elapsed = now - self.last_update
            self.tokens = min(self.requests_per_second, self.tokens + elapsed * self.requests_per_second)
            self.last_update = now

            if self.tokens < 1:
                wait_time = (1 - self.tokens) / self.requests_per_second
                await asyncio.sleep(wait_time)
                self.tokens = 0
            else:
                self.tokens -= 1


class BatchOrchestrator:
    """Orchestrate async batch processing of VLM requests."""

    def __init__(self, batch_size: int = 10, requests_per_second: float = 5.0, timeout_seconds: float = 60.0):
        """Initialize orchestrator."""
        self.batch_size = batch_size
        self.rate_limiter = RateLimiter(requests_per_second)
        self.timeout_seconds = timeout_seconds

    async def process_batch(
        self,
        items: List[Any],
        async_func: Callable[[Any], Awaitable[Any]],
        on_error: Optional[Callable[[Any, Exception], Any]] = None,
    ) -> List[Any]:
        """Process items in batches with rate limiting."""
        results = []
        errors = []

        for i in range(0, len(items), self.batch_size):
            batch = items[i : i + self.batch_size]
            batch_results = await asyncio.gather(
                *[self._process_with_rate_limit(item, async_func, on_error) for item in batch],
                return_exceptions=False,
            )
            results.extend(batch_results)

        return results

    async def _process_with_rate_limit(
        self, item: Any, async_func: Callable[[Any], Awaitable[Any]], on_error: Optional[Callable[[Any, Exception], Any]]
    ) -> Any:
        """Process single item with rate limiting and timeout."""
        await self.rate_limiter.acquire()
        try:
            return await asyncio.wait_for(async_func(item), timeout=self.timeout_seconds)
        except asyncio.TimeoutError as e:
            if on_error:
                return on_error(item, e)
            raise
        except Exception as e:
            if on_error:
                return on_error(item, e)
            raise

    async def process_with_retries(
        self,
        items: List[Any],
        async_func: Callable[[Any], Awaitable[Any]],
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        on_error: Optional[Callable[[Any, Exception], Any]] = None,
    ) -> List[Any]:
        """Process items with exponential backoff retry logic."""
        results = []

        for i in range(0, len(items), self.batch_size):
            batch = items[i : i + self.batch_size]
            batch_results = await asyncio.gather(
                *[self._process_with_retries(item, async_func, max_retries, backoff_factor, on_error) for item in batch],
                return_exceptions=False,
            )
            results.extend(batch_results)

        return results

    async def _process_with_retries(
        self,
        item: Any,
        async_func: Callable[[Any], Awaitable[Any]],
        max_retries: int,
        backoff_factor: float,
        on_error: Optional[Callable[[Any, Exception], Any]],
    ) -> Any:
        """Process with retry logic."""
        last_exception = None

        for attempt in range(max_retries):
            try:
                await self.rate_limiter.acquire()
                return await asyncio.wait_for(async_func(item), timeout=self.timeout_seconds)
            except (asyncio.TimeoutError, aiohttp.ClientError) as e:
                last_exception = e
                if attempt < max_retries - 1:
                    wait_time = backoff_factor**attempt
                    await asyncio.sleep(wait_time)
            except Exception as e:
                last_exception = e
                break

        if on_error and last_exception:
            return on_error(item, last_exception)
        raise last_exception or RuntimeError("Unknown error in retry logic")


class ConfidenceScorer:
    """Score confidence of predictions based on multiple factors."""

    @staticmethod
    def compute_confidence(
        image_quality_score: float,
        evidence_alignment: float,
        user_history_risk: float,
        model_certainty: float = 0.8,
    ) -> float:
        """Compute overall confidence score (0-1)."""
        # Weighted combination of multiple factors
        weights = {"image_quality": 0.25, "evidence_alignment": 0.35, "model_certainty": 0.30, "user_history": 0.10}

        confidence = (
            weights["image_quality"] * image_quality_score
            + weights["evidence_alignment"] * evidence_alignment
            + weights["model_certainty"] * model_certainty
            + (1 - weights["user_history"] * user_history_risk)
        )

        return max(0.0, min(1.0, confidence))

    @staticmethod
    def get_confidence_tier(confidence: float) -> str:
        """Map confidence to human-readable tier."""
        if confidence >= 0.85:
            return "high"
        elif confidence >= 0.65:
            return "medium"
        elif confidence >= 0.45:
            return "low"
        else:
            return "very_low"
