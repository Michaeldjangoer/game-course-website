"""Helpers for signed, enrollment-checked lesson video streaming."""

import os
from pathlib import Path

from django.conf import settings
from django.core import signing

STREAM_TOKEN_SALT = "learning.lesson-stream.v1"
TOKEN_SEPARATOR = ":"

VIDEO_CONTENT_TYPES = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
}


def make_stream_token(user, lesson) -> str:
    """Return a timestamped token tied to one learner and one lesson."""
    signer = signing.TimestampSigner(salt=STREAM_TOKEN_SALT)
    payload = f"{user.pk}{TOKEN_SEPARATOR}{lesson.pk}"
    return signer.sign(payload)


def read_stream_token(token: str) -> tuple[int, int] | None:
    """Return ``(user_id, lesson_id)`` for a valid, unexpired token."""
    if not token:
        return None

    signer = signing.TimestampSigner(salt=STREAM_TOKEN_SALT)
    try:
        payload = signer.unsign(token, max_age=settings.LESSON_STREAM_TOKEN_MAX_AGE)
        user_id, lesson_id = payload.split(TOKEN_SEPARATOR)
        return int(user_id), int(lesson_id)
    except (signing.BadSignature, ValueError, TypeError):
        return None


def video_content_type(filename: str) -> str:
    """Return the MIME type for a lesson video, falling back to octet-stream."""
    suffix = Path(filename).suffix.lower()
    return VIDEO_CONTENT_TYPES.get(suffix, "application/octet-stream")


class RangeNotSatisfiable(Exception):
    """Raised when a Range header asks for bytes the file does not have."""


def parse_byte_range(range_header: str | None, file_size: int) -> tuple[int, int] | None:
    """Parse a single ``bytes=`` range.

    Returns an inclusive ``(start, end)`` pair, or ``None`` when the file should
    be sent in full (no header, an unknown unit, or several ranges at once).
    Raises ``RangeNotSatisfiable`` when the requested range cannot be served.
    """
    if not range_header or not range_header.startswith("bytes="):
        return None

    spec = range_header[len("bytes=") :].strip()
    if not spec or "," in spec or "-" not in spec:
        return None

    start_text, end_text = (part.strip() for part in spec.split("-", 1))

    if start_text == "":
        # Suffix range: the last N bytes of the file.
        if not end_text.isdigit() or file_size == 0:
            raise RangeNotSatisfiable
        suffix_length = int(end_text)
        if suffix_length <= 0:
            raise RangeNotSatisfiable
        return max(file_size - suffix_length, 0), file_size - 1

    if not start_text.isdigit():
        raise RangeNotSatisfiable
    start = int(start_text)
    if start >= file_size:
        raise RangeNotSatisfiable

    if end_text == "":
        return start, file_size - 1
    if not end_text.isdigit():
        raise RangeNotSatisfiable
    end = int(end_text)
    if end < start:
        raise RangeNotSatisfiable

    return start, min(end, file_size - 1)


def iter_file_range(file_handle, start: int, length: int):
    """Yield ``length`` bytes from ``file_handle`` starting at ``start``."""
    chunk_size = settings.LESSON_STREAM_CHUNK_SIZE
    try:
        if length <= 0:
            return
        file_handle.seek(start)
        remaining = length
        while remaining > 0:
            chunk = file_handle.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk
    finally:
        file_handle.close()


def file_size_of(file_handle) -> int:
    """Measure an open binary file and leave its position at the start."""
    size = file_handle.seek(0, os.SEEK_END)
    file_handle.seek(0)
    return size
