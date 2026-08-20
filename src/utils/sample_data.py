"""
Synthetic tweet generator for sample data and scraper fallback.

Generates realistic Indian stock market tweets with Hindi/English mix,
engagement metrics, and proper Unicode content strictly timestamped
within the specified time window (default 24 hours).
"""

from __future__ import annotations

import random
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Set

TICKERS = [
    "RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN", "BHARTIARTL",
    "ITC", "KOTAKBANK", "LT", "TATAMOTORS", "AXISBANK", "MARUTI", "SUNPHARMA",
    "TITAN", "BAJFINANCE", "ADANIENT", "TATASTEEL", "NTPC", "POWERGRID",
    "ZOMATO", "PAYTM", "JIOFIN", "HAL", "BEL", "VEDL", "COALINDIA", "WIPRO",
]

HASHTAGS = [
    "#nifty50", "#sensex", "#intraday", "#banknifty", "#nse", "#bse",
    "#stockmarket", "#trading", "#indianstockmarket", "#nifty", "#stocks",
    "#optionstrading", "#FnO", "#niftyoptions", "#bankniftyoptions", "#midcap",
]

TEMPLATES_BULLISH = [
    "{tag} looking exceptionally strong today! Nifty heading towards {target} 🚀 #buy",
    "Great breakout on {tag}! Support firmly held at {level}. Bullish momentum continues.",
    "{tag} forming strong green candles on 15m chart. Bank Nifty leading the rally! 📈",
    "Intraday tip: {tag} ({ticker}) में भारी तेजी देखने को मिल रही है। Target {target} #trading",
    "Nifty50 all time high incoming? Sentiment extremely bullish on {tag} and {ticker}",
    "Added fresh long positions in {tag}. RSI {rsi} showing massive bullish divergence. #intraday",
    "{tag} {strike} CE options giving 80%+ returns today. Market mood very positive! 🟢",
    "Sensex up {pts} points! {ticker} and banking heavyweights driving the massive move 🚀",
    "Massive call unwinding seen at {level} PE. Bulls in complete control of {tag}.",
    "{ticker} breakout confirmed above {level} with 3x average daily volume! #stocks",
    "FIIs net buyers today. Bull run in {tag} continues with target {target} 🐂",
    "Supertrend turned green on 1h chart for {tag}. Expect upside momentum towards {target}.",
    "{tag} bounce back from 200 EMA support at {level}. Target {target} set for expiry.",
    "निफ्टी और सेंसेक्स में नया रिकॉर्ड हाई बनने के संकेत। {tag} में खरीदारी का सुनहरा मौका!",
    "Option buyers making solid gains in {tag} {strike} Call. Trailing SL to {level} 👍",
    "{ticker} quarterly results beat estimates! Stock rallying towards {target} #trading",
    "Gap up opening expected for {tag}. Global cues strongly positive, SGX/GIFT Nifty bullish.",
    "PCR ratio jumped to 1.35. Strong put writing at {level} making {tag} invincible today.",
]

TEMPLATES_BEARISH = [
    "{tag} breaking down below crucial support {level}. Caution strictly advised! #sell 🔻",
    "Bearish divergence on {tag} hourly chart. Expect sharp correction towards {target}.",
    "{tag} heavy resistance at {target} holding strong. Time to book profits and hedge.",
    "Market looks visibly weak. {tag} ({ticker}) में मंदी का दबाव बढ़ रहा है 📉 #nifty",
    "Global cues negative, crude oil spike. {tag} may test lower support levels around {target}.",
    "Stop loss hit on {tag} long trade. Cutting losses, switching to short positions. #intraday",
    "FII selling pressure aggressive today. {tag} and {ticker} underperforming broader market.",
    "Bank Nifty showing structural weakness. Avoid fresh longs in {tag} below {level}.",
    "Heavy call writing observed at {strike} CE. Upside capped for {tag} this weekly expiry.",
    "{ticker} breakdown below 50 DMA with heavy volume. Target {target} on the downside.",
    "India VIX surged past 16! Market volatility high, bearish engulfing candle on {tag} ⚠️",
    "Death cross on daily chart for {tag}. Bear market pullback rally fizzling out at {level}.",
    "{tag} rejects {target} resistance for the third consecutive session. Short on every rise.",
    "बाजार में भारी गिरावट! {tag} में बिकवाली का माहौल, तुरंत प्रॉफिट बुक करें। 🔴",
    "Put buyers minting money as {tag} slips below {level}. Next support at {target}.",
    "{ticker} management guidance downgrade triggers sell-off in {tag} sector.",
    "Gap down opening seen across Asian markets. {tag} vulnerable below {level}.",
    "Overbought zone on daily RSI for {tag}. Healthy profit booking underway towards {level}.",
]

TEMPLATES_NEUTRAL = [
    "{tag} consolidating in tight range {level}-{target}. Wait for confirmed breakout.",
    "Sideways market session today. {tag} trading in narrow {pts} pt band. #nifty50",
    "Watching {tag} ({ticker}) for directional cue. Volume low, no clear trend yet.",
    "Pre-market analysis: {tag} expected to open flat near {level}. #sensex",
    "Options open interest data shows mixed signals for {tag} between {level} and {target}.",
    "{tag} पर आज कोई खास गति नहीं। Range-bound trade करें with strict SL.",
    "Max pain for {tag} this expiry sits at {level}. Expect expiry close nearby.",
    "Market in wait-and-watch mode ahead of RBI MPC policy meet. {tag} rangebound.",
    "{ticker} trading near fair value. Accumulate on dips near {level} for long term.",
    "No-trade zone for {tag} between {level} and {target}. Capital protection first!",
    "Straddle sellers dominating {tag} at {strike} strike. Premium decay day.",
]

USERNAMES = [
    "TradeMaster_IN", "NiftyTrader", "StockGuru_Mumbai", "BSEWatcher",
    "IntradayKing", "MarketPulse_IN", "DesiTrader", "NSE_Analyst",
    "BankNiftyPro", "SensexTracker", "ProfitSeeker_IN", "ChartWizard",
    "DhanYogTrader", "EquityEdge", "BullRunIndia", "TradeSmart_IN",
    "DalalStreetHero", "QuantAnalyst_IN", "OptionGeek_IN", "IndianTrader99",
    "AlphaHunter_IN", "MarketSniper_IN", "FinGuru_India", "CapitalCraft_IN",
    "StockSurfer_IN", "TradeTitan_IN", "DalalBull_IN", "ZenTrader_IN",
]

MENTIONS_POOL = [
    "NSEIndia", "BSEIndia", "Zerodha", "groww_in", "MoneyControl",
    "CNBCTV18Live", "ETNOWlive", "ZeeBusiness", "livemint", "BloombergQuint",
]


def generate_sample_tweets(
    count: int = 2000,
    existing_ids: Set[str] | None = None,
    max_age_hours: int = 24,
) -> List[Dict[str, Any]]:
    """Generate realistic, diverse sample tweets strictly within the last max_age_hours."""
    existing_ids = existing_ids or set()
    tweets: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for i in range(count):
        tweet_id = str(abs(hash(f"{uuid.uuid4().hex}_{i}_{time.time()}_{random.random()}")) % 10**18)
        while tweet_id in existing_ids:
            tweet_id = str(abs(hash(f"{uuid.uuid4().hex}_{i}_{random.random()}")) % 10**18)
        existing_ids.add(tweet_id)

        sentiment_roll = random.random()
        if sentiment_roll < 0.45:
            template = random.choice(TEMPLATES_BULLISH)
        elif sentiment_roll < 0.80:
            template = random.choice(TEMPLATES_BEARISH)
        else:
            template = random.choice(TEMPLATES_NEUTRAL)

        tag = random.choice(HASHTAGS)
        ticker = random.choice(TICKERS)
        level = random.choice([21800, 22200, 22500, 22800, 47500, 48200, 49000, 72500, 73800, 74500])
        target = level + random.choice([150, 250, 400, 600, -150, -250, -400])
        pts = random.randint(100, 750)
        rsi = random.randint(25, 82)
        strike = level + random.choice([-200, -100, 0, 100, 200])

        content = template.format(
            tag=tag,
            ticker=ticker,
            level=level,
            target=target,
            pts=pts,
            rsi=rsi,
            strike=strike,
        )

        extra_tags = random.sample(HASHTAGS, k=random.randint(0, 2))
        for t in extra_tags:
            if t not in content:
                content += f" {t}"

        mentions = random.sample(MENTIONS_POOL, k=random.randint(0, 2))
        for m in mentions:
            content += f" @{m}"

        # Strictly within the last max_age_hours (e.g. 24h)
        hours_ago = random.uniform(0.01, max_age_hours)
        ts = now - timedelta(hours=hours_ago)

        likes = max(0, int(random.lognormvariate(2.2, 1.4)))
        retweets = max(0, int(likes * random.uniform(0.05, 0.35)))
        replies = max(0, int(likes * random.uniform(0.02, 0.20)))

        all_tags = list(set([tag.lstrip("#")] + [t.lstrip("#") for t in extra_tags]))

        tweets.append({
            "tweet_id": tweet_id,
            "username": random.choice(USERNAMES),
            "timestamp": ts.isoformat(),
            "content": content,
            "likes": likes,
            "retweets": retweets,
            "replies": replies,
            "mentions": mentions,
            "hashtags": all_tags,
            "source_hashtag": tag,
            "collected_at": now.isoformat(),
        })

    return tweets
