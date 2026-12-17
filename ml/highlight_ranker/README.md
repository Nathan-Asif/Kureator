# HighlightRanker (`ml/highlight_ranker`)

XGBoost-based tabular ranking model (**HighlightRanker v1**) for scoring candidate livestream and video segments.

## Structure

- `features/` — Multimodal feature extraction (audio energy, transcript sentiment/density, vision signals)
- `training/` — XGBoost training scripts and hyperparameter configs
- `eval/` — Offline ranking evaluation (precision@k, NDCG, calibration checks)
