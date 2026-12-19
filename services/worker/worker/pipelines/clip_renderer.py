from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import tempfile

from worker.pipelines.captions import escape_ffmpeg_filter_path


class ClipRenderError(RuntimeError):
    """Raised when FFmpeg vertical clip rendering fails."""


class FFmpegUnavailableError(ClipRenderError):
    """Raised when the configured FFmpeg binary is missing or cannot execute."""


@dataclass(frozen=True)
class ClipRenderRequest:
    """Parameters for rendering a single vertical MP4 clip with optional ASS captions."""

    input_path: Path
    output_path: Path
    start_seconds: float
    end_seconds: float
    width: int = 1080
    height: int = 1920
    has_audio: bool = True
    ass_subtitle_path: Path | None = None
    ffmpeg_bin: str = "ffmpeg"
    timeout_seconds: int = 300
    crf: int = 23
    preset: str = "medium"
    audio_bitrate: str = "128k"


@dataclass(frozen=True)
class ClipRenderResult:
    """Metadata produced after a successful FFmpeg clip render."""

    output_path: Path
    duration_seconds: float
    width: int
    height: int
    file_size_bytes: int
    captions_applied: bool


def _sanitize_ffmpeg_error(stderr: str) -> str:
    """Strip filesystem paths from FFmpeg stderr before persisting user-facing error text."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    tail = " | ".join(lines[-4:]) if lines else "FFmpeg exited with a non-zero status."
    # Redact Windows drive paths and POSIX absolute paths
    sanitized = re.sub(r"[A-Za-z]:\\[^\s'\"]+", "<path>", tail)
    sanitized = re.sub(r"(?<!\w)/(?:[^\s'\"/]+/)+[^\s'\"]*", "<path>", sanitized)
    return sanitized[:500]


def build_video_filter(width: int, height: int, ass_subtitle_path: Path | None = None) -> str:
    """Build the FFmpeg video filtergraph for 9:16 center-crop and optional ASS burn-in."""
    filters = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase",
        f"crop={width}:{height}",
        "setsar=1",
    ]
    if ass_subtitle_path is not None:
        escaped_path = escape_ffmpeg_filter_path(ass_subtitle_path)
        filters.append(f"ass='{escaped_path}'")
    return ",".join(filters)


def build_ffmpeg_command(request: ClipRenderRequest, target_output_path: Path) -> list[str]:
    """Build a safe subprocess argument list for FFmpeg vertical MP4 rendering."""
    duration = request.end_seconds - request.start_seconds
    if duration <= 0:
        raise ClipRenderError("Clip duration must be positive.")

    vf = build_video_filter(
        width=request.width,
        height=request.height,
        ass_subtitle_path=request.ass_subtitle_path,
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

    if request.has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", request.audio_bitrate])
    else:
        cmd.append("-an")

    cmd.extend(["-movflags", "+faststart", str(target_output_path)])
    return cmd


def render_vertical_clip(
    request: ClipRenderRequest,
    ass_content: str | None = None,
) -> ClipRenderResult:
    """Render a 9:16 MP4 clip using FFmpeg, cleaning up partial outputs on failure."""
    if not request.input_path.exists() or not request.input_path.is_file():
        raise ClipRenderError("Source media file is unavailable for rendering.")

    duration = request.end_seconds - request.start_seconds
    if duration <= 0 or request.start_seconds < 0:
        raise ClipRenderError("Invalid clip trim bounds.")

    request.output_path.parent.mkdir(parents=True, exist_ok=True)
    part_output = request.output_path.with_name(f"{request.output_path.stem}.part.mp4")

    temp_ass_path: Path | None = None
    effective_request = request

    try:
        if ass_content:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".ass",
                delete=False,
            ) as tmp_ass:
                tmp_ass.write(ass_content)
                temp_ass_path = Path(tmp_ass.name)

            effective_request = ClipRenderRequest(
                input_path=request.input_path,
                output_path=request.output_path,
                start_seconds=request.start_seconds,
                end_seconds=request.end_seconds,
                width=request.width,
                height=request.height,
                has_audio=request.has_audio,
                ass_subtitle_path=temp_ass_path,
                ffmpeg_bin=request.ffmpeg_bin,
                timeout_seconds=request.timeout_seconds,
                crf=request.crf,
                preset=request.preset,
                audio_bitrate=request.audio_bitrate,
            )

        cmd = build_ffmpeg_command(effective_request, target_output_path=part_output)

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
            raise ClipRenderError(f"FFmpeg render failed: {_sanitize_ffmpeg_error(proc.stderr or '')}")

        if not part_output.exists() or part_output.stat().st_size == 0:
            raise ClipRenderError("FFmpeg completed without producing a valid output MP4.")

        part_output.replace(request.output_path)
        file_size = request.output_path.stat().st_size

        return ClipRenderResult(
            output_path=request.output_path,
            duration_seconds=duration,
            width=request.width,
            height=request.height,
            file_size_bytes=file_size,
            captions_applied=bool(ass_content),
        )
    except Exception:
        part_output.unlink(missing_ok=True)
        request.output_path.unlink(missing_ok=True)
        raise
    finally:
        if temp_ass_path is not None:
            temp_ass_path.unlink(missing_ok=True)
