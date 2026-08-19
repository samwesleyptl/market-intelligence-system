"""Exact and content-hash based deduplication."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Set

import pandas as pd

from src.utils.logging_config import get_logger

logger = get_logger("deduplicator")


class TweetDeduplicator:
    """Removes duplicate tweets by ID and content hash."""

    def __init__(self, config: Dict[str, Any]) -> None:
        proc = config.get("processing", {})
        self.dedup_fields = proc.get(
            "dedup_key_fields", ["tweet_id", "username", "content_hash"]
        )
        self.hash_algo = proc.get("content_hash_algorithm", "sha256")

    def content_hash(self, content: str, username: str = "") -> str:
        key = f"{username}:{content}".encode("utf-8")
        h = hashlib.new(self.hash_algo, key)
        return h.hexdigest()

    def deduplicate(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """O(n) deduplication using set lookups."""
        seen_ids: Set[str] = set()
        seen_hashes: Set[str] = set()
        unique: List[Dict[str, Any]] = []

        for record in records:
            tweet_id = str(record.get("tweet_id", ""))
            content = record.get("content", "")
            username = record.get("username", "")
            c_hash = self.content_hash(content, username)

            if tweet_id and tweet_id in seen_ids:
                continue
            if c_hash in seen_hashes:
                continue

            record["content_hash"] = c_hash
            if tweet_id:
                seen_ids.add(tweet_id)
            seen_hashes.add(c_hash)
            unique.append(record)

        removed = len(records) - len(unique)
        logger.info(
            "Deduplication: %d -> %d records (%d removed)",
            len(records),
            len(unique),
            removed,
        )
        return unique

    def deduplicate_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Pandas-native dedup for large datasets."""
        if df.empty:
            return df

        if "content_hash" not in df.columns:
            df = df.copy()
            df["content_hash"] = df.apply(
                lambda r: self.content_hash(
                    str(r.get("content", "")),
                    str(r.get("username", "")),
                ),
                axis=1,
            )

        before = len(df)
        df = df.drop_duplicates(subset=["tweet_id"], keep="first")
        df = df.drop_duplicates(subset=["content_hash"], keep="first")
        logger.info(
            "DataFrame dedup: %d -> %d rows", before, len(df)
        )
        return df.reset_index(drop=True)
