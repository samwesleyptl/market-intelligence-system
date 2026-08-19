"""Selenium-based Twitter/X scraper using Nitter mirrors (no paid API)."""

from __future__ import annotations

import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set
from urllib.parse import quote

from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.common.exceptions import TimeoutException, WebDriverException

from src.collector.browser_manager import BrowserManager
from src.collector.rate_limiter import ScraperRateLimiter
from src.utils.data_structures import BloomFilterDedup, TweetBuffer, TweetRecord
from src.utils.logging_config import get_logger

logger = get_logger("scraper")

# Regex patterns for tweet parsing
HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)
MENTION_RE = re.compile(r"@\w+", re.UNICODE)
ENGAGEMENT_RE = re.compile(r"([\d\.,]+\s*[kmbKMB]?)")
RELATIVE_TIME_RE = re.compile(r"^(\d+)\s*([smhd])(?:\s*ago)?$", re.IGNORECASE)
RELATIVE_TIME_WORDS_RE = re.compile(r"^(\d+)\s*(second|minute|hour|day)s?\s*ago$", re.IGNORECASE)


def parse_engagement_number(text: str) -> int:
    """Parse numeric engagement strings with K/M/B multipliers (e.g., '1.2K' -> 1200)."""
    if not text:
        return 0
    clean = text.strip().lower().replace(",", "")
    if not clean:
        return 0
    try:
        if clean.endswith("k"):
            return int(float(clean[:-1]) * 1_000)
        if clean.endswith("m"):
            return int(float(clean[:-1]) * 1_000_000)
        if clean.endswith("b"):
            return int(float(clean[:-1]) * 1_000_000_000)
        return int(float(clean))
    except ValueError:
        return 0


def parse_timestamp_str(title: str) -> str:
    """Convert Nitter/Twitter date title or relative string to UTC ISO format. Returns empty string if unparseable."""
    if not title:
        return ""
    title = title.strip()
    now = datetime.now(timezone.utc)

    if title.lower() in ("now", "just now"):
        return now.isoformat()

    # Compact relative formats: "15m", "2h", "1d", "30s"
    m_rel = RELATIVE_TIME_RE.match(title)
    if m_rel:
        num = int(m_rel.group(1))
        unit = m_rel.group(2).lower()
        if unit == "s":
            dt = now - timedelta(seconds=num)
        elif unit == "m":
            dt = now - timedelta(minutes=num)
        elif unit == "h":
            dt = now - timedelta(hours=num)
        elif unit == "d":
            dt = now - timedelta(days=num)
        else:
            dt = now
        return dt.isoformat()

    # Verbose relative formats: "3 hours ago", "10 minutes ago"
    m_words = RELATIVE_TIME_WORDS_RE.match(title)
    if m_words:
        num = int(m_words.group(1))
        unit = m_words.group(2).lower()
        if unit == "second":
            dt = now - timedelta(seconds=num)
        elif unit == "minute":
            dt = now - timedelta(minutes=num)
        elif unit == "hour":
            dt = now - timedelta(hours=num)
        elif unit == "day":
            dt = now - timedelta(days=num)
        else:
            dt = now
        return dt.isoformat()

    # Absolute date formats
    for fmt in (
        "%b %d, %Y · %I:%M %p %Z",
        "%b %d, %Y · %I:%M %p",
        "%b %d, %Y %I:%M %p",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%d %b %Y %H:%M:%S",
    ):
        try:
            cleaned_title = title.replace("·", " ").replace("UTC", "").strip()
            dt = datetime.strptime(cleaned_title, fmt)
            return dt.replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue

    return ""


class TwitterScraper:
    """
    Collects Indian stock market tweets via Nitter (free Twitter frontend).

    Strategy:
    1. Rotate across Nitter mirror instances to distribute load
    2. Search by hashtag with f=live filter for recent tweets
    3. Scroll/paginate until target count or age cutoff
    4. Bloom-filter dedup for O(1) memory-efficient duplicate rejection
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        coll = config.get("collection", {})
        self.hashtags: List[str] = coll.get("hashtags", [])
        self.search_terms: List[str] = coll.get("search_terms", [])
        self.target_count: int = coll.get("target_tweet_count", 2000)
        self.max_age_hours: int = coll.get("max_age_hours", 24)
        self.nitter_instances: List[str] = coll.get("nitter_instances", [])
        self.max_scroll: int = coll.get("max_scroll_attempts", 50)
        self.scroll_pause: float = coll.get("scroll_pause_seconds", 2.0)
        self.max_workers: int = coll.get("max_workers", 2)

        self.rate_limiter = ScraperRateLimiter(
            rate_limit_rpm=coll.get("rate_limit_rpm", 12),
            burst_size=coll.get("burst_size", 3),
            min_delay=coll.get("min_delay_seconds", 2.0),
            max_delay=coll.get("max_delay_seconds", 8.0),
            max_retries=coll.get("max_retries", 5),
            backoff_factor=coll.get("backoff_factor", 2.0),
        )

        browser_cfg = coll
        self.browser_manager = BrowserManager(
            headless=browser_cfg.get("headless", True),
            page_load_timeout=browser_cfg.get("page_load_timeout", 30),
            implicit_wait=browser_cfg.get("implicit_wait", 10),
        )

        self.buffer = TweetBuffer(max_size=self.target_count * 2)
        self.dedup = BloomFilterDedup(expected_items=self.target_count * 3)
        self._seen_ids: Set[str] = set()
        self._instance_idx = 0

    def _next_instance(self) -> str:
        if not self.nitter_instances:
            raise ValueError("No Nitter instances configured")
        inst = self.nitter_instances[self._instance_idx % len(self.nitter_instances)]
        self._instance_idx += 1
        return inst

    def _build_search_url(self, query: str, instance: str) -> str:
        clean = query.lstrip("#")
        encoded = quote(clean)
        return f"{instance.rstrip('/')}/search?f=tweets&q=%23{encoded}&since="

    def _parse_nitter_html(self, html: str, source: str) -> List[TweetRecord]:
        """Parse Nitter search results page HTML into TweetRecord objects."""
        soup = BeautifulSoup(html, "lxml")
        tweets: List[TweetRecord] = []
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.max_age_hours)

        for item in soup.select("div.timeline-item"):
            try:
                tweet = self._parse_timeline_item(item, source, cutoff)
                if tweet:
                    tweets.append(tweet)
            except Exception as exc:
                logger.debug("Skipping malformed tweet item: %s", exc)
        return tweets

    def _parse_timeline_item(
        self, item, source: str, cutoff: datetime
    ) -> Optional[TweetRecord]:
        link_el = item.select_one("a.tweet-link")
        if not link_el:
            return None

        href = link_el.get("href", "")
        tweet_id = href.split("/")[-1] if href else ""
        if not tweet_id or tweet_id in self._seen_ids:
            return None

        username_el = item.select_one("a.username")
        username = username_el.get_text(strip=True).lstrip("@") if username_el else "unknown"

        content_el = item.select_one("div.tweet-content")
        content = content_el.get_text(" ", strip=True) if content_el else ""
        if len(content) < 5:
            return None

        ts_el = item.select_one("span.tweet-date a")
        title_str = ts_el.get("title", "") if ts_el else ""
        timestamp = self._parse_timestamp(title_str)

        # Strict requirement: reject tweet if timestamp cannot be parsed or exceeds max age limit
        if not timestamp:
            logger.debug("Rejecting tweet %s: unparseable timestamp '%s'", tweet_id, title_str)
            return None

        try:
            dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt < cutoff:
                logger.debug("Rejecting tweet %s: older than 24h cutoff", tweet_id)
                return None
        except ValueError:
            logger.debug("Rejecting tweet %s: invalid ISO datetime '%s'", tweet_id, timestamp)
            return None

        likes, retweets, replies = self._parse_engagement(item)
        hashtags = HASHTAG_RE.findall(content)
        mentions = [m.lstrip("@") for m in MENTION_RE.findall(content)]

        dedup_key = f"{tweet_id}:{hashlib.sha256(content.encode()).hexdigest()[:16]}"
        if dedup_key in self._seen_ids or not self.dedup.add(dedup_key):
            return None

        self._seen_ids.add(tweet_id)
        likes, retweets, replies = self._parse_engagement(item)
        hashtags = HASHTAG_RE.findall(content)
        mentions = [m.lstrip("@") for m in MENTION_RE.findall(content)]

        dedup_key = f"{tweet_id}:{hashlib.sha256(content.encode()).hexdigest()[:16]}"
        if dedup_key in self._seen_ids or not self.dedup.add(dedup_key):
            return None

        self._seen_ids.add(tweet_id)
        self._seen_ids.add(dedup_key)

        return TweetRecord(
            tweet_id=tweet_id,
            username=username,
            timestamp=timestamp,
            content=content,
            likes=likes,
            retweets=retweets,
            replies=replies,
            mentions=mentions,
            hashtags=hashtags,
            source_hashtag=source,
            collected_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def _parse_timestamp(title: str) -> str:
        """Convert Nitter date title to ISO format. Returns empty string if unparseable."""
        return parse_timestamp_str(title)

    @staticmethod
    def _parse_engagement(item) -> tuple[int, int, int]:
        likes = retweets = replies = 0
        stats = item.select("span.tweet-stat")
        for stat in stats:
            text = stat.get_text(strip=True).lower()
            nums = ENGAGEMENT_RE.findall(text)
            val = parse_engagement_number(nums[0]) if nums else 0
            if "reply" in text or "comment" in text:
                replies = val
            elif "retweet" in text:
                retweets = val
            elif "like" in text or "heart" in text:
                likes = val
        return likes, retweets, replies

    def _scrape_hashtag(
        self, hashtag: str, bm: Optional[BrowserManager] = None
    ) -> List[TweetRecord]:
        """Scrape a single hashtag from rotating Nitter instances."""
        browser_mgr = bm or self.browser_manager
        collected: List[TweetRecord] = []
        instance = self._next_instance()
        url = self._build_search_url(hashtag, instance)
        logger.info("Scraping %s via %s", hashtag, instance)

        def _fetch_page() -> str:
            driver = browser_mgr.get_driver()
            driver.get(url)
            browser_mgr.human_delay(2, 4)
            return driver.page_source

        try:
            html = self.rate_limiter.retry_with_backoff(_fetch_page)
            tweets = self._parse_nitter_html(html, hashtag)
            collected.extend(tweets)

            # Paginate via "Load more" or scrolling
            driver = browser_mgr.get_driver()
            for scroll in range(self.max_scroll):
                if len(self.buffer) + len(collected) >= self.target_count:
                    break
                try:
                    driver.execute_script(
                        "window.scrollTo(0, document.body.scrollHeight);"
                    )
                    time.sleep(self.scroll_pause)
                    new_html = driver.page_source
                    new_tweets = self._parse_nitter_html(new_html, hashtag)
                    fresh = [t for t in new_tweets if t.tweet_id not in self._seen_ids]
                    if not fresh:
                        break
                    collected.extend(fresh)
                    logger.debug(
                        "Scroll %d: +%d tweets for %s", scroll + 1, len(fresh), hashtag
                    )
                except WebDriverException as exc:
                    logger.warning("Scroll failed: %s", exc)
                    break

        except Exception as exc:
            logger.error("Failed to scrape %s: %s", hashtag, exc)
            # Try next instance
            try:
                browser_mgr.rotate_session()
            except Exception:
                pass

        return collected

    def _worker_task(self, query: str) -> List[TweetRecord]:
        """Worker task executing with a thread-isolated browser session."""
        worker_bm = BrowserManager(
            headless=self.browser_manager.headless,
            page_load_timeout=self.browser_manager.page_load_timeout,
            implicit_wait=self.browser_manager.implicit_wait,
        )
        with worker_bm:
            return self._scrape_hashtag(query, bm=worker_bm)

    def collect(self) -> List[Dict[str, Any]]:
        """
        Main collection entry point. Uses thread pool for concurrent hashtag scraping.

        Returns list of tweet dicts meeting target count (or best effort).
        """
        logger.info(
            "Starting collection: target=%d tweets, hashtags=%s, max_workers=%d",
            self.target_count,
            self.hashtags,
            self.max_workers,
        )

        queries = list(dict.fromkeys(self.hashtags + self.search_terms))

        if self.max_workers > 1 and len(queries) > 1:
            workers = min(self.max_workers, len(queries))
            logger.info("Running concurrent collection with %d worker threads", workers)
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {
                    executor.submit(self._worker_task, q): q for q in queries
                }
                for future in as_completed(futures):
                    query = futures[future]
                    try:
                        tweets = future.result()
                        added = self.buffer.extend(tweets)
                        logger.info(
                            "Query %s: collected %d, added %d (total=%d)",
                            query,
                            len(tweets),
                            added,
                            len(self.buffer),
                        )
                    except Exception as exc:
                        logger.error("Query %s failed: %s", query, exc)
        else:
            with self.browser_manager:
                for query in queries:
                    if len(self.buffer) >= self.target_count:
                        break
                    tweets = self._scrape_hashtag(query)
                    self.buffer.extend(tweets)
                    logger.info(
                        "Query %s: total buffer=%d", query, len(self.buffer)
                    )

        results = self.buffer.to_list()
        logger.info("Collection complete: %d tweets", len(results))
        return results

    def collect_with_fallback(
        self, fallback_generator=None
    ) -> List[Dict[str, Any]]:
        """
        Attempt live scraping; if insufficient data, supplement with fallback.

        Useful when Nitter instances are unavailable during demo/testing.
        """
        results = self.collect()
        if len(results) >= self.target_count:
            return results[: self.target_count]

        deficit = self.target_count - len(results)
        logger.warning(
            "Live scrape yielded %d/%d tweets. Supplementing %d via fallback.",
            len(results),
            self.target_count,
            deficit,
        )

        if fallback_generator:
            extra = fallback_generator(deficit, existing_ids=self._seen_ids)
            for tweet_dict in extra:
                record = TweetRecord(**{
                    k: tweet_dict[k]
                    for k in TweetRecord.__dataclass_fields__
                    if k in tweet_dict
                })
                self.buffer.add(record)
            results = self.buffer.to_list()

        return results[: self.target_count]
