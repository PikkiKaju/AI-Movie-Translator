"""Reconcile caption cues from overlapping audio windows."""

import re
from collections.abc import Sequence

from ai_movie_translator.caption.audio import (
    PADDING_SECONDS,
    AudioWindow,
    Transcript,
    TranscriptCue,
    TranscriptWord,
)


def stitch_window(
    previous_tail: Sequence[TranscriptCue],
    transcript: Transcript,
    window: AudioWindow,
    duration: float,
) -> tuple[list[TranscriptCue], list[TranscriptCue], float]:
    """Return finalized cues, cues held for the next window, and covered video time."""
    # Incoming timestamps are relative to the audio slice. The saved tail uses video time.
    incoming = _absolute_cues(transcript, window, duration)
    remaining = list(previous_tail)
    combined: list[TranscriptCue] = []

    for cue in incoming:
        # Match each previous cue at most once to preserve repeated dialogue near a join.
        match = _match_previous(cue, remaining)
        if match is None:
            combined.append(cue)
        else:
            index, merged = match
            combined.append(merged)
            remaining.pop(index)

    combined.extend(remaining)
    combined.sort(key=lambda cue: (cue.start, cue.end))
    if window.end >= duration:
        # The final window can publish the entire tail because there is no future overlap.
        return combined, [], duration

    # A cue ending inside the next window's left padding can be transcribed twice.
    next_start = window.end - PADDING_SECONDS
    # Publish a chronological prefix so later cues wait behind the first held cue.
    split = next(
        (index for index, cue in enumerate(combined) if cue.end > next_start), len(combined)
    )
    finalized, tail = combined[:split], combined[split:]
    # Coverage stops at the overlap or at the start of unfinished speech, whichever comes first.
    ready_through = min(next_start, tail[0].start) if tail else next_start
    return finalized, tail, ready_through


def _absolute_cues(
    transcript: Transcript, window: AudioWindow, duration: float
) -> list[TranscriptCue]:
    cues: list[TranscriptCue] = []
    last_time = min(window.padded_end, duration)

    for cue in transcript.cues:
        start = window.padded_start + cue.start
        end = min(last_time, window.padded_start + cue.end)
        if end <= start:
            continue

        # Keep word timings inside the cue after clipping it to the slice boundary.
        words: list[TranscriptWord] = []
        for word in cue.words:
            word_start = max(start, window.padded_start + word.start)
            word_end = min(end, window.padded_start + word.end)
            if word_end > word_start:
                words.append(TranscriptWord(start=word_start, end=word_end, text=word.text))

        cues.append(TranscriptCue(start=start, end=end, text=cue.text, words=words))
    return sorted(cues, key=lambda cue: (cue.start, cue.end))


def _match_previous(
    cue: TranscriptCue, previous: Sequence[TranscriptCue]
) -> tuple[int, TranscriptCue] | None:
    best: tuple[int, TranscriptCue] | None = None
    best_overlap = 0.0
    
    for index, old in enumerate(previous):
        # Prefer the match with the greatest shared time if several cues can merge.
        overlap = min(cue.end, old.end) - max(cue.start, old.start)
        if overlap <= best_overlap:
            continue
        merged = _merge_overlap(old, cue, overlap)
        if merged is not None:
            best = (index, merged)
            best_overlap = overlap
    return best


def _tokens(text: str) -> tuple[str, ...]:
    # Normalize case, punctuation, and the two common apostrophe forms when matching words.
    return tuple(re.findall(r"\w+(?:'\w+)*", text.casefold().replace("’", "'")))


def _merge_overlap(old: TranscriptCue, new: TranscriptCue, overlap: float) -> TranscriptCue | None:
    old_tokens, new_tokens = _tokens(old.text), _tokens(new.text)
    start, end = min(old.start, new.start), max(old.end, new.end)
    old_duration, new_duration = old.end - old.start, new.end - new.start
    shorter_duration = min(old_duration, new_duration)

    if old_tokens and old_tokens == new_tokens:
        # Timing agreement distinguishes a duplicate from the same words spoken again.
        edge_delta = min(abs(old.start - new.start), abs(old.end - new.end))
        close_edges = overlap >= shorter_duration / 2 and edge_delta <= 0.4
        mostly_shared = overlap >= max(old_duration, new_duration) * 0.8
        if close_edges or mostly_shared:
            richer = max((old, new), key=lambda cue: (len(cue.words), cue.end - cue.start))
            return TranscriptCue(start=start, end=end, text=richer.text, words=richer.words)

    left, right = sorted((old, new), key=lambda cue: (cue.start, cue.end))
    words = _join_words(left, right)
    if words:
        return TranscriptCue(
            start=start,
            end=end,
            text=" ".join(word.text.strip() for word in words),
            words=words,
        )

    # A clipped phrase can merge into the full cue if the text is contained and the times agree.
    if len(old_tokens) <= len(new_tokens):
        fragment, full, long = old_tokens, new_tokens, new
    else:
        fragment, full, long = new_tokens, old_tokens, old
    if (
        2 <= len(fragment) < len(full)
        and overlap >= shorter_duration * 0.75
        and any(
            full[index : index + len(fragment)] == fragment
            for index in range(len(full) - len(fragment) + 1)
        )
    ):
        return TranscriptCue(start=start, end=end, text=long.text, words=long.words)
    return None


def _join_words(left: TranscriptCue, right: TranscriptCue) -> list[TranscriptWord]:
    if not left.words or not right.words:
        return []

    # WhisperX can omit word timings. Rebuild the text only when the timed words cover it all.
    for cue in (left, right):
        if _tokens(" ".join(word.text for word in cue.words)) != _tokens(cue.text):
            return []

    # Try the longest shared ending and beginning first, then append only the remaining words.
    for size in range(min(len(left.words), len(right.words)), 0, -1):
        overlap_words = zip(left.words[-size:], right.words[:size], strict=True)
        if all(_same_word(old, new) for old, new in overlap_words):
            return [*left.words, *right.words[size:]]
    return []


def _same_word(old: TranscriptWord, new: TranscriptWord) -> bool:
    tokens = _tokens(old.text)
    # Compare midpoints to tolerate small timing shifts between transcription passes.
    old_center = (old.start + old.end) / 2
    new_center = (new.start + new.end) / 2
    return bool(tokens) and tokens == _tokens(new.text) and abs(old_center - new_center) <= 0.3
