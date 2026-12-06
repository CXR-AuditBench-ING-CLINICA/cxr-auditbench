"""Synthetic model integration tests with local placeholder bytes and injected runtimes."""

import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cxr_auditbench.adapters import chexzero, torchxrayvision as xrv
from tests.test_torchxrayvision_adapter import HAS_PREPROCESSING_DEPS


class CheXzeroEnsembleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root / "members.json"
        self.members = []
        for name in chexzero.PUBLISHED_ENSEMBLE_MEMBERS:
            data = name.encode()
            (self.root / name).write_bytes(data)
            self.members.append({"filename": name, "sha256": hashlib.sha256(data).hexdigest()})

    def create(self, members):
        data = json.dumps({
            "schema_version": "chexzero-ensemble-manifest-0.1.0",
            "aggregation": "arithmetic_mean_of_member_prompt_softmax_scores",
            "members": members,
        }).encode()
        self.manifest.write_bytes(data)
        verify = chexzero._verified_bytes

        def verified(path, expected):
            if path.name == "zero_shot.py":
                self.assertEqual(expected, chexzero.ENSEMBLE_AGGREGATION_SOURCE_SHA256)
                return b"synthetic upstream verification"
            return verify(path, expected)

        with patch.object(chexzero, "_verified_bytes", side_effect=verified):
            return chexzero.CheXzeroEnsembleModel(self.root, self.manifest, hashlib.sha256(data).hexdigest())

    def test_ensemble_rejects_missing_or_duplicate_member(self):
        with self.assertRaisesRegex(chexzero.CheXzeroError, "ten-member"):
            self.create(self.members[:-1])
        with self.assertRaisesRegex(chexzero.CheXzeroError, "canonical order"):
            self.create(self.members[:-1] + [self.members[0]])
        self.members[-1]["sha256"] = self.members[0]["sha256"]
        with self.assertRaisesRegex(chexzero.CheXzeroError, "distinct"):
            self.create(self.members)

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Optional inference dependencies are not installed")
    def test_member_scores_are_aggregated_after_scoring_in_canonical_order(self):
        ensemble = self.create(self.members)
        returned = [SimpleNamespace(predict_images=lambda *args, i=i, **kw: [[i / 10] * 5])
                    for i in range(len(self.members))]
        with patch.object(chexzero, "CheXzeroModel", side_effect=returned) as model:
            result = ensemble.predict_images([Path("synthetic.jpg")], expected_sha256=["a" * 64])
        self.assertEqual([call.args[1].name for call in model.call_args_list],
                         list(chexzero.PUBLISHED_ENSEMBLE_MEMBERS))
        for score in result[0]:
            self.assertAlmostEqual(score, 0.45, places=12)

    @unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Optional inference dependencies are not installed")
    def test_invalid_member_probability_is_not_hidden_by_mean(self):
        ensemble = self.create(self.members)
        returned = [SimpleNamespace(predict_images=lambda *args, **kw: [[0.5] * 5])] * 9
        returned.append(SimpleNamespace(predict_images=lambda *args, **kw: [[-1] * 5]))
        with patch.object(chexzero, "CheXzeroModel", side_effect=returned):
            with self.assertRaisesRegex(chexzero.CheXzeroError, "member.*probabilit"):
                ensemble.predict_images([Path("synthetic.jpg")])


@unittest.skipUnless(HAS_PREPROCESSING_DEPS, "Optional inference dependencies are not installed")
class XRVIntegrationTests(unittest.TestCase):
    def test_unsupported_model_output_stops_before_tensor_load(self):
        import torch
        from unittest.mock import Mock

        artifact = Mock()
        targets = ["Cardiomegaly"] + [""] * 17
        distribution = SimpleNamespace(models=SimpleNamespace(
            DenseNet=lambda **kwargs: artifact,
            model_urls={"mimic_ch": {"labels": targets, "op_threshs": [0.5] + [float("nan")] * 17}},
        ))
        labels, mapping = ["requested"], {"requested": "InventedFinding"}
        with patch.dict("sys.modules", {"torchxrayvision": distribution}), patch.object(
            xrv, "_verified_checkpoint", return_value=b"synthetic placeholder"
        ), patch.object(xrv, "_require_pinned_distribution"), patch.object(xrv, "load_tensor_state") as load:
            with self.assertRaisesRegex(xrv.TorchXRayVisionError, "output labels"):
                xrv.TorchXRayVisionModel(Path("synthetic.safetensors"), "a" * 64, variant="mimic_ch",
                    labels=labels, native_label_by_output=mapping, label_map_reviewed=True,
                    label_map_sha256=xrv.output_mapping_sha256(labels, mapping), threads=torch.get_num_threads())
        load.assert_not_called()
