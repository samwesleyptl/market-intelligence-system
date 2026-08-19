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
        raw_files = sorted(Path("data/raw").glob("*.parquet"), reverse=True)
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

    path = storage.save_processed(unique, filename=args.output)
    logger.info("Processed %d tweets -> %s", len(unique), path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
