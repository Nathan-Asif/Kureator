import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

logger = logging.getLogger(__name__)


class TranscriptionError(Exception):
    """Base error for transcription pipeline failures."""


class TranscriptionUnavailableError(TranscriptionError):
    """Raised when Faster-Whisper is not installed or model loading fails."""


class MissingAudioError(TranscriptionError):
    """Raised when the media file is missing or contains no transcribable audio."""


class TranscriptionFailedError(TranscriptionError):
    """Raised when Faster-Whisper fails during transcription."""


class TranscriptValidationError(TranscriptionError):
    """Raised when produced transcript segments fail structural validation."""


@dataclass(frozen=True)
class TranscribedSegment:
    """Validated timestamped transcript segment."""

    sequence_number: int
    start_seconds: float
    end_seconds: float
    text: str


@dataclass(frozen=True)
class TranscriptionResult:
    """Complete transcription output for a media asset."""

    language: str | None
    language_probability: float | None
    full_text: str
    segments: list[TranscribedSegment]


def validate_segments(raw_segments: list[tuple[float, float, str]]) -> list[TranscribedSegment]:
    """Validate and normalize raw (start, end, text) tuples into ordered segments.

    Raises TranscriptValidationError on negative timestamps or inverted intervals.
    Skips empty/whitespace-only text segments.
    """
    validated: list[TranscribedSegment] = []
    seq = 0
    for start, end, text in raw_segments:
        if start < 0:
            raise TranscriptValidationError(
                f"Segment start_seconds must be >= 0, got {start}."
            )
        if end < start:
            raise TranscriptValidationError(
                f"Segment end_seconds ({end}) must be >= start_seconds ({start})."
            )
        cleaned = " ".join(text.strip().split())
        if not cleaned:
            continue
        validated.append(
            TranscribedSegment(
                sequence_number=seq,
                start_seconds=round(float(start), 3),
                end_seconds=round(float(end), 3),
                text=cleaned,
            )
        )
        seq += 1
    return validated


class WhisperModelManager:
    """Loads and caches a Faster-Whisper model once per worker process."""

    def __init__(self, model_factory: Callable[..., Any] | None = None) -> None:
        self._model_factory = model_factory
        self._cached_key: tuple[str, str, str] | None = None
        self._model: Any = None

    def get_model(self, model_size: str, device: str, compute_type: str) -> Any:
        key = (model_size, device, compute_type)
        if self._model is not None and self._cached_key == key:
            return self._model

        factory = self._model_factory
        if factory is None:
            try:
                from faster_whisper import WhisperModel  # type: ignore[import-not-found]
            except ImportError as exc:
                raise TranscriptionUnavailableError(
                    "faster-whisper is not installed in the worker environment. "
                    "Install services/worker/requirements.txt to enable transcription."
                ) from exc
            factory = WhisperModel

        try:
            self._model = factory(
                model_size,
                device=device,
                compute_type=compute_type,
            )
        except Exception as exc:
            raise TranscriptionUnavailableError(
                f"Failed to load Faster-Whisper model '{model_size}' "
                f"(device={device}, compute_type={compute_type}): {exc}"
            ) from exc

        self._cached_key = key
        return self._model


class TranscriptionProvider(Protocol):
    """Provider interface for local speech-to-text transcription."""

    name: str

    def transcribe(
        self,
        file_path: Path,
        *,
        model_size: str,
        device: str,
        compute_type: str,
        language: str | None,
        beam_size: int,
        vad_filter: bool,
        has_audio_stream: bool | None,
    ) -> TranscriptionResult:
        """Return a validated transcription result for the given local media file."""
        ...


class FasterWhisperProvider:
    """Local Faster-Whisper transcription provider (no paid external services)."""

    name = "faster-whisper"

    def __init__(self, model_manager: WhisperModelManager) -> None:
        self._model_manager = model_manager

    def transcribe(
        self,
        file_path: Path,
        *,
        model_size: str,
        device: str,
        compute_type: str,
        language: str | None,
        beam_size: int,
        vad_filter: bool,
        has_audio_stream: bool | None,
    ) -> TranscriptionResult:
        return transcribe_media_file(
            file_path=file_path,
            model_manager=self._model_manager,
            model_size=model_size,
            device=device,
            compute_type=compute_type,
            language=language,
            beam_size=beam_size,
            vad_filter=vad_filter,
            has_audio_stream=has_audio_stream,
        )


def extract_audio_track(
    file_path: Path,
    output_path: Path,
    ffmpeg_bin: str = "ffmpeg",
    timeout_seconds: int = 120,
) -> Path:
    """Extract a 16 kHz mono WAV audio track with host FFmpeg for transcription."""
    if not file_path.exists() or not file_path.is_file():
        raise MissingAudioError(f"Media file does not exist on disk: {file_path}")

    command = [
        ffmpeg_bin,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(file_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MissingAudioError(f"FFmpeg audio extraction failed: {exc}") from exc

    if completed.returncode != 0 or not output_path.exists():
        stderr = (completed.stderr or "").strip()[:500]
        raise MissingAudioError(f"FFmpeg audio extraction failed: {stderr or 'unknown error'}")
    return output_path


def transcribe_media_file(
    file_path: Path,
    model_manager: WhisperModelManager,
    model_size: str = "base",
    device: str = "cpu",
    compute_type: str = "int8",
    language: str | None = None,
    beam_size: int = 5,
    vad_filter: bool = True,
    has_audio_stream: bool | None = None,
) -> TranscriptionResult:
    """Run Faster-Whisper transcription on a local media file.

    Never downloads models at import/startup; model loading happens lazily on first call
    and is cached in `model_manager` for subsequent jobs in the same worker process.
    """
    if has_audio_stream is False:
        raise MissingAudioError("Media asset has no audio stream to transcribe.")

    if not file_path.exists() or not file_path.is_file():
        raise MissingAudioError(f"Media file does not exist on disk: {file_path}")

    model = model_manager.get_model(
        model_size=model_size,
        device=device,
        compute_type=compute_type,
    )

    try:
        segments_iter, info = model.transcribe(
            str(file_path),
            language=language or None,
            beam_size=beam_size,
            vad_filter=vad_filter,
        )
        raw_segments = [
            (float(seg.start), float(seg.end), str(seg.text))
            for seg in segments_iter
        ]
    except TranscriptValidationError:
        raise
    except Exception as exc:
        msg = str(exc).lower()
        if "no audio" in msg or "audio stream" in msg or "invalid data found" in msg:
            raise MissingAudioError(f"No readable audio stream in media file: {exc}") from exc
        raise TranscriptionFailedError(f"Faster-Whisper transcription failed: {exc}") from exc

    segments = validate_segments(raw_segments)
    full_text = " ".join(seg.text for seg in segments).strip()
    detected_language = getattr(info, "language", None) or language
    language_prob = getattr(info, "language_probability", None)

    return TranscriptionResult(
        language=detected_language,
        language_probability=float(language_prob) if language_prob is not None else None,
        full_text=full_text,
        segments=segments,
    )
