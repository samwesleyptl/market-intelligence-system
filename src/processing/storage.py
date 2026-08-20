"""Efficient Parquet storage with date partitioning."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.utils.logging_config import get_logger

logger = get_logger("storage")

TWEET_SCHEMA = pa.schema([
    ("tweet_id", pa.string()),
    ("username", pa.string()),
    ("timestamp", pa.string()),
    ("content", pa.string()),
    ("content_clean", pa.string()),
    ("likes", pa.int64()),
    ("retweets", pa.int64()),
    ("replies", pa.int64()),
    ("mentions", pa.list_(pa.string())),
    ("hashtags", pa.list_(pa.string())),
    ("source_hashtag", pa.string()),
    ("collected_at", pa.string()),
    ("content_hash", pa.string()),
    ("engagement_score", pa.float64()),
    ("has_hindi", pa.bool_()),
])


class ParquetStorage:
    """Read/write tweet datasets in columnar Parquet format."""

    def __init__(self, config: Dict[str, Any]) -> None:
        storage = config.get("storage", {})
        self.raw_dir = Path(storage.get("raw_dir", "data/raw"))
        self.processed_dir = Path(storage.get("processed_dir", "data/processed"))
        self.output_dir = Path(storage.get("output_dir", "data/output"))
        self.compression = storage.get("parquet_compression", "snappy")
        self.partition_by = storage.get("partition_by", "date")

        for d in (self.raw_dir, self.processed_dir, self.output_dir):
            d.mkdir(parents=True, exist_ok=True)

    def save_raw(self, records: List[Dict[str, Any]], filename: Optional[str] = None) -> Path:
        """Persist raw collected tweets."""
        path = self._resolve_path(self.raw_dir, filename, "raw_tweets")
        return self._write_parquet(records, path)

    def save_processed(
        self, records: List[Dict[str, Any]], filename: Optional[str] = None
    ) -> Path:
        """Persist cleaned and deduplicated tweets."""
        path = self._resolve_path(self.processed_dir, filename, "processed_tweets")
        return self._write_parquet(records, path, schema=TWEET_SCHEMA)

    def save_output(
        self, df: pd.DataFrame, name: str, subdir: str = "analysis"
    ) -> Path:
        """Save analysis output DataFrame."""
        out_path = self.output_dir / subdir
        out_path.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = out_path / f"{name}_{ts}.parquet"
        df.to_parquet(path, compression=self.compression, index=False)
        logger.info("Saved output: %s (%d rows)", path, len(df))
        return path

    def load(self, path: str | Path) -> pd.DataFrame:
        """Load Parquet file into DataFrame."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Parquet file not found: {path}")
        df = pd.read_parquet(path)
        logger.info("Loaded %d rows from %s", len(df), path)
        return df

    def load_latest_raw(self) -> pd.DataFrame:
        """Load most recent raw dataset by modification time."""
        files = sorted(self.raw_dir.glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            raise FileNotFoundError("No raw Parquet files found")
        return self.load(files[0])

    def load_latest_processed(self) -> pd.DataFrame:
        """Load most recent processed dataset by modification time."""
        files = sorted(self.processed_dir.glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            raise FileNotFoundError("No processed Parquet files found")
        return self.load(files[0])

    def _resolve_path(
        self, base: Path, filename: Optional[str], prefix: str
    ) -> Path:
        if filename:
            return base / filename
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        return base / f"{prefix}_{ts}.parquet"

    def _write_parquet(
        self,
        records: List[Dict[str, Any]],
        path: Path,
        schema: Optional[pa.Schema] = None,
    ) -> Path:
        if not records:
            logger.warning("No records to write")
            return path

        df = pd.DataFrame(records)

        # Ensure list columns for nested types
        for col in ("mentions", "hashtags"):
            if col in df.columns:
                df[col] = df[col].apply(
                    lambda x: x if isinstance(x, list) else ([] if pd.isna(x) else [str(x)])
                )

        # Fill defaults for schema columns
        defaults = {
            "content_clean": "",
            "content_hash": "",
            "engagement_score": 0.0,
            "has_hindi": False,
            "likes": 0,
            "retweets": 0,
            "replies": 0,
        }
        for col, default in defaults.items():
            if col not in df.columns:
                df[col] = default

        table = pa.Table.from_pandas(df, preserve_index=False, schema=schema)
        pq.write_table(table, path, compression=self.compression)
        logger.info("Wrote %d records to %s", len(records), path)
        return path

    def merge_partitions(self, pattern: str = "*.parquet") -> pd.DataFrame:
        """Merge all matching Parquet files (for 10x scale processing)."""
        files = list(self.processed_dir.glob(pattern))
        if not files:
            return pd.DataFrame()
        dfs = [pd.read_parquet(f) for f in files]
        merged = pd.concat(dfs, ignore_index=True)
        logger.info("Merged %d files -> %d rows", len(files), len(merged))
        return merged
