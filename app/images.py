"""Validation of the one screenshot a /review request may carry.

    parse_image(value) -> (Screenshot, None) | (None, reason)

The image arrives as a data URL ("data:image/png;base64,...") inside the JSON body.
It is checked, never decoded into pixels: the server does not open the image with an
image library, so a malformed or decompression-bomb file cannot hurt it. The model
provider receives exactly the data URL that passed these checks.

Checks
    * a data URL with base64 payload and a declared type in config.IMAGE_TYPES
    * the payload decodes and is at most config.MAX_IMAGE_BYTES
    * the file signature (magic bytes) matches the declared type, so a renamed
      file or arbitrary data is rejected before any model call is paid for

Privacy: nothing here logs, caches or writes the image. The Screenshot object lives
only for the request; log lines carry the size in KB and nothing else.
"""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass

from app import config

_DATA_URL = re.compile(r"^data:(image/[a-z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)$", re.IGNORECASE)


def _signature_ok(mime, head):
    if mime == "image/png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/jpeg":
        return head.startswith(b"\xff\xd8\xff")
    if mime == "image/webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return False


@dataclass(frozen=True)
class Screenshot:
    data_url: str
    mime: str
    size: int          # decoded bytes

    def __repr__(self):   # never print the payload, even by accident
        return f"Screenshot({self.mime}, {self.size} bytes)"


def parse_image(value):
    """(Screenshot, None) when value is an acceptable image, else (None, reason)."""
    if not isinstance(value, str) or not value.strip():
        return None, "image must be a data URL string."
    match = _DATA_URL.match(value.strip())
    if not match:
        return None, "image must be a base64 data URL (data:image/png;base64,...)."
    mime = match.group(1).lower()
    if mime == "image/jpg":
        mime = "image/jpeg"
    if mime not in config.IMAGE_TYPES:
        return None, "image must be a PNG, JPEG or WebP file."
    encoded = re.sub(r"\s+", "", match.group(2))
    # Reject before decoding when the encoded size alone proves it is too large.
    if len(encoded) * 3 // 4 > config.MAX_IMAGE_BYTES + 3:
        return None, f"image must be at most {config.MAX_IMAGE_BYTES // (1024 * 1024)} MB."
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None, "image is not valid base64 data."
    if not raw:
        return None, "image is empty."
    if len(raw) > config.MAX_IMAGE_BYTES:
        return None, f"image must be at most {config.MAX_IMAGE_BYTES // (1024 * 1024)} MB."
    if not _signature_ok(mime, raw[:16]):
        return None, "image content does not match its declared file type."
    return Screenshot(data_url=f"data:{mime};base64,{encoded}", mime=mime, size=len(raw)), None
