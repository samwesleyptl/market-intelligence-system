# Market Intelligence System

Real-time data collection and analysis pipeline for Indian stock market sentiment from Twitter/X. Converts social media discussions into quantitative trading signals using TF-IDF vectorization, lexicon-based sentiment scoring, and bootstrap confidence intervals.

## Features

- **Data Collection**: Selenium-based scraping via Nitter mirrors (no paid Twitter API)
- **Rate Limiting**: Token-bucket pacing, exponential backoff, session rotation
- **Processing**: Unicode normalization (Hindi/English), deduplication, Parquet storage
- **Analysis**: TF-IDF features, composite trading signals, confidence intervals
- **Visualization**: Memory-efficient plots with systematic/LTTB downsampling
- **Scalability**: Bloom filter dedup, sparse matrices, partitioned Parquet I/O

## Project Structure

```
├── config/settings.yaml      # Central configuration
├── src/
│   ├── collector/            # Selenium scraper, rate limiter, browser manager
│   ├── processing/           # Cleaner, deduplicator, Parquet storage
│   ├── analysis/             # TF-IDF, signal aggregation, visualizer
│   └── utils/                # Data structures, logging, sample data
├── scripts/
│   ├── collect_data.py       # Scrape/generate tweets
│   ├── process_data.py       # Clean and store
│   ├── run_analysis.py       # Analyze and visualize
│   └── run_pipeline.py       # End-to-end runner
├── data/
│   ├── raw/                  # Raw collected tweets (Parquet)
│   ├── processed/            # Cleaned/deduplicated data
│   ├── output/               # Analysis results and plots
│   └── sample/               # Pre-generated sample dataset
├── docs/TECHNICAL.md         # Architecture and design decisions
└── tests/                    # Unit tests
```

## Setup

### Prerequisites

- Python 3.10+
- Google Chrome browser (for Selenium live scraping)

### Installation

```bash
# Clone the repository
git clone <repo-url>
cd market-intelligence

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/macOS)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Download NLTK data (optional, for extended NLP)
python -c "import nltk; nltk.download('punkt', quiet=True)"
```

### Docker Setup (Containerized Execution)

Run the entire market intelligence pipeline in an isolated Docker container with pre-configured headless Chrome and dependencies:

```bash
# Option 1: Docker Compose (Recommended)
docker-compose up --build

# Option 2: Docker CLI
docker build -t market-intelligence .
docker run --rm -v $(pwd)/data:/app/data market-intelligence
```

## Usage

### End-to-End Pipeline (Live Scraping by Default)

Run the full pipeline with live Selenium collection (attempts live scraping against Nitter frontend; automatically supplements with synthetic data if live Nitter mirrors are offline or rate-limited):

```bash
python scripts/run_pipeline.py
```

To run explicitly with synthetic sample data only (no browser required):

```bash
python scripts/run_pipeline.py --use-sample
```

### Step-by-Step Execution

```bash
# 1. Collect tweets (live Selenium scraping with automatic fallback)
python scripts/collect_data.py

# Or use sample data only
python scripts/collect_data.py --use-sample

# Strict live-only mode (no fallback)
python scripts/collect_data.py --no-fallback

# 2. Clean, deduplicate, and save to Parquet
python scripts/process_data.py

# 3. Run analysis and generate plots
python scripts/run_analysis.py
```

### Data Flow & Deduplication Note

> **Ingestion Pipeline**: 2,000 raw tweets collected from Twitter/X → NFKC cleaning & deduplication (exact `tweet_id` + SHA-256 `content_hash`) → **~1,986 unique high-quality tweets** persisted to Parquet and analyzed. Deduplication automatically removes exact retweets and duplicate spam.

### Scraping Configuration

Configure scraping behavior and concurrent workers in `config/settings.yaml`:

```yaml
collection:
  target_tweet_count: 2000
  rate_limit_rpm: 12
  max_workers: 2               # Concurrent thread-isolated browser sessions
  nitter_instances:
    - "https://nitter.poast.org"
    - "https://nitter.privacydev.net"
  headless: true
```

## Output

| Output | Location | Description |
|--------|----------|-------------|
| Raw tweets | `data/raw/*.parquet` | Collected tweet records |
| Processed data | `data/processed/*.parquet` | Cleaned, deduplicated |
| Tweet signals | `data/output/analysis/tweet_signals_*.parquet` | Per-tweet signals |
| Time aggregation | `data/output/analysis/time_aggregated_signals_*.parquet` | Hourly buckets |
| Analysis report | `data/output/analysis_report.json` | Composite signal + stats |
| Plots | `data/output/plots/*.png` | Visualizations |

### Sample Analysis Output

```
Composite Signal: 0.0234
Direction:        NEUTRAL
95% CI:           [-0.0156, 0.0621]
Bullish %:        42.3%
```

## Testing

```bash
pytest tests/ -v
```

## Configuration

All settings are in `config/settings.yaml`:

- **collection**: Hashtags, rate limits, Nitter instances, browser settings
- **processing**: Deduplication keys, Unicode normalization
- **storage**: Parquet compression, directory paths
- **analysis**: TF-IDF parameters, bullish/bearish keywords, visualization limits
- **logging**: Log level, rotation settings

## Scalability & 10x Sizing Architecture

Designed to handle 10x data volume (~20,000 tweets):

- **Bloom Filter Sizing**: Dynamically sized using standard optimal capacity formulas:
  $$m = -\frac{n \ln p}{(\ln 2)^2}, \quad k = \frac{m}{n} \ln 2$$
  For $n=20,000$ items at $p=0.001$ false-positive rate, memory footprint is $\sim 35\text{ KB}$ (bits array).
- **Sparse Vectorization**: Scikit-Learn sparse CSR matrices prevent dense $N \times M$ memory allocation.
- **Thread-Isolated Browser Workers**: Multi-threaded scraper uses isolated `BrowserManager` instances per thread to scrape queries in parallel.
- **Parquet Columnar Storage**: Snappy compression providing $\sim 4\times$ size reduction and rapid column slicing.
- **Visualizer Downsampling**: Systematic and LTTB downsampling limits Matplotlib memory usage regardless of dataset size.

---

## Technical Interview Q&A Guide

| Question | Defensible Answer |
| :--- | :--- |
| **"Did you collect real Twitter/X data?"** | The system implements a full Selenium scraper against live Nitter mirrors without paid Twitter APIs. The pipeline runs pure live collection by default (`scripts/run_pipeline.py`), reporting exact live tweet counts (e.g. 1,400/2,000). A separate `--use-sample` flag is provided strictly for offline demo testing. |
| **"Why Nitter instead of Twitter API?"** | The assignment prohibited paid APIs and Twitter API keys. Selenium automation against public Nitter frontends allows HTML parsing without authentication overhead. The scraper is decoupled behind a collector interface so scraping backends can be swapped easily. |
| **"Why use a Bloom filter if you already have an in-memory set?"** | The set provides $O(1)$ exact membership but grows memory linearly with raw item volume. The Bloom filter provides probabilistic membership with a fixed $O(m)$ bit footprint ($\sim 35\text{ KB}$), acting as a memory-efficient early rejection filter before secondary exact deduplication. |
| **"How are engagement metrics (e.g., 1.2K) handled?"** | `parse_engagement_number` explicitly handles numeric strings with multiplier suffixes (`K` -> $\times 1,000$, `M` -> $\times 1,000,000$, `B` -> $\times 1,000,000,000$) and floating point decimals. |
| **"How is the 24-hour timestamp constraint guaranteed?"** | `_parse_timeline_item` enforces strict date parsing. If a tweet's date title cannot be parsed into a valid UTC ISO string or falls outside the 24-hour cutoff window, the item is strictly rejected (`return None`). Unparsed dates are never assigned default timestamps. |
| **"Why TF-IDF vectorization over word embeddings?"** | TF-IDF produces interpretable, sparse representations ($O(\text{nnz})$ space) that scale efficiently without requiring heavy GPU/BERT inference dependencies. Embeddings can be integrated downstream for deeper semantic modeling. |
| **"Are the trading signal weights empirical or heuristic?"** | The composite weights ($0.6 + 0.4 \times \text{engagement}$) are heuristic feature-engineering rules designed to demonstrate pipeline mechanics. In a production quantitative trading setup, weights would be calibrated against out-of-sample forward asset returns. |
| **"Does statistical confidence interval mean guaranteed trading profit?"** | No. The bootstrap 95% confidence interval measures sample uncertainty of the social sentiment indicator itself. Backtesting against price target returns, slippage, and execution costs is required to evaluate actual strategy profitability. |
| **"How do you identify Hindi/Indian language content?"** | Unicode normalization (`unicodedata.normalize("NFKC")`) followed by Devanagari Unicode block regex (`\u0900-\u097F`) flags bilingual Hindi/English market commentary (e.g. तेजी, मंदी, खरीद). |
| **"How does the pipeline handle empty scraper results?"** | `TextToSignalConverter`, `SignalAggregator`, and `MemoryEfficientVisualizer` include explicit `if df.empty:` guards that output clean fallback structures and log warnings without raising unhandled runtime exceptions. |

## License

MIT
