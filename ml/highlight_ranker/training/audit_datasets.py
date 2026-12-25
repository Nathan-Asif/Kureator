"""Phase 1: Audit all four Video Summarization HDF5 datasets.

Produces:
  - ml/datasets/manifests/dataset_audit.csv
  - ml/datasets/manifests/dataset_audit_summary.json
Prints a concise terminal summary without discarding invalid records.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
DATASET_DIR = REPO_ROOT / "ml" / "datasets" / "video-summarization-dataset"
MANIFEST_DIR = REPO_ROOT / "ml" / "datasets" / "manifests"

DATASET_FILES: dict[str, str] = {
    "tvsum": "eccv16_dataset_tvsum_google_pool5.h5",
    "summe": "eccv16_dataset_summe_google_pool5.h5",
    "ovp": "eccv16_dataset_ovp_google_pool5.h5",
    "youtube": "eccv16_dataset_youtube_google_pool5.h5",
}


def compute_array_hash(arr: np.ndarray) -> str:
    """Return a short deterministic MD5 hash of a NumPy array's raw bytes."""
    return hashlib.md5(np.ascontiguousarray(arr).tobytes()).hexdigest()[:16]


def classify_label_encoding(values: np.ndarray) -> str:
    """Classify label array as constant, binary, discrete_small, or continuous."""
    finite_vals = values[np.isfinite(values)]
    if finite_vals.size == 0:
        return "all_non_finite"
    unique_vals = np.unique(finite_vals)
    if unique_vals.size == 1:
        return "constant"
    if unique_vals.size == 2 and set(np.round(unique_vals, 6).tolist()).issubset({0.0, 1.0}):
        return "binary_0_1"
    if unique_vals.size <= 10:
        return "discrete_small"
    return "continuous"


def audit_single_video(dataset_name: str, video_id: str, group: h5py.Group) -> dict[str, Any]:
    """Inspect a single HDF5 video group and return audit metadata."""
    keys = sorted(list(group.keys()))
    has_features = "features" in group
    has_gtscore = "gtscore" in group

    n_obs = -1
    feat_dim = -1
    feat_dtype = "missing"
    feat_nan = 0
    feat_inf = 0
    feat_hash = ""

    if has_features:
        features = group["features"][()]
        feat_dtype = str(features.dtype)
        if features.ndim == 2:
            n_obs, feat_dim = int(features.shape[0]), int(features.shape[1])
        else:
            n_obs = int(features.shape[0]) if features.ndim >= 1 else 0
            feat_dim = -1
        feat_nan = int(np.isnan(features).sum())
        feat_inf = int(np.isinf(features).sum())
        feat_hash = compute_array_hash(features)

    score_len = -1
    score_dtype = "missing"
    score_nan = 0
    score_inf = 0
    score_min = float("nan")
    score_max = float("nan")
    score_mean = float("nan")
    score_std = float("nan")
    label_encoding = "missing"

    if has_gtscore:
        gtscore = group["gtscore"][()]
        score_dtype = str(gtscore.dtype)
        score_len = int(gtscore.shape[0]) if gtscore.ndim >= 1 else 0
        score_nan = int(np.isnan(gtscore).sum())
        score_inf = int(np.isinf(gtscore).sum())
        finite_scores = gtscore[np.isfinite(gtscore)]
        if finite_scores.size > 0:
            score_min = float(np.min(finite_scores))
            score_max = float(np.max(finite_scores))
            score_mean = float(np.mean(finite_scores))
            score_std = float(np.std(finite_scores))
        label_encoding = classify_label_encoding(gtscore)

    shape_mismatch = has_features and has_gtscore and (n_obs != score_len)
    has_non_finite = (feat_nan + feat_inf + score_nan + score_inf) > 0
    is_valid = has_features and has_gtscore and (not shape_mismatch) and (not has_non_finite)

    return {
        "dataset_name": dataset_name,
        "video_id": video_id,
        "unique_key": f"{dataset_name}:{video_id}",
        "n_obs": n_obs,
        "feat_dim": feat_dim,
        "feat_dtype": feat_dtype,
        "feat_nan_count": feat_nan,
        "feat_inf_count": feat_inf,
        "feat_hash": feat_hash,
        "score_len": score_len,
        "score_dtype": score_dtype,
        "score_nan_count": score_nan,
        "score_inf_count": score_inf,
        "score_min": round(score_min, 6) if np.isfinite(score_min) else None,
        "score_max": round(score_max, 6) if np.isfinite(score_max) else None,
        "score_mean": round(score_mean, 6) if np.isfinite(score_mean) else None,
        "score_std": round(score_std, 6) if np.isfinite(score_std) else None,
        "label_encoding": label_encoding,
        "shape_mismatch": shape_mismatch,
        "is_valid": is_valid,
        "metadata_keys": ";".join(keys),
    }


def read_readme_excerpt(readme_path: Path, max_chars: int = 2000) -> str:
    """Read bundled readme.txt safely for provenance documentation."""
    if not readme_path.exists():
        return "readme.txt not found."
    return readme_path.read_text(encoding="utf-8", errors="replace").strip()[:max_chars]


def main() -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    missing_files: list[str] = []

    for dataset_name, filename in DATASET_FILES.items():
        path = DATASET_DIR / filename
        if not path.exists():
            missing_files.append(str(path))
            print(f"[WARNING] Missing file: {path}")
            continue

        with h5py.File(path, "r") as h5f:
            for video_id in sorted(h5f.keys()):
                rows.append(audit_single_video(dataset_name, video_id, h5f[video_id]))

    if not rows:
        raise FileNotFoundError(f"No HDF5 dataset files found under {DATASET_DIR}")

    df = pd.DataFrame(rows)
    csv_path = MANIFEST_DIR / "dataset_audit.csv"
    df.to_csv(csv_path, index=False)

    valid_hashes = df[df["feat_hash"] != ""]
    dup_hash_groups = valid_hashes[valid_hashes.duplicated("feat_hash", keep=False)]
    duplicate_records: dict[str, list[str]] = (
        dup_hash_groups.groupby("feat_hash")["unique_key"].apply(list).to_dict()
        if not dup_hash_groups.empty
        else {}
    )

    dataset_summaries: dict[str, Any] = {}
    for name, sub in df.groupby("dataset_name"):
        dataset_summaries[str(name)] = {
            "video_count": int(len(sub)),
            "valid_video_count": int(sub["is_valid"].sum()),
            "invalid_video_count": int((~sub["is_valid"]).sum()),
            "total_observations": int(sub.loc[sub["n_obs"] > 0, "n_obs"].sum()),
            "feature_dims": sorted(sub["feat_dim"].unique().tolist()),
            "label_encodings": sub["label_encoding"].value_counts().to_dict(),
            "score_global_min": float(sub["score_min"].min()) if sub["score_min"].notna().any() else None,
            "score_global_max": float(sub["score_max"].max()) if sub["score_max"].notna().any() else None,
            "score_mean_of_means": round(float(sub["score_mean"].mean()), 6)
            if sub["score_mean"].notna().any()
            else None,
            "shape_mismatches": int(sub["shape_mismatch"].sum()),
            "total_nan_or_inf": int(
                sub["feat_nan_count"].sum()
                + sub["feat_inf_count"].sum()
                + sub["score_nan_count"].sum()
                + sub["score_inf_count"].sum()
            ),
        }

    readme_excerpt = read_readme_excerpt(DATASET_DIR / "readme.txt")
    summary = {
        "total_video_entries": int(len(df)),
        "total_valid_entries": int(df["is_valid"].sum()),
        "total_invalid_entries": int((~df["is_valid"]).sum()),
        "missing_files": missing_files,
        "feature_hash_duplicates": duplicate_records,
        "datasets": dataset_summaries,
        "readme_excerpt": readme_excerpt,
    }

    summary_path = MANIFEST_DIR / "dataset_audit_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== Kureator Dataset Audit Summary ===")
    print(
        f"Total video entries: {summary['total_video_entries']} "
        f"(valid: {summary['total_valid_entries']}, invalid: {summary['total_invalid_entries']})"
    )
    for name, stats in dataset_summaries.items():
        print(
            f"  - {name:8s}: videos={stats['video_count']:2d}, "
            f"valid={stats['valid_video_count']:2d}, "
            f"obs={stats['total_observations']:5d}, "
            f"feat_dims={stats['feature_dims']}, "
            f"score=[{stats['score_global_min']}, {stats['score_global_max']}], "
            f"encodings={stats['label_encodings']}, "
            f"nan/inf={stats['total_nan_or_inf']}"
        )
    print(f"Duplicate feature-matrix hashes found: {len(duplicate_records)}")
    print(f"\nSaved CSV manifest: {csv_path}")
    print(f"Saved JSON summary: {summary_path}")


if __name__ == "__main__":
    main()
