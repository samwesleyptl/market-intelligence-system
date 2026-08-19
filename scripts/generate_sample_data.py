#!/usr/bin/env python3
"""Generate and persist sample dataset for deliverables."""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from src.processing.cleaner import TweetCleaner
from src.processing.deduplicator import TweetDeduplicator
from src.processing.storage import ParquetStorage
from src.utils.sample_data import generate_sample_tweets


def main() -> int:
    config_path = Path("config/settings.yaml")
    with open(config_path, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    target = config["collection"]["target_tweet_count"]
    print(f"Generating {target} sample tweets...")

    records = generate_sample_tweets(count=target)
    cleaner = TweetCleaner(config)
    cleaned = cleaner.clean_batch(records)
    dedup = TweetDeduplicator(config)
    unique = dedup.deduplicate(cleaned)

    storage = ParquetStorage(config)
    raw_path = storage.save_raw(records, filename="sample_raw_tweets.parquet")
    processed_path = storage.save_processed(
        unique, filename="sample_processed_tweets.parquet"
    )

    sample_dir = Path("data/sample")
    sample_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(processed_path, sample_dir / "sample_tweets.parquet")
    shutil.copy(raw_path, sample_dir / "sample_raw_tweets.parquet")

    print(f"Saved {len(unique)} tweets to {sample_dir / 'sample_tweets.parquet'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
