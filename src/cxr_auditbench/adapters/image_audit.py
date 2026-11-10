"""Bounded JPEG decoding and byte/pixel fingerprints; never export source paths."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import warnings

from PIL import Image, ImageFile, UnidentifiedImageError


MAX_IMAGE_BYTES = 64 * 1024 * 1024
MAX_IMAGE_PIXELS = 64 * 1024 * 1024


class ImageAuditError(ValueError):
    """A decoding failure safe to include in an aggregate audit log."""


def audit_jpeg(path: Path) -> dict:
    """Verify structure, force full decoding and fingerprint unchanged pixels.

    Pixel hashes bind dimensions and mode to raw decoded bytes. This function
    performs no resizing, orientation correction, color conversion or inference.
    """
    if ImageFile.LOAD_TRUNCATED_IMAGES:
        raise ImageAuditError("Strict JPEG decoding requires truncated-image loading disabled.")
    try:
        with Path(path).open("rb") as stream:
            encoded = stream.read(MAX_IMAGE_BYTES + 1)
    except (OSError, RuntimeError, ValueError):
        raise ImageAuditError("Unable to read the selected image.") from None
    if len(encoded) > MAX_IMAGE_BYTES:
        raise ImageAuditError("Selected image exceeds the encoded-byte limit.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(encoded), formats=("JPEG",)) as image:
                width, height = image.size
                mode = image.mode
                if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                    raise ImageAuditError("Selected image exceeds the decoded-pixel limit.")
                if mode not in ("L", "RGB"):
                    raise ImageAuditError("Only original grayscale or RGB JPEG inputs are supported.")
                image.verify()
            with Image.open(io.BytesIO(encoded), formats=("JPEG",)) as image:
                image.load()
                header = json.dumps(
                    {"width": width, "height": height, "mode": mode},
                    sort_keys=True, separators=(",", ":"),
                ).encode()
                pixel_digest = hashlib.sha256(header + b"\0" + image.tobytes()).hexdigest()
    except ImageAuditError:
        raise
    except (
        OSError, ValueError, UnidentifiedImageError,
        Image.DecompressionBombError, Image.DecompressionBombWarning,
    ):
        raise ImageAuditError("Selected file is not a fully decodable supported JPEG.") from None
    return {
        "encoded_sha256": hashlib.sha256(encoded).hexdigest(),
        "decoded_sha256": pixel_digest,
        "width": width,
        "height": height,
        "mode": mode,
    }
