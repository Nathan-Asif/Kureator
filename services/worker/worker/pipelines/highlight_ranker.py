from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import re
from typing import Any, Protocol

from worker.pipelines.transcribe import TranscribedSegment


SCORING_METHOD = "baseline_heuristic_v1"
GENERATION_ALGORITHM = "sentence_boundary_grouping_v1"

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

FILLER_PHRASES = (
    re.compile(r"\byou know\b", re.IGNORECASE),
    re.compile(r"\bi mean\b", re.IGNORECASE),
)
FILLER_WORDS = frozenset(
    {"um", "uh", "umm", "uhh", "er", "ah", "like", "basically", "kinda", "sorta"}
)

_WORD_RE = re.compile(r"\b[\w']+\b")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\u2026])\s+")
_SENTENCE_END_RE = re.compile(r"[.!?\u2026][\"')\]]?\s*$")


@dataclass(frozen=True)
class HighlightConfig:
    """Configuration for deterministic baseline highlight generation."""

    # Target candidate duration in seconds (used by boundary-aware grouping).
    window_seconds: float = 30.0
    # Retained for backward compatibility; grouping snaps to speech boundaries.
    stride_seconds: float = 10.0
    min_duration_seconds: float = 15.0
    max_duration_seconds: float = 60.0
    pause_threshold_seconds: float = 2.0
    max_overlap_ratio: float = 0.4
    max_candidates: int = 10
    weight_speech_density: float = 0.24
    weight_keyword_signals: float = 0.14
    weight_question_hook: float = 0.10
    weight_sentence_completeness: float = 0.14
    weight_opening_hook: float = 0.16
    weight_qa_pattern: float = 0.10
    weight_duration_fit: float = 0.12
    weight_repetition_filler: float = 0.18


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


class HighlightRanker(Protocol):
    """Ranking strategy interface.

    Custom multimodal models can implement this interface later without changing
    candidate generation, persistence, or API contracts.
    """

    scoring_method: str

    def rank(
        self,
        segments: Sequence[TranscribedSegment],
        config: HighlightConfig | None = None,
        *,
        media_duration_seconds: float | None = None,
    ) -> list[RankedHighlight]:
        ...


def _normalized_weights(cfg: HighlightConfig) -> tuple[dict[str, float], float]:
    raw_positive = {
        "speech_density": max(0.0, cfg.weight_speech_density),
        "keyword_signals": max(0.0, cfg.weight_keyword_signals),
        "question_hook": max(0.0, cfg.weight_question_hook),
        "sentence_completeness": max(0.0, cfg.weight_sentence_completeness),
        "opening_hook": max(0.0, cfg.weight_opening_hook),
        "qa_pattern": max(0.0, cfg.weight_qa_pattern),
        "duration_fit": max(0.0, cfg.weight_duration_fit),
    }
    penalty = max(0.0, cfg.weight_repetition_filler)
    total = sum(raw_positive.values()) + penalty
    if total <= 0.0:
        equal = {
            "speech_density": 1.0,
            "keyword_signals": 1.0,
            "question_hook": 1.0,
            "sentence_completeness": 1.0,
            "opening_hook": 1.0,
            "qa_pattern": 1.0,
            "duration_fit": 1.0,
        }
        return equal, 0.0
    return {k: v / total for k, v in raw_positive.items()}, penalty / total


def _effective_max_duration(cfg: HighlightConfig) -> float:
    return max(cfg.max_duration_seconds, cfg.window_seconds, cfg.min_duration_seconds, 1.0)


def _normalize_segments(
    segments: Sequence[TranscribedSegment],
    media_duration_seconds: float | None,
) -> list[TranscribedSegment]:
    """Drop unusable segments, clamp to the source media duration, and sort deterministically."""
    normalized: list[TranscribedSegment] = []
    seen: set[tuple[float, float, str]] = set()
    for seg in segments:
        text = " ".join((seg.text or "").strip().split())
        if not text:
            continue
        start = max(0.0, float(seg.start_seconds))
        end = float(seg.end_seconds)
        if media_duration_seconds is not None and media_duration_seconds > 0:
            end = min(end, float(media_duration_seconds))
        if end - start <= 1e-6:
            continue
        key = (round(start, 3), round(end, 3), text)
        if key in seen:
            continue
        seen.add(key)
        normalized.append(
            TranscribedSegment(
                sequence_number=seg.sequence_number,
                start_seconds=round(start, 3),
                end_seconds=round(end, 3),
                text=text,
            )
        )
    normalized.sort(key=lambda s: (s.start_seconds, s.end_seconds, s.sequence_number))
    return normalized


def _build_sentence_blocks(
    segments: list[TranscribedSegment],
    pause_threshold_seconds: float,
) -> list[list[TranscribedSegment]]:
    """Split segments on sentence-ending punctuation and speech pauses."""
    blocks: list[list[TranscribedSegment]] = []
    current: list[TranscribedSegment] = []
    for seg in segments:
        if current and (seg.start_seconds - current[-1].end_seconds) >= pause_threshold_seconds:
            blocks.append(current)
            current = []
        current.append(seg)
        if _SENTENCE_END_RE.search(seg.text):
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _split_long_blocks(
    blocks: list[list[TranscribedSegment]],
    max_duration_seconds: float,
) -> list[list[TranscribedSegment]]:
    """Keep each sentence block within the maximum candidate duration where possible."""
    result: list[list[TranscribedSegment]] = []
    for block in blocks:
        current: list[TranscribedSegment] = []
        for seg in block:
            if current and (seg.end_seconds - current[0].start_seconds) > max_duration_seconds:
                result.append(current)
                current = []
            current.append(seg)
        if current:
            result.append(current)
    return result


def _build_windows(
    segments: Sequence[TranscribedSegment],
    cfg: HighlightConfig,
    media_duration_seconds: float | None = None,
) -> list[tuple[float, float, list[TranscribedSegment]]]:
    ordered = _normalize_segments(segments, media_duration_seconds)
    if not ordered:
        return []

    pause = max(0.25, cfg.pause_threshold_seconds)
    min_duration = max(0.5, cfg.min_duration_seconds)
    target = max(min_duration, cfg.window_seconds)
    max_duration = _effective_max_duration(cfg)

    blocks = _split_long_blocks(_build_sentence_blocks(ordered, pause), max_duration)
    if not blocks:
        return []

    windows: list[tuple[float, float, list[TranscribedSegment]]] = []
    seen_bounds: set[tuple[float, float]] = set()
    max_raw_windows = 500

    def _add(group: list[TranscribedSegment]) -> None:
        if not group or len(windows) >= max_raw_windows:
            return
        start = round(group[0].start_seconds, 3)
        end = round(max(seg.end_seconds for seg in group), 3)
        if end - start <= 1e-6:
            return
        bounds = (start, end)
        if bounds in seen_bounds:
            return
        seen_bounds.add(bounds)
        windows.append((start, end, group))

    for i in range(len(blocks)):
        if len(windows) >= max_raw_windows:
            break
        group = list(blocks[i])
        end = group[-1].end_seconds
        j = i + 1
        while j < len(blocks):
            next_block = blocks[j]
            next_start = next_block[0].start_seconds
            next_end = max(seg.end_seconds for seg in next_block)
            if (next_start - end) >= pause:
                break
            if (next_end - group[0].start_seconds) > max_duration:
                break
            group.extend(next_block)
            end = next_end
            j += 1
            if (end - group[0].start_seconds) >= target:
                break
        duration = end - group[0].start_seconds
        if duration >= min_duration:
            _add(group)

    if not windows:
        # Short videos or sparse speech: emit boundary-respecting blocks as candidates
        # only when there is real speech. Never fabricate highlights from silence.
        for block in blocks:
            _add(block)

    return windows


def generate_candidate_windows(
    segments: list[TranscribedSegment],
    window_seconds: float = 30.0,
    stride_seconds: float = 10.0,
    min_duration_seconds: float = 15.0,
    max_duration_seconds: float = 60.0,
    media_duration_seconds: float | None = None,
    pause_threshold_seconds: float = 2.0,
    target_duration_seconds: float | None = None,
) -> list[tuple[float, float, list[TranscribedSegment]]]:
    """Build deduplicated speech-boundary candidate groups from transcript segments."""
    cfg = HighlightConfig(
        window_seconds=target_duration_seconds or window_seconds,
        stride_seconds=stride_seconds,
        min_duration_seconds=min_duration_seconds,
        max_duration_seconds=max_duration_seconds,
        pause_threshold_seconds=pause_threshold_seconds,
    )
    return _build_windows(segments, cfg, media_duration_seconds=media_duration_seconds)


def _score_window(
    start_seconds: float,
    end_seconds: float,
    segments: list[TranscribedSegment],
    weights: dict[str, float],
    penalty_weight: float,
    cfg: HighlightConfig,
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

    # 4. Opening hook: inspect the first sentence / first ~12 words
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
    opening_text = " ".join(words[:12])
    opening_has_pattern = any(pat.search(opening_text) for pat in HOOK_PATTERNS)
    opening_keyword = any(w.lower() in HIGHLIGHT_KEYWORDS for w in words[:12])
    opening_question = "?" in (sentences[0] if sentences else text)
    clean_start = bool(text) and (text[0].isupper() or text[0].isdigit())
    clean_end = bool(text) and text[-1] in ".!?\u2026"
    opening_hook = min(
        1.0,
        (0.25 if clean_start else 0.0)
        + (0.4 if opening_keyword else 0.0)
        + (0.35 if (opening_has_pattern or opening_question) else 0.0),
    )

    # 5. Question-and-answer pattern: a question followed by an answer sentence
    qa_pairs = 0
    for index, sentence in enumerate(sentences[:-1]):
        if "?" in sentence:
            following = _WORD_RE.findall(sentences[index + 1])
            if len(following) >= 3 and "?" not in sentences[index + 1]:
                qa_pairs += 1
    qa_pattern = min(1.0, qa_pairs / 2.0)

    # 6. Informational completeness: clean boundaries, sentence closure, lexical diversity
    sentence_completeness = (0.5 if clean_start else 0.0) + (0.5 if clean_end else 0.0)
    terminal_marks = sum(text.count(mark) for mark in ".!?\u2026")
    expected_sentences = max(1, round(max(1, word_count) / 18.0))
    punctuation_completeness = min(1.0, terminal_marks / expected_sentences)
    content_words = [w.lower() for w in words if len(w) > 3 and w.lower() not in FILLER_WORDS]
    lexical_diversity = (
        len(set(content_words)) / len(content_words) if content_words else 0.0
    )
    informational_completeness = min(
        1.0,
        0.4 * sentence_completeness
        + 0.35 * punctuation_completeness
        + 0.25 * lexical_diversity,
    )

    # 7. Duration fit against configured target range
    min_duration = cfg.min_duration_seconds
    max_duration = _effective_max_duration(cfg)
    if min_duration <= duration <= max_duration:
        duration_fit = 1.0
    elif duration < min_duration:
        duration_fit = max(0.0, duration / max(0.001, min_duration))
    else:
        duration_fit = max(0.0, 1.0 - (duration - max_duration) / max_duration)

    # 8. Repetition and filler penalty
    filler_count = sum(len(pat.findall(text)) for pat in FILLER_PHRASES)
    filler_count += sum(1 for w in lower_words if w in FILLER_WORDS)
    filler_ratio = filler_count / max(1, word_count)
    filler_penalty = min(1.0, filler_ratio * 6.0)
    if content_words:
        repetition_ratio = 1.0 - (len(set(content_words)) / len(content_words))
    else:
        repetition_ratio = 0.0
    repetition_penalty = min(1.0, repetition_ratio * 2.0)
    repetition_filler_penalty = min(
        1.0, 0.6 * filler_penalty + 0.4 * repetition_penalty
    )

    feature_values = {
        "speech_density": speech_density,
        "keyword_signals": keyword_signals,
        "question_hook": question_hook,
        "sentence_completeness": informational_completeness,
        "opening_hook": opening_hook,
        "qa_pattern": qa_pattern,
        "duration_fit": duration_fit,
    }
    positive_score = sum(weights[name] * feature_values[name] for name in feature_values)
    raw_score = positive_score - penalty_weight * repetition_filler_penalty
    score = round(max(0.0, min(1.0, raw_score)), 4)

    reasons: list[str] = [f"{words_per_second:.2f} words/s"]
    if opening_hook >= 0.6:
        reasons.append("strong opening hook")
    if qa_pairs > 0:
        reasons.append(f"{qa_pairs} question-answer pattern(s)")
    if keyword_hits > 0:
        reasons.append(f"{keyword_hits} keyword signal(s)")
    if informational_completeness >= 0.7:
        reasons.append("complete information-dense phrasing")
    if repetition_filler_penalty <= 0.15:
        reasons.append("low filler/repetition")
    elif repetition_filler_penalty >= 0.5:
        reasons.append(f"filler/repetition penalty {repetition_filler_penalty:.2f}")
    reasons.append(f"{duration:.0f}s duration")

    explanation = (
        f"Baseline heuristic score {score:.2f} ({SCORING_METHOD}): "
        + ", ".join(reasons)
        + "."
    )

    features: dict[str, Any] = {
        "algorithm": GENERATION_ALGORITHM,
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
        "opening_hook": round(opening_hook, 4),
        "qa_pairs": qa_pairs,
        "qa_pattern": round(qa_pattern, 4),
        "clean_start": clean_start,
        "clean_end": clean_end,
        "sentence_completeness": round(sentence_completeness, 4),
        "punctuation_completeness": round(punctuation_completeness, 4),
        "lexical_diversity": round(lexical_diversity, 4),
        "informational_completeness": round(informational_completeness, 4),
        "duration_fit": round(duration_fit, 4),
        "filler_count": filler_count,
        "filler_ratio": round(filler_ratio, 4),
        "repetition_ratio": round(repetition_ratio, 4),
        "repetition_filler_penalty": round(repetition_filler_penalty, 4),
        "weights": {k: round(v, 4) for k, v in weights.items()},
        "penalty_weight": round(penalty_weight, 4),
        "scoring_method": SCORING_METHOD,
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


class BaselineHeuristicRanker:
    """Deterministic, explainable heuristic ranker over transcript segments.

    These are heuristic scores, not trained ML predictions.
    """

    scoring_method = SCORING_METHOD

    def rank(
        self,
        segments: Sequence[TranscribedSegment],
        config: HighlightConfig | None = None,
        *,
        media_duration_seconds: float | None = None,
    ) -> list[RankedHighlight]:
        cfg = config or HighlightConfig()
        weights, penalty_weight = _normalized_weights(cfg)
        windows = _build_windows(
            segments, cfg, media_duration_seconds=media_duration_seconds
        )
        if not windows:
            return []

        scored: list[tuple[float, float, float, str, dict[str, Any]]] = []
        for start_s, end_s, win_segs in windows:
            score, explanation, features = _score_window(
                start_s, end_s, win_segs, weights, penalty_weight, cfg
            )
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
                    scoring_method=self.scoring_method,
                    explanation=explanation,
                    features=features,
                )
            )
            if len(selected) >= cfg.max_candidates:
                break

        return selected


def rank_highlights(
    segments: Sequence[TranscribedSegment],
    config: HighlightConfig | None = None,
    *,
    media_duration_seconds: float | None = None,
    ranker: HighlightRanker | None = None,
) -> list[RankedHighlight]:
    """Generate, score, filter for overlap, and deterministically rank highlights."""
    active_ranker = ranker or BaselineHeuristicRanker()
    return active_ranker.rank(
        segments,
        config=config,
        media_duration_seconds=media_duration_seconds,
    )
