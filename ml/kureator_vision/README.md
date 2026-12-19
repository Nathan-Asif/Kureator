# Kureator Vision (`ml/kureator_vision`)

Fine-tuned specialist visual detector (**Kureator Vision v1**) for identifying high-signal visual events in creator streams and videos.

Training runs offline either locally (GPU) or on Google Colab, with dataset manifests tracked in `ml/datasets/manifests/`.

## Structure

- `training/` — Fine-tuning scripts, Colab notebooks, and experiment configurations
- `eval/` — Detection evaluation metrics and error analysis
