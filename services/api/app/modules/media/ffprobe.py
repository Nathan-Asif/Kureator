from dataclasses import dataclass
import json
from pathlib import Path
import subprocess


class MediaInspectionError(Exception):
    """Base error raised when FFprobe inspection fails."""


class FFprobeUnavailableError(MediaInspectionError):
    """Raised when the FFprobe executable cannot be found or executed."""


class FFprobeTimeoutError(MediaInspectionError):
    """Raised when FFprobe exceeds the configured execution timeout."""


class InvalidMediaError(MediaInspectionError):
    """Raised when a file is corrupt, unsupported, or lacks a valid video stream."""


@dataclass(frozen=True)
class VideoProbeMetadata:
    """Structured technical metadata extracted from a video file via FFprobe."""

    duration_seconds: float | None
    width: int
    height: int
    fps: float | None
    video_codec: str
    audio_codec: str | None


def _parse_frame_rate(raw_rate: str | None) -> float | None:
    """Parse FFprobe rational frame rate strings (e.g. '30000/1001' or '30')."""
    if not raw_rate or raw_rate in {"0/0", "N/A"}:
        return None
    if "/" in raw_rate:
        num_str, den_str = raw_rate.split("/", 1)
        try:
            numerator = float(num_str)
            denominator = float(den_str)
        except ValueError:
            return None
        if denominator <= 0 or numerator <= 0:
            return None
        return round(numerator / denominator, 3)
    try:
        value = float(raw_rate)
    except ValueError:
        return None
    return round(value, 3) if value > 0 else None


def _parse_duration(raw_duration: object) -> float | None:
    """Parse a positive duration value in seconds."""
    if raw_duration is None or raw_duration == "N/A":
        return None
    try:
        value = float(raw_duration)
    except (TypeError, ValueError):
        return None
    return round(value, 3) if value >= 0 else None


def probe_video(
    file_path: Path,
    ffprobe_bin: str = "ffprobe",
    timeout_seconds: int = 30,
) -> VideoProbeMetadata:
    """Run FFprobe on a local video file and extract structured stream metadata."""
    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except FileNotFoundError as exc:
        raise FFprobeUnavailableError(
            f"FFprobe executable '{ffprobe_bin}' was not found on this host."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise FFprobeTimeoutError(
            f"FFprobe timed out after {timeout_seconds} seconds while inspecting media."
        ) from exc
    except OSError as exc:
        raise FFprobeUnavailableError(
            f"Failed to execute FFprobe '{ffprobe_bin}': {exc}"
        ) from exc

    if result.returncode != 0:
        detail = (result.stderr or "").strip()
        raise InvalidMediaError(
            f"FFprobe failed to inspect video file (exit code {result.returncode})"
            + (f": {detail}" if detail else ".")
        )

    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise InvalidMediaError("FFprobe returned malformed JSON metadata.") from exc

    streams = payload.get("streams")
    if not isinstance(streams, list) or not streams:
        raise InvalidMediaError("No media streams were detected in the uploaded file.")

    video_stream = next(
        (s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"),
        None,
    )
    if video_stream is None:
        raise InvalidMediaError("Uploaded file does not contain a video stream.")

    width = video_stream.get("width")
    height = video_stream.get("height")
    video_codec = video_stream.get("codec_name")

    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        raise InvalidMediaError("Video stream is missing valid frame dimensions.")
    if not isinstance(video_codec, str) or not video_codec.strip():
        raise InvalidMediaError("Video stream is missing a valid video codec.")

    audio_stream = next(
        (s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"),
        None,
    )
    audio_codec = (
        str(audio_stream.get("codec_name")).strip()
        if audio_stream and audio_stream.get("codec_name")
        else None
    )

    fmt = payload.get("format") if isinstance(payload.get("format"), dict) else {}
    duration_seconds = _parse_duration(fmt.get("duration"))
    if duration_seconds is None:
        duration_seconds = _parse_duration(video_stream.get("duration"))

    fps = _parse_frame_rate(video_stream.get("avg_frame_rate"))
    if fps is None:
        fps = _parse_frame_rate(video_stream.get("r_frame_rate"))

    return VideoProbeMetadata(
        duration_seconds=duration_seconds,
        width=width,
        height=height,
        fps=fps,
        video_codec=video_codec.strip(),
        audio_codec=audio_codec,
    )
