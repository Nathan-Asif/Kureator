from dataclasses import dataclass
from pathlib import Path
import re
import subprocess

from worker.pipelines.captions import escape_ffmpeg_filter_path
from worker.pipelines.clip_renderer import (
    ClipRenderError,
    FFmpegUnavailableError,
    _sanitize_ffmpeg_error,
)

_SAFE_WATERMARK_RE = re.compile(r"[^A-Za-z0-9 _.-]+")
_WATERMARK_FONT_CANDIDATES = (
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
)


def detect_watermark_font_file() -> Path | None:
    """Return an existing host font file for drawtext so watermarking avoids fontconfig."""
    for candidate in _WATERMARK_FONT_CANDIDATES:
        path = Path(candidate)
        if path.exists() and path.is_file():
            return path
    return None


@dataclass(frozen=True)
class ClipExportRequest:
    """Parameters for exporting a highlight as an aspect-preserving MP4 clip."""

    input_path: Path
    output_path: Path
    start_seconds: float
    end_seconds: float
    width: int
    height: int
    has_audio: bool = True
    watermark: bool = True
    watermark_text: str = "Kureator"
    watermark_font_file: Path | None = None
    ffmpeg_bin: str = "ffmpeg"
    timeout_seconds: int = 300
    crf: int = 20
    preset: str = "medium"
    audio_bitrate: str = "128k"


@dataclass(frozen=True)
class ClipExportResult:
    """Metadata produced after a successful FFmpeg highlight export."""

    output_path: Path
    duration_seconds: float
    width: int
    height: int
    file_size_bytes: int
    watermark_applied: bool


def sanitize_watermark_text(text: str | None) -> str:
    """Keep watermark text free of FFmpeg filtergraph special characters."""
    cleaned = _SAFE_WATERMARK_RE.sub("", text or "").strip()
    return cleaned[:48] or "Kureator"


def build_export_video_filter(
    width: int,
    height: int,
    *,
    watermark: bool = False,
    watermark_text: str = "Kureator",
    watermark_font_file: Path | None = None,
) -> str:
    """Build an aspect-preserving scale filter with an optional bottom-right watermark."""
    filters = [
        f"scale={width}:{height}:flags=lanczos",
        "setsar=1",
    ]
    if watermark:
        safe_text = sanitize_watermark_text(watermark_text)
        font_size = max(18, int(round(height * 0.035)))
        font_file = watermark_font_file or detect_watermark_font_file()
        fontfile_option = ""
        if font_file is not None:
            escaped_font = escape_ffmpeg_filter_path(font_file)
            fontfile_option = f"fontfile='{escaped_font}':"
        filters.append(
            "drawtext="
            f"{fontfile_option}text='{safe_text}':"
            "x=w-tw-24:y=h-th-24:"
            f"fontsize={font_size}:"
            "fontcolor=white@0.85:"
            "borderw=2:"
            "bordercolor=black@0.45"
        )
    return ",".join(filters)


def build_export_ffmpeg_command(
    request: ClipExportRequest,
    target_output_path: Path,
) -> list[str]:
    """Build a safe subprocess argument list for highlight MP4 export."""
    duration = request.end_seconds - request.start_seconds
    if duration <= 0:
        raise ClipRenderError("Clip duration must be positive.")
    if request.width <= 0 or request.height <= 0 or request.width % 2 != 0 or request.height % 2 != 0:
        raise ClipRenderError("Clip output dimensions must be positive even numbers.")

    vf = build_export_video_filter(
        request.width,
        request.height,
        watermark=request.watermark,
        watermark_text=request.watermark_text,
        watermark_font_file=request.watermark_font_file,
    )

    cmd = [
        request.ffmpeg_bin,
        "-y",
        "-ss",
        f"{request.start_seconds:.3f}",
        "-i",
        str(request.input_path),
        "-t",
        f"{duration:.3f}",
        "-map",
        "0:v:0",
    ]
    if request.has_audio:
        cmd.extend(["-map", "0:a:0?"])
    cmd.extend(
        [
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            request.preset,
            "-crf",
            str(request.crf),
            "-pix_fmt",
            "yuv420p",
        ]
    )
    if request.has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", request.audio_bitrate])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(target_output_path)])
    return cmd


def render_export_clip(request: ClipExportRequest) -> ClipExportResult:
    """Render a highlight MP4 atomically, cleaning partial outputs on failure."""
    if not request.input_path.exists() or not request.input_path.is_file():
        raise ClipRenderError("Source media file is unavailable for rendering.")

    duration = request.end_seconds - request.start_seconds
    if duration <= 0 or request.start_seconds < 0:
        raise ClipRenderError("Invalid clip trim bounds.")

    request.output_path.parent.mkdir(parents=True, exist_ok=True)
    part_output = request.output_path.with_name(f"{request.output_path.stem}.part.mp4")

    try:
        cmd = build_export_ffmpeg_command(request, target_output_path=part_output)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=request.timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise FFmpegUnavailableError(
                "FFmpeg binary was not found. Install FFmpeg and ensure it is on PATH."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ClipRenderError(
                f"FFmpeg rendering timed out after {request.timeout_seconds} seconds."
            ) from exc
        except OSError as exc:
            raise FFmpegUnavailableError("FFmpeg failed to start.") from exc

        if proc.returncode != 0:
            raise ClipRenderError(
                f"FFmpeg render failed: {_sanitize_ffmpeg_error(proc.stderr or '')}"
            )

        if not part_output.exists() or part_output.stat().st_size == 0:
            raise ClipRenderError("FFmpeg completed without producing a valid output MP4.")

        part_output.replace(request.output_path)
        file_size = request.output_path.stat().st_size

        return ClipExportResult(
            output_path=request.output_path,
            duration_seconds=duration,
            width=request.width,
            height=request.height,
            file_size_bytes=file_size,
            watermark_applied=request.watermark,
        )
    except Exception:
        part_output.unlink(missing_ok=True)
        request.output_path.unlink(missing_ok=True)
        raise
