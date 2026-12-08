"""Synthetic development-run regressions; no model weights or clinical data."""

from __future__ import annotations

import copy
import csv
from datetime import date
import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from cxr_auditbench.adapters.chexpert import LABELS, inspect_chexpert
from cxr_auditbench.inference import (
    EngineeringRunError, PRIMARY_LABELS, PREPROCESSING, PROMPTS, SOURCE_COMMIT,
    run_engineering,
)


class DummyModel:
    source_hashes = {"model.py": "c" * 64}
    checkpoint_sha256 = "a" * 64

    def __init__(self):
        self.position = 0
        self.expected_hashes = []

    def predict_images(self, paths, *, expected_sha256=None):
        result = []
        for path, expected in zip(paths, expected_sha256):
            assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == expected
            self.expected_hashes.append(expected)
            value = (0.2, 0.6, 0.8)[self.position]
            self.position += 1
            result.append([value] * len(PRIMARY_LABELS))
        return result


class EngineeringRunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.images = self.root / "private-images"
        self.images.mkdir()
        self.csv_path = self.root / "private-labels.csv"
        self.location_path = self.root / "location.json"
        self.config_path = self.root / "protocol.yaml"
        self.output = self.root / "run"
        self.key = self.root / "private-key"
        self.rows = []
        self.add_image("valid/patient11111/study1/view1_frontal.jpg", 1, 40)
        self.add_image("valid/patient11111/study1/view2_frontal.jpg", 1, 70)
        self.add_image("valid/patient11111/study1/view3_lateral.jpg", 1, 100, "Lateral", "")
        self.add_image("valid/patient99999/study1/view1_frontal.jpg", 0, 160)
        self.save_csv()
        audit = inspect_chexpert(
            self.csv_path, self.images, "valid", path_prefix="CheXpert-v1.0-small", decode_images=True,
        )
        self.config = {
            "schema_version": "engineering-protocol-0.1.0",
            "status": "frozen", "purpose": "development_engineering",
            "independent_external_claim": False,
            "dataset": {
                "registry_id": "chexpert", "split": "valid",
                "csv_sha256": audit["label_csv_sha256"],
                "expected_image_inventory_sha256": audit["image_audit"]["inventory_sha256"],
                "expected_images": 4, "expected_selected_images": 3,
                "expected_studies": 2, "expected_patients": 2,
                "selection": "all_frontal", "aggregation": "mean_score_per_study",
                "require_complete_study_coverage": True, "primary_labels": list(PRIMARY_LABELS),
            },
            "model": {
                "registry_id": "chexzero", "checkpoint_id": "synthetic-fixture.pt",
                "checkpoint_sha256": "a" * 64, "source_commit": SOURCE_COMMIT,
                "preprocessing": dict(PREPROCESSING), "prompts": dict(PROMPTS),
            },
            "evaluation": {
                "probability_method": "unscaled_positive_negative_prompt_softmax",
                "calibration_bins": 10, "uncertainty": "not_estimated",
            },
            "execution": {"device": "cpu", "batch_size": 2, "threads": 4, "seed": 42},
        }
        self.location = {
            "root": str(self.images), "valid_csv": str(self.csv_path),
            "path_prefix": "CheXpert-v1.0-small", "authorized_access": "user-reported",
            "located_variant": "CheXpert-v1.0-small",
        }
        self.save()

    def add_image(self, relative, positive, pixel, view="Frontal", projection="PA"):
        path = self.images / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("L", (16, 24), pixel).save(path, format="JPEG")
        row = {label: str(positive if label in PRIMARY_LABELS else 0) for label in LABELS}
        row.update(Path="CheXpert-v1.0-small/" + relative, **{"Frontal/Lateral": view, "AP/PA": projection})
        self.rows.append(row)

    def save_csv(self):
        with self.csv_path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=("Path", "Frontal/Lateral", "AP/PA", *LABELS), lineterminator="\n")
            writer.writeheader()
            writer.writerows(self.rows)

    def save(self):
        self.config_path.write_text(yaml.safe_dump(self.config, sort_keys=False))
        self.location_path.write_text(json.dumps(self.location))

    def execute(self, model=None):
        self.save()
        model = model or DummyModel()
        with patch("cxr_auditbench.inference._create_model", return_value=model):
            result = run_engineering(
                self.config_path, self.location_path, self.root / "weights.pt",
                self.root / "source", self.output, self.key,
                approved_protocol_sha256=hashlib.sha256(self.config_path.read_bytes()).hexdigest(),
            )
        return result, model

    def assert_safe_failure(self):
        with self.assertRaises(EngineeringRunError) as caught:
            self.execute()
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertNotIn("patient11111", str(caught.exception))
        self.assertNotIn("patient99999", str(caught.exception))

    def test_complete_run_aggregates_images_per_study(self):
        result, model = self.execute()
        self.assertEqual(result["counts"], {"selected_images": 3, "studies": 2, "patients": 2})
        records = [json.loads(line) for line in (self.output / "study-predictions.jsonl").read_text().splitlines()]
        self.assertEqual(sorted(record["n_images"] for record in records), [1, 2])
        self.assertEqual(sorted(round(record["outputs"][0]["score"], 6) for record in records), [0.4, 0.8])
        self.assertEqual(len(model.expected_hashes), 3)
        metrics = json.loads((self.output / "metrics.json").read_text())
        self.assertEqual(metrics["labels"]["Edema"]["n"], 2)
        self.assertEqual(metrics["uncertainty"]["status"], "not_estimated")

    def test_manifest_binds_exact_artifacts_sources_and_configuration(self):
        result, _ = self.execute()
        manifest = json.loads((self.output / "run-manifest.json").read_text())
        self.assertEqual(manifest["status"], "complete")
        self.assertEqual(manifest["configuration_sha256"], hashlib.sha256(self.config_path.read_bytes()).hexdigest())
        self.assertEqual(manifest["model"]["source_hashes"], DummyModel.source_hashes)
        self.assertIn("inference.py", manifest["implementation"]["file_sha256"])
        self.assertEqual(result["manifest_sha256"], hashlib.sha256((self.output / "run-manifest.json").read_bytes()).hexdigest())
        for name, item in manifest["artifacts"].items():
            self.assertEqual(item["sha256"], hashlib.sha256((self.output / name).read_bytes()).hexdigest())

    def test_private_pseudonyms_and_no_raw_input_paths_in_artifacts(self):
        self.execute()
        key = self.key.read_bytes()
        self.assertEqual(len(key), 32)
        self.assertEqual(self.key.stat().st_mode & 0o077, 0)
        records = [json.loads(line) for line in (self.output / "image-predictions.jsonl").read_text().splitlines()]
        expected = hmac.new(key, b"chexpert-patient-v1\0patient11111", hashlib.sha256).hexdigest()
        self.assertEqual(sum(record["patient_group_id"] == expected for record in records), 2)
        for path in self.output.iterdir():
            text = path.read_text()
            self.assertNotIn(str(self.root), text)
            self.assertNotIn("patient11111", text)
            self.assertNotIn("patient99999", text)

    def test_existing_output_is_never_overwritten(self):
        self.output.mkdir()
        marker = self.output / "keep"
        marker.write_text("unchanged")
        self.assert_safe_failure()
        self.assertEqual(marker.read_text(), "unchanged")

    def test_draft_external_or_other_purpose_contracts_are_rejected(self):
        original = copy.deepcopy(self.config)
        for update in ({"status": "draft"}, {"purpose": "external_validation"}, {"independent_external_claim": True}):
            with self.subTest(update=update):
                self.config = copy.deepcopy(original)
                self.config.update(update)
                self.assert_safe_failure()
        self.assertFalse(self.output.exists())

    def test_pending_or_wrong_checkpoint_identity_is_blocked(self):
        self.config["model"]["checkpoint_sha256"] = "pending-download"
        self.assert_safe_failure()
        self.config["model"]["checkpoint_sha256"] = "b" * 64
        self.assert_safe_failure()

    def test_csv_hash_mismatch_blocks_before_inference(self):
        self.config["dataset"]["csv_sha256"] = "0" * 64
        self.assert_safe_failure()
        self.assertFalse(self.output.exists())

    def test_uppercase_hex_fingerprints_remain_valid(self):
        for name in ("csv_sha256", "expected_image_inventory_sha256"):
            self.config["dataset"][name] = self.config["dataset"][name].upper()
        self.config["model"]["checkpoint_sha256"] = self.config["model"]["checkpoint_sha256"].upper()
        result, _ = self.execute()
        self.assertEqual(result["status"], "complete")

    def test_non_json_configuration_is_blocked_before_output_creation(self):
        for value in (date(2026, 11, 9), float("nan")):
            with self.subTest(value_type=type(value).__name__):
                self.config["extra_note"] = value
                self.assert_safe_failure()
                self.assertFalse(self.output.exists())

    def test_decoded_inventory_mismatch_blocks_before_inference(self):
        self.config["dataset"]["expected_image_inventory_sha256"] = "0" * 64
        self.assert_safe_failure()
        self.assertFalse(self.output.exists())

    def test_missing_study_in_frontal_selection_is_blocked(self):
        self.rows[-1]["Path"] = self.rows[-1]["Path"].replace("view1_frontal.jpg", "view1_lateral.jpg")
        self.rows[-1]["Frontal/Lateral"] = "Lateral"
        self.rows[-1]["AP/PA"] = ""
        old = self.images / "valid/patient99999/study1/view1_frontal.jpg"
        old.rename(old.with_name("view1_lateral.jpg"))
        self.save_csv()
        audit = inspect_chexpert(self.csv_path, self.images, "valid", path_prefix="CheXpert-v1.0-small", decode_images=True)
        self.config["dataset"]["csv_sha256"] = audit["label_csv_sha256"]
        self.config["dataset"]["expected_image_inventory_sha256"] = audit["image_audit"]["inventory_sha256"]
        self.assert_safe_failure()

    def test_tampered_preprocessing_declaration_is_blocked(self):
        self.config["model"]["preprocessing"]["normalize_std"] = 1
        self.assert_safe_failure()

    def test_tampered_prompt_declaration_is_blocked(self):
        self.config["model"]["prompts"]["negative"] = "healthy {}"
        self.assert_safe_failure()

    def test_unknown_schema_and_unresolved_checkpoint_id_are_blocked(self):
        original = copy.deepcopy(self.config)
        self.config["schema_version"] = "unsupported"
        self.assert_safe_failure()
        self.config = copy.deepcopy(original)
        self.config["model"]["checkpoint_id"] = " pending-file-selection"
        self.assert_safe_failure()

    def test_shared_or_invalid_existing_pseudonym_key_is_blocked(self):
        self.key.write_bytes(b"1" * 32)
        self.key.chmod(0o644)
        self.assert_safe_failure()
        self.key.chmod(0o600)
        self.key.write_bytes(b"short")
        self.assert_safe_failure()

    def test_model_failure_leaves_only_sanitized_failure_evidence(self):
        class FailingModel(DummyModel):
            def predict_images(self, paths, *, expected_sha256=None):
                raise RuntimeError("private patient11111 " + str(paths[0]))
        with self.assertRaises(EngineeringRunError):
            self.execute(FailingModel())
        failure = json.loads((self.output / "failure.json").read_text())
        self.assertEqual(failure["status"], "failed")
        manifest = json.loads((self.output / "run-manifest.json").read_text())
        self.assertEqual(manifest["status"], "failed")
        self.assertNotIn("patient11111", (self.output / "failure.json").read_text())

    def test_nonfinite_or_out_of_range_model_scores_fail(self):
        class InvalidModel(DummyModel):
            def predict_images(self, paths, *, expected_sha256=None):
                return [[float("nan")] * len(PRIMARY_LABELS) for _ in paths]
        with self.assertRaises(EngineeringRunError):
            self.execute(InvalidModel())
        self.assertTrue((self.output / "failure.json").is_file())
