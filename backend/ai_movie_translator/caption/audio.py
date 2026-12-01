"""Audio windows and timestamped transcription data for caption generation."""

import math
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, Field, field_validator, model_validator

WINDOW_SECONDS = 45.0
PADDING_SECONDS = 3.0
FFMPEG_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class AudioWindow:
    """One caption interval and its padded audio bounds, in media seconds."""

    sequence: int
    start: float
    end: float
    padded_start: float
    padded_end: float


def audio_windows(duration: float) -> Iterator[AudioWindow]:
    """Yield contiguous cores with up to three seconds of audio on each side."""
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Video duration must be finite and positive.")

    for index in range(math.ceil(duration / WINDOW_SECONDS)):
        start = index * WINDOW_SECONDS
        end = min((index + 1) * WINDOW_SECONDS, duration)
        yield AudioWindow(
            sequence=index + 1,
            start=start,
            end=end,
            padded_start=max(0.0, start - PADDING_SECONDS),
            padded_end=min(duration, end + PADDING_SECONDS),
        )


Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]


class _TranscriptSpan(BaseModel):
    start: Seconds
    end: Seconds
    text: str

    @field_validator("text")
    @classmethod
    def _validate_text(cls, text: str) -> str:
        if not text.strip():
            raise ValueError("Transcript text must contain non-whitespace characters.")
        return text

    @model_validator(mode="after")
    def _validate_interval(self) -> Self:
        if self.end <= self.start:
            raise ValueError("Transcript end time must be after its start time.")
        return self


class TranscriptWord(_TranscriptSpan):
    """An aligned word or token within a transcript cue."""


class TranscriptCue(_TranscriptSpan):
    """A timed stretch of speech with optional word alignment."""

    words: list[TranscriptWord] = Field(default_factory=list[TranscriptWord])


class Transcript(BaseModel):
    """The transcribed cues, which may be empty for a silent interval."""

    cues: list[TranscriptCue]


class AudioExtractionError(RuntimeError):
    """Raised when FFmpeg cannot produce an audio window."""


def extract_mp3(video: Path, window: AudioWindow, destination: Path) -> None:
    """Write the first audio track as a mono 16 kHz MP3 on the window clock."""
    duration = window.padded_end - window.padded_start
    command = [
        "ffmpeg",
        "-nostdin",  # Disable interactive input in the background worker.
        "-hide_banner",  # Hide version and build information.
        "-loglevel",
        "error",  # Report errors only.
        "-y",  # Allow reuse of the temporary output path between windows.
        "-ss",
        f"{window.padded_start:.9f}",  # Seek to the padded window's start in the input.
        "-i",
        str(video.resolve()),
        "-map",
        "0:a:0",  # Select the first audio track from the source video.
        "-af",
        # Align audio to the window clock and fill leading or trailing gaps with silence.
        "aresample=async=1:first_pts=0,apad",
        "-t",
        f"{duration:.9f}",  # Limit the output, including silence, to the padded window.
        "-ac",
        "1",  # Downmix to mono.
        "-ar",
        "16000",  # Use a 16 kHz sample rate for transcription.
        "-c:a",
        "libmp3lame",  # Encode the audio with LAME.
        "-b:a",
        "64k",  # Set the audio bitrate to 64 kb/s.
        "-f",
        "mp3",  # Select the MP3 output format explicitly.
        str(destination.resolve()),
    ]
    try:
        subprocess.run(
            command,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=FFMPEG_TIMEOUT_SECONDS,
        )
    except OSError:
        raise AudioExtractionError(
            "FFmpeg could not start. Check that it is installed and on PATH."
        ) from None
    except subprocess.TimeoutExpired:
        raise AudioExtractionError(
            "FFmpeg timed out while extracting a video audio window."
        ) from None
    except subprocess.CalledProcessError:
        raise AudioExtractionError(
            "FFmpeg could not extract audio. Check that the video contains a readable audio track."
        ) from None
