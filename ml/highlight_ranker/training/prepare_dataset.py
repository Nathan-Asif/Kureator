"""Phase 2: Prepare TVSum dataset with strict video-grouped splits.

Produces:
  - ml/datasets/manifests/tvsum_splits.json
  - ml/datasets/manifests/tvsum_stats.json
  - ml/highlight_ranker/artifacts/tvsum_prepared.npz
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
TVSUM_PATH = (
    REPO_ROOT
    / "ml"
    / "datasets"
    / "video-summarization-dataset"
    / "eccv16_dataset_tvsum_google_pool5.h5"
)
MANIFEST_DIR = REPO_ROOT / "ml" / "datasets" / "manifests"
ARTIFACTS_DIR = REPO_ROOT / "ml" / "highlight_ranker" / "artifacts"

RANDOM_SEED = 42
TRAIN_FRAC = 0.70
VAL_FRAC = 0.14


def split_video_ids(
    video_ids: list[str],
    seed: int = RANDOM_SEED,
    train_frac: float = TRAIN_FRAC,
    val_frac: float = VAL_FRAC,
) -> dict[str, list[str]]:
    """Deterministically partition video IDs into disjoint train/val/test lists."""
    rng = np.random.default_rng(seed)
    ids = np.array(sorted(video_ids))
    rng.shuffle(ids)

    n = len(ids)
    n_train = int(round(n * train_frac))
    n_val = int(round(n * val_frac))

    train_ids = sorted(ids[:n_train].tolist())
    val_ids = sorted(ids[n_train : n_train + n_val].tolist())
    test_ids = sorted(ids[n_train + n_val :].tolist())

    assert set(train_ids).isdisjoint(val_ids), "Leakage between train and val!"
    assert set(train_ids).isdisjoint(test_ids), "Leakage between train and test!"
    assert set(val_ids).isdisjoint(test_ids), "Leakage between val and test!"
    assert len(train_ids) + len(val_ids) + len(test_ids) == n

    return {"train": train_ids, "val": val_ids, "test": test_ids}


def load_tvsum(h5_path: Path) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Load and validate all TVSum video features and gtscore labels."""
    if not h5_path.exists():
        raise FileNotFoundError(f"TVSum HDF5 file not found: {h5_path}")

    features_by_vid: dict[str, np.ndarray] = {}
    scores_by_vid: dict[str, np.ndarray] = {}

    with h5py.File(h5_path, "r") as h5f:
        for vid in sorted(h5f.keys()):
            grp = h5f[vid]
            if "features" not in grp or "gtscore" not in grp:
                raise ValueError(f"TVSum {vid} missing 'features' or 'gtscore'.")
            X = np.asarray(grp["features"][()], dtype=np.float32)
            y = np.asarray(grp["gtscore"][()], dtype=np.float32)

            if X.ndim != 2 or y.ndim != 1 or X.shape[0] != y.shape[0]:
                raise ValueError(f"Shape mismatch in {vid}: X={X.shape}, y={y.shape}")
            if not np.isfinite(X).all() or not np.isfinite(y).all():
                raise ValueError(f"Non-finite values detected in {vid}")

            features_by_vid[vid] = X
            scores_by_vid[vid] = y

    return features_by_vid, scores_by_vid


def stack_split(
    video_ids: list[str],
    features_by_vid: dict[str, np.ndarray],
    scores_by_vid: dict[str, np.ndarray],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Stack videos in a split into flat arrays while preserving video_id and obs_idx."""
    X_list, y_list, vid_list, idx_list = [], [], [], []
    for vid in video_ids:
        X = features_by_vid[vid]
        y = scores_by_vid[vid]
        n_obs = X.shape[0]
        X_list.append(X)
        y_list.append(y)
        vid_list.append(np.full(n_obs, vid, dtype=object))
        idx_list.append(np.arange(n_obs, dtype=np.int32))

    return (
        np.vstack(X_list).astype(np.float32),
        np.concatenate(y_list).astype(np.float32),
        np.concatenate(vid_list).astype(str),
        np.concatenate(idx_list).astype(np.int32),
    )


def summarize_split(y: np.ndarray, video_ids: list[str]) -> dict[str, Any]:
    """Compute label statistics for one split."""
    return {
        "video_count": len(video_ids),
        "observation_count": int(y.shape[0]),
        "score_min": round(float(np.min(y)), 6),
        "score_max": round(float(np.max(y)), 6),
        "score_mean": round(float(np.mean(y)), 6),
        "score_std": round(float(np.std(y)), 6),
    }


def main() -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    features_by_vid, scores_by_vid = load_tvsum(TVSUM_PATH)
    video_ids = sorted(features_by_vid.keys())
    splits = split_video_ids(video_ids, seed=RANDOM_SEED)

    X_train, y_train, v_train, i_train = stack_split(splits["train"], features_by_vid, scores_by_vid)
    X_val, y_val, v_val, i_val = stack_split(splits["val"], features_by_vid, scores_by_vid)
    X_test, y_test, v_test, i_test = stack_split(splits["test"], features_by_vid, scores_by_vid)

    splits_manifest = {
        "dataset_name": "tvsum",
        "source_file": TVSUM_PATH.name,
        "split_strategy": "video_grouped_random",
        "random_seed": RANDOM_SEED,
        "note": (
            "TVSum has 50 videos; no official benchmark split is bundled in the HDF5 file. "
            "Use this held-out split with 5-fold GroupKFold on train/val for model selection."
        ),
        "splits": splits,
    }
    splits_path = MANIFEST_DIR / "tvsum_splits.json"
    splits_path.write_text(json.dumps(splits_manifest, indent=2), encoding="utf-8")

    stats_manifest = {
        "dataset_name": "tvsum",
        "feature_dim": int(X_train.shape[1]),
        "preprocessing": "none (original float32 Google Pool5 features and gtscore)",
        "train": summarize_split(y_train, splits["train"]),
        "val": summarize_split(y_val, splits["val"]),
        "test": summarize_split(y_test, splits["test"]),
    }
    stats_path = MANIFEST_DIR / "tvsum_stats.json"
    stats_path.write_text(json.dumps(stats_manifest, indent=2), encoding="utf-8")

    npz_path = ARTIFACTS_DIR / "tvsum_prepared.npz"
    np.savez_compressed(
        npz_path,
        X_train=X_train,
        y_train=y_train,
        video_id_train=v_train,
        obs_idx_train=i_train,
        X_val=X_val,
        y_val=y_val,
        video_id_val=v_val,
        obs_idx_val=i_val,
        X_test=X_test,
        y_test=y_test,
        video_id_test=v_test,
        obs_idx_test=i_test,
    )

    print("\n=== TVSum Preparation Complete ===")
    for split_name in ("train", "val", "test"):
        s = stats_manifest[split_name]
        print(
            f"  - {split_name:5s}: videos={s['video_count']:2d}, "
            f"obs={s['observation_count']:5d}, "
            f"score=[{s['score_min']}, {s['score_max']}], "
            f"mean={s['score_mean']:.4f}, std={s['score_std']:.4f}"
        )
    print(f"\nSaved split manifest: {splits_path}")
    print(f"Saved stats manifest: {stats_path}")
    print(f"Saved prepared NPZ:   {npz_path}")


if __name__ == "__main__":
    main()
