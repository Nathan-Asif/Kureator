from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HOOK_PATTERNS = re.compile(
    r"\b(why|how|secret|mistake|truth|never|always|actually|nobody|rule|lesson|TLDR)\b",
    re.IGNORECASE,
)


def _extract_segments(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if isinstance(payload.get("segments"), list):
        raw = payload["segments"]
    elif isinstance(payload.get("transcript"), dict) and isinstance(
        payload["transcript"].get("segments"), list
    ):
        raw = payload["transcript"]["segments"]
    else:
        raw = []

    segments: list[dict[str, Any]] = []
    for seg in raw:
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        start = float(seg.get("start", seg.get("start_seconds", 0.0)))
        end = float(seg.get("end", seg.get("end_seconds", start)))
        if end <= start:
            continue
        segments.append({"start": start, "end": end, "text": text})
    segments.sort(key=lambda s: (s["start"], s["end"]))
    return segments


def _build_windows(
    video_id: str,
    segments: list[dict[str, Any]],
    target_min_sec: float = 20.0,
    target_max_sec: float = 40.0,
    step_sec: float = 15.0,
) -> list[dict[str, Any]]:
    if not segments:
        return []
    total_end = max(s["end"] for s in segments)
    if total_end < target_min_sec:
        return []

    rows: list[dict[str, Any]] = []
    cursor = 0.0
    idx = 0

    while cursor + target_min_sec <= total_end:
        win_start = cursor
        win_end = min(cursor + target_max_sec, total_end)
        if win_end - win_start < target_min_sec:
            break

        overlapping = [
            s["text"]
            for s in segments
            if s["end"] > win_start and s["start"] < win_end
        ]
        text = " ".join(overlapping).strip()
        words = text.split()
        word_count = len(words)
        duration_sec = win_end - win_start
        wps = word_count / max(duration_sec, 1e-6)
        hook_hits = len(HOOK_PATTERNS.findall(text))
        q_marks = text.count("?")
        ex_marks = text.count("!")

        # Heuristic benchmark only (never fed into XGBRegressor feature matrix).
        heuristic_bench = (
            min(word_count / 90.0, 1.0) * 0.45
            + min(wps / 3.2, 1.0) * 0.25
            + min(hook_hits / 3.0, 1.0) * 0.20
            + min((q_marks + ex_marks) / 3.0, 1.0) * 0.10
        )

        rows.append(
            {
                "video_id": video_id,
                "candidate_id": f"{video_id}_w{idx:03d}",
                "start_sec": round(win_start, 2),
                "end_sec": round(win_end, 2),
                "duration_sec": round(duration_sec, 2),
                "word_count": word_count,
                "words_per_sec": round(wps, 3),
                "hook_keyword_count": hook_hits,
                "question_count": q_marks,
                "exclamation_count": ex_marks,
                "transcript_snippet": text[:300],
                "human_score": "",
                "is_top_pick": "",
                "baseline_heuristic_score_eval_only": round(heuristic_bench, 4),
            }
        )
        idx += 1
        cursor += step_sec

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Production v1 candidate windows.")
    parser.add_argument(
        "--transcripts-dir",
        type=Path,
        default=Path("ml/datasets/production_v1/transcripts"),
    )
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=Path("ml/datasets/production_v1/production_v1_labels_template.csv"),
    )
    parser.add_argument("--min-sec", type=float, default=20.0)
    parser.add_argument("--max-sec", type=float, default=40.0)
    parser.add_argument("--step-sec", type=float, default=15.0)
    args = parser.parse_args()

    files = sorted(args.transcripts_dir.glob("*.json"))
    if not files:
        raise SystemExit(f"No transcript JSON files found in {args.transcripts_dir}")

    all_rows: list[dict[str, Any]] = []
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        video_id = str(payload.get("video_id") or payload.get("media_id") or path.stem)
        segments = _extract_segments(payload)
        all_rows.extend(
            _build_windows(
                video_id=video_id,
                segments=segments,
                target_min_sec=args.min_sec,
                target_max_sec=args.max_sec,
                step_sec=args.step_sec,
            )
        )

    args.out_csv.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(all_rows)
    df.to_csv(args.out_csv, index=False)
    print(f"Exported {len(df)} candidates across {df['video_id'].nunique()} videos -> {args.out_csv}")


if __name__ == "__main__":
    main()