"""Deterministic adapters for exercising the caption pipeline locally."""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NotRequired, TypedDict, cast

from ai_movie_translator.caption.audio import AudioWindow, Transcript, TranscriptCue
from ai_movie_translator.simplifier import CEFRLevel

_DIALOGUE = (
    (1.0, 4.0, "The organizers postponed our departure."),
    (6.0, 8.0, "I can wait."),
    (43.0, 47.0, "We cannot proceed without authorization."),
    (52.0, 54.0, "Stay here."),
)
_REWRITES = {
    "The organizers postponed our departure.": "They moved our trip to a later time.",
    "We cannot proceed without authorization.": "We need permission to go.",
}
_LEVELS = {
    "The organizers postponed our departure.": CEFRLevel.B2,
    "We cannot proceed without authorization.": CEFRLevel.C1,
    "They moved our trip to a later time.": CEFRLevel.A2,
    "We need permission to go.": CEFRLevel.A2,
}


async def mock_transcribe(_audio: Path, _language: str, window: AudioWindow) -> Transcript:
    """Return scripted cues, including a line visible in two overlapping slices."""
    return Transcript(
        cues=[
            TranscriptCue(
                start=max(start, window.padded_start) - window.padded_start,
                end=min(end, window.padded_end) - window.padded_start,
                text=text,
            )
            for start, end, text in _DIALOGUE
            if start < window.padded_end and end > window.padded_start
        ]
    )


async def mock_classify(texts: Sequence[str]) -> list[CEFRLevel]:
    return [_LEVELS.get(text, CEFRLevel.A1) for text in texts]


class _DialogueEntry(TypedDict):
    id: int
    text: str


class _RewriteRequest(TypedDict):
    id: int
    original: NotRequired[str]


class _Prompt(TypedDict):
    dialogue: NotRequired[list[_DialogueEntry]]
    rewrites: list[_RewriteRequest]


class MockRewriteClient:
    """Return scripted rewrites using the same response shape as the LLM client."""

    async def complete(self, *, system: str, prompt: str, schema: Mapping[str, object]) -> str:
        request = cast(_Prompt, json.loads(prompt))
        dialogue = {entry["id"]: entry["text"] for entry in request.get("dialogue", [])}
        rewrites: list[_DialogueEntry] = []
        for item in request["rewrites"]:
            cue_id = item["id"]
            original = item["original"] if "original" in item else dialogue[cue_id]
            rewrites.append({"id": cue_id, "text": _REWRITES.get(original, original)})
        return json.dumps({"rewrites": rewrites})
