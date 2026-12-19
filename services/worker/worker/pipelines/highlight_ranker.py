from dataclasses import dataclass
import re
from typing import Any

from worker.pipelines.transcribe import TranscribedSegment


SCORING_METHOD = "baseline_heuristic_v1"

# Curated high-signal creator & hook keywords (case-insensitive)
HIGHLIGHT_KEYWORDS = frozenset(
    {
        "secret",
        "mistake",
        "never",
        "always",
        "best",
        "worst",
        "crazy",
        "insane",
        "actually",
        "truth",
        "important",
        "tip",
        "tips",
        "hack",
        "reason",
        "problem",
        "solution",
        "why",
        "how",
        "warning",
        "avoid",
        "finally",
        "surprise",
        "surprising",
        "reveal",
    }
)

HOOK_PATTERNS = (
    re.compile(r"\bwhat if\b", re.IGNORECASE),
    re.compile(r"\bdid you know\b", re.IGNORECASE),
    re.compile(r"\bhere(?:'s| is) why\b", re.IGNORECASE),
    re.compile(r"\bhow to\b", re.IGNORECASE),
    re.compile(r"\bthink about\b", re.IGNORECASE),
    re.compile(r"\bhave you ever\b", re.IGNORECASE),
    re.compile(r"\blet me show\b", re.IGNORECASE),
    re.compile(r"\bthe truth is\b", re.IGNORECASE),
)

_WORD_RE = re.compile(r"\b[\w']+\b")


@dataclass(frozen=True)
class HighlightConfig:
    """Configuration for deterministic baseline highlight generation."""

    window_seconds: float = 30.0
    stride_seconds: float = 10.0
    min_duration_seconds: float = 8.0
    max_overlap_ratio: float = 0.4
    max_candidates: int = 10
    weight_speech_density: float = 0.30
    weight_keyword_signals: float = 0.25
    weight_question_hook: float = 0.25
    weight_sentence_completeness: float = 0.20


@dataclass(frozen=True)
class RankedHighlight:
    """Scored, ranked, and explainable highlight candidate."""

    rank: int
    start_seconds: float
    end_seconds: float
    score: float
    scoring_method: str
    explanation: str
    features: dict[str, Any]


def _normalized_weights(cfg: HighlightConfig) -> dict[str, float]:
    raw = {
        "speech_density": max(0.0, cfg.weight_speech_density),
        "keyword_signals": max(0.0, cfg.weight_keyword_signals),
        "question_hook": max(0.0, cfg.weight_question_hook),
        "sentence_completeness": max(0.0, cfg.weight_sentence_completeness),
    }
    total = sum(raw.values())
    if total <= 0.0:
        return {
            "speech_density": 0.25,
            "keyword_signals": 0.25,
            "question_hook": 0.25,
            "sentence_completeness": 0.25,
        }
    return {k: v / total for k, v in raw.items()}


def generate_candidate_windows(
    segments: list[TranscribedSegment],
    window_seconds: float = 30.0,
    stride_seconds: float = 10.0,
    min_duration_seconds: float = 8.0,
) -> list[tuple[float, float, list[TranscribedSegment]]]:
    """Build deduplicated sliding-window segment groups snapped to speech boundaries."""
    if not segments:
        return []

    ordered = sorted(segments, key=lambda s: (s.start_seconds, s.end_seconds, s.sequence_number))
    min_start = ordered[0].start_seconds
    max_end = max(seg.end_seconds for seg in ordered)
    total_span = max_end - min_start

    if total_span <= 0:
        return []

    # If the entire transcript is shorter than min_duration_seconds, emit one full window.
    if total_span < min_duration_seconds:
        return [(min_start, max_end, ordered)]

    stride = max(1.0, stride_seconds)
    win = max(min_duration_seconds, window_seconds)

    windows: list[tuple[float, float, list[TranscribedSegment]]] = []
    seen_bounds: set[tuple[float, float]] = set()

    cursor = min_start
    while cursor < max_end:
        w_end = cursor + win
        included = [
            seg
            for seg in ordered
            if seg.end_seconds > cursor and seg.start_seconds < w_end
        ]
        if included:
            actual_start = round(included[0].start_seconds, 3)
            actual_end = round(max(seg.end_seconds for seg in included), 3)
            duration = actual_end - actual_start
            if duration >= min_duration_seconds and (actual_start, actual_end) not in seen_bounds:
                seen_bounds.add((actual_start, actual_end))
                windows.append((actual_start, actual_end, included))
        if w_end >= max_end:
            break
        cursor += stride

    return windows


def _score_window(
    start_seconds: float,
    end_seconds: float,
    segments: list[TranscribedSegment],
    weights: dict[str, float],
) -> tuple[float, str, dict[str, Any]]:
    duration = max(0.001, end_seconds - start_seconds)
    text = " ".join(seg.text for seg in segments).strip()
    words = _WORD_RE.findall(text)
    word_count = len(words)
    words_per_second = word_count / duration

    # 1. Speech density: 3.0 words/sec (180 wpm) -> 1.0
    speech_density = min(1.0, words_per_second / 3.0)

    # 2. Keyword signals: count matching keywords + exclamation marks
    lower_words = [w.lower() for w in words]
    keyword_hits = sum(1 for w in lower_words if w in HIGHLIGHT_KEYWORDS)
    exclamation_hits = text.count("!")
    keyword_signals = min(1.0, (keyword_hits + 0.5 * exclamation_hits) / 3.0)

    # 3. Question / hook patterns
    question_count = text.count("?")
    hook_hits = sum(1 for pat in HOOK_PATTERNS if pat.search(text))
    question_hook = min(1.0, (question_count * 0.5) + (hook_hits * 0.5))

    # 4. Sentence completeness (starts cleanly and ends with terminal punctuation)
    clean_start = bool(text) and (text[0].isupper() or text[0].isdigit())
    clean_end = bool(text) and text[-1] in ".!?"
    sentence_completeness = (0.5 if clean_start else 0.0) + (0.5 if clean_end else 0.0)

    raw_score = (
        weights["speech_density"] * speech_density
        + weights["keyword_signals"] * keyword_signals
        + weights["question_hook"] * question_hook
        + weights["sentence_completeness"] * sentence_completeness
    )
    score = round(max(0.0, min(1.0, raw_score)), 4)

    reasons: list[str] = [f"{words_per_second:.2f} words/s"]
    if keyword_hits > 0:
        reasons.append(f"{keyword_hits} keyword signal(s)")
    if question_count > 0 or hook_hits > 0:
        reasons.append(f"{question_count} question(s), {hook_hits} hook pattern(s)")
    if clean_end:
        reasons.append("complete ending punctuation")

    explanation = (
        f"Baseline heuristic score {score:.2f} ({SCORING_METHOD}): "
        + ", ".join(reasons)
        + "."
    )

    features: dict[str, Any] = {
        "duration_seconds": round(duration, 3),
        "word_count": word_count,
        "words_per_second": round(words_per_second, 4),
        "speech_density": round(speech_density, 4),
        "keyword_hits": keyword_hits,
        "exclamation_hits": exclamation_hits,
        "keyword_signals": round(keyword_signals, 4),
        "question_count": question_count,
        "hook_hits": hook_hits,
        "question_hook": round(question_hook, 4),
        "clean_start": clean_start,
        "clean_end": clean_end,
        "sentence_completeness": round(sentence_completeness, 4),
        "weights": {k: round(v, 4) for k, v in weights.items()},
        "score": score,
    }
    return score, explanation, features


def _overlap_ratio(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    if inter <= 0.0:
        return 0.0
    min_dur = min(a_end - a_start, b_end - b_start)
    if min_dur <= 0.0:
        return 0.0
    return inter / min_dur


def rank_highlights(
    segments: list[TranscribedSegment],
    config: HighlightConfig | None = None,
) -> list[RankedHighlight]:
    """Generate, score, filter for overlap, and deterministically rank highlights."""
    cfg = config or HighlightConfig()
    weights = _normalized_weights(cfg)
    windows = generate_candidate_windows(
        segments=segments,
        window_seconds=cfg.window_seconds,
        stride_seconds=cfg.stride_seconds,
        min_duration_seconds=cfg.min_duration_seconds,
    )
    if not windows:
        return []

    scored: list[tuple[float, float, float, str, dict[str, Any]]] = []
    for start_s, end_s, win_segs in windows:
        score, explanation, features = _score_window(start_s, end_s, win_segs, weights)
        scored.append((score, start_s, end_s, explanation, features))

    # Deterministic sort: highest score first, then earliest start, then shortest end
    scored.sort(key=lambda item: (-item[0], item[1], item[2]))

    selected: list[RankedHighlight] = []
    for score, start_s, end_s, explanation, features in scored:
        if any(
            _overlap_ratio(start_s, end_s, chosen.start_seconds, chosen.end_seconds)
            > cfg.max_overlap_ratio
            for chosen in selected
        ):
            continue
        selected.append(
            RankedHighlight(
                rank=len(selected) + 1,
                start_seconds=start_s,
                end_seconds=end_s,
                score=score,
                scoring_method=SCORING_METHOD,
                explanation=explanation,
                features=features,
            )
        )
        if len(selected) >= cfg.max_candidates:
            break

    return selected
