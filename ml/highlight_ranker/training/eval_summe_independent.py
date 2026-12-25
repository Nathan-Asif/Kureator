"""Phase 6 (Step 1): Independent SumMe check & zero-shot TVSum v0 transfer test.

Evaluates:
  1. Zero-shot transfer of ml/highlight_ranker/artifacts/xgboost_tvsum_v0.json on SumMe.
  2. Within-SumMe 5-fold GroupKFold baseline (Ridge vs XGBRegressor) on SumMe's own splits.

Outputs:
  - ml/highlight_ranker/reports/summe_independent_eval.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import h5py
import numpy as np
from scipy.stats import spearmanr
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

REPO_ROOT = Path(__file__).resolve().parents[3]
SUMME_PATH = (
    REPO_ROOT
    / "ml"
    / "datasets"
    / "video-summarization-dataset"
    / "eccv16_dataset_summe_google_pool5.h5"
)
TVSUM_XGB_PATH = REPO_ROOT / "ml" / "highlight_ranker" / "artifacts" / "xgboost_tvsum_v0.json"
REPORTS_DIR = REPO_ROOT / "ml" / "highlight_ranker" / "reports"

RANDOM_SEED = 42


def load_summe(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load SumMe features, gtscore labels, and video_id groups."""
    if not path.exists():
        raise FileNotFoundError(f"Missing SumMe HDF5 file: {path}")

    X_list, y_list, g_list = [], [], []
    with h5py.File(path, "r") as h5f:
        for vid in sorted(h5f.keys()):
            grp = h5f[vid]
            X = np.asarray(grp["features"][()], dtype=np.float32)
            y = np.asarray(grp["gtscore"][()], dtype=np.float32)
            if X.ndim != 2 or y.ndim != 1 or X.shape[0] != y.shape[0]:
                raise ValueError(f"Shape mismatch in SumMe {vid}: X={X.shape}, y={y.shape}")
            if not np.isfinite(X).all() or not np.isfinite(y).all():
                raise ValueError(f"Non-finite values in SumMe {vid}")
            X_list.append(X)
            y_list.append(y)
            g_list.append(np.full(X.shape[0], vid, dtype=object))

    return np.vstack(X_list), np.concatenate(y_list), np.concatenate(g_list).astype(str)


def per_video_spearman_summary(
    y_true: np.ndarray, y_pred: np.ndarray, groups: np.ndarray
) -> dict[str, Any]:
    """Compute mean/median per-video Spearman while skipping constant arrays."""
    rhos: list[float] = []
    for vid in sorted(np.unique(groups).tolist()):
        m = groups == vid
        yt, yp = y_true[m], y_pred[m]
        if yt.size < 2 or np.std(yt) == 0.0 or np.std(yp) == 0.0:
            continue
        r = float(spearmanr(yt, yp).statistic)
        if math.isfinite(r):
            rhos.append(r)
    return {
        "spearman_mean": float(np.mean(rhos)) if rhos else None,
        "spearman_median": float(np.median(rhos)) if rhos else None,
        "valid_videos": len(rhos),
    }


def main() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    X, y, groups = load_summe(SUMME_PATH)

    report: dict[str, Any] = {
        "dataset": "summe",
        "videos": int(np.unique(groups).size),
        "observations": int(y.shape[0]),
        "score_range": [float(np.min(y)), float(np.max(y))],
    }

    # 1. Zero-shot transfer from TVSum-trained XGBoost v0
    if TVSUM_XGB_PATH.exists():
        tvsum_xgb = XGBRegressor()
        tvsum_xgb.load_model(str(TVSUM_XGB_PATH))
        zs_pred = tvsum_xgb.predict(X)
        zs_rho = per_video_spearman_summary(y, zs_pred, groups)
        report["zero_shot_tvsum_v0"] = {
            "mae": float(mean_absolute_error(y, zs_pred)),
            "rmse": float(root_mean_squared_error(y, zs_pred)),
            **zs_rho,
        }
    else:
        report["zero_shot_tvsum_v0"] = {"error": f"Missing {TVSUM_XGB_PATH}"}

    # 2. Within-SumMe 5-fold GroupKFold (Ridge vs XGBRegressor)
    gkf = GroupKFold(n_splits=5)
    cv_summary: dict[str, Any] = {}

    estimators: dict[str, Any] = {
        "ridge_alpha_1000": Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=1000.0))]),
        "xgb_conservative": XGBRegressor(
            objective="reg:squarederror",
            n_estimators=200,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.2,
            min_child_weight=10.0,
            reg_lambda=5.0,
            tree_method="hist",
            n_jobs=-1,
            random_state=RANDOM_SEED,
        ),
    }

    for name, est in estimators.items():
        oof_pred = np.zeros_like(y, dtype=np.float32)
        for tr, va in gkf.split(X, y, groups=groups):
            est.fit(X[tr], y[tr])
            oof_pred[va] = est.predict(X[va])
        rho_info = per_video_spearman_summary(y, oof_pred, groups)
        cv_summary[name] = {
            "oof_mae": float(mean_absolute_error(y, oof_pred)),
            "oof_rmse": float(root_mean_squared_error(y, oof_pred)),
            **rho_info,
        }

    report["within_summe_groupkfold_5"] = cv_summary

    out_path = REPORTS_DIR / "summe_independent_eval.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n=== Phase 6: Independent SumMe Check ===")
    zs = report["zero_shot_tvsum_v0"]
    if "mae" in zs:
        print(
            f"  - Zero-shot TVSum v0 -> SumMe | MAE={zs['mae']:.4f} RMSE={zs['rmse']:.4f} "
            f"rho={zs['spearman_mean']} (n={zs['valid_videos']})"
        )
    for name, s in cv_summary.items():
        print(
            f"  - Within-SumMe {name:16s} | OOF MAE={s['oof_mae']:.4f} "
            f"RMSE={s['oof_rmse']:.4f} rho={s['spearman_mean']} (n={s['valid_videos']})"
        )
    print(f"Saved report: {out_path}")


if __name__ == "__main__":
    main()