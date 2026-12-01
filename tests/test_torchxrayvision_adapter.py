"""Synthetic contracts for the offline XRV adapter; no checkpoints or CXR data."""

from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from cxr_auditbench.adapters.torchxrayvision import (
    TorchXRayVisionError,
    output_mapping_sha256,
    preprocess_xrv_png16,
    validate_output_mapping,
)


HAS_PREPROCESSING_DEPS = all(
    importlib.util.find_spec(name) is not None for name in ("numpy", "torch")
)


class TorchXRayVisionAdapterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_output_map_requires_review_and_preserves_requested_order(self):
        labels = ["Consolidation", "Atelectasis"]
        mapping = {"Atelectasis": "Atelectasis", "Consolidation": "Consolidation"}
        mapping_sha256 = output_mapping_sha256(labels, mapping)
        self.assertEqual(
            validate_output_mapping(
                labels, mapping, label_map_reviewed=True, label_map_sha256=mapping_sha256,
            ),
            ("Consolidation", "Atelectasis"),
        )
        with self.assertRaises(TorchXRayVisionError):
            validate_output_mapping(
                labels, mapping, label_map_reviewed=False, label_map_sha256="a" * 64,
            )
        with self.assertRaises(TorchXRayVisionError):
            validate_output_mapping(
                labels, {"Atelectasis": "Atelectasis"},
                label_map_reviewed=True, label_map_sha256="a" * 64,
            )

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Install the inference extra for PNG tensor preprocessing.")
    def test_png16_preprocessing_maps_endpoints_to_xrv_range(self):
        path = self.root / "generated.png"
        with Image.new("I;16", (2, 2)) as image:
            image.putdata([0, 65535, 16384, 49151])
            image.save(path, format="PNG")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        tensor = preprocess_xrv_png16(path, expected_sha256=digest)
        self.assertEqual(tuple(tensor.shape), (1, 2, 2))
        self.assertAlmostEqual(float(tensor.min()), -1024.0, places=4)
        self.assertAlmostEqual(float(tensor.max()), 1024.0, places=4)

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Install the inference extra for PNG tensor preprocessing.")
    def test_png16_preprocessing_rejects_wrong_hash_and_rectangular_input(self):
        path = self.root / "generated.png"
        with Image.new("I;16", (3, 2)) as image:
            image.putdata([1, 2, 3, 4, 5, 6])
            image.save(path, format="PNG")
        with self.assertRaisesRegex(TorchXRayVisionError, "differs from its frozen SHA-256"):
            preprocess_xrv_png16(path, expected_sha256="0" * 64)
        with self.assertRaisesRegex(TorchXRayVisionError, "requires square PNG images"):
            preprocess_xrv_png16(path)


if __name__ == "__main__":
    unittest.main()
