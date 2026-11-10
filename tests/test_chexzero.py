"""CheXzero engineering adapter tests using only synthetic files and tensors."""

from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from cxr_auditbench.adapters.chexzero import (
    PRIMARY_LABELS,
    SOURCE_COMMIT,
    SOURCE_HASHES,
    CheXzeroError,
    CheXzeroModel,
    _verified_bytes,
    preprocess_jpeg,
)


HAS_INFERENCE = all(importlib.util.find_spec(name) is not None for name in ("torch", "cv2", "numpy"))


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.private_file = self.root / "patient-private-checkpoint.pt"
        self.payload = b"small synthetic bytes; not a model"
        self.private_file.write_bytes(self.payload)
        self.digest = hashlib.sha256(self.payload).hexdigest()

    def assert_sanitized(self, operation):
        with self.assertRaises(CheXzeroError) as caught:
            operation()
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertNotIn(self.private_file.name, str(caught.exception))

    def test_fingerprint_returns_only_exact_bytes(self):
        self.assertEqual(_verified_bytes(self.private_file, self.digest), self.payload)

    def test_uppercase_fingerprint_is_accepted(self):
        self.assertEqual(_verified_bytes(self.private_file, self.digest.upper()), self.payload)

    def test_pending_or_malformed_hash_is_never_accepted(self):
        for value in ("pending-download", "a" * 63, "z" * 64, None, ""):
            with self.subTest(value=value):
                self.assert_sanitized(lambda: _verified_bytes(self.private_file, value))

    def test_wrong_fingerprint_is_sanitized(self):
        self.assert_sanitized(lambda: _verified_bytes(self.private_file, "0" * 64))

    def test_missing_file_and_directory_are_sanitized(self):
        for path in (self.root / "patient-missing.pt", self.root):
            with self.subTest(kind="missing" if path != self.root else "directory"):
                self.assert_sanitized(lambda: _verified_bytes(path, self.digest))

    def test_symlink_cycle_is_sanitized(self):
        loop = self.root / "patient-private-loop"
        loop.symlink_to(loop.name)
        self.assert_sanitized(lambda: _verified_bytes(loop, self.digest))

    def test_modified_source_is_rejected_before_any_source_execution(self):
        source = self.root / "source"
        source.mkdir()
        (source / "model.py").write_bytes(b"raise AssertionError('never execute unverified source')")
        with patch("cxr_auditbench.adapters.chexzero._source_module") as load_source:
            self.assert_sanitized(lambda: CheXzeroModel(source, self.private_file, self.digest))
        load_source.assert_not_called()

    def test_checkpoint_fingerprint_is_checked_before_source_execution(self):
        source = self.root / "source"
        source.mkdir()
        synthetic_hashes = {}
        for name in SOURCE_HASHES:
            content = f"synthetic source {name}".encode()
            (source / name).write_bytes(content)
            synthetic_hashes[name] = hashlib.sha256(content).hexdigest()
        with patch("cxr_auditbench.adapters.chexzero.SOURCE_HASHES", synthetic_hashes), patch(
            "cxr_auditbench.adapters.chexzero._source_module"
        ) as load_source:
            self.assert_sanitized(lambda: CheXzeroModel(source, self.private_file, "pending-download"))
        load_source.assert_not_called()

    def test_device_and_threads_are_explicit(self):
        for kwargs in ({"device": "cuda"}, {"threads": True}, {"threads": 0}, {"threads": 65}):
            with self.subTest(kwargs=kwargs):
                self.assert_sanitized(lambda: CheXzeroModel(self.root, self.private_file, self.digest, **kwargs))

    def test_pinned_contract_has_fixed_labels_and_complete_hashes(self):
        self.assertEqual(PRIMARY_LABELS, ("Atelectasis", "Cardiomegaly", "Consolidation", "Edema", "Pleural Effusion"))
        self.assertRegex(SOURCE_COMMIT, r"^[0-9a-f]{40}$")
        self.assertEqual(set(SOURCE_HASHES), {"model.py", "simple_tokenizer.py", "bpe_simple_vocab_16e6.txt.gz"})
        for digest in SOURCE_HASHES.values():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")


@unittest.skipUnless(HAS_INFERENCE, "Optional inference dependencies are not installed")
class PreprocessingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "patient-private-image.jpg"

    def save(self, *, mode="L", size=(64, 64), color=0, format="JPEG"):
        Image.new(mode, size, color).save(self.path, format=format, quality=100)
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def test_black_square_has_published_0_to_255_normalization(self):
        import torch
        digest = self.save(color=0)
        actual = preprocess_jpeg(self.path, expected_sha256=digest)
        self.assertEqual(tuple(actual.shape), (3, 224, 224))
        self.assertEqual(actual.dtype, torch.float32)
        self.assertTrue(torch.isfinite(actual).all())
        self.assertTrue(torch.allclose(actual, torch.full_like(actual, -101.48761 / 83.43944), atol=1e-5))

    def test_white_square_uses_raw_uint8_scale(self):
        import torch
        self.save(color=255)
        actual = preprocess_jpeg(self.path)
        self.assertTrue(torch.allclose(actual, torch.full_like(actual, (255 - 101.48761) / 83.43944), atol=1e-5))

    def test_rectangular_image_has_centered_black_padding_and_repeated_grayscale(self):
        import torch
        self.save(size=(80, 40), color=128)
        actual = preprocess_jpeg(self.path)
        black = -101.48761 / 83.43944
        center = (128 - 101.48761) / 83.43944
        self.assertAlmostEqual(actual[0, 0, 112].item(), black, places=5)
        self.assertAlmostEqual(actual[0, 112, 112].item(), center, places=5)
        self.assertAlmostEqual(actual[0, -1, 112].item(), black, places=5)
        self.assertTrue(torch.equal(actual[0], actual[1]))
        self.assertTrue(torch.equal(actual[1], actual[2]))

    def test_rgb_image_is_converted_to_grayscale_not_three_distinct_rgb_channels(self):
        import torch
        self.save(mode="RGB", color=(255, 0, 0))
        actual = preprocess_jpeg(self.path)
        self.assertTrue(torch.equal(actual[0], actual[1]))
        self.assertTrue(torch.equal(actual[1], actual[2]))
        # The JPEG decoder reconstructs almost pure red, which PIL maps to ~76.
        self.assertAlmostEqual(actual[0, 112, 112].item(), (76 - 101.48761) / 83.43944, delta=0.025)

    def test_tensor_resize_is_bicubic_and_explicitly_unantialiased(self):
        import torch.nn.functional as functional
        self.save()
        original = functional.interpolate
        with patch("torch.nn.functional.interpolate", wraps=original) as resize:
            preprocess_jpeg(self.path)
        resize.assert_called_once()
        self.assertEqual(resize.call_args.kwargs["size"], (224, 224))
        self.assertEqual(resize.call_args.kwargs["mode"], "bicubic")
        self.assertIs(resize.call_args.kwargs["align_corners"], False)
        self.assertIs(resize.call_args.kwargs["antialias"], False)

    def test_input_fingerprint_mismatch_is_sanitized(self):
        self.save()
        with self.assertRaises(CheXzeroError) as caught:
            preprocess_jpeg(self.path, expected_sha256="0" * 64)
        self.assertNotIn(str(self.path), str(caught.exception))

    def test_empty_input_is_a_sanitized_model_error(self):
        self.path.write_bytes(b"")
        with self.assertRaises(CheXzeroError) as caught:
            preprocess_jpeg(self.path)
        self.assertNotIn(str(self.path), str(caught.exception))

    def test_png_disguised_as_jpeg_is_rejected(self):
        self.save(format="PNG")
        with self.assertRaises(CheXzeroError):
            preprocess_jpeg(self.path)

    def test_undecodable_input_is_sanitized(self):
        self.path.write_bytes(b"synthetic, not an image")
        with self.assertRaises(CheXzeroError) as caught:
            preprocess_jpeg(self.path)
        self.assertNotIn(str(self.path), str(caught.exception))


@unittest.skipUnless(HAS_INFERENCE, "Optional inference dependencies are not installed")
class ScoringTests(unittest.TestCase):
    def model(self, feature):
        import torch
        adapter = object.__new__(CheXzeroModel)
        adapter.device = torch.device("cpu")
        adapter.model = SimpleNamespace(
            encode_image=lambda batch: torch.tensor(feature, dtype=torch.float32).repeat(len(batch), 1),
            logit_scale=torch.tensor(1000.0),
        )
        adapter.text_features = torch.tensor([[1.0, 0.0]] * 5 + [[-1.0, 0.0]] * 5)
        return adapter

    def test_positive_minus_negative_cosines_have_correct_sign_without_logit_scale(self):
        import math
        import torch
        adapter = self.model([1.0, 0.0])
        with patch("cxr_auditbench.adapters.chexzero.preprocess_jpeg", return_value=torch.zeros(3, 224, 224)):
            scores = adapter.predict_images([Path("synthetic.jpg")])
        self.assertEqual(len(scores), 1)
        self.assertEqual(len(scores[0]), 5)
        for score in scores[0]:
            self.assertAlmostEqual(score, 1 / (1 + math.exp(-2)), places=6)

    def test_negative_feature_reverses_preference(self):
        import math
        import torch
        adapter = self.model([-1.0, 0.0])
        with patch("cxr_auditbench.adapters.chexzero.preprocess_jpeg", return_value=torch.zeros(3, 224, 224)):
            scores = adapter.predict_images([Path("synthetic.jpg")])
        self.assertAlmostEqual(scores[0][0], 1 / (1 + math.exp(2)), places=6)

    def test_equal_cosines_return_half(self):
        import torch
        adapter = self.model([0.0, 1.0])
        with patch("cxr_auditbench.adapters.chexzero.preprocess_jpeg", return_value=torch.zeros(3, 224, 224)):
            scores = adapter.predict_images([Path("synthetic.jpg")])
        self.assertEqual(scores, [[0.5] * 5])

    def test_zero_norm_features_fail_closed(self):
        import torch
        adapter = self.model([0.0, 0.0])
        with patch("cxr_auditbench.adapters.chexzero.preprocess_jpeg", return_value=torch.zeros(3, 224, 224)):
            with self.assertRaises(CheXzeroError):
                adapter.predict_images([Path("synthetic.jpg")])

    def test_each_path_receives_its_frozen_hash(self):
        import torch
        adapter = self.model([1.0, 0.0])
        paths = [Path("synthetic-a.jpg"), Path("synthetic-b.jpg")]
        hashes = ["a" * 64, "b" * 64]
        with patch("cxr_auditbench.adapters.chexzero.preprocess_jpeg", return_value=torch.zeros(3, 224, 224)) as transform:
            adapter.predict_images(paths, expected_sha256=hashes)
        self.assertEqual([call.kwargs["expected_sha256"] for call in transform.call_args_list], hashes)

    def test_hash_count_mismatch_and_empty_batches_fail(self):
        adapter = self.model([1.0, 0.0])
        with self.assertRaises(CheXzeroError):
            adapter.predict_images([])
        with self.assertRaises(CheXzeroError):
            adapter.predict_images([Path("synthetic.jpg")], expected_sha256=[])

    def test_loader_requests_weights_only_cpu_and_does_not_download_a_base_model(self):
        import torch
        class FakeModel:
            context_length = 77
            visual = SimpleNamespace(input_resolution=224)
            def float(self): return self
            def eval(self): return self
            def to(self, device): return self
            def encode_text(self, tokens): return torch.ones(len(tokens), 2)
        class FakeTokenizer:
            encoder = {"<|startoftext|>": 1, "<|endoftext|>": 9}
            def __init__(self, **kwargs): pass
            def encode(self, text): return [2]
        model_module = SimpleNamespace(build_model=lambda state: FakeModel())
        tokenizer_module = SimpleNamespace(SimpleTokenizer=FakeTokenizer)
        with patch("cxr_auditbench.adapters.chexzero._verified_bytes", return_value=b"synthetic"), patch(
            "cxr_auditbench.adapters.chexzero._source_module", side_effect=[model_module, tokenizer_module]
        ), patch("torch.load", return_value={"weight": torch.zeros(1)}) as load:
            adapter = CheXzeroModel(Path("synthetic-source"), Path("synthetic.pt"), "a" * 64)
        self.assertEqual(adapter.checkpoint_sha256, "a" * 64)
        self.assertTrue(load.call_args.kwargs["weights_only"])
        self.assertEqual(load.call_args.kwargs["map_location"], "cpu")


if __name__ == "__main__":
    unittest.main()
