"""Phase 3: Train and evaluate baseline regression models on TVSum.

Models:
  1. DummyRegressor (mean)
  2. StandardScaler + Ridge
  3. DecisionTreeRegressor (shallow)
  4. RandomForestRegressor (bounded)

Outputs:
  - ml/highlight_ranker/reports/baseline_metrics.json
  - ml/highlight_ranker/reports/baseline_per_video_spearman.csv
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor

REPO_ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_PATH = REPO_ROOT / "ml" / "highlight_ranker" / "artifacts" / "tvsum_prepared.npz"
REPORTS_DIR = REPO_ROOT / "ml" / "highlight_ranker" / "reports"

RANDOM_SEED = 42


def compute_per_video_spearman(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    video_ids: np.ndarray,
) -> dict[str, float]:
    """Compute Spearman rank correlation per video; return NaN for constant targets."""
    scores: dict[str, float] = {}
    for vid in sorted(np.unique(video_ids).tolist()):
        mask = video_ids == vid
        yt = y_true[mask]
        yp = y_pred[mask]
        if yt.size < 2 or np.std(yt) == 0.0 or np.std(yp) == 0.0:
            scores[str(vid)] = float("nan")
            continue
        corr = spearmanr(yt, yp).statistic
        scores[str(vid)] = float(corr) if corr is not None and np.isfinite(corr) else float("nan")
    return scores


def evaluate_predictions(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    video_ids: np.ndarray,
) -> dict[str, Any]:
    """Compute pooled error metrics and video-level Spearman summaries."""
    per_video = compute_per_video_spearman(y_true, y_pred, video_ids)
    valid_corrs = np.array([v for v in per_video.values() if np.isfinite(v)], dtype=np.float64)
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(root_mean_squared_error(y_true, y_pred)),
        "spearman_mean": float(np.mean(valid_corrs)) if valid_corrs.size else None,
        "spearman_median": float(np.median(valid_corrs)) if valid_corrs.size else None,
        "spearman_valid_videos": int(valid_corrs.size),
        "per_video_spearman": per_video,
    }


def build_candidate_models() -> dict[str, list[tuple[str, Any]]]:
    """Return bounded hyperparameter grids per baseline family for GroupKFold selection."""
    return {
        "dummy_mean": [
            ("mean", DummyRegressor(strategy="mean")),
        ],
        "ridge": [
            ("alpha_10", Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=10.0))])),
            ("alpha_100", Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=100.0))])),
            ("alpha_1000", Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=1000.0))])),
        ],
        "decision_tree": [
            (
                "depth_4_leaf_25",
                DecisionTreeRegressor(max_depth=4, min_samples_leaf=25, random_state=RANDOM_SEED),
            ),
            (
                "depth_6_leaf_50",
                DecisionTreeRegressor(max_depth=6, min_samples_leaf=50, random_state=RANDOM_SEED),
            ),
        ],
        "random_forest": [
            (
                "n60_d8_f0.2",
                RandomForestRegressor(
                    n_estimators=60,
                    max_depth=8,
                    max_features=0.2,
                    min_samples_leaf=10,
                    n_jobs=-1,
                    random_state=RANDOM_SEED,
                ),
            ),
            (
                "n100_d12_f0.2",
                RandomForestRegressor(
                    n_estimators=100,
                    max_depth=12,
                    max_features=0.2,
                    min_samples_leaf=5,
                    n_jobs=-1,
                    random_state=RANDOM_SEED,
                ),
            ),
        ],
    }


def main() -> None:
    if not ARTIFACT_PATH.exists():
        raise FileNotFoundError(f"Prepared artifact missing: {ARTIFACT_PATH}. Run prepare_dataset.py first.")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    data = np.load(ARTIFACT_PATH, allow_pickle=False)

    X_train, y_train, v_train = data["X_train"], data["y_train"], data["video_id_train"]
    X_val, y_val, v_val = data["X_val"], data["y_val"], data["video_id_val"]
    X_test, y_test, v_test = data["X_test"], data["y_test"], data["video_id_test"]

    X_tv = np.vstack([X_train, X_val])
    y_tv = np.concatenate([y_train, y_val])
    v_tv = np.concatenate([v_train, v_val])

    gkf = GroupKFold(n_splits=5)
    families = build_candidate_models()

    results: dict[str, Any] = {
        "dataset": "tvsum",
        "random_seed": RANDOM_SEED,
        "cv_strategy": "GroupKFold(n_splits=5) on train+val (42 videos)",
        "models": {},
    }
    per_video_rows: list[dict[str, Any]] = []

    print("\n=== Phase 3: TVSum Baseline Results ===")
    for family_name, candidates in families.items():
        best_tag = ""
        best_estimator = None
        best_cv_rmse = float("inf")
        cv_summary: dict[str, Any] = {}

        for tag, estimator in candidates:
            fold_rmses: list[float] = []
            fold_spearmans: list[float] = []

            for tr_idx, va_idx in gkf.split(X_tv, y_tv, groups=v_tv):
                est = estimator
                est.fit(X_tv[tr_idx], y_tv[tr_idx])
                preds = est.predict(X_tv[va_idx])
                fold_rmses.append(float(root_mean_squared_error(y_tv[va_idx], preds)))
                vid_corr = compute_per_video_spearman(y_tv[va_idx], preds, v_tv[va_idx])
                vals = [c for c in vid_corr.values() if np.isfinite(c)]
                if vals:
                    fold_spearmans.append(float(np.mean(vals)))

            mean_rmse = float(np.mean(fold_rmses))
            cv_summary[tag] = {
                "cv_rmse_mean": mean_rmse,
                "cv_spearman_mean": float(np.mean(fold_spearmans)) if fold_spearmans else None,
            }
            if mean_rmse < best_cv_rmse:
                best_cv_rmse = mean_rmse
                best_tag = tag
                best_estimator = estimator

        assert best_estimator is not None
        # Refit selected variant strictly on train split, then evaluate val and test once
        best_estimator.fit(X_train, y_train)
        val_pred = best_estimator.predict(X_val)
        test_pred = best_estimator.predict(X_test)

        val_metrics = evaluate_predictions(y_val, val_pred, v_val)
        test_metrics = evaluate_predictions(y_test, test_pred, v_test)

        results["models"][family_name] = {
            "selected_variant": best_tag,
            "cv_candidates": cv_summary,
            "val": {k: v for k, v in val_metrics.items() if k != "per_video_spearman"},
            "test": {k: v for k, v in test_metrics.items() if k != "per_video_spearman"},
        }

        for split_name, metrics in (("val", val_metrics), ("test", test_metrics)):
            for vid, rho in metrics["per_video_spearman"].items():
                per_video_rows.append(
                    {
                        "model": family_name,
                        "variant": best_tag,
                        "split": split_name,
                        "video_id": vid,
                        "spearman": rho,
                    }
                )

        print(
            f"  - {family_name:13s} ({best_tag:15s}) | "
            f"CV RMSE={best_cv_rmse:.4f} | "
            f"Val MAE={val_metrics['mae']:.4f} RMSE={val_metrics['rmse']:.4f} rho={val_metrics['spearman_mean']} | "
            f"Test MAE={test_metrics['mae']:.4f} RMSE={test_metrics['rmse']:.4f} rho={test_metrics['spearman_mean']}"
        )

    metrics_path = REPORTS_DIR / "baseline_metrics.json"
    metrics_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    csv_path = REPORTS_DIR / "baseline_per_video_spearman.csv"
    pd.DataFrame(per_video_rows).to_csv(csv_path, index=False)

    print(f"\nSaved metrics JSON:          {metrics_path}")
    print(f"Saved per-video Spearman CSV:{csv_path}")


if __name__ == "__main__":
    main()