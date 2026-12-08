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
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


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


def audit_png16(path: Path) -> dict:
    """Verify a grayscale 16-bit PNG without reducing its pixel precision."""
    return _audit_grayscale_png(path, 16)


def audit_png8(path: Path) -> dict:
    """Verify the original NIH 8-bit grayscale PNG and fingerprint its pixels."""
    return _audit_grayscale_png(path, 8)


def _audit_grayscale_png(path: Path, expected_bits: int) -> dict:
    allowed_modes = ("L",) if expected_bits == 8 else ("I", "I;16", "I;16B", "I;16L")
    if ImageFile.LOAD_TRUNCATED_IMAGES:
        raise ImageAuditError("Strict PNG decoding requires truncated-image loading disabled.")
    try:
        with Path(path).open("rb") as stream:
            encoded = stream.read(MAX_IMAGE_BYTES + 1)
    except (OSError, RuntimeError, ValueError):
        raise ImageAuditError("Unable to read the selected image.") from None
    if len(encoded) > MAX_IMAGE_BYTES:
        raise ImageAuditError("Selected image exceeds the encoded-byte limit.")
    if (
        len(encoded) < 33 or encoded[:8] != PNG_SIGNATURE
        or int.from_bytes(encoded[8:12], "big") != 13 or encoded[12:16] != b"IHDR"
    ):
        raise ImageAuditError("Expected a structurally valid grayscale PNG.")
    width = int.from_bytes(encoded[16:20], "big")
    height = int.from_bytes(encoded[20:24], "big")
    bit_depth, color_type = encoded[24], encoded[25]
    if (
        width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS
        or bit_depth != expected_bits or color_type != 0
    ):
        raise ImageAuditError("Only bounded grayscale PNG inputs at the declared bit depth are supported.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(encoded), formats=("PNG",)) as image:
                if image.size != (width, height) or image.mode not in allowed_modes:
                    raise ImageAuditError("Decoded PNG mode or dimensions do not match its grayscale header.")
                image.verify()
            with Image.open(io.BytesIO(encoded), formats=("PNG",)) as image:
                image.load()
                low, high = image.getextrema()
                if low < 0 or high > (1 << expected_bits) - 1:
                    raise ImageAuditError("Decoded PNG pixels exceed the declared unsigned range.")
                header = json.dumps(
                    {
                        "width": width, "height": height, "mode": image.mode,
                        "bit_depth": bit_depth, "color_type": color_type,
                    },
                    sort_keys=True, separators=(",", ":"),
                ).encode()
                pixel_digest = hashlib.sha256(header + b"\0" + image.tobytes()).hexdigest()
                mode = image.mode
    except ImageAuditError:
        raise
    except (
        OSError, ValueError, UnidentifiedImageError,
        Image.DecompressionBombError, Image.DecompressionBombWarning,
    ):
        raise ImageAuditError("Selected file is not a fully decodable supported PNG.") from None
    return {
        "encoded_sha256": hashlib.sha256(encoded).hexdigest(),
        "decoded_sha256": pixel_digest,
        "width": width,
        "height": height,
        "mode": mode,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "pixel_min": int(low),
        "pixel_max": int(high),
    }


def audit_image(path: Path, image_format: str) -> dict:
    """Dispatch only explicitly declared supported image formats."""
    if image_format == "jpeg":
        return audit_jpeg(path)
    if image_format == "png8_grayscale":
        return audit_png8(path)
    if image_format == "png16_grayscale":
        return audit_png16(path)
    raise ImageAuditError("Image format is not in the supported audit contract.")
