# ML Overview

Kureator incorporates two custom ML models trained and evaluated offline under `ml/`:

## 1. XGBoost HighlightRanker v1 (`ml/highlight_ranker/`)

- **Purpose**: Scores and ranks candidate video/livestream segments for clip-worthiness.
- **Inputs**: Tabular multimodal features combining audio dynamics, transcript signals, and visual event scores.
- **Artifacts**: Feature definitions (`features/`), training scripts (`training/`), and offline ranking evaluation (`eval/`).

## 2. Kureator Vision v1 (`ml/kureator_vision/`)

- **Purpose**: Fine-tuned specialist visual detector for identifying high-signal visual moments in creator streams and videos.
- **Artifacts**: Fine-tuning pipelines (`training/`) and detection evaluation (`eval/`).

## Dataset Provenance (`ml/datasets/manifests/`)

All training/validation/test splits and dataset provenance records must be tracked via manifests before model training begins.
