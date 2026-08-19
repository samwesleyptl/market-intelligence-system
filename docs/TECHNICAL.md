# Technical Documentation

## Overview

This system collects Indian stock market discussions from Twitter/X, processes them into a normalized Parquet dataset, and converts textual content into quantitative trading signals suitable for algorithmic trading research.

## Architecture

```
┌─────────────┐    ┌──────────────┐    ┌─────────────┐    ┌──────────────┐
│  Collector  │───▶│  Processing  │───▶│  Analysis   │───▶│ Visualization│
│  (Selenium) │    │  (Clean/Dedup│    │  (TF-IDF +  │    │  (Sampling)  │
│             │    │   Parquet)   │    │   Signals)  │    │              │
└─────────────┘    └──────────────┘    └─────────────┘    └──────────────┘
       │                  │                    │
       ▼                  ▼                    ▼
  data/raw/         data/processed/      data/output/
```

## 1. Data Collection Strategy

### Why Nitter?

Twitter/X requires paid API access for programmatic data retrieval. Nitter is an open-source alternative frontend that exposes tweet data via standard HTML pages, scrapeable with Selenium without authentication or API keys.

### Anti-Bot Measures

| Technique | Implementation |
|-----------|----------------|
| Rate limiting | Token-bucket limiter (12 RPM default) with jittered delays (2–8s) |
| User-agent rotation | Random selection from 4 realistic browser UAs |
| WebDriver masking | CDP script hides `navigator.webdriver` property |
| Session rotation | Fresh browser session after failures |
| Exponential backoff | 5 retries with 2^n + jitter delay |
| Instance rotation | Cycle through multiple Nitter mirrors |

### Data Structures

- **TweetBuffer**: Fixed-capacity deque (O(1) append/evict) for streaming ingestion
- **BloomFilterDedup**: Probabilistic dedup (~0.1% FP rate) for high-throughput collection without unbounded memory growth
- **RateLimiter**: Token-bucket for request pacing

### Concurrent Processing

Hashtag queries are scraped concurrently using a `ThreadPoolExecutor(max_workers=workers)`. To ensure thread safety with Selenium WebDriver, each worker thread dynamically instantiates its own isolated `BrowserManager` session with its own headless Chrome process. Results are aggregated atomically into the shared thread-safe `TweetBuffer` and `BloomFilterDedup`.

## 2. Data Processing

### Unicode Handling

Indian market tweets frequently mix English and Hindi (Devanagari script). Processing uses:

- `unicodedata.normalize("NFKC")` for canonical Unicode form
- `regex` library with `\u0900-\u097F` range detection for Hindi content flagging
- UTF-8 throughout the pipeline (Parquet, JSON, logs)

### Deduplication

Two-layer dedup strategy:

1. **Collection-time**: Bloom filter + in-memory set on tweet_id
2. **Processing-time**: Exact dedup on `tweet_id` then `content_hash` (SHA-256 of username+content)

This catches both exact retweets and cross-user duplicate content.

### Storage Schema (Parquet)

| Column | Type | Description |
|--------|------|-------------|
| tweet_id | string | Unique tweet identifier |
| username | string | Author handle |
| timestamp | string | ISO 8601 UTC |
| content | string | Raw tweet text |
| content_clean | string | Normalized text for NLP |
| likes/retweets/replies | int64 | Engagement metrics |
| mentions/hashtags | list[string] | Extracted entities |
| engagement_score | float64 | Weighted: likes + 2×RT + 1.5×replies |
| content_hash | string | SHA-256 dedup key |
| has_hindi | bool | Devanagari script detected |

Snappy compression provides ~3-5x size reduction vs raw JSON.

## 3. Analysis Pipeline

### Text-to-Signal Conversion

**TF-IDF Vectorization** (scikit-learn):
- 5000 max features, bigrams, sublinear TF scaling
- Sparse CSR matrix storage: O(nnz) memory vs O(n×m) dense

**Lexicon Sentiment** (custom):
- English + Hindi keyword lists for bullish/bearish classification
- Net sentiment: (bull - bear) / total matches, range [-1, 1]

**Composite Signal**:
```
weighted_signal = net_sentiment × (0.6 + 0.4 × engagement_norm) × (0.5 + 0.5 × tfidf_norm)
```

Engagement weighting ensures high-reach tweets influence the signal more, reflecting market impact.

### Signal Aggregation

Time-bucketed aggregation (default: 1-hour windows):
- Engagement-weighted mean signal
- Bootstrap confidence intervals (1000 resamples, 95% CI)
- Bullish ratio (% tweets with positive sentiment)

Composite market signal combines all tweets into a single directional indicator with statistical significance testing via CI overlap with zero.

### Memory-Efficient Visualization

For datasets exceeding 5000 points:

| Strategy | Use Case | Complexity |
|----------|----------|------------|
| Systematic | General downsampling | O(k) where k = max_points |
| Random | Distribution plots | O(k) |
| LTTB | Time series fidelity | O(n) single pass |

Matplotlib `Agg` backend avoids GUI overhead. Figures are saved and closed immediately to release memory.

## 4. Performance Characteristics

### Time Complexity

| Operation | Complexity | Notes |
|-----------|-----------|-------|
| Tweet ingestion | O(1) amortized | Bloom filter + deque |
| Deduplication | O(n) | Set lookups |
| TF-IDF fit | O(n × avg_len) | Sparse matrix construction |
| Signal aggregation | O(n) | Single pass + bootstrap |
| Plot sampling | O(n) or O(k) | LTTB vs systematic |

### Space Complexity

| Component | Space | 2000 tweets | 20,000 tweets |
|-----------|-------|-------------|---------------|
| TweetBuffer | O(capacity) | ~2 MB | ~20 MB |
| Bloom filter | O(m bits) | ~60 KB | ~600 KB |
| TF-IDF matrix | O(nnz) | ~5 MB | ~50 MB |
| Parquet on disk | O(n) | ~1 MB | ~10 MB |

### 10x Scale Recommendations

1. Partition Parquet by date/hashtag for parallel reads
2. Use `merge_partitions()` for batch aggregation
3. Increase Bloom filter capacity proportionally
4. Switch TF-IDF to incremental/hashed vectorizer (sklearn HashingVectorizer)
5. Deploy multiple collector workers with separate browser sessions
6. Consider DuckDB for SQL analytics on Parquet without full DataFrame load

## 5. Indian Market Context

### Target Hashtags

- `#nifty50`: NSE Nifty 50 index — broad market sentiment
- `#sensex`: BSE Sensex — alternative benchmark
- `#banknifty`: Banking sector index — sector-specific signal
- `#intraday`: Day trading community — short-term sentiment

### Keyword Lexicon

Includes Hindi terms (तेजी/bullish momentum, मंदी/bearish trend, खरीद/buy, बिक्री/sell) reflecting the bilingual nature of Indian financial Twitter.

### Market Hours Consideration

The 24-hour collection window captures pre-market analysis (IST 7–9 AM), live trading hours (9:15 AM–3:30 PM), and post-market commentary. Time-bucketed aggregation aligns signals with trading sessions when configured with `--freq 30min`.

## 6. Error Handling

- All scraper operations wrapped in retry-with-backoff
- Graceful degradation: live scrape → sample fallback
- Invalid tweets filtered during cleaning (empty, too short)
- Logging with rotation (10 MB × 5 files) at INFO level
- Non-zero exit codes when collection target not met (strict mode)

## 7. Dependencies Rationale

| Package | Purpose |
|---------|---------|
| selenium + webdriver-manager | Browser automation, auto driver install |
| pyarrow | Columnar Parquet I/O |
| scikit-learn | TF-IDF vectorization |
| scipy | Bootstrap statistics |
| regex | Unicode-aware text processing |
| matplotlib | Memory-efficient static plots |

No paid services or API keys required.
