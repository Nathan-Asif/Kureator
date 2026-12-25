from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.dummy import DummyRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, ndcg_score
from sklearn.model_selection import GroupKFold
from xgboost import XGBRegressor

DROP_COLS = {
    "video_id",
    "candidate_id",
    "transcript_snippet",
    "human_score",
    "is_top_pick",
}


def precision_at_k(y_true: np.ndarray, y_score: np.ndarray, k: int = 5, threshold: float = 2.0) -> float:
    if len(y_true) == 0:
        return float("nan")
    order = np.argsort(-y_score)[: min(k, len(y_true))]
    return float(np.mean(y_true[order] >= threshold))


def main() -> None:
    parser = argparse.ArgumentParser(description="Train HighlightRanker Production v1 (video-grouped CV).")
    parser.add_argument(
        "--labels-csv",
        type=Path,
        default=Path("ml/datasets/production_v1/production_v1_pilot_subset.csv"),
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("ml/highlight_ranker/artifacts/production_v1"),
    )
    args = parser.parse_args()

    df = pd.read_csv(args.labels_csv)
    df["human_score"] = pd.to_numeric(df["human_score"], errors="coerce")
    df = df.dropna(subset=["human_score"]).copy()

    n_groups = df["video_id"].nunique()
    if n_groups < 2:
        raise SystemExit("Need at least 2 labeled videos for GroupKFold CV.")

    feature_cols = [
        c for c in df.columns
        if c not in DROP_COLS and not c.endswith("_eval_only")
    ]
    X = df[feature_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=np.float32)
    y = df["human_score"].to_numpy(dtype=np.float32)
    groups = df["video_id"].astype(str).to_numpy()

    n_splits = min(5, n_groups)
    gkf = GroupKFold(n_splits=n_splits)

    oof_xgb = np.zeros(len(df), dtype=np.float64)
    oof_dummy = np.zeros(len(df), dtype=np.float64)

    for tr_idx, va_idx in gkf.split(X, y, groups):
        model = XGBRegressor(
            n_estimators=80,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            n_jobs=2,
        )
        model.fit(X[tr_idx], y[tr_idx])
        oof_xgb[va_idx] = model.predict(X[va_idx])

        dummy = DummyRegressor(strategy="mean")
        dummy.fit(X[tr_idx], y[tr_idx])
        oof_dummy[va_idx] = dummy.predict(X[va_idx])

    bench_raw = pd.to_numeric(df.get("baseline_heuristic_score_eval_only"), errors="coerce").fillna(0.0).to_numpy()
    bench_scaled = bench_raw * 3.0 if bench_raw.max(initial=0.0) <= 1.0 else bench_raw

    def eval_preds(name: str, preds: np.ndarray) -> dict[str, float]:
        per_vid_rho, per_vid_ndcg, per_vid_p5 = [], [], []
        for vid, g_idx in df.groupby("video_id").indices.items():
            idx = np.asarray(list(g_idx))
            yt = y[idx]
            yp = preds[idx]
            if len(yt) >= 2 and np.std(yt) > 0 and np.std(yp) > 0:
                rho = spearmanr(yt, yp).statistic
                if np.isfinite(rho):
                    per_vid_rho.append(float(rho))
            if len(yt) >= 2 and np.sum(yt) > 0:
                per_vid_ndcg.append(float(ndcg_score([yt], [yp], k=5)))
            per_vid_p5.append(precision_at_k(yt, yp, k=5, threshold=2.0))
        return {
            "mae": float(mean_absolute_error(y, preds)),
            "rmse": float(np.sqrt(mean_squared_error(y, preds))),
            "mean_spearman": float(np.mean(per_vid_rho)) if per_vid_rho else float("nan"),
            "mean_ndcg_at_5": float(np.mean(per_vid_ndcg)) if per_vid_ndcg else float("nan"),
            "mean_p_at_5_ge_2": float(np.mean(per_vid_p5)) if per_vid_p5 else float("nan"),
        }

    report = {
        "n_rows": int(len(df)),
        "n_videos": int(n_groups),
        "n_splits": int(n_splits),
        "feature_cols": feature_cols,
        "dummy_mean": eval_preds("dummy_mean", oof_dummy),
        "baseline_heuristic_eval_only": eval_preds("baseline_heuristic", bench_scaled),
        "xgboost_prod_v1_oof": eval_preds("xgboost_prod_v1", oof_xgb),
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "cv_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    full_model = XGBRegressor(
        n_estimators=80,
        max_depth=3,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        n_jobs=2,
    )
    full_model.fit(X, y)
    full_model.save_model(str(args.out_dir / "xgboost_prod_v1.json"))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()