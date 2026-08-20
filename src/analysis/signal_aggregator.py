"""Composite trading signal aggregation with confidence intervals."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import stats

from src.utils.logging_config import get_logger

logger = get_logger("signal_aggregator")


class SignalAggregator:
    """
    Aggregates per-tweet signals into time-bucketed composite trading signals.

    Uses engagement-weighted mean with bootstrap confidence intervals.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        signal_cfg = config.get("analysis", {}).get("signal", {})
        self.confidence_level = signal_cfg.get("confidence_level", 0.95)

    def aggregate_by_time(
        self,
        df: pd.DataFrame,
        freq: str = "1H",
        signal_col: str = "weighted_signal",
    ) -> pd.DataFrame:
        """
        Bucket signals by time interval and compute aggregate metrics.

        Returns DataFrame with: timestamp, mean_signal, weighted_mean,
        ci_lower, ci_upper, tweet_count, total_engagement
        """
        work = df.copy()
        work["ts"] = pd.to_datetime(work["timestamp"], utc=True, errors="coerce")
        work = work.dropna(subset=["ts"])
        work = work.set_index("ts").sort_index()

        buckets = []
        freq_norm = freq.replace("H", "h").replace("M", "min")
        for period, group in work.groupby(pd.Grouper(freq=freq_norm)):
            if group.empty:
                continue

            signals = group[signal_col].values.astype(float)
            raw_weights = group["engagement_score"].fillna(0).values.astype(float)
            # Add base weight of 1.0 so zero-engagement tweets have non-zero weight
            weights = np.maximum(raw_weights, 0.0) + 1.0

            mean_sig = float(np.mean(signals))
            if np.sum(weights) > 0:
                weighted_mean = float(np.average(signals, weights=weights))
            else:
                weighted_mean = mean_sig

            ci_lower, ci_upper = self._bootstrap_ci(signals, weights)

            buckets.append({
                "timestamp": period,
                "mean_signal": mean_sig,
                "weighted_mean_signal": weighted_mean,
                "ci_lower": ci_lower,
                "ci_upper": ci_upper,
                "tweet_count": len(group),
                "total_engagement": float(group["engagement_score"].sum()),
                "bullish_ratio": float(
                    (group["net_sentiment"] > 0).mean()
                ),
            })

        agg = pd.DataFrame(buckets)
        logger.info("Aggregated %d time buckets", len(agg))
        return agg

    def aggregate_by_hashtag(
        self, df: pd.DataFrame, signal_col: str = "weighted_signal"
    ) -> pd.DataFrame:
        """Per-hashtag signal summary for sector/theme analysis."""
        rows: List[Dict[str, Any]] = []

        for _, row in df.iterrows():
            tags = row.get("hashtags", [])
            if hasattr(tags, "tolist"):
                tags = tags.tolist()
            if not isinstance(tags, (list, tuple)):
                tags = [tags] if pd.notna(tags) and tags != "" else []
            if not tags:
                tags = ["untagged"]
            for tag in tags:
                rows.append({
                    "hashtag": tag,
                    "signal": row[signal_col],
                    "sentiment": row.get("net_sentiment", 0),
                    "engagement": row.get("engagement_score", 0),
                })

        if not rows:
            return pd.DataFrame()

        tag_df = pd.DataFrame(rows)
        agg = tag_df.groupby("hashtag").agg(
            mean_signal=("signal", "mean"),
            mean_sentiment=("sentiment", "mean"),
            tweet_count=("signal", "count"),
            total_engagement=("engagement", "sum"),
        ).reset_index()

        agg["signal_strength"] = agg["mean_signal"].abs() * np.log1p(
            agg["tweet_count"]
        )
        return agg.sort_values("signal_strength", ascending=False)

    def composite_market_signal(
        self, df: pd.DataFrame, signal_col: str = "weighted_signal"
    ) -> Dict[str, Any]:
        """
        Single composite market-wide signal with confidence interval.

        Suitable for algorithmic trading decision input.
        """
        if df.empty:
            logger.warning("Empty DataFrame passed to composite_market_signal")
            return {
                "composite_signal": 0.0,
                "ci_lower": 0.0,
                "ci_upper": 0.0,
                "confidence_level": self.confidence_level,
                "direction": "NEUTRAL",
                "bullish_pct": 0.0,
                "sample_size": 0,
                "interpretation": "No tweet data available for signal computation",
            }

        signals = df[signal_col].values.astype(float)
        raw_weights = df["engagement_score"].fillna(0).values.astype(float)
        weights = np.maximum(raw_weights, 0.0) + 1.0

        if np.sum(weights) > 0:
            composite = float(np.average(signals, weights=weights))
        else:
            composite = float(np.mean(signals))

        ci_lower, ci_upper = self._bootstrap_ci(signals, weights)
        bullish_pct = float((df["net_sentiment"] > 0).mean())

        direction = "BULLISH" if composite > 0.05 else (
            "BEARISH" if composite < -0.05 else "NEUTRAL"
        )

        result = {
            "composite_signal": composite,
            "ci_lower": ci_lower,
            "ci_upper": ci_upper,
            "confidence_level": self.confidence_level,
            "direction": direction,
            "bullish_pct": bullish_pct,
            "sample_size": len(df),
            "interpretation": self._interpret(composite, ci_lower, ci_upper),
        }
        logger.info(
            "Composite signal: %.4f [%+.4f, %+.4f] -> %s",
            composite,
            ci_lower,
            ci_upper,
            direction,
        )
        return result

    def _bootstrap_ci(
        self,
        signals: np.ndarray,
        weights: Optional[np.ndarray] = None,
        n_bootstrap: int = 1000,
    ) -> tuple[float, float]:
        """Bootstrap confidence interval for weighted mean signal."""
        if len(signals) < 2:
            return float(signals[0]) if len(signals) == 1 else 0.0, 0.0

        rng = np.random.default_rng(42)
        boot_means = []
        n = len(signals)

        for _ in range(n_bootstrap):
            idx = rng.integers(0, n, size=n)
            sample = signals[idx]
            if weights is not None:
                w = weights[idx]
                w_sum = np.sum(w)
                if w_sum > 0:
                    boot_means.append(float(np.average(sample, weights=w)))
                else:
                    boot_means.append(float(np.mean(sample)))
            else:
                boot_means.append(float(np.mean(sample)))

        alpha = 1 - self.confidence_level
        lower = float(np.percentile(boot_means, 100 * alpha / 2))
        upper = float(np.percentile(boot_means, 100 * (1 - alpha / 2)))
        return lower, upper

    @staticmethod
    def _interpret(signal: float, ci_lower: float, ci_upper: float) -> str:
        if ci_lower > 0:
            return "Statistically significant bullish sentiment"
        if ci_upper < 0:
            return "Statistically significant bearish sentiment"
        if abs(signal) < 0.05:
            return "Neutral/mixed sentiment, no clear directional bias"
        return "Directional lean present but not statistically significant"
