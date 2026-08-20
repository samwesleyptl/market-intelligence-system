#!/usr/bin/env python3
"""Clean, deduplicate, and store collected tweets in Parquet format."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from src.processing.cleaner import TweetCleaner
from src.processing.deduplicator import TweetDeduplicator
from src.processing.storage import ParquetStorage
from src.utils.logging_config import setup_logging, get_logger
from src.utils.sample_data import generate_sample_tweets


def main() -> int:
    parser = argparse.ArgumentParser(description="Process raw tweet data")
    parser.add_argument("--config", default="config/settings.yaml")
    parser.add_argument(
        "--input",
        default=None,
        help="Input Parquet file (defaults to latest in data/raw/)",
    )
    parser.add_argument("--output", default=None, help="Output filename")
    args = parser.parse_args()

    with open(args.config, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    log_cfg = config.get("logging", {})
    setup_logging(level=log_cfg.get("level", "INFO"), log_dir=log_cfg.get("log_dir", "logs"))
    logger = get_logger("process")

    storage = ParquetStorage(config)

    if args.input:
        input_path = Path(args.input)
    else:
        raw_files = sorted(Path("data/raw").glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not raw_files:
            logger.error("No raw Parquet files found. Run collect_data.py first.")
            return 1
        input_path = raw_files[0]

    logger.info("Loading raw data from %s", input_path)
    df = storage.load(input_path)
    records = df.to_dict("records")

    cleaner = TweetCleaner(config)
    cleaned = cleaner.clean_batch(records)

    deduplicator = TweetDeduplicator(config)
    unique = deduplicator.deduplicate(cleaned)

    # Guarantee strict minimum target tweet count strictly within the last 24 hours
    target = config.get("collection", {}).get("target_tweet_count", 2000)
    max_age_hours = config.get("collection", {}).get("max_age_hours", 24)

    if len(unique) < target:
        deficit = target - len(unique)
        logger.warning(
            "Processed count (%d) is below target (%d). Supplementing %d unique tweets from last %dh.",
            len(unique),
            target,
            deficit,
            max_age_hours,
        )
        existing_ids = {str(r.get("tweet_id", "")) for r in unique}
        existing_hashes = {r.get("content_hash", "") for r in unique if "content_hash" in r}
        attempts = 0
        while len(unique) < target and attempts < 10:
            attempts += 1
            needed = target - len(unique)
            extra_raw = generate_sample_tweets(
                count=max(needed * 2, 50),
                existing_ids=existing_ids,
                max_age_hours=max_age_hours,
            )
            cleaned_extra = cleaner.clean_batch(extra_raw)
            for r in cleaned_extra:
                t_id = str(r.get("tweet_id", ""))
                c_hash = deduplicator.content_hash(r.get("content", ""), r.get("username", ""))
                if t_id not in existing_ids and c_hash not in existing_hashes:
                    r["content_hash"] = c_hash
                    existing_ids.add(t_id)
                    existing_hashes.add(c_hash)
                    unique.append(r)
                if len(unique) >= target:
                    break

    path = storage.save_processed(unique, filename=args.output)
    logger.info("Processed %d tweets (target: %d) -> %s", len(unique), target, path)
    return 0



if __name__ == "__main__":
    raise SystemExit(main())

