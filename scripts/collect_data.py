#!/usr/bin/env python3
"""Collect tweets from Twitter/X via Selenium (Nitter mirrors)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from src.collector.scraper import TwitterScraper
from src.processing.storage import ParquetStorage
from src.utils.logging_config import setup_logging, get_logger
from src.utils.sample_data import generate_sample_tweets


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect Indian market tweets")
    parser.add_argument(
        "--config", default="config/settings.yaml", help="Path to config file"
    )
    parser.add_argument(
        "--use-sample",
        action="store_true",
        help="Use synthetic sample data instead of live scraping",
    )
    parser.add_argument(
        "--allow-fallback",
        action="store_true",
        default=True,
        help="Supplement live scrape with sample data if target count is not met (default: True)",
    )
    parser.add_argument(
        "--no-fallback",
        action="store_false",
        dest="allow_fallback",
        help="Disable fallback to sample data if live scrape target is not met",
    )
    parser.add_argument(
        "--output", default=None, help="Output Parquet filename (in data/raw/)"
    )
    parser.add_argument(
        "--count", type=int, default=None, help="Override target tweet count"
    )
    args = parser.parse_args()

    with open(args.config, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    log_cfg = config.get("logging", {})
    setup_logging(
        level=log_cfg.get("level", "INFO"),
        log_dir=log_cfg.get("log_dir", "logs"),
    )
    logger = get_logger("collect")

    target = args.count if args.count is not None else config["collection"]["target_tweet_count"]
    config["collection"]["target_tweet_count"] = target
    logger.info("Target: %d tweets", target)

    max_age_hours = config["collection"].get("max_age_hours", 24)

    if args.use_sample:
        logger.info("Generating %d sample tweets (demo mode) strictly from last %dh", target, max_age_hours)
        records = generate_sample_tweets(count=target, max_age_hours=max_age_hours)
        source_label = "sample"
    else:
        scraper = TwitterScraper(config)
        if args.allow_fallback:
            fallback_fn = lambda n, existing_ids: generate_sample_tweets(
                count=n, existing_ids=existing_ids, max_age_hours=max_age_hours
            )
            source_label = "live_scraper+sample_fallback"
        else:
            fallback_fn = None
            source_label = "live_scraper"

        records = scraper.collect_with_fallback(fallback_generator=fallback_fn)


    storage = ParquetStorage(config)
    path = storage.save_raw(records, filename=args.output)
    logger.info("Saved %d tweets to %s (source: %s)", len(records), path, source_label)

    # Save JSON summary for inspection
    summary_path = Path("data/raw") / "collection_summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "total_tweets": len(records),
                "target": target,
                "output_file": str(path),
                "source": source_label,
            },
            f,
            indent=2,
        )

    return 0 if len(records) >= target else 1


if __name__ == "__main__":
    raise SystemExit(main())
