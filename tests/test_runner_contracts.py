"""Integration with generated JPEGs and dummy models, never real inference."""

import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tests import test_inference as fixtures
from cxr_auditbench.adapters.cohort_manifest import load_prepared_cohort
from cxr_auditbench.evaluation.reproducibility import _identity
from cxr_auditbench.inference import EngineeringRunError, PRIMARY_LABELS, _validate_config


class RunnerContractsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.EngineeringRunTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.config = self.fixture.config
        self.config.update(schema_version="engineering-protocol-0.2.0")
        self.config["dataset"]["lineage_state"] = "PRETRAIN_DEVELOPMENT"
        self.config["model"]["lineage_evidence_granularity"] = "publication_family"
        self.config["execution"].update(device="cuda:0", deterministic_algorithms=True, allow_tf32=False)

    def test_explicit_cuda_contract_uses_injected_model_without_gpu(self):
        result, _ = self.fixture.execute()
        self.assertEqual(result["status"], "complete")
        manifest = json.loads((self.fixture.output / "run-manifest.json").read_text())
        self.assertEqual(manifest["execution"]["device"], "cuda:0")
        self.assertEqual(manifest["model"]["lineage_evidence_granularity"], "publication_family")
        self.assertEqual(manifest["model"]["checkpoint_sha256"], self.config["model"]["checkpoint_sha256"])
        self.assertEqual(manifest["schema_version"], "engineering-run-0.4.0")
        _identity(manifest)

    def test_missing_unrecognized_or_inconsistent_lineage_is_rejected(self):
        model, dataset = self.config["model"], self.config["dataset"]
        for granularity in (None, "invented"):
            with self.subTest(granularity=granularity):
                model.pop("lineage_evidence_granularity", None)
                if granularity is not None:
                    model["lineage_evidence_granularity"] = granularity
                with self.assertRaisesRegex(EngineeringRunError, "evidence granularity"):
                    _validate_config(self.config)
        # Unknown evidence is valid in the engineering-only path and remains unknown.
        model["lineage_evidence_granularity"] = "unknown"
        _validate_config(self.config)
        model["lineage_evidence_granularity"] = "publication_family"
        dataset["lineage_state"] = "EXTERNAL_ELIGIBLE"
        with self.assertRaisesRegex(EngineeringRunError, "reviewed lineage"):
            _validate_config(self.config)

    def test_unfrozen_or_automatic_device_contract_is_rejected(self):
        for device in ("auto", "cuda:-1", "cuda:01", "cuda:1;touch /tmp/test", "mps", None):
            with self.subTest(device=device):
                self.config["execution"]["device"] = device
                with self.assertRaises(EngineeringRunError):
                    _validate_config(self.config)

    def test_medclip_logits_do_not_receive_probability_calibration(self):
        self.config["model"].update(
            registry_id="medclip", source_commit="9c3396f20d5d54e4fae241b8cb06ca45848e98c9",
            asset_config="/not-opened/assets.yaml", asset_config_sha256="b" * 64,
            preprocessing={"contract_source": "asset_config"},
        )
        self.config["evaluation"]["probability_method"] = "scaled_similarity_logits"

        class LogitModel(fixtures.DummyModel):
            labels = PRIMARY_LABELS
            probabilities = False
            score_semantics = "scaled_similarity_logits"

            def predict_images(self, paths, *, expected_sha256=None):
                return [[-2.5] * len(PRIMARY_LABELS) for _ in paths]

        result, _ = self.fixture.execute(LogitModel())
        self.assertEqual(result["status"], "complete")
        metrics = json.loads((self.fixture.output / "metrics.json").read_text())
        for label in PRIMARY_LABELS:
            self.assertIsNone(metrics["labels"][label]["brier"])
            self.assertIsNone(metrics["labels"][label]["ece"])
        image = json.loads((self.fixture.output / "image-predictions.jsonl").read_text().splitlines()[0])
        self.assertEqual(image["outputs"][0]["score"], -2.5)
        self.assertIsNone(image["outputs"][0]["probability"])

    def prepare_manifest(self):
        rows = []
        for index, row in enumerate(self.fixture.rows):
            relative = row["Path"].removeprefix("CheXpert-v1.0-small/")
            source_study = str(Path(relative).parent)
            patient = str(Path(relative).parts[1])
            rows.append({
                "case_id": hashlib.sha256(f"synthetic-case-{index}".encode()).hexdigest(),
                "study_id": hashlib.sha256(source_study.encode()).hexdigest(),
                "patient_group_id": hashlib.sha256(patient.encode()).hexdigest(),
                "relative_path": relative,
                "image_sha256": hashlib.sha256((self.fixture.images / relative).read_bytes()).hexdigest(),
                "view": "frontal" if row["Frontal/Lateral"] == "Frontal" else "lateral",
                "reference_labels": {label: int(row[label]) for label in PRIMARY_LABELS},
            })
        manifest_path = self.fixture.root / "prepared.jsonl"
        manifest_path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        _, audit = load_prepared_cohort(manifest_path, self.fixture.images, expected_manifest_sha256=digest, labels=PRIMARY_LABELS)
        dataset = self.config["dataset"]
        dataset.pop("csv_sha256")
        dataset.update(
            format="prepared_manifest", manifest_sha256=digest,
            expected_image_inventory_sha256=audit["image_audit"]["inventory_sha256"],
            variant="synthetic-JPEG", split="synthetic-valid", source="Synthetic test fixtures",
            label_map_reviewed=True, label_map_sha256="c" * 64,
        )
        self.fixture.location = {"authorized_access": "user-reported", "manifest_path": str(manifest_path), "image_root": str(self.fixture.images)}
        return rows, manifest_path

    def test_prepared_manifest_preserves_identity_under_filename_changes(self):
        rows, path = self.prepare_manifest()
        self.fixture.execute()
        first = [json.loads(line) for line in (self.fixture.output / "image-predictions.jsonl").read_text().splitlines()]
        self.fixture.output = self.fixture.root / "second-run"
        for index, row in enumerate(rows):
            original = self.fixture.images / row["relative_path"]
            relative = f"renamed/{index}.jpg"
            replacement = self.fixture.images / relative
            replacement.parent.mkdir(exist_ok=True)
            replacement.write_bytes(original.read_bytes())
            row["relative_path"] = relative
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        _, audit = load_prepared_cohort(path, self.fixture.images, expected_manifest_sha256=digest, labels=PRIMARY_LABELS)
        self.config["dataset"].update(manifest_sha256=digest, expected_image_inventory_sha256=audit["image_audit"]["inventory_sha256"])
        self.fixture.execute()
        second = [json.loads(line) for line in (self.fixture.output / "image-predictions.jsonl").read_text().splitlines()]
        for left, right in zip(first, second):
            for key in ("case_id", "study_id", "patient_group_id"):
                self.assertEqual(left[key], right[key])
        manifest = json.loads((self.fixture.output / "run-manifest.json").read_text())
        _identity(manifest)
        self.assertIn("label_manifest_sha256", manifest["dataset"])
        self.assertNotIn("label_csv_sha256", manifest["dataset"])

    def test_unreviewed_mapping_blocks_before_model_construction(self):
        self.prepare_manifest()
        self.config["dataset"]["label_map_reviewed"] = False
        with patch("cxr_auditbench.inference._create_model") as model:
            self.fixture.save()
            with self.assertRaises(EngineeringRunError):
                from cxr_auditbench.inference import run_engineering
                run_engineering(
                    self.fixture.config_path, self.fixture.location_path,
                    self.fixture.root / "not-present.pt", self.fixture.root,
                    self.fixture.output, self.fixture.key,
                    approved_protocol_sha256=hashlib.sha256(self.fixture.config_path.read_bytes()).hexdigest(),
                )
            model.assert_not_called()
        self.assertFalse(self.fixture.output.exists())
