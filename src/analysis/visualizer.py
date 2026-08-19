"""Memory-efficient visualization for large tweet datasets."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import matplotlib

matplotlib.use("Agg")  # Non-interactive backend for server/CI
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

from src.utils.logging_config import get_logger

logger = get_logger("visualizer")


class MemoryEfficientVisualizer:
    """
    Low-memory plotting via systematic sampling and streaming aggregation.

    For datasets > max_plot_points, uses systematic downsampling to preserve
    temporal distribution without loading full arrays into plot buffers.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        viz = config.get("analysis", {}).get("visualization", {})
        self.max_points = viz.get("max_plot_points", 5000)
        self.sample_strategy = viz.get("sample_strategy", "systematic")
        self.dpi = viz.get("figure_dpi", 100)
        self.output_format = viz.get("output_format", "png")
        self.output_dir = Path(config.get("storage", {}).get("output_dir", "data/output"))
        self.plots_dir = self.output_dir / "plots"
        self.plots_dir.mkdir(parents=True, exist_ok=True)

    def _sample(self, df: pd.DataFrame) -> pd.DataFrame:
        """Downsample DataFrame for plotting without loading excess memory."""
        n = len(df)
        if n <= self.max_points:
            return df

        if self.sample_strategy == "random":
            return df.sample(n=self.max_points, random_state=42)
        if self.sample_strategy == "lttb":
            return self._lttb_sample(df, self.max_points)

        # Systematic: evenly spaced indices preserve time ordering
        step = n // self.max_points
        indices = np.arange(0, n, max(step, 1))[: self.max_points]
        return df.iloc[indices]

    @staticmethod
    def _lttb_sample(df: pd.DataFrame, threshold: int) -> pd.DataFrame:
        """Largest-Triangle-Three-Buckets downsampling for time series."""
        if len(df) <= threshold:
            return df

        y_col = "weighted_signal" if "weighted_signal" in df.columns else df.columns[-1]
        y = df[y_col].values.astype(float)
        n = len(y)

        sampled_idx = [0]
        bucket_size = (n - 2) / (threshold - 2)

        a = 0
        for i in range(threshold - 2):
            avg_range_start = int((i + 1) * bucket_size) + 1
            avg_range_end = min(int((i + 2) * bucket_size) + 1, n)
            avg_x = (avg_range_start + avg_range_end) / 2
            avg_y = np.mean(y[avg_range_start:avg_range_end])

            range_start = int(i * bucket_size) + 1
            range_end = min(int((i + 1) * bucket_size) + 1, n)

            max_area = -1
            next_a = range_start
            for j in range(range_start, range_end):
                area = abs(
                    (a - avg_x) * (y[j] - y[a]) - (a - j) * (avg_y - y[a])
                )
                if area > max_area:
                    max_area = area
                    next_a = j
            sampled_idx.append(next_a)
            a = next_a

        sampled_idx.append(n - 1)
        return df.iloc[sampled_idx]

    def plot_signal_timeseries(
        self,
        agg_df: pd.DataFrame,
        title: str = "Market Sentiment Signal Over Time",
        filename: Optional[str] = None,
    ) -> Path:
        """Plot aggregated signal with confidence band."""
        fig, ax = plt.subplots(figsize=(12, 5), dpi=self.dpi)

        ts = pd.to_datetime(agg_df["timestamp"])
        mean_sig = agg_df["weighted_mean_signal"].values

        ax.plot(ts, mean_sig, color="#2563eb", linewidth=1.5, label="Weighted Signal")
        ax.fill_between(
            ts,
            agg_df["ci_lower"],
            agg_df["ci_upper"],
            alpha=0.2,
            color="#2563eb",
            label="95% CI",
        )
        ax.axhline(0, color="gray", linestyle="--", linewidth=0.8)
        ax.set_xlabel("Time (UTC)")
        ax.set_ylabel("Composite Signal")
        ax.set_title(title)
        ax.legend(loc="upper right")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        fig.autofmt_xdate()
        plt.tight_layout()

        path = self.plots_dir / (filename or f"signal_timeseries.{self.output_format}")
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        logger.info("Saved plot: %s", path)
        return path

    def plot_sentiment_distribution(
        self,
        df: pd.DataFrame,
        filename: Optional[str] = None,
    ) -> Path:
        """Histogram of net sentiment with sampled data."""
        sample = self._sample(df)
        fig, ax = plt.subplots(figsize=(10, 5), dpi=self.dpi)

        ax.hist(
            sample["net_sentiment"],
            bins=50,
            color="#059669",
            edgecolor="white",
            alpha=0.85,
        )
        ax.axvline(0, color="red", linestyle="--", linewidth=1)
        ax.set_xlabel("Net Sentiment")
        ax.set_ylabel("Tweet Count")
        ax.set_title(f"Sentiment Distribution (n={len(sample):,})")
        plt.tight_layout()

        path = self.plots_dir / (filename or f"sentiment_dist.{self.output_format}")
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        logger.info("Saved plot: %s", path)
        return path

    def plot_hashtag_signals(
        self,
        hashtag_agg: pd.DataFrame,
        top_n: int = 15,
        filename: Optional[str] = None,
    ) -> Path:
        """Bar chart of top hashtags by signal strength."""
        top = hashtag_agg.head(top_n).sort_values("mean_signal")
        fig, ax = plt.subplots(figsize=(10, 6), dpi=self.dpi)

        colors = ["#dc2626" if v < 0 else "#059669" for v in top["mean_signal"]]
        ax.barh(top["hashtag"], top["mean_signal"], color=colors, edgecolor="white")
        ax.axvline(0, color="gray", linestyle="--", linewidth=0.8)
        ax.set_xlabel("Mean Signal")
        ax.set_title(f"Top {top_n} Hashtags by Trading Signal")
        plt.tight_layout()

        path = self.plots_dir / (filename or f"hashtag_signals.{self.output_format}")
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        logger.info("Saved plot: %s", path)
        return path

    def plot_engagement_vs_signal(
        self,
        df: pd.DataFrame,
        filename: Optional[str] = None,
    ) -> Path:
        """Scatter plot with density-aware alpha sampling."""
        sample = self._sample(df)
        fig, ax = plt.subplots(figsize=(10, 6), dpi=self.dpi)

        ax.scatter(
            sample["engagement_score"],
            sample["weighted_signal"],
            alpha=0.3,
            s=10,
            c=sample["net_sentiment"],
            cmap="RdYlGn",
            vmin=-1,
            vmax=1,
        )
        ax.axhline(0, color="gray", linestyle="--", linewidth=0.8)
        ax.set_xlabel("Engagement Score")
        ax.set_ylabel("Weighted Signal")
        ax.set_title("Engagement vs Trading Signal")
        plt.colorbar(ax.collections[0], ax=ax, label="Net Sentiment")
        plt.tight_layout()

        path = self.plots_dir / (filename or f"engagement_signal.{self.output_format}")
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        logger.info("Saved plot: %s", path)
        return path

    def generate_all(
        self,
        signals_df: pd.DataFrame,
        agg_df: pd.DataFrame,
        hashtag_agg: pd.DataFrame,
    ) -> Dict[str, Path]:
        """Generate full analysis plot suite."""
        paths = {
            "timeseries": self.plot_signal_timeseries(agg_df),
            "sentiment": self.plot_sentiment_distribution(signals_df),
            "hashtags": self.plot_hashtag_signals(hashtag_agg),
            "engagement": self.plot_engagement_vs_signal(signals_df),
        }
        return paths
