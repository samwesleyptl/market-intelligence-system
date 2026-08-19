"""Tests for data structures."""

import pytest

from src.utils.data_structures import BloomFilterDedup, TweetBuffer, TweetRecord, RateLimiter


def test_tweet_buffer_dedup():
    buf = TweetBuffer(max_size=100)
    t1 = TweetRecord("1", "user", "2024-01-01", "hello")
    t2 = TweetRecord("1", "user", "2024-01-01", "hello again")
    assert buf.add(t1) is True
    assert buf.add(t2) is False
    assert len(buf) == 1


def test_bloom_filter():
    bf = BloomFilterDedup(expected_items=1000)
    assert bf.add("key1") is True
    assert bf.add("key1") is False
    assert bf.might_contain("key1") is True


def test_rate_limiter():
    limiter = RateLimiter(rate_per_minute=60, burst_size=5)
    wait = limiter.acquire(0.0)
    assert wait == 0.0
