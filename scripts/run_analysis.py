#!/usr/bin/env python3
"""Run TF-IDF analysis, signal aggregation, and generate visualizations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from src.analysis.signal_aggregator import SignalAggregator
from src.analysis.text_to_signal import TextToSignalConverter
from src.analysis.visualizer import MemoryEfficientVisualizer
from src.processing.storage import ParquetStorage
from src.utils.logging_config import setup_logging, get_logger


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze tweet data and generate signals")
    parser.add_argument("--config", default="config/settings.yaml")
    parser.add_argument(
        "--input",
        default=None,
        help="Input processed Parquet file",
    )
    parser.add_argument(
        "--freq",
        default="1h",
        help="Time aggregation frequency (e.g. 30min, 1h, 2h)",
    )
    args = parser.parse_args()

    with open(args.config, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    log_cfg = config.get("logging", {})
    setup_logging(level=log_cfg.get("level", "INFO"), log_dir=log_cfg.get("log_dir", "logs"))
    logger = get_logger("analysis")

    storage = ParquetStorage(config)

    if args.input:
        df = storage.load(args.input)
    else:
        try:
            df = storage.load_latest_processed()
        except FileNotFoundError as exc:
            logger.error("%s. Run process_data.py first.", exc)
            return 1

    logger.info("Analyzing %d tweets", len(df))

    converter = TextToSignalConverter(config)
    signals_df = converter.compute_signals(df)

    aggregator = SignalAggregator(config)
    time_agg = aggregator.aggregate_by_time(signals_df, freq=args.freq)
    hashtag_agg = aggregator.aggregate_by_hashtag(signals_df)
    composite = aggregator.composite_market_signal(signals_df)

    top_terms = converter.get_top_terms(n=25)

    # Persist results
    storage.save_output(signals_df, "tweet_signals")
    storage.save_output(time_agg, "time_aggregated_signals")
    storage.save_output(hashtag_agg, "hashtag_signals")

    results_dir = Path("data/output")
    results_dir.mkdir(parents=True, exist_ok=True)

    analysis_report = {
        "composite_market_signal": composite,
        "top_tfidf_terms": [{"term": t, "weight": w} for t, w in top_terms],
        "summary_stats": {
            "total_tweets": len(signals_df),
            "mean_sentiment": float(signals_df["net_sentiment"].mean()),
            "mean_signal": float(signals_df["weighted_signal"].mean()),
            "bullish_pct": float((signals_df["net_sentiment"] > 0).mean()),
            "hindi_content_pct": float(signals_df["has_hindi"].mean())
            if "has_hindi" in signals_df.columns
            else 0.0,
        },
    }

    report_path = results_dir / "analysis_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(analysis_report, f, indent=2, default=str)
    logger.info("Analysis report: %s", report_path)

    # Visualizations
    visualizer = MemoryEfficientVisualizer(config)
    plot_paths = visualizer.generate_all(signals_df, time_agg, hashtag_agg)
    logger.info("Generated %d plots", len(plot_paths))

    print("\n" + "=" * 60)
    print("MARKET INTELLIGENCE ANALYSIS RESULTS")
    print("=" * 60)
    print(f"Composite Signal: {composite['composite_signal']:.4f}")
    print(f"Direction:        {composite['direction']}")
    print(f"95% CI:           [{composite['ci_lower']:.4f}, {composite['ci_upper']:.4f}]")
    print(f"Bullish %:        {composite['bullish_pct']:.1%}")
    print(f"Sample Size:      {composite['sample_size']}")
    print(f"\nInterpretation:   {composite['interpretation']}")
    print("\nTop TF-IDF Terms:")
    for term, weight in top_terms[:10]:
        print(f"  {term:20s} {weight:.4f}")
    print("\nPlots saved to:", config["storage"]["output_dir"], "/plots/")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
