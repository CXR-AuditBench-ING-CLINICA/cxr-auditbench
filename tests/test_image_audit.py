"""JPEG audit checks with generated pixels and temporary local files only."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageFile

from cxr_auditbench.adapters.image_audit import ImageAuditError, audit_jpeg, audit_png16


class ImageAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "patient99999-secret-view.jpg"
        self.png_path = self.root / "patient99999-secret-view.png"

    def jpeg_bytes(self, mode="L", size=(8, 6), color=128):
        buffer = io.BytesIO()
        with Image.new(mode, size, color=color) as image:
            image.save(buffer, format="JPEG", quality=95)
        return buffer.getvalue()

    def write_jpeg(self, **kwargs):
        payload = self.jpeg_bytes(**kwargs)
        self.path.write_bytes(payload)
        return payload

    def assert_private_error(self, operation):
        with self.assertRaises(ImageAuditError) as caught:
            operation()
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertNotIn("patient99999", str(caught.exception))
        self.assertNotIn("secret-view", str(caught.exception))
        return caught.exception

    def assert_sha256(self, value):
        self.assertIsInstance(value, str)
        self.assertRegex(value, r"^[a-f0-9]{64}$")

    def test_grayscale_jpeg_decodes_and_records_dimensions(self):
        self.write_jpeg()
        result = audit_jpeg(self.path)
        self.assertEqual(result["width"], 8)
        self.assertEqual(result["height"], 6)
        self.assertEqual(result["mode"], "L")
        self.assert_sha256(result["encoded_sha256"])
        self.assert_sha256(result["decoded_sha256"])

    def test_rgb_jpeg_decodes_without_implicit_grayscale_conversion(self):
        self.write_jpeg(mode="RGB", size=(9, 5), color=(30, 100, 200))
        result = audit_jpeg(self.path)
        self.assertEqual(result["mode"], "RGB")
        self.assertEqual((result["width"], result["height"]), (9, 5))

    def test_encoded_fingerprint_matches_exact_file_bytes(self):
        payload = self.write_jpeg()
        self.assertEqual(
            audit_jpeg(self.path)["encoded_sha256"],
            hashlib.sha256(payload).hexdigest(),
        )

    def test_identical_files_have_identical_encoded_and_decoded_fingerprints(self):
        payload = self.write_jpeg()
        duplicate = self.root / "duplicate.jpg"
        duplicate.write_bytes(payload)
        first, second = audit_jpeg(self.path), audit_jpeg(duplicate)
        self.assertEqual(first["encoded_sha256"], second["encoded_sha256"])
        self.assertEqual(first["decoded_sha256"], second["decoded_sha256"])

    def test_metadata_change_alters_encoded_hash_but_preserves_decoded_hash(self):
        payload = self.write_jpeg()
        comment = b"private-header-patient99999"
        # Add a valid JPEG COM segment after SOI without changing coded pixels.
        changed = (
            payload[:2] + b"\xff\xfe"
            + (len(comment) + 2).to_bytes(2, "big") + comment + payload[2:]
        )
        other = self.root / "with-comment.jpg"
        other.write_bytes(changed)
        original, modified = audit_jpeg(self.path), audit_jpeg(other)
        self.assertNotEqual(original["encoded_sha256"], modified["encoded_sha256"])
        self.assertEqual(original["decoded_sha256"], modified["decoded_sha256"])
        serialized = json.dumps(modified)
        self.assertNotIn("private-header", serialized)
        self.assertNotIn("patient99999", serialized)

    def test_changed_pixels_change_the_decoded_fingerprint(self):
        self.write_jpeg(color=0)
        first = audit_jpeg(self.path)
        self.write_jpeg(color=255)
        self.assertNotEqual(first["decoded_sha256"], audit_jpeg(self.path)["decoded_sha256"])

    def test_decoded_fingerprint_binds_dimensions_not_just_pixel_bytes(self):
        self.write_jpeg(size=(8, 8), color=128)
        first = audit_jpeg(self.path)
        self.write_jpeg(size=(4, 16), color=128)
        second = audit_jpeg(self.path)
        self.assertNotEqual(first["decoded_sha256"], second["decoded_sha256"])

    def test_result_does_not_export_source_identifiers_or_paths(self):
        self.write_jpeg()
        result = audit_jpeg(self.path)
        serialized = json.dumps(result)
        self.assertNotIn(str(self.root), serialized)
        self.assertNotIn("patient99999", serialized)
        self.assertFalse({"path", "filename", "exif", "comment"} & set(result))

    def test_png_renamed_as_jpeg_is_rejected(self):
        with Image.new("L", (8, 6), color=128) as image:
            image.save(self.path, format="PNG")
        self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_non_image_bytes_are_rejected_with_sanitized_error(self):
        self.path.write_bytes(b"Not a medical image or any image.")
        self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_empty_file_is_rejected(self):
        self.path.write_bytes(b"")
        self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_missing_file_is_rejected_without_leaking_os_error_path(self):
        self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_directory_is_rejected_without_leaking_os_error_path(self):
        self.path.mkdir()
        self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_cyclic_symlink_is_rejected_without_leaking_target_path(self):
        self.path.symlink_to(self.path.name)
        self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_truncated_jpeg_is_rejected_after_header_parsing(self):
        payload = self.write_jpeg()
        self.assertEqual(payload[-2:], b"\xff\xd9")
        self.path.write_bytes(payload[:-2])
        with patch.object(ImageFile, "LOAD_TRUNCATED_IMAGES", False):
            self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_permissive_pillow_setting_is_rejected_and_not_mutated(self):
        self.write_jpeg()
        with patch.object(ImageFile, "LOAD_TRUNCATED_IMAGES", True):
            self.assert_private_error(lambda: audit_jpeg(self.path))
            self.assertTrue(ImageFile.LOAD_TRUNCATED_IMAGES)

    def test_byte_limit_rejects_before_accepting_a_large_payload(self):
        payload = self.write_jpeg()
        with patch("cxr_auditbench.adapters.image_audit.MAX_IMAGE_BYTES", len(payload) - 1):
            self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_byte_limit_is_inclusive_at_the_exact_limit(self):
        payload = self.write_jpeg()
        with patch("cxr_auditbench.adapters.image_audit.MAX_IMAGE_BYTES", len(payload)):
            self.assertEqual(audit_jpeg(self.path)["width"], 8)

    def test_pixel_limit_rejects_before_large_decode_allocation(self):
        self.write_jpeg(size=(8, 6))
        with patch("cxr_auditbench.adapters.image_audit.MAX_IMAGE_PIXELS", 47):
            self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_pixel_limit_is_inclusive_at_the_exact_limit(self):
        self.write_jpeg(size=(8, 6))
        with patch("cxr_auditbench.adapters.image_audit.MAX_IMAGE_PIXELS", 48):
            self.assertEqual(audit_jpeg(self.path)["height"], 6)

    def test_cmyk_jpeg_is_rejected_instead_of_silently_color_converted(self):
        self.write_jpeg(mode="CMYK", color=(0, 0, 0, 0))
        self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_pillow_decompression_warning_is_rejected_as_a_sanitized_error(self):
        self.write_jpeg(size=(8, 6))
        # 48 pixels triggers Pillow's warning above 30, below its error at 60.
        with patch.object(Image, "MAX_IMAGE_PIXELS", 30):
            self.assert_private_error(lambda: audit_jpeg(self.path))

    def test_grayscale_16bit_png_preserves_high_pixel_values(self):
        with Image.new("I;16", (8, 6)) as image:
            image.putdata([0, 255, 256, 4095, 16384, 32768, 65534, 65535] * 6)
            image.save(self.png_path, format="PNG")
        result = audit_png16(self.png_path)
        self.assertEqual((result["width"], result["height"]), (8, 6))
        self.assertEqual(result["bit_depth"], 16)
        self.assertEqual(result["color_type"], 0)
        self.assertEqual((result["pixel_min"], result["pixel_max"]), (0, 65535))
        self.assert_sha256(result["encoded_sha256"])
        self.assert_sha256(result["decoded_sha256"])
        self.assertNotIn("patient99999", json.dumps(result))

    def test_8bit_or_color_png_is_rejected_by_the_16bit_contract(self):
        with Image.new("L", (8, 6), color=128) as image:
            image.save(self.png_path, format="PNG")
        self.assert_private_error(lambda: audit_png16(self.png_path))
