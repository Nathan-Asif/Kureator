from dataclasses import dataclass
from pathlib import Path
import textwrap
from typing import Protocol, Sequence


class SegmentLike(Protocol):
    start_seconds: float
    end_seconds: float
    text: str


@dataclass(frozen=True)
class CaptionStyle:
    """Simple configurable styling for ASS burned-in captions."""

    enabled: bool = True
    font_name: str = "Arial"
    font_size: int = 56
    margin_v: int = 160
    max_chars_per_line: int = 28
    max_lines: int = 2
    play_res_x: int = 1080
    play_res_y: int = 1920
    primary_color: str = "&H00FFFFFF"
    outline_color: str = "&H00000000"
    outline: int = 3
    shadow: int = 1


@dataclass(frozen=True)
class CaptionCue:
    """Clip-relative caption cue."""

    start_seconds: float
    end_seconds: float
    text: str


def escape_ass_text(text: str) -> str:
    """Escape text for safe inclusion inside an ASS Dialogue line."""
    normalized = " ".join(text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ").split())
    return (
        normalized.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
    )


def format_ass_timestamp(seconds: float) -> str:
    """Format non-negative seconds as ASS timestamp H:MM:SS.cc."""
    clamped = max(0.0, float(seconds))
    total_centiseconds = int(round(clamped * 100))
    hours, rem = divmod(total_centiseconds, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, centis = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path for use inside an FFmpeg filtergraph argument."""
    posix_path = path.resolve().as_posix()
    return (
        posix_path.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
        .replace(";", "\\;")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def _wrap_text(text: str, max_chars_per_line: int) -> list[str]:
    width = max(8, int(max_chars_per_line))
    lines = textwrap.wrap(
        text,
        width=width,
        break_long_words=True,
        break_on_hyphens=False,
    )
    return lines or [text]


def build_caption_cues(
    segments: Sequence[SegmentLike],
    clip_start_seconds: float,
    clip_end_seconds: float,
    max_chars_per_line: int = 28,
    max_lines: int = 2,
) -> list[CaptionCue]:
    """Convert absolute transcript segments into clip-relative, wrapped caption cues."""
    clip_duration = float(clip_end_seconds) - float(clip_start_seconds)
    if clip_duration <= 0:
        return []

    line_limit = max(1, int(max_lines))
    cues: list[CaptionCue] = []

    for seg in segments:
        seg_start = float(seg.start_seconds)
        seg_end = float(seg.end_seconds)
        if seg_end <= clip_start_seconds or seg_start >= clip_end_seconds:
            continue

        rel_start = max(0.0, seg_start - clip_start_seconds)
        rel_end = min(clip_duration, seg_end - clip_start_seconds)
        if rel_end <= rel_start:
            continue

        cleaned = " ".join(str(seg.text).split())
        if not cleaned:
            continue

        wrapped_lines = _wrap_text(cleaned, max_chars_per_line=max_chars_per_line)
        if len(wrapped_lines) <= line_limit:
            cues.append(
                CaptionCue(
                    start_seconds=round(rel_start, 3),
                    end_seconds=round(rel_end, 3),
                    text="\n".join(wrapped_lines),
                )
            )
            continue

        # Split long segments into sequential multi-line chunks proportional to character length.
        chunks = [
            wrapped_lines[i : i + line_limit]
            for i in range(0, len(wrapped_lines), line_limit)
        ]
        total_chars = sum(len(" ".join(chunk)) for chunk in chunks) or 1
        span = rel_end - rel_start
        cursor = rel_start

        for idx, chunk in enumerate(chunks):
            if idx == len(chunks) - 1:
                chunk_end = rel_end
            else:
                weight = len(" ".join(chunk)) / total_chars
                chunk_end = min(rel_end, cursor + span * weight)

            if chunk_end > cursor:
                cues.append(
                    CaptionCue(
                        start_seconds=round(cursor, 3),
                        end_seconds=round(chunk_end, 3),
                        text="\n".join(chunk),
                    )
                )
            cursor = chunk_end

    return cues


def render_ass_subtitles(cues: Sequence[CaptionCue], style: CaptionStyle) -> str:
    """Render clip-relative CaptionCue items into an ASS subtitle document."""
    safe_font_name = escape_ass_text(style.font_name) or "Arial"
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {style.play_res_x}\n"
        f"PlayResY: {style.play_res_y}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{safe_font_name},{style.font_size},{style.primary_color},"
        f"&H000000FF,{style.outline_color},&H80000000,1,0,0,0,100,100,0,0,1,"
        f"{style.outline},{style.shadow},2,60,60,{style.margin_v},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    dialogue_lines: list[str] = []
    for cue in cues:
        escaped_lines = [escape_ass_text(line) for line in cue.text.splitlines() if line.strip()]
        if not escaped_lines:
            continue
        ass_text = r"\N".join(escaped_lines)
        start_ts = format_ass_timestamp(cue.start_seconds)
        end_ts = format_ass_timestamp(cue.end_seconds)
        dialogue_lines.append(f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,0,,{ass_text}")

    return header + "\n".join(dialogue_lines) + ("\n" if dialogue_lines else "")
