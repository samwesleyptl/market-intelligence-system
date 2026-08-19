"""TF-IDF and lexicon-based text-to-signal conversion."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer

from src.utils.logging_config import get_logger

logger = get_logger("text_to_signal")


class TextToSignalConverter:
    """
    Transforms tweet text into numerical feature vectors and sentiment signals.

    Pipeline:
    1. TF-IDF vectorization for topic/term importance
    2. Lexicon-based bullish/bearish scoring (English + Hindi keywords)
    3. Engagement-weighted composite per-tweet signal
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        analysis = config.get("analysis", {})
        tfidf_cfg = analysis.get("tfidf", {})
        signal_cfg = analysis.get("signal", {})

        self.vectorizer = TfidfVectorizer(
            max_features=tfidf_cfg.get("max_features", 5000),
            ngram_range=tuple(tfidf_cfg.get("ngram_range", [1, 2])),
            min_df=tfidf_cfg.get("min_df", 2),
            max_df=tfidf_cfg.get("max_df", 0.95),
            sublinear_tf=True,
            strip_accents="unicode",
        )

        self.bullish_keywords = set(
            k.lower() for k in signal_cfg.get("bullish_keywords", [])
        )
        self.bearish_keywords = set(
            k.lower() for k in signal_cfg.get("bearish_keywords", [])
        )
        self._tfidf_matrix: csr_matrix | None = None
        self._feature_names: List[str] = []

    def fit_transform(self, texts: List[str]) -> csr_matrix:
        """Fit TF-IDF on corpus and return sparse feature matrix."""
        logger.info("Fitting TF-IDF on %d documents", len(texts))
        self._tfidf_matrix = self.vectorizer.fit_transform(texts)
        self._feature_names = list(self.vectorizer.get_feature_names_out())
        logger.info(
            "TF-IDF matrix shape: %s, features: %d",
            self._tfidf_matrix.shape,
            len(self._feature_names),
        )
        return self._tfidf_matrix

    def transform(self, texts: List[str]) -> csr_matrix:
        return self.vectorizer.transform(texts)

    def lexicon_sentiment(self, text: str) -> Tuple[float, float, float]:
        """
        Score text using keyword lexicon.

        Returns (bullish_score, bearish_score, net_sentiment) in [-1, 1].
        """
        words = text.lower().split()
        bull = sum(1 for w in words if w in self.bullish_keywords)
        bear = sum(1 for w in words if w in self.bearish_keywords)
        total = bull + bear
        if total == 0:
            return 0.0, 0.0, 0.0
        net = (bull - bear) / total
        return bull / total, bear / total, net

    def compute_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Generate per-tweet trading signals from processed DataFrame.

        Adds columns: bullish_score, bearish_score, net_sentiment,
        tfidf_norm, weighted_signal
        """
        if df.empty:
            logger.warning("Empty DataFrame passed to compute_signals")
            res = df.copy()
            for col in ("bullish_score", "bearish_score", "net_sentiment", "tfidf_norm", "weighted_signal"):
                res[col] = pd.Series(dtype=float)
            return res

        texts = df["content_clean"].fillna(df["content"]).astype(str).tolist()
        tfidf = self.fit_transform(texts)

        # L2 norm of TF-IDF vector as content richness proxy
        tfidf_norms = np.sqrt(
            tfidf.multiply(tfidf).sum(axis=1)
        ).A1

        sentiments = [self.lexicon_sentiment(t) for t in texts]
        bull_scores = np.array([s[0] for s in sentiments])
        bear_scores = np.array([s[1] for s in sentiments])
        net_sentiment = np.array([s[2] for s in sentiments])

        engagement = df["engagement_score"].fillna(0).values.astype(float)
        eng_norm = engagement / (engagement.max() + 1e-8)

        # Composite: sentiment weighted by engagement and content richness
        weighted_signal = net_sentiment * (0.6 + 0.4 * eng_norm) * (
            0.5 + 0.5 * (tfidf_norms / (tfidf_norms.max() + 1e-8))
        )

        result = df.copy()
        result["bullish_score"] = bull_scores
        result["bearish_score"] = bear_scores
        result["net_sentiment"] = net_sentiment
        result["tfidf_norm"] = tfidf_norms
        result["weighted_signal"] = weighted_signal

        logger.info(
            "Signals computed: mean_sentiment=%.3f, mean_signal=%.3f",
            net_sentiment.mean(),
            weighted_signal.mean(),
        )
        return result

    def get_top_terms(self, n: int = 20) -> List[Tuple[str, float]]:
        """Return top TF-IDF terms by mean weight across corpus."""
        if self._tfidf_matrix is None:
            return []
        mean_weights = np.asarray(self._tfidf_matrix.mean(axis=0)).flatten()
        indices = np.argsort(mean_weights)[::-1][:n]
        return [
            (self._feature_names[i], float(mean_weights[i]))
            for i in indices
        ]

    @property
    def tfidf_matrix(self) -> csr_matrix | None:
        return self._tfidf_matrix
