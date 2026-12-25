"""Phase 5: Unified ranking and regression evaluation on TVSum test split.

Compares:
  - DummyRegressor (mean)
  - Ridge (alpha=1000, scaled inside train)
  - DecisionTreeRegressor (depth=4, min_samples_leaf=25)
  - RandomForestRegressor (n=100, depth=12, max_features=0.2)
  - Saved XGBoost v0 model (ml/highlight_ranker/artifacts/xgboost_tvsum_v0.json)

Outputs:
  - ml/highlight_ranker/reports/eval_summary.json
  - ml/highlight_ranker/reports/eval_per_video.csv
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor
from xgboost import XGBRegressor

REPO_ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_PATH = REPO_ROOT / "ml" / "highlight_ranker" / "artifacts" / "tvsum_prepared.npz"
XGB_MODEL_PATH = REPO_ROOT / "ml" / "highlight_ranker" / "artifacts" / "xgboost_tvsum_v0.json"
REPORTS_DIR = REPO_ROOT / "ml" / "highlight_ranker" / "reports"

RANDOM_SEED = 42
TOP_K = 5
PREC_QUANTILE = 0.75


def ndcg_at_k(y_true: np.ndarray, y_pred: np.ndarray, k: int = TOP_K) -> float:
    """Compute NDCG@k using continuous non-negative relevance gains."""
    if y_true.size == 0:
        return float("nan")
    k_eff = min(k, y_true.size)
    order = np.argsort(-y_pred, kind="mergesort")[:k_eff]
    ideal_order = np.argsort(-y_true, kind="mergesort")[:k_eff]

    discounts = np.log2(np.arange(2, k_eff + 2, dtype=np.float64))
    dcg = float(np.sum((np.power(2.0, y_true[order]) - 1.0) / discounts))
    idcg = float(np.sum((np.power(2.0, y_true[ideal_order]) - 1.0) / discounts))
    if idcg <= 0.0:
        return float("nan")
    return dcg / idcg


def precision_at_k_quantile(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    k: int = TOP_K,
    quantile: float = PREC_QUANTILE,
) -> float:
    """Compute Precision@k against a per-video quantile relevance threshold."""
    if y_true.size == 0:
        return float("nan")
    threshold = float(np.quantile(y_true, quantile))
    relevant = y_true >= threshold
    if not np.any(relevant) or np.all(relevant):
        return float("nan")
    k_eff = min(k, y_true.size)
    top_idx = np.argsort(-y_pred, kind="mergesort")[:k_eff]
    return float(np.mean(relevant[top_idx]))


def evaluate_by_video(
    model_name: str,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    video_ids: np.ndarray,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compute per-video and aggregated ranking/error metrics."""
    rows: list[dict[str, Any]] = []
    rhos: list[float] = []
    ndcgs: list[float] = []
    precs: list[float] = []

    for vid in sorted(np.unique(video_ids).tolist()):
        mask = video_ids == vid
        yt = y_true[mask]
        yp = y_pred[mask]

        if yt.size >= 2 and np.std(yt) > 0.0 and np.std(yp) > 0.0:
            r = float(spearmanr(yt, yp).statistic)
            rho = r if math.isfinite(r) else float("nan")
        else:
            rho = float("nan")

        ndcg = ndcg_at_k(yt, yp, k=TOP_K)
        prec = precision_at_k_quantile(yt, yp, k=TOP_K, quantile=PREC_QUANTILE)

        if math.isfinite(rho):
            rhos.append(rho)
        if math.isfinite(ndcg):
            ndcgs.append(ndcg)
        if math.isfinite(prec):
            precs.append(prec)

        rows.append(
            {
                "model": model_name,
                "video_id": str(vid),
                "n_obs": int(yt.size),
                "mae": float(mean_absolute_error(yt, yp)),
                "rmse": float(root_mean_squared_error(yt, yp)),
                "spearman": rho,
                "ndcg_at_5": ndcg,
                "precision_at_5_q75": prec,
            }
        )

    summary = {
        "pooled_mae": float(mean_absolute_error(y_true, y_pred)),
        "pooled_rmse": float(root_mean_squared_error(y_true, y_pred)),
        "spearman_mean": float(np.mean(rhos)) if rhos else None,
        "spearman_median": float(np.median(rhos)) if rhos else None,
        "ndcg_at_5_mean": float(np.mean(ndcgs)) if ndcgs else None,
        "precision_at_5_q75_mean": float(np.mean(precs)) if precs else None,
        "valid_video_counts": {
            "spearman": len(rhos),
            "ndcg_at_5": len(ndcgs),
            "precision_at_5_q75": len(precs),
        },
    }
    return rows, summary


def main() -> None:
    if not ARTIFACT_PATH.exists():
        raise FileNotFoundError(f"Missing prepared dataset: {ARTIFACT_PATH}")
    if not XGB_MODEL_PATH.exists():
        raise FileNotFoundError(f"Missing XGBoost model: {XGB_MODEL_PATH}")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    data = np.load(ARTIFACT_PATH, allow_pickle=False)

    X_train, y_train = data["X_train"], data["y_train"]
    X_test, y_test, v_test = data["X_test"], data["y_test"], data["video_id_test"]

    sklearn_models: dict[str, Any] = {
        "dummy_mean": DummyRegressor(strategy="mean"),
        "ridge_alpha_1000": Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=1000.0))]),
        "decision_tree_d4": DecisionTreeRegressor(max_depth=4, min_samples_leaf=25, random_state=RANDOM_SEED),
        "random_forest_v0": RandomForestRegressor(
            n_estimators=100,
            max_depth=12,
            max_features=0.2,
            min_samples_leaf=5,
            n_jobs=-1,
            random_state=RANDOM_SEED,
        ),
    }

    all_rows: list[dict[str, Any]] = []
    summaries: dict[str, Any] = {}

    for name, est in sklearn_models.items():
        est.fit(X_train, y_train)
        preds = est.predict(X_test)
        rows, summary = evaluate_by_video(name, y_test, preds, v_test)
        all_rows.extend(rows)
        summaries[name] = summary

    xgb_model = XGBRegressor()
    xgb_model.load_model(str(XGB_MODEL_PATH))
    xgb_preds = xgb_model.predict(X_test)
    xgb_rows, xgb_summary = evaluate_by_video("xgboost_tvsum_v0", y_test, xgb_preds, v_test)
    all_rows.extend(xgb_rows)
    summaries["xgboost_tvsum_v0"] = xgb_summary

    report = {
        "track": "Track A - HighlightRanker Research v0",
        "split_evaluated": "test (8 videos, 4178 observations)",
        "methodology_caveats": [
            "gtscore is sampled frame-level visual importance, not standalone 20-40s clip quality.",
            "Precision@5 uses a per-video 75th-percentile proxy threshold for research comparison only.",
            "8 held-out videos have wide variance; treat rankings as directional rather than conclusive.",
        ],
        "models": summaries,
    }

    summary_path = REPORTS_DIR / "eval_summary.json"
    summary_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    per_video_path = REPORTS_DIR / "eval_per_video.csv"
    pd.DataFrame(all_rows).to_csv(per_video_path, index=False)

    print("\n=== Phase 5: TVSum Test Evaluation Summary ===")
    for name, s in summaries.items():
        rho_str = f"{s['spearman_mean']:.4f}" if s["spearman_mean"] is not None else "None"
        ndcg_str = f"{s['ndcg_at_5_mean']:.4f}" if s["ndcg_at_5_mean"] is not None else "None"
        prec_str = f"{s['precision_at_5_q75_mean']:.4f}" if s["precision_at_5_q75_mean"] is not None else "None"
        print(
            f"  - {name:18s} | MAE={s['pooled_mae']:.4f} RMSE={s['pooled_rmse']:.4f} "
            f"| rho={rho_str} | NDCG@5={ndcg_str} | P@5(q75)={prec_str}"
        )
    print(f"\nSaved summary:   {summary_path}")
    print(f"Saved per-video: {per_video_path}")


if __name__ == "__main__":
    main()