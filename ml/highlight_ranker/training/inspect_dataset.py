
from pathlib import Path
import h5py

DATASET_DIR = (
    Path(__file__).resolve().parents[2]
    / "datasets"
    / "video-summarization-dataset"
)

DATASETS = {
    "TVSum": "eccv16_dataset_tvsum_google_pool5.h5",
    "SumMe": "eccv16_dataset_summe_google_pool5.h5",
    "OVP": "eccv16_dataset_ovp_google_pool5.h5",
    "YouTube": "eccv16_dataset_youtube_google_pool5.h5",
}

def inspect_dataset(name, filename):
    path = DATASET_DIR / filename

    print(f"\n{'=' * 50}")
    print(f"Dataset: {name}")
    print(f"{'=' * 50}")

    with h5py.File(path, "r") as dataset:
        video_ids = list(dataset.keys())
        print("Number of videos:", len(video_ids))

        if not video_ids:
            return

        video_id = video_ids[0]
        video = dataset[video_id]

        print("Example video:", video_id)

        for key in video.keys():
            item = video[key]

            if isinstance(item, h5py.Dataset):
                print(
                    f"{key}: "
                    f"shape={item.shape}, "
                    f"dtype={item.dtype}"
                )
            else:
                print(f"{key}: group")

for name, filename in DATASETS.items():
    inspect_dataset(name, filename)