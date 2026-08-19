"""Rate limiting and retry logic for web scraping."""

from __future__ import annotations

import random
import time
from functools import wraps
from typing import Callable, TypeVar

from src.utils.data_structures import RateLimiter
from src.utils.logging_config import get_logger

logger = get_logger("rate_limiter")

T = TypeVar("T")


class ScraperRateLimiter:
    """Combines token-bucket pacing with jittered delays and exponential backoff."""

    def __init__(
        self,
        rate_limit_rpm: float = 12.0,
        burst_size: int = 3,
        min_delay: float = 2.0,
        max_delay: float = 8.0,
        max_retries: int = 5,
        backoff_factor: float = 2.0,
    ) -> None:
        self._limiter = RateLimiter(rate_limit_rpm, burst_size)
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor

    def wait(self) -> None:
        """Block until next request slot is available."""
        wait_time = self._limiter.acquire(time.monotonic())
        if wait_time > 0:
            logger.debug("Rate limit wait: %.2fs", wait_time)
            time.sleep(wait_time)
        jitter = random.uniform(self.min_delay, self.max_delay)
        time.sleep(jitter)

    def retry_with_backoff(self, func: Callable[..., T], *args, **kwargs) -> T:
        """Execute callable with exponential backoff on failure."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                self.wait()
                return func(*args, **kwargs)
            except Exception as exc:
                last_exc = exc
                delay = self.backoff_factor ** attempt + random.uniform(0, 1)
                logger.warning(
                    "Attempt %d/%d failed: %s. Retrying in %.1fs",
                    attempt + 1,
                    self.max_retries,
                    exc,
                    delay,
                )
                time.sleep(delay)
        raise RuntimeError(
            f"Failed after {self.max_retries} retries"
        ) from last_exc


def rate_limited(limiter: ScraperRateLimiter) -> Callable:
    """Decorator applying rate limiting to scraper methods."""

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            limiter.wait()
            return func(*args, **kwargs)

        return wrapper

    return decorator
