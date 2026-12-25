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

DROP_COLS = {"video_id", "candidate_id", "transcript_snippet", "human_score", "is_top_pick"}
BASE_LEXICAL = ["duration_sec", "word_count", "words_per_sec", "hook_keyword_count", "question_count", "exclamation_count"]


def precision_at_k(y_true: np.ndarray, y_score: np.ndarray, k: int = 5, threshold: float = 2.0) -> float:
    order = np.argsort(-y_score)[: min(k, len(y_true))]
    return float(np.mean(y_true[order] >= threshold))


def eval_set(df: pd.DataFrame, feat_cols: list[str], add_rel_pos: bool = False) -> dict:
    work = df.copy()
    cols = list(feat_cols)
    if add_rel_pos:
        vid_max = work.groupby("video_id")["end_sec"].transform("max").replace(0, np.nan)
        work["rel_start"] = (work["start_sec"] / vid_max).fillna(0.0)
        work["rel_end"] = (work["end_sec"] / vid_max).fillna(0.0)
        cols = cols + ["rel_start", "rel_end"]

    X = work[cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=np.float32)
    y = work["human_score"].to_numpy(dtype=np.float32)
    groups = work["video_id"].astype(str).to_numpy()
    gkf = GroupKFold(n_splits=min(5, work["video_id"].nunique()))

    oof_xgb = np.zeros(len(work), dtype=np.float64)
    oof_dummy = np.zeros(len(work), dtype=np.float64)
    for tr, va in gkf.split(X, y, groups):
        m = XGBRegressor(
            n_estimators=80, max_depth=3, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8, random_state=42, n_jobs=2,
        )
        m.fit(X[tr], y[tr])
        oof_xgb[va] = m.predict(X[va])

        d = DummyRegressor(strategy="mean")
        d.fit(X[tr], y[tr])
        oof_dummy[va] = d.predict(X[va])

    bench_raw = pd.to_numeric(work["baseline_heuristic_score_eval_only"], errors="coerce").fillna(0.0).to_numpy()
    bench = bench_raw * 3.0 if bench_raw.max(initial=0.0) <= 1.0 else bench_raw

    def metrics(preds: np.ndarray) -> dict:
        rhos, ndcgs, p5s = [], [], []
        for _, idx in work.groupby("video_id").indices.items():
            i = np.asarray(list(idx))
            yt, yp = y[i], preds[i]
            if len(yt) >= 2 and np.std(yt) > 0 and np.std(yp) > 0:
                r = spearmanr(yt, yp).statistic
                if np.isfinite(r):
                    rhos.append(float(r))
            if len(yt) >= 2 and np.sum(yt) > 0:
                ndcgs.append(float(ndcg_score([yt], [yp], k=5)))
            p5s.append(precision_at_k(yt, yp, k=5, threshold=2.0))
        return {
            "mae": float(mean_absolute_error(y, preds)),
            "rmse": float(np.sqrt(mean_squared_error(y, preds))),
            "mean_spearman": float(np.mean(rhos)) if rhos else float("nan"),
            "mean_ndcg_at_5": float(np.mean(ndcgs)) if ndcgs else float("nan"),
            "mean_p_at_5_ge_2": float(np.mean(p5s)) if p5s else float("nan"),
        }

    return {"features": cols, "dummy": metrics(oof_dummy), "heuristic": metrics(bench), "xgb_oof": metrics(oof_xgb)}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--labels-csv", type=Path, default=Path("ml/datasets/production_v1/production_v1_pilot_subset_labeled.csv"))
    p.add_argument("--out-json", type=Path, default=Path("ml/highlight_ranker/reports/prod_v1_timestamp_ablation.json"))
    args = p.parse_args()

    df = pd.read_csv(args.labels_csv)
    df["human_score"] = pd.to_numeric(df["human_score"], errors="coerce")
    df = df.dropna(subset=["human_score"]).copy()

    out = {
        "full_8_feats": eval_set(df, ["start_sec", "end_sec"] + BASE_LEXICAL, add_rel_pos=False),
        "no_timestamps_6_feats": eval_set(df, BASE_LEXICAL, add_rel_pos=False),
        "relative_pos_8_feats": eval_set(df, BASE_LEXICAL, add_rel_pos=True),
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()