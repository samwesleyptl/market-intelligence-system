"""Tests for tweet cleaning and deduplication."""

from src.processing.cleaner import TweetCleaner
from src.processing.deduplicator import TweetDeduplicator


CONFIG = {
    "processing": {
        "normalize_unicode": True,
        "strip_urls": False,
        "min_content_length": 5,
        "dedup_key_fields": ["tweet_id", "content_hash"],
        "content_hash_algorithm": "sha256",
    }
}


def test_unicode_normalization():
    cleaner = TweetCleaner(CONFIG)
    record = {
        "content": "Nifty50 तेज\u0940 में! #nifty50",
        "hashtags": ["nifty50"],
        "mentions": [],
        "likes": 10,
        "retweets": 2,
        "replies": 1,
        "timestamp": "2024-01-01T00:00:00+00:00",
    }
    cleaned = cleaner.clean_record(record)
    assert cleaned is not None
    assert cleaned["has_hindi"] is True
    assert "content_clean" in cleaned


def test_deduplication():
    dedup = TweetDeduplicator(CONFIG)
    records = [
        {"tweet_id": "1", "username": "a", "content": "same tweet"},
        {"tweet_id": "2", "username": "a", "content": "same tweet"},
        {"tweet_id": "3", "username": "b", "content": "different"},
    ]
    unique = dedup.deduplicate(records)
    assert len(unique) == 2


def test_engagement_metric_parsing():
    from src.collector.scraper import parse_engagement_number

    assert parse_engagement_number("1,234") == 1234
    assert parse_engagement_number("1.2K") == 1200
    assert parse_engagement_number("3.5M") == 3500000
    assert parse_engagement_number("0") == 0


def test_timestamp_strict_validation():
    from datetime import datetime, timedelta, timezone
    from src.collector.scraper import TwitterScraper, parse_timestamp_str

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)

    # Valid timestamp within 24h
    valid_ts = TwitterScraper._parse_timestamp(now.strftime("%Y-%m-%d %H:%M:%S"))
    assert valid_ts != ""

    # Relative timestamps
    rel_2h = parse_timestamp_str("2h")
    assert rel_2h != ""
    dt_2h = datetime.fromisoformat(rel_2h)
    assert (now - dt_2h).total_seconds() >= 7100

    rel_15m = parse_timestamp_str("15m ago")
    assert rel_15m != ""

    # Old timestamp > 24h
    old_dt = now - timedelta(hours=48)
    old_ts = TwitterScraper._parse_timestamp(old_dt.strftime("%Y-%m-%d %H:%M:%S"))
    dt_parsed = datetime.fromisoformat(old_ts.replace("Z", "+00:00"))
    assert dt_parsed < cutoff

    # Invalid timestamp string
    invalid_ts = TwitterScraper._parse_timestamp("Invalid date string")
    assert invalid_ts == ""


def test_parquet_storage_roundtrip(tmp_path):
    from src.processing.storage import ParquetStorage

    cfg = {
        "storage": {
            "raw_dir": str(tmp_path / "raw"),
            "processed_dir": str(tmp_path / "processed"),
            "output_dir": str(tmp_path / "output"),
            "parquet_compression": "snappy",
        }
    }
    storage = ParquetStorage(cfg)
    records = [
        {
            "tweet_id": "101",
            "username": "trader1",
            "timestamp": "2026-08-19T12:00:00+00:00",
            "content": "Nifty breakout #nifty50",
            "content_clean": "nifty breakout #nifty50",
            "likes": 10,
            "retweets": 2,
            "replies": 1,
            "mentions": ["zerodha"],
            "hashtags": ["nifty50"],
            "source_hashtag": "#nifty50",
            "collected_at": "2026-08-19T12:05:00+00:00",
        }
    ]
    p_file = storage.save_processed(records, filename="test.parquet")
    df = storage.load(p_file)

    assert len(df) == 1
    assert df.iloc[0]["tweet_id"] == "101"
    assert "nifty50" in df.iloc[0]["hashtags"]
