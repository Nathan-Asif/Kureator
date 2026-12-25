from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

logger = logging.getLogger("kureator.ranker_v1")

DEFAULT_FEATURE_COLS = [
    "start_sec",
    "end_sec",
    "duration_sec",
    "word_count",
    "words_per_sec",
    "hook_keyword_count",
    "question_count",
    "exclamation_count",
]


def baseline_heuristic_v1(df: pd.DataFrame) -> np.ndarray:
    """Deterministic fallback ranker (0..3 scale) when XGBoost artifact is unavailable."""
    wc = pd.to_numeric(df.get("word_count", 0.0), errors="coerce").fillna(0.0)
    wps = pd.to_numeric(df.get("words_per_sec", 0.0), errors="coerce").fillna(0.0)
    hk = pd.to_numeric(df.get("hook_keyword_count", 0.0), errors="coerce").fillna(0.0)
    q = pd.to_numeric(df.get("question_count", 0.0), errors="coerce").fillna(0.0)
    ex = pd.to_numeric(df.get("exclamation_count", 0.0), errors="coerce").fillna(0.0)
    raw = 0.35 * np.clip(wps / 4.0, 0.0, 1.0) + 0.25 * np.clip(wc / 160.0, 0.0, 1.0) + 0.25 * np.clip(hk / 3.0, 0.0, 1.0) + 0.15 * np.clip((q + ex) / 4.0, 0.0, 1.0)
    return (np.clip(raw, 0.0, 1.0) * 3.0).to_numpy(dtype=np.float64)


@dataclass
class HighlightRankerV1:
    model_path: Path
    metrics_path: Path
    feature_cols: list[str]
    model: XGBRegressor | None = None
    backend: str = "baseline_heuristic_v1"

    @classmethod
    def load(
        cls,
        model_path: Path = Path("ml/highlight_ranker/artifacts/production_v1/xgboost_prod_v1.json"),
        metrics_path: Path = Path("ml/highlight_ranker/artifacts/production_v1/cv_metrics.json"),
    ) -> "HighlightRankerV1":
        feature_cols = list(DEFAULT_FEATURE_COLS)
        if metrics_path.exists():
            try:
                meta = json.loads(metrics_path.read_text(encoding="utf-8"))
                if isinstance(meta.get("feature_cols"), list) and meta["feature_cols"]:
                    feature_cols = [str(c) for c in meta["feature_cols"]]
            except Exception as exc:
                logger.warning("Failed to read feature_cols from %s: %s", metrics_path, exc)

        if not model_path.exists():
            logger.warning("Model artifact missing at %s; using baseline_heuristic_v1 fallback.", model_path)
            return cls(model_path=model_path, metrics_path=metrics_path, feature_cols=feature_cols, model=None, backend="baseline_heuristic_v1")

        try:
            booster = XGBRegressor()
            booster.load_model(str(model_path))
            return cls(model_path=model_path, metrics_path=metrics_path, feature_cols=feature_cols, model=booster, backend="xgboost_prod_v1")
        except Exception as exc:
            logger.warning("Failed to load %s (%s); falling back to baseline_heuristic_v1.", model_path, exc)
            return cls(model_path=model_path, metrics_path=metrics_path, feature_cols=feature_cols, model=None, backend="baseline_heuristic_v1")

    def score(self, candidates: pd.DataFrame) -> np.ndarray:
        if candidates.empty:
            return np.array([], dtype=np.float64)
        missing = [c for c in self.feature_cols if c not in candidates.columns]
        if missing or self.model is None:
            if missing:
                logger.warning("Missing required features %s; using baseline_heuristic_v1 fallback.", missing)
            return baseline_heuristic_v1(candidates)
        X = candidates[self.feature_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=np.float32)
        preds = self.model.predict(X)
        return np.clip(np.asarray(preds, dtype=np.float64), 0.0, 3.0)