"""Memory-efficient data structures for real-time tweet processing."""

from __future__ import annotations

import hashlib
import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, Iterator, List, Optional, Set


@dataclass
class TweetRecord:
    """In-memory representation of a collected tweet."""

    tweet_id: str
    username: str
    timestamp: str
    content: str
    likes: int = 0
    retweets: int = 0
    replies: int = 0
    mentions: List[str] = field(default_factory=list)
    hashtags: List[str] = field(default_factory=list)
    source_hashtag: str = ""
    collected_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tweet_id": self.tweet_id,
            "username": self.username,
            "timestamp": self.timestamp,
            "content": self.content,
            "likes": self.likes,
            "retweets": self.retweets,
            "replies": self.replies,
            "mentions": self.mentions,
            "hashtags": self.hashtags,
            "source_hashtag": self.source_hashtag,
            "collected_at": self.collected_at,
        }


class TweetBuffer:
    """
    Fixed-capacity ring buffer for streaming tweet ingestion.

    O(1) append and eviction; supports iteration without copying the full buffer.
    """

    def __init__(self, max_size: int = 10_000) -> None:
        self._buffer: Deque[TweetRecord] = deque(maxlen=max_size)
        self._ids: Set[str] = set()
        self.max_size = max_size

    def __len__(self) -> int:
        return len(self._buffer)

    def add(self, tweet: TweetRecord) -> bool:
        """Add tweet if not duplicate. Returns True if added."""
        if tweet.tweet_id in self._ids:
            return False
        if len(self._buffer) == self.max_size:
            evicted = self._buffer[0]
            self._ids.discard(evicted.tweet_id)
        self._buffer.append(tweet)
        self._ids.add(tweet.tweet_id)
        return True

    def extend(self, tweets: List[TweetRecord]) -> int:
        """Bulk add; returns count of newly added tweets."""
        return sum(1 for t in tweets if self.add(t))

    def to_list(self) -> List[Dict[str, Any]]:
        return [t.to_dict() for t in self._buffer]

    def __iter__(self) -> Iterator[TweetRecord]:
        return iter(self._buffer)


class BloomFilterDedup:
    """
    Probabilistic deduplication filter for high-throughput ingestion.

    Space: O(m) bits where m = capacity * bits_per_item.
    False positive rate ~0.1% at 10x scale with default sizing.
    """

    def __init__(self, expected_items: int = 50_000, fp_rate: float = 0.001) -> None:
        self.size = self._optimal_size(expected_items, fp_rate)
        self.hash_count = self._optimal_hashes(self.size, expected_items)
        self._bits = bytearray(math.ceil(self.size / 8))

    @staticmethod
    def _optimal_size(n: int, p: float) -> int:
        if n <= 0:
            return 1024
        return max(1024, int(-n * math.log(p) / (math.log(2) ** 2)))

    @staticmethod
    def _optimal_hashes(m: int, n: int) -> int:
        if n <= 0:
            return 1
        return max(1, int(round(m / n * math.log(2))))

    def _hashes(self, key: str) -> List[int]:
        h1 = int(hashlib.md5(key.encode()).hexdigest(), 16)
        h2 = int(hashlib.sha1(key.encode()).hexdigest(), 16)
        return [(h1 + i * h2) % self.size for i in range(self.hash_count)]

    def _set_bit(self, idx: int) -> None:
        self._bits[idx // 8] |= 1 << (idx % 8)

    def _get_bit(self, idx: int) -> bool:
        return bool(self._bits[idx // 8] & (1 << (idx % 8)))

    def add(self, key: str) -> bool:
        """Returns True if key was likely new, False if probably duplicate."""
        indices = self._hashes(key)
        if all(self._get_bit(i) for i in indices):
            return False
        for i in indices:
            self._set_bit(i)
        return True

    def might_contain(self, key: str) -> bool:
        return all(self._get_bit(i) for i in self._hashes(key))


class RateLimiter:
    """Token-bucket rate limiter for scraper request pacing."""

    def __init__(
        self,
        rate_per_minute: float = 12.0,
        burst_size: int = 3,
    ) -> None:
        self.rate = rate_per_minute / 60.0
        self.burst = burst_size
        self._tokens = float(burst_size)
        self._last_refill: Optional[float] = None

    def acquire(self, now: float) -> float:
        """
        Consume one token. Returns seconds to wait (0 if token available).
        Caller should sleep for returned duration before proceeding.
        """
        if self._last_refill is None:
            self._last_refill = now

        elapsed = now - self._last_refill
        self._tokens = min(self.burst, self._tokens + elapsed * self.rate)
        self._last_refill = now

        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return 0.0

        deficit = 1.0 - self._tokens
        return deficit / self.rate
