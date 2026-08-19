"""Tweet text normalization and Unicode handling for Indian language content."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List

import regex

from src.utils.logging_config import get_logger

logger = get_logger("cleaner")

# Devanagari range for Hindi content common in Indian market tweets
DEVANAGARI_RE = regex.compile(r"[\u0900-\u097F]+")
URL_RE = re.compile(r"https?://\S+|www\.\S+")
WHITESPACE_RE = re.compile(r"\s+")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class TweetCleaner:
    """Normalizes raw tweet data for downstream analysis."""

    def __init__(self, config: Dict[str, Any]) -> None:
        proc = config.get("processing", {})
        self.normalize_unicode = proc.get("normalize_unicode", True)
        self.strip_urls = proc.get("strip_urls", False)
        self.min_content_length = proc.get("min_content_length", 5)

    def clean_record(self, record: Dict[str, Any]) -> Dict[str, Any] | None:
        """Clean a single tweet record. Returns None if invalid."""
        content = record.get("content", "")
        if not content or not isinstance(content, str):
            return None

        content = self.clean_text(content)
        if len(content) < self.min_content_length:
            return None

        cleaned = dict(record)
        cleaned["content"] = content
        cleaned["content_clean"] = self.clean_text(content, aggressive=True)
        cleaned["has_hindi"] = bool(DEVANAGARI_RE.search(content))
        cleaned["hashtags"] = self._normalize_list(record.get("hashtags", []))
        cleaned["mentions"] = self._normalize_list(record.get("mentions", []))
        cleaned["engagement_score"] = self._engagement_score(record)
        cleaned["timestamp"] = self._normalize_timestamp(record.get("timestamp", ""))
        return cleaned

    def clean_batch(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Clean a batch of records, filtering invalid entries."""
        cleaned = []
        skipped = 0
        for record in records:
            result = self.clean_record(record)
            if result:
                cleaned.append(result)
            else:
                skipped += 1
        logger.info("Cleaned %d records, skipped %d", len(cleaned), skipped)
        return cleaned

    def clean_text(self, text: str, aggressive: bool = False) -> str:
        """Normalize Unicode and optionally strip URLs/noise."""
        if not text:
            return ""

        text = CONTROL_CHARS_RE.sub("", text)

        if self.normalize_unicode:
            text = unicodedata.normalize("NFKC", text)

        if self.strip_urls or aggressive:
            text = URL_RE.sub("", text)

        if aggressive:
            # Keep alphanumeric, hashtags, mentions, Devanagari, basic punctuation
            text = regex.sub(
                r"[^\w\s#@.,!?\-₹%&+\u0900-\u097F]",
                " ",
                text,
                flags=regex.UNICODE,
            )

        return WHITESPACE_RE.sub(" ", text).strip()

    @staticmethod
    def _normalize_list(items: List[Any]) -> List[str]:
        if items is None:
            return []
        # Handle numpy arrays / pandas Series from Parquet round-trip
        if hasattr(items, "tolist"):
            items = items.tolist()
        if not isinstance(items, list):
            items = [items]
        if len(items) == 0:
            return []
        result = []
        for item in items:
            s = str(item).strip().lstrip("#@").lower()
            if s:
                result.append(s)
        return list(dict.fromkeys(result))

    @staticmethod
    def _engagement_score(record: Dict[str, Any]) -> float:
        likes = int(record.get("likes", 0) or 0)
        retweets = int(record.get("retweets", 0) or 0)
        replies = int(record.get("replies", 0) or 0)
        return likes + 2.0 * retweets + 1.5 * replies

    @staticmethod
    def _normalize_timestamp(ts: str) -> str:
        if not ts:
            return ""
        return ts.replace("Z", "+00:00").strip()
