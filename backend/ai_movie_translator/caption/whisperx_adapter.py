"""Adapt WhisperX segments to the caption worker's audio-window contract."""

from importlib import import_module
from pathlib import Path
from typing import Protocol, TypedDict, cast

from fastapi.concurrency import run_in_threadpool

from ai_movie_translator.caption.audio import AudioWindow, Transcript, TranscriptCue


class TranscriptionError(RuntimeError):
    """A transcription failure with a message suitable for caption job status."""


class _Segment(TypedDict):
    start: float
    end: float
    text: str


class _Transcriber(Protocol):
    def load_audio(self, audioPath: str) -> object: ...

    def transcribe(self, audio: object) -> list[_Segment]: ...


class WhisperXTranscriber:
    """Load one English CPU model on the first uncached slice and reuse it."""

    def __init__(self, model: str) -> None:
        self._model = model
        self._engine: _Transcriber | None = None

    async def __call__(self, audio: Path, language: str, _window: AudioWindow) -> Transcript:
        if language != "en":
            raise TranscriptionError("WhisperX transcription is configured for English.")

        # Model loading and inference are synchronous, so keep them off the event loop.
        return await run_in_threadpool(self._transcribe, audio)

    def _transcribe(self, audio: Path) -> Transcript:
        try:
            if self._engine is None:
                # Import the optional dependencies only when a WhisperX job needs them.
                module = import_module("Transcriber.Transcriber")
                self._engine = cast(
                    _Transcriber, module.Transcriber(modelName=self._model, device="cpu")
                )
            samples = self._engine.load_audio(str(audio))
            segments = self._engine.transcribe(samples)
            # WhisperX starts at zero for each padded MP3. The stitcher adds the video offset.
            return Transcript(
                cues=[
                    TranscriptCue(start=segment["start"], end=segment["end"], text=text)
                    for segment in segments
                    if (text := segment["text"].strip())
                ]
            )
        except ModuleNotFoundError as error:
            raise TranscriptionError(
                "WhisperX dependencies could not be loaded. Install the whisperx extra."
            ) from error
        except Exception as error:
            raise TranscriptionError(
                "WhisperX could not transcribe the audio. Check the FastAPI log for details."
            ) from error
