"""Tests for text-to-signal conversion."""

import pandas as pd

from src.analysis.text_to_signal import TextToSignalConverter
from src.analysis.signal_aggregator import SignalAggregator


CONFIG = {
    "analysis": {
        "tfidf": {"max_features": 100, "ngram_range": [1, 2], "min_df": 1, "max_df": 1.0},
        "signal": {
            "bullish_keywords": ["bullish", "buy", "green"],
            "bearish_keywords": ["bearish", "sell", "red"],
            "confidence_level": 0.95,
        },
    }
}


def test_signal_computation():
    df = pd.DataFrame({
        "content": ["Nifty bullish breakout buy!", "Market bearish sell red"],
        "content_clean": ["Nifty bullish breakout buy!", "Market bearish sell red"],
        "engagement_score": [100.0, 50.0],
        "timestamp": ["2024-01-01T10:00:00+00:00", "2024-01-01T11:00:00+00:00"],
        "hashtags": [["nifty50"], ["sensex"]],
    })

    converter = TextToSignalConverter(CONFIG)
    result = converter.compute_signals(df)

    assert "weighted_signal" in result.columns
    assert result.loc[0, "net_sentiment"] > 0
    assert result.loc[1, "net_sentiment"] < 0


def test_composite_signal():
    df = pd.DataFrame({
        "weighted_signal": [0.5, 0.3, -0.2, 0.1],
        "net_sentiment": [0.5, 0.3, -0.2, 0.1],
        "engagement_score": [100, 80, 60, 40],
    })
    agg = SignalAggregator(CONFIG)
    composite = agg.composite_market_signal(df)
    assert "composite_signal" in composite
    assert "ci_lower" in composite
    assert composite["sample_size"] == 4


def test_empty_dataframe_analysis():
    empty_df = pd.DataFrame()
    converter = TextToSignalConverter(CONFIG)
    signals = converter.compute_signals(empty_df)
    assert signals.empty

    agg = SignalAggregator(CONFIG)
    composite = agg.composite_market_signal(empty_df)
    assert composite["sample_size"] == 0
    assert composite["direction"] == "NEUTRAL"
