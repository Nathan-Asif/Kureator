"""Phase 4: Train and evaluate XGBRegressor on TVSum with GroupKFold selection.

Persists:
  - ml/highlight_ranker/artifacts/xgboost_tvsum_v0.json
  - ml/highlight_ranker/reports/xgboost_run_metadata.json
  - ml/highlight_ranker/reports/xgboost_per_video_spearman.csv
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GroupKFold
from xgboost import XGBRegressor

REPO_ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_PATH = REPO_ROOT / "ml" / "highlight_ranker" / "artifacts" / "tvsum_prepared.npz"
SPLITS_MANIFEST_PATH = REPO_ROOT / "ml" / "datasets" / "manifests" / "tvsum_splits.json"
MODEL_OUT_PATH = REPO_ROOT / "ml" / "highlight_ranker" / "artifacts" / "xgboost_tvsum_v0.json"
REPORTS_DIR = REPO_ROOT / "ml" / "highlight_ranker" / "reports"

RANDOM_SEED = 42


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest for provenance tracking."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_per_video_spearman(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    video_ids: np.ndarray,
) -> dict[str, float]:
    """Compute Spearman rank correlation per video; return NaN for constant arrays."""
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


def evaluate_split(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    video_ids: np.ndarray,
) -> dict[str, Any]:
    """Compute MAE, RMSE, and per-video Spearman summary statistics."""
    per_video = compute_per_video_spearman(y_true, y_pred, video_ids)
    valid = np.array([v for v in per_video.values() if np.isfinite(v)], dtype=np.float64)
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(root_mean_squared_error(y_true, y_pred)),
        "spearman_mean": float(np.mean(valid)) if valid.size else None,
        "spearman_median": float(np.median(valid)) if valid.size else None,
        "spearman_valid_videos": int(valid.size),
        "per_video_spearman": per_video,
    }


def bounded_configs() -> list[dict[str, Any]]:
    """Small, bounded XGBRegressor search space for TVSum research v0."""
    return [
        {
            "name": "xgb_conservative",
            "n_estimators": 200,
            "max_depth": 3,
            "learning_rate": 0.05,
            "subsample": 0.8,
            "colsample_bytree": 0.2,
            "min_child_weight": 10.0,
            "reg_lambda": 5.0,
        },
        {
            "name": "xgb_balanced",
            "n_estimators": 300,
            "max_depth": 4,
            "learning_rate": 0.05,
            "subsample": 0.8,
            "colsample_bytree": 0.2,
            "min_child_weight": 5.0,
            "reg_lambda": 10.0,
        },
        {
            "name": "xgb_regularized_deep",
            "n_estimators": 250,
            "max_depth": 5,
            "learning_rate": 0.03,
            "subsample": 0.75,
            "colsample_bytree": 0.15,
            "min_child_weight": 15.0,
            "reg_lambda": 20.0,
        },
    ]


def make_model(cfg: dict[str, Any]) -> XGBRegressor:
    """Instantiate XGBRegressor from a config dictionary."""
    return XGBRegressor(
        objective="reg:squarederror",
        n_estimators=cfg["n_estimators"],
        max_depth=cfg["max_depth"],
        learning_rate=cfg["learning_rate"],
        subsample=cfg["subsample"],
        colsample_bytree=cfg["colsample_bytree"],
        min_child_weight=cfg["min_child_weight"],
        reg_lambda=cfg["reg_lambda"],
        tree_method="hist",
        n_jobs=-1,
        random_state=RANDOM_SEED,
    )


def main() -> None:
    if not ARTIFACT_PATH.exists():
        raise FileNotFoundError(f"Missing prepared dataset: {ARTIFACT_PATH}")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    data = np.load(ARTIFACT_PATH, allow_pickle=False)
    X_train, y_train, v_train = data["X_train"], data["y_train"], data["video_id_train"]
    X_val, y_val, v_val = data["X_val"], data["y_val"], data["video_id_val"]
    X_test, y_test, v_test = data["X_test"], data["y_test"], data["video_id_test"]

    X_tv = np.vstack([X_train, X_val])
    y_tv = np.concatenate([y_train, y_val])
    v_tv = np.concatenate([v_train, v_val])

    gkf = GroupKFold(n_splits=5)
    configs = bounded_configs()

    cv_results: list[dict[str, Any]] = []
    best_cfg: dict[str, Any] | None = None
    best_cv_rmse = float("inf")

    print("\n=== Phase 4: XGBoost GroupKFold Selection ===")
    for cfg in configs:
        fold_rmses: list[float] = []
        fold_spearmans: list[float] = []

        for tr_idx, va_idx in gkf.split(X_tv, y_tv, groups=v_tv):
            model = make_model(cfg)
            model.fit(X_tv[tr_idx], y_tv[tr_idx])
            preds = model.predict(X_tv[va_idx])
            fold_rmses.append(float(root_mean_squared_error(y_tv[va_idx], preds)))
            per_vid = compute_per_video_spearman(y_tv[va_idx], preds, v_tv[va_idx])
            vals = [c for c in per_vid.values() if np.isfinite(c)]
            if vals:
                fold_spearmans.append(float(np.mean(vals)))

        mean_rmse = float(np.mean(fold_rmses))
        mean_rho = float(np.mean(fold_spearmans)) if fold_spearmans else None
        cv_results.append(
            {
                "config": cfg,
                "cv_rmse_mean": mean_rmse,
                "cv_rmse_std": float(np.std(fold_rmses)),
                "cv_spearman_mean": mean_rho,
            }
        )
        print(f"  - {cfg['name']:22s} | CV RMSE={mean_rmse:.4f} | CV rho={mean_rho}")

        if mean_rmse < best_cv_rmse:
            best_cv_rmse = mean_rmse
            best_cfg = cfg

    assert best_cfg is not None

    # Fit once on train, evaluate val, then evaluate held-out test once
    final_model = make_model(best_cfg)
    final_model.fit(X_train, y_train)
    final_model.save_model(str(MODEL_OUT_PATH))

    val_pred = final_model.predict(X_val)
    test_pred = final_model.predict(X_test)

    val_metrics = evaluate_split(y_val, val_pred, v_val)
    test_metrics = evaluate_split(y_test, test_pred, v_test)

    splits_meta: dict[str, Any] = {"path": str(SPLITS_MANIFEST_PATH)}
    if SPLITS_MANIFEST_PATH.exists():
        splits_meta["sha256"] = sha256_file(SPLITS_MANIFEST_PATH)

    metadata = {
        "model_track": "Track A - HighlightRanker Research v0",
        "model_type": "XGBRegressor",
        "objective": "reg:squarederror",
        "random_seed": RANDOM_SEED,
        "feature_schema": {
            "name": "google_pool5",
            "dim": int(X_train.shape[1]),
            "dtype": str(X_train.dtype),
        },
        "dataset_provenance": {
            "dataset_name": "tvsum",
            "source_file": "eccv16_dataset_tvsum_google_pool5.h5",
            "prepared_artifact": str(ARTIFACT_PATH),
            "prepared_artifact_sha256": sha256_file(ARTIFACT_PATH),
            "splits_manifest": splits_meta,
        },
        "cv_selection": {
            "strategy": "GroupKFold(n_splits=5) on train+val (42 videos)",
            "candidates": cv_results,
            "selected_config": best_cfg,
        },
        "val_metrics": {k: v for k, v in val_metrics.items() if k != "per_video_spearman"},
        "test_metrics": {k: v for k, v in test_metrics.items() if k != "per_video_spearman"},
        "model_artifact": str(MODEL_OUT_PATH),
    }

    meta_path = REPORTS_DIR / "xgboost_run_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    per_video_rows: list[dict[str, Any]] = []
    for split_name, metrics in (("val", val_metrics), ("test", test_metrics)):
        for vid, rho in metrics["per_video_spearman"].items():
            per_video_rows.append(
                {
                    "model": "xgboost_v0",
                    "config": best_cfg["name"],
                    "split": split_name,
                    "video_id": vid,
                    "spearman": rho,
                }
            )
    pv_path = REPORTS_DIR / "xgboost_per_video_spearman.csv"
    pd.DataFrame(per_video_rows).to_csv(pv_path, index=False)

    print("\n=== Selected XGBoost v0 Summary ===")
    print(f"Selected config: {best_cfg['name']}")
    print(f"Val  MAE={val_metrics['mae']:.4f} RMSE={val_metrics['rmse']:.4f} rho={val_metrics['spearman_mean']}")
    print(f"Test MAE={test_metrics['mae']:.4f} RMSE={test_metrics['rmse']:.4f} rho={test_metrics['spearman_mean']}")
    print(f"Saved model:    {MODEL_OUT_PATH}")
    print(f"Saved metadata: {meta_path}")


if __name__ == "__main__":
    main()