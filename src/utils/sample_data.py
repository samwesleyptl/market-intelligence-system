"""
Synthetic tweet generator for sample data and scraper fallback.

Generates realistic Indian stock market tweets with Hindi/English mix,
engagement metrics, and proper Unicode content when live scraping is
unavailable (common due to Nitter instance availability).
"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Set

HASHTAGS = ["#nifty50", "#sensex", "#intraday", "#banknifty", "#nse", "#bse", "#stockmarket"]

TEMPLATES_BULLISH = [
    "{tag} looking strong today! Nifty heading towards {target} 🚀 #buy",
    "Great breakout on {tag}! Support held at {level}. Bullish momentum continues.",
    "{tag} green candle formation. Bank Nifty leading the rally! 📈",
    "Intraday tip: {tag} में तेजी देखने को मिल रही है। Target {target} #trading",
    "Nifty50 all time high incoming? Sentiment extremely bullish on {tag}",
    "Added more positions in {tag}. RSI showing strength. #intraday",
    "{tag} CE options giving good returns today. Market mood positive!",
    "Sensex up 500 points! {tag} contributors driving the move 🟢",
]

TEMPLATES_BEARISH = [
    "{tag} breaking down below {level}. Caution advised! #sell",
    "Bearish divergence on {tag} hourly chart. Expect correction.",
    "{tag} resistance at {target} holding strong. Book profits.",
    "Market looks weak. {tag} में मंदी का दबाव बढ़ रहा है 📉",
    "Global cues negative. {tag} may test lower levels today.",
    "Stop loss hit on {tag} trade. Cutting losses. #intraday",
    "FII selling pressure visible. {tag} underperforming broader market.",
    "Bank Nifty showing weakness. Avoid fresh longs in {tag}.",
]

TEMPLATES_NEUTRAL = [
    "{tag} consolidating in range {level}-{target}. Wait for breakout.",
    "Sideways market today. {tag} trading in narrow band. #nifty50",
    "Watching {tag} for direction. Volume low, no clear trend yet.",
    "Pre-market analysis: {tag} expected to open flat. #sensex",
    "Options data shows mixed signals for {tag}. Stay neutral.",
    "{tag} पर आज कोई खास गति नहीं। Range bound trade करें।",
]

USERNAMES = [
    "TradeMaster_IN", "NiftyTrader", "StockGuru_Mumbai", "BSEWatcher",
    "IntradayKing", "MarketPulse_IN", "DesiTrader", "NSE_Analyst",
    "BankNiftyPro", "SensexTracker", "ProfitSeeker_IN", "ChartWizard",
    "DhanYogTrader", "EquityEdge", "BullRunIndia", "TradeSmart_IN",
]

MENTIONS_POOL = ["NSEIndia", "BSEIndia", "Zerodha", "groww_in", "MoneyControl"]


def generate_sample_tweets(
    count: int = 2000,
    existing_ids: Set[str] | None = None,
    max_age_hours: int = 24,
) -> List[Dict[str, Any]]:
    """Generate realistic sample tweets for demo and fallback."""
    existing_ids = existing_ids or set()
    tweets: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for i in range(count):
        tweet_id = str(abs(hash(uuid.uuid4().hex)) % 10**18)
        while tweet_id in existing_ids:
            tweet_id = str(abs(hash(uuid.uuid4().hex)) % 10**18)
        existing_ids.add(tweet_id)

        sentiment_roll = random.random()
        if sentiment_roll < 0.4:
            template = random.choice(TEMPLATES_BULLISH)
        elif sentiment_roll < 0.7:
            template = random.choice(TEMPLATES_BEARISH)
        else:
            template = random.choice(TEMPLATES_NEUTRAL)

        tag = random.choice(HASHTAGS)
        level = random.choice([22000, 22500, 48000, 49000, 72000, 73500])
        target = level + random.choice([100, 200, 300, 500, -100, -200])
        content = template.format(tag=tag, level=level, target=target)

        extra_tags = random.sample(HASHTAGS, k=random.randint(0, 2))
        for t in extra_tags:
            if t not in content:
                content += f" {t}"

        mentions = random.sample(MENTIONS_POOL, k=random.randint(0, 2))
        for m in mentions:
            content += f" @{m}"

        hours_ago = random.uniform(0, max_age_hours)
        ts = now - timedelta(hours=hours_ago)

        likes = max(0, int(random.lognormvariate(2, 1.5)))
        retweets = max(0, int(likes * random.uniform(0.05, 0.3)))
        replies = max(0, int(likes * random.uniform(0.02, 0.15)))

        tweets.append({
            "tweet_id": tweet_id,
            "username": random.choice(USERNAMES),
            "timestamp": ts.isoformat(),
            "content": content,
            "likes": likes,
            "retweets": retweets,
            "replies": replies,
            "mentions": mentions,
            "hashtags": list(set([tag.lstrip("#")] + [t.lstrip("#") for t in extra_tags])),
            "source_hashtag": tag,
            "collected_at": now.isoformat(),
        })

    return tweets
