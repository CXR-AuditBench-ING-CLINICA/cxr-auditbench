"""Synthetic contracts for the offline XRV adapter; no checkpoints or CXR data."""

from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from cxr_auditbench.adapters.torchxrayvision import (
    PREPROCESSING_CONTRACT,
    TorchXRayVisionError,
    TorchXRayVisionModel,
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

    def write_png16(self, name, rows):
        path = self.root / name
        with Image.new("I;16", (len(rows[0]), len(rows))) as image:
            image.putdata([value for row in rows for value in row])
            image.save(path)
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    def test_declared_normalization_matches_intensity_endpoints(self):
        self.assertEqual(PREPROCESSING_CONTRACT["normalization"], "(2 * (pixel / 65535) - 1) * 1024")

    def test_mapping_digest_and_native_collisions(self):
        labels = ["First", "Second"]
        source = {"First": "Edema", "Second": "Effusion"}
        digest = output_mapping_sha256(labels, source)
        changed = {"First": "Effusion", "Second": "Edema"}
        with self.assertRaisesRegex(TorchXRayVisionError, "does not match its frozen SHA-256"):
            validate_output_mapping(labels, changed, label_map_reviewed=True, label_map_sha256=digest)
        with self.assertRaisesRegex(TorchXRayVisionError, "one-to-one"):
            output_mapping_sha256(labels, {"First": "Edema", "Second": "Edema"})

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Install the inference extra for PNG tensor preprocessing.")
    def test_png16_decoding_normalization_and_extrema_without_geometry_change(self):
        path, digest = self.write_png16("identity.png", [[0, 65535, 16384, 49151] * 56] * 224)
        with Image.open(path) as decoded:
            self.assertEqual([decoded.getpixel((x, 0)) for x in range(4)], [0, 65535, 16384, 49151])
        tensor = preprocess_xrv_png16(path, expected_sha256=digest)
        self.assertEqual(tuple(tensor.shape), (1, 224, 224))
        self.assertEqual((tensor.min().item(), tensor.max().item()), (-1024.0, 1024.0))
        expected = [-1024.0, 1024.0, -511.9921873807889, 511.9921873807889]
        for observed, reference in zip(tensor[0, 0, :4].tolist(), expected):
            self.assertAlmostEqual(observed, reference, delta=0.0001)

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Install the inference extra for PNG tensor preprocessing.")
    def test_png16_crop_and_antialiased_bilinear_against_numpy_oracle(self):
        import numpy as np

        fixtures = [
            ([[800, 0, 65535], [900, 32768, 20000]], (slice(None), slice(0, 2))),
            ([[800, 900, 1000, 1100], [0, 1000, 2000, 3000],
              [4000, 5000, 6000, 7000]], (slice(None), slice(1, 4))),
            ([[0, 16000], [32000, 65535]], (slice(None), slice(None))),
            ([[40 * x + 90 * y + (10 if x % 2 else 0) for x in range(448)] for y in range(450)],
             (slice(1, 449), slice(None))),
        ]

        for index, (rows, crop) in enumerate(fixtures):
            with self.subTest(index=index):
                path, digest = self.write_png16(f"geometry-{index}.png", rows)
                with Image.open(path) as decoded:
                    np.testing.assert_array_equal(np.asarray(decoded), rows)
                cropped = np.asarray(rows, dtype=np.float64)[crop]
                size = cropped.shape[0]
                # Half-pixel centers; the triangle expands on downsampling.
                scale = size / 224
                centers = (np.arange(224) + 0.5) * scale - 0.5
                distance = abs(centers[:, None] - np.arange(size))
                weights = np.maximum(0, 1 - distance / max(1, scale))
                weights /= weights.sum(axis=1, keepdims=True)
                expected = (weights @ cropped @ weights.T) * (2048 / 65535) - 1024
                image = preprocess_xrv_png16(path, expected_sha256=digest)
                self.assertEqual(tuple(image.shape), (1, 224, 224))
                np.testing.assert_allclose(image.numpy()[0], expected, atol=0.03, rtol=0)

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Install the inference extra for PNG tensor preprocessing.")
    def test_mixed_shapes_keep_batch_order_and_raw_logit_semantics(self):
        import torch
        first, first_sha = self.write_png16("zero.png", [[0] * 3] * 5)
        second, second_sha = self.write_png16("max.png", [[65535] * 7] * 4)
        adapter = TorchXRayVisionModel.__new__(TorchXRayVisionModel)
        adapter.device = torch.device("cpu")
        adapter.output_indexes = (1, 0)

        class SyntheticDenseNet:
            def features2(self, batch):
                if tuple(batch.shape) != (2, 1, 224, 224):
                    raise AssertionError("Unexpected batch dimensions")
                return batch[:, 0, 0, 0] / 1024

            def classifier(self, features):
                return torch.stack((features, -features), dim=1)

        adapter.model = SyntheticDenseNet()
        scores = adapter.predict_images([first, second], expected_sha256=[first_sha, second_sha])
        self.assertFalse(adapter.probabilities)
        self.assertAlmostEqual(scores[0][0], 0.7310585786, places=6)
        self.assertAlmostEqual(scores[0][1], 0.2689414214, places=6)
        self.assertEqual(scores[0], scores[1][::-1])

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Install the inference extra for PNG tensor preprocessing.")
    def test_png16_rejects_wrong_digest_corruption_and_invalid_bit_depth(self):
        path, _ = self.write_png16("wrong-digest.png", [[1, 2, 3], [4, 5, 6]])
        with self.assertRaisesRegex(TorchXRayVisionError, "differs from its frozen SHA-256"):
            preprocess_xrv_png16(path, expected_sha256="0" * 64)
        corrupt = self.root / "corrupt.png"
        corrupt.write_bytes(path.read_bytes()[:30])
        invalid = self.root / "eight-bit.png"
        with Image.new("L", (2, 2), 17) as image:
            image.save(invalid)
        for image in (corrupt, invalid):
            with self.subTest(image=image.name), self.assertRaisesRegex(TorchXRayVisionError, "16-bit"):
                preprocess_xrv_png16(image)


if __name__ == "__main__":
    unittest.main()
