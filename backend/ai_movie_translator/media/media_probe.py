"""Read upload metadata with FFmpeg's ffprobe executable."""

import subprocess
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError

# ffprobe reports the same format aliases for MP4, QuickTime, 3GP, and MJ2.
_MP4_BRANDS = {"isom", "mp41", "mp42", "avc1", "dash", "M4V"} | {
    f"iso{suffix}" for suffix in "23456789abcd"
}
_NON_MP4_MAJOR_BRANDS = {"qt", "mjp2", "mj2s", "M4A", "M4B", "M4P"}


class InvalidMediaError(ValueError):
    """The upload is unreadable or has an unsupported container or codec."""


class MediaProbeUnavailableError(RuntimeError):
    """ffprobe could not start or did not complete."""


class _Disposition(BaseModel):
    attached_pic: int = 0


class _Stream(BaseModel):
    codec_type: str | None = None
    codec_name: str | None = None
    disposition: _Disposition = Field(default_factory=_Disposition)


class _FormatTags(BaseModel):
    major_brand: str = ""
    compatible_brands: str = ""


class _Format(BaseModel):
    format_name: str
    duration: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    tags: _FormatTags = Field(default_factory=_FormatTags)


class _Metadata(BaseModel):
    format: _Format
    streams: list[_Stream]


def probe_mp4(path: Path) -> float:
    """Validate the container and streams and return the playback duration in seconds."""
    try:
        result = subprocess.run(
            [
                "ffprobe",  # Inspect container and stream metadata.
                "-v",
                "error",  # Write only errors to stderr.
                "-protocol_whitelist",
                "file",  # Limit input access to the local file protocol.
                "-format_whitelist",
                "mov",  # FFmpeg uses this demuxer for MP4 and related containers.
                "-show_entries",  # Select the fields used for validation.
                # Brand tags identify MP4 variants, and attached_pic identifies cover art.
                "format=format_name,duration:format_tags=major_brand,compatible_brands:"
                "stream=codec_type,codec_name:stream_disposition=attached_pic",
                "-of",
                "json",  # Emit structured metadata for parsing.
                "-i",
                str(path.absolute()),  # Probe the staged upload by its absolute path.
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
            check=False,
        )
    except OSError:
        raise MediaProbeUnavailableError("ffprobe could not start. Check your PATH.") from None
    except subprocess.TimeoutExpired:
        raise MediaProbeUnavailableError("ffprobe timed out while reading the upload.") from None

    if result.returncode not in (0, 1):
        raise MediaProbeUnavailableError("ffprobe stopped unexpectedly while reading the upload.")
    if result.returncode != 0 or result.stderr:
        raise InvalidMediaError("Could not read the file as MP4.")
    try:
        metadata = _Metadata.model_validate_json(result.stdout)
    except ValidationError:
        raise InvalidMediaError("Could not read the MP4 metadata or duration.") from None

    container = metadata.format
    major_brand = container.tags.major_brand.strip()
    compatible_brands = container.tags.compatible_brands
    # ffprobe concatenates the four-character compatible brand identifiers.
    brands = {major_brand}
    brands.update(
        compatible_brands[index : index + 4].strip()
        for index in range(0, len(compatible_brands), 4)
    )

    if (
        "mp4" not in container.format_name.split(",")
        or major_brand in _NON_MP4_MAJOR_BRANDS
        or major_brand.startswith(("3g", "3v"))
        or brands.isdisjoint(_MP4_BRANDS)
    ):
        raise InvalidMediaError("The uploaded file must be an MP4 container.")
    
    if not any(
        stream.codec_type == "video"
        and stream.codec_name == "h264"
        and not stream.disposition.attached_pic
        for stream in metadata.streams
    ):
        raise InvalidMediaError("The MP4 must contain an H.264 video stream.")
    
    if not any(
        stream.codec_type == "audio" 
        and stream.codec_name == "aac" 
        for stream in metadata.streams
    ):
        raise InvalidMediaError("The MP4 must contain an AAC audio stream.")
    
    return container.duration
