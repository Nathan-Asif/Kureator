
from pathlib import Path

import h5py
import numpy as np
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = (
    ROOT
    / "datasets"
    / "video-summarization-dataset"
    / "eccv16_dataset_tvsum_google_pool5.h5"
)

with h5py.File(DATASET_PATH, "r") as dataset:
    video = dataset["video_1"]

    features = video["features"][:]
    scores = video["gtscore"][:]
    picks = video["picks"][:]
    n_frames = int(video["n_frames"][()])

print("Features shape:", features.shape)
print("Scores shape:", scores.shape)
print("Original frame count:", n_frames)

print("\nScore statistics:")
print("Minimum:", float(np.min(scores)))
print("Maximum:", float(np.max(scores)))
print("Mean:", float(np.mean(scores)))
print("Standard deviation:", float(np.std(scores)))

print("\nScore percentiles:")
for percentile in [0, 25, 50, 75, 100]:
    value = np.percentile(scores, percentile)
    print(f"{percentile}%: {value:.4f}")

fig, axes = plt.subplots(2, 1, figsize=(12, 7))

axes[0].plot(picks, scores)
axes[0].set_title("TVSum Video 1: Importance Over Time")
axes[0].set_xlabel("Original frame index")
axes[0].set_ylabel("Importance score")

axes[1].hist(scores, bins=20)
axes[1].set_title("Distribution of Importance Scores")
axes[1].set_xlabel("Importance score")
axes[1].set_ylabel("Frequency")

plt.tight_layout()
plt.show()
