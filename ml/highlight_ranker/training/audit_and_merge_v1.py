from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--template-csv", type=Path, default=Path("ml/datasets/production_v1/production_v1_labels_template.csv"))
    p.add_argument("--pilot-csv", type=Path, default=Path("ml/datasets/production_v1/production_v1_pilot_subset_labeled.csv"))
    p.add_argument("--merged-csv", type=Path, default=Path("ml/datasets/production_v1/production_v1_labels_merged.csv"))
    p.add_argument("--audit-csv", type=Path, default=Path("ml/highlight_ranker/reports/label_audit_queue.csv"))
    p.add_argument("--report-json", type=Path, default=Path("ml/highlight_ranker/reports/prod_v1_audit_parity.json"))
    args = p.parse_args()

    tmpl = pd.read_csv(args.template_csv)
    pilot = pd.read_csv(args.pilot_csv)

    pilot_map = pilot.set_index("candidate_id")[["human_score", "is_top_pick"]]
    merged = tmpl.copy()
    for col in ("human_score", "is_top_pick"):
        if col not in merged.columns:
            merged[col] = np.nan
        mapped = merged["candidate_id"].map(pilot_map[col])
        merged[col] = mapped.combine_first(merged[col])

    args.merged_csv.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(args.merged_csv, index=False)

    # Spot-check queue: extreme pilot scores + diverse videos from remaining unlabeled candidates
    labeled = merged[merged["human_score"].notna()].copy()
    extremes = labeled[labeled["human_score"].isin([0, 3])].groupby("video_id", group_keys=False).head(2)
    unlabeled = merged[merged["human_score"].isna()].copy()
    unlabeled_sample = unlabeled.groupby("video_id", group_keys=False).head(2).head(max(0, 20 - len(extremes)))
    audit = pd.concat([extremes.assign(audit_bucket="pilot_extreme"), unlabeled_sample.assign(audit_bucket="unlabeled_wave2")], ignore_index=True)
    args.audit_csv.parent.mkdir(parents=True, exist_ok=True)
    audit.to_csv(args.audit_csv, index=False)

    # Parity check on labeled rows
    valid = labeled[labeled["baseline_heuristic_score_eval_only"].notna()].copy()
    per_video_counts = valid.groupby("video_id")["candidate_id"].count().to_dict()
    report = {
        "template_rows": int(len(tmpl)),
        "pilot_rows": int(len(pilot)),
        "merged_labeled_rows": int(merged["human_score"].notna().sum()),
        "merged_unlabeled_rows": int(merged["human_score"].isna().sum()),
        "parity_rows_identical_mask": int(len(valid)),
        "videos_with_lt_5_labeled": {k: int(v) for k, v in per_video_counts.items() if v < 5},
        "audit_queue_rows": int(len(audit)),
    }
    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()