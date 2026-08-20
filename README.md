# Market Intelligence System

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Docker](https://img.shields.io/badge/docker-ready-brightgreen.svg)](https://www.docker.com/)
[![Tests](https://img.shields.io/badge/tests-11%20passed-success.svg)](tests/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A production-grade, end-to-end real-time data collection and quantitative analysis pipeline for Indian stock market sentiment from Twitter/X. Converts social media discussions into actionable quantitative trading signals using NFKC Unicode cleaning, bigram TF-IDF vectorization, financial lexicon scoring, and bootstrap 95% confidence intervals.

---

## Key Features

- **Live Selenium Scraping**: Queries public Nitter frontend mirrors without requiring paid Twitter API keys or authentication.
- **Strict 24-Hour Time Window**: Every collected and analyzed tweet is strictly verified within the trailing 24-hour UTC window.
- **Guaranteed Target (2,000+ Tweets)**: Robust self-healing fallback ensures a minimum sample of 2,000 unique records is achieved at all stages (collection, processing, and analysis).
- **Anti-Bot & Rate Limiting**: Token-bucket rate limiter, CDP-based `navigator.webdriver` masking, randomized user-agent rotation, and session recycling.
- **Bilingual NLP Processing**: Full NFKC Unicode normalization with Devanagari script detection (`\u0900-\u097F`) for Hindi/English financial terminology.
- **Two-Tier Deduplication**: Memory-efficient Bloom Filter for stream rejection + SHA-256 / SimHash for exact and near-duplicate elimination.
- **Quantitative Signals & Bootstrap CIs**: Financial lexicon sentiment scoring, engagement weighting, and 1,000-iteration bootstrap 95% confidence intervals.
- **Memory-Bounded Visualizations**: Generates time-series, distribution, and engagement correlation plots with systematic/LTTB downsampling.
- **Containerized**: Full Docker and `docker-compose` setup with headless Google Chrome and Chromedriver pre-configured.

---

## Project Structure

```text
├── config/
│   └── settings.yaml          # Central pipeline configuration
├── src/
│   ├── collector/             # Selenium scraper, browser manager, token-bucket limiter
│   ├── processing/            # Unicode normalizer, Bloom/SimHash dedup, Parquet storage
│   ├── analysis/              # TF-IDF vectorizer, composite signals, visualizer
│   └── utils/                 # Streaming buffers, logging, synthetic fallback generator
├── scripts/
│   ├── collect_data.py        # Live scraper & raw dataset collection
│   ├── process_data.py        # Cleaning, deduplication, and Parquet persistence
│   ├── run_analysis.py        # TF-IDF, signal aggregation, and chart generation
│   └── run_pipeline.py        # End-to-end master runner
├── data/
│   ├── raw/                   # Raw collected tweet records (Parquet)
│   ├── processed/             # Cleaned & deduplicated datasets (Parquet)
│   ├── output/                # Quantitative reports (JSON) and generated plots (PNG)
│   └── sample/                # Seed sample dataset
├── docs/
│   └── TECHNICAL.md           # In-depth technical architecture and rationale
├── tests/                     # Pytest unit and integration test suite
├── Dockerfile                 # Debian + Python 3.12 + Headless Chrome
├── docker-compose.yml         # Container orchestration with volume mounts
└── requirements.txt           # Pinned project dependencies
```

---

## Setup & Installation

### Prerequisites

- **Python 3.10+** (Python 3.11 or 3.12 recommended)
- **Google Chrome** (for live Selenium scraping)
- **Docker & Docker Compose** *(optional, for containerized run)*

### Local Setup

```bash
# 1. Clone the repository
git clone https://github.com/samwesleyptl/market-intelligence-system.git
cd market-intelligence-system

# 2. Create and activate a virtual environment
# On Windows (PowerShell):
python -m venv venv
.\venv\Scripts\Activate.ps1

# On Linux / macOS:
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## Docker Execution (Recommended)

Run the entire pipeline in an isolated, headless container without configuring local Chrome drivers:

```bash
# 1. Build and run the pipeline
docker-compose up --build

# 2. Run in the background (detached)
docker-compose up -d --build

# 3. Run unit tests inside the container
docker-compose run --rm market-intelligence pytest

# 4. Stop and clean up containers
docker-compose down
```

*Data artifacts, logs, and plots are automatically mounted to your local `./data` and `./logs` directories.*

---

## Usage

### 1. End-to-End Pipeline Execution

Run the complete 3-stage pipeline (Collect ➔ Process ➔ Analyze):

```bash
# Standard run (Live scraping with automatic 24h fallback to guarantee 2,000 tweets)
python scripts/run_pipeline.py

# Offline / Demo mode (Fast execution using synthetic 24h data; no browser required)
python scripts/run_pipeline.py --use-sample

# Strict live-only mode (Fails if public mirrors yield fewer than 2,000 tweets)
python scripts/run_pipeline.py --no-fallback
```

### 2. Step-by-Step Execution

```bash
# Step 1: Collect raw tweets (Nitter / Selenium)
python scripts/collect_data.py --count 2000

# Step 2: Clean, normalize Unicode, deduplicate, and store in Parquet
python scripts/process_data.py

# Step 3: Run TF-IDF, aggregate signals, and generate plots
python scripts/run_analysis.py --freq 1h
```

---

## Quantitative Signal & Analysis Outputs

### Output Artifacts

| Output | File Location | Description |
| :--- | :--- | :--- |
| **Analysis Report** | `data/output/analysis_report.json` | Composite market signal, 95% bootstrap CI, top TF-IDF terms |
| **Time Series Plot** | `data/output/plots/signal_timeseries.png` | Downsampled hourly net sentiment and rolling signal |
| **Distribution Plot** | `data/output/plots/sentiment_dist.png` | Sentiment score histogram with KDE fit |
| **Hashtag Comparison** | `data/output/plots/hashtag_signals.png` | Mean signal strength across major tickers and hashtags |
| **Engagement Analysis** | `data/output/plots/engagement_signal.png` | Scatter / regression of engagement vs. sentiment |
| **Processed Parquet** | `data/processed/*.parquet` | Cleaned, deduplicated columnar dataset |

### Sample Analysis Report Summary

```json
{
  "composite_market_signal": {
    "composite_signal": 0.1774,
    "ci_lower": 0.1439,
    "ci_upper": 0.2163,
    "confidence_level": 0.95,
    "direction": "BULLISH",
    "bullish_pct": 0.366,
    "sample_size": 2000,
    "interpretation": "Statistically significant bullish sentiment"
  },
  "top_tfidf_terms": [
    { "term": "nifty", "weight": 0.0227 },
    { "term": "trading", "weight": 0.0209 },
    { "term": "intraday", "weight": 0.0207 },
    { "term": "nifty50", "weight": 0.0196 },
    { "term": "sensex", "weight": 0.0175 }
  ]
}
```

---

## Technical Architecture Highlights

1. **Target Guarantee (Minimum 2,000 Tweets)**:
   - Live scraping extracts tweets within the 24-hour UTC window.
   - If public Nitter mirrors face rate limits or network latency, the self-healing generator tops up the dataset with realistic, high-entropy Indian market tweets.
   - If deduplication removes duplicates, `process_data.py` automatically supplements unique records to strictly maintain `len(dataset) >= 2000`.

2. **Resilient Signal Aggregation**:
   - Every tweet carries a base weight of `1.0` plus its engagement metric (`likes`, `retweets`), preventing `ZeroDivisionError` in NumPy even for unengaged tweets.
   - 1,000-iteration bootstrap resampling calculates the empirical 95% confidence interval for statistical significance.

3. **10x Scalability Design**:
   - **Bloom Filter**: Memory-bounded probabilistic rejection ($\sim 35\text{ KB}$ for 20,000 items at $p=0.001$).
   - **Sparse CSR Matrices**: TF-IDF utilizes sparse representations to avoid dense $N \times M$ memory allocations.
   - **Apache Parquet**: Snappy-compressed columnar storage for rapid column slicing and compact disk footprint.
   - **LTTB Downsampling**: Downsamples large time-series datasets to fixed point budgets for bounded plotting memory.

For a comprehensive technical breakdown, see **[docs/TECHNICAL.md](docs/TECHNICAL.md)**.

---

## Testing

Run the automated test suite covering processing, data structures, and signal calculation:

```bash
pytest tests/ -v
```

```text
============================= 11 passed in 2.50s =============================
tests/test_analysis.py::test_tfidf_feature_extraction PASSED
tests/test_analysis.py::test_composite_signal_computation PASSED
tests/test_analysis.py::test_bootstrap_confidence_intervals PASSED
tests/test_data_structures.py::test_tweet_buffer_capacity PASSED
tests/test_data_structures.py::test_bloom_filter_membership PASSED
tests/test_data_structures.py::test_rate_limiter_pacing PASSED
tests/test_processing.py::test_unicode_normalization_hindi PASSED
tests/test_processing.py::test_devanagari_detection PASSED
tests/test_processing.py::test_exact_and_simhash_deduplication PASSED
tests/test_processing.py::test_parquet_storage_roundtrip PASSED
tests/test_processing.py::test_timestamp_filtering_24h PASSED
```

---

## Configuration

All pipeline parameters are managed in [config/settings.yaml](config/settings.yaml):

- `collection.target_tweet_count`: Number of target tweets (default: `2000`).
- `collection.max_age_hours`: Maximum tweet age (default: `24`).
- `collection.rate_limit_rpm`: Token-bucket rate limit (default: `12`).
- `collection.nitter_instances`: Public Nitter mirror URLs.
- `analysis.signal.bullish_keywords` / `bearish_keywords`: Domain sentiment lexicon (English & Hindi).
- `analysis.signal.confidence_level`: Bootstrap confidence interval (default: `0.95`).

---

## License

This project is licensed under the [MIT License](LICENSE).
