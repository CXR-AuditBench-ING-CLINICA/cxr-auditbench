"""Synthetic independent control and tampered-artifact comparison fixtures."""

import hashlib
import json
import unittest

import yaml

from cxr_auditbench.evaluation.benchmark import BenchmarkComparisonError, compare_benchmark_runs
from cxr_auditbench.inference import PRIMARY_LABELS
from tests import test_inference, test_runner_contracts


class BenchmarkIntegrityTests(unittest.TestCase):
    def setUp(self):
        fixture = test_runner_contracts.RunnerContractsTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        rows, path = fixture.prepare_manifest()
        for row in rows:
            row["selection_rule_sha256"] = "d" * 64
        payload = "".join(json.dumps(row) + "\n" for row in rows).encode()
        path.write_bytes(payload)
        fixture.config["dataset"]["manifest_sha256"] = hashlib.sha256(payload).hexdigest()
        fixture.config["dataset"]["selection_rule_sha256"] = "d" * 64
        self.run_a = fixture.fixture.output
        fixture.fixture.execute()
        self.run_b = fixture.fixture.root / "run-b"
        fixture.fixture.output = self.run_b
        fixture.config["model"].update(
            registry_id="medclip", source_commit="9c3396f20d5d54e4fae241b8cb06ca45848e98c9",
            asset_config="synthetic-assets.yaml", asset_config_sha256="b" * 64,
            checkpoint_sha256="e" * 64, preprocessing={"contract_source": "asset_config"},
        )
        fixture.config["evaluation"]["probability_method"] = "scaled_similarity_logits"

        class SecondModel(test_inference.DummyModel):
            checkpoint_sha256 = "e" * 64

            def predict_images(self, paths, *, expected_sha256=None):
                return [[3 * score - 1 for score in row]
                        for row in super().predict_images(paths, expected_sha256=expected_sha256)]

        fixture.fixture.execute(SecondModel())
        self.protocol = fixture.fixture.root / "comparison.yaml"
        self.output = fixture.fixture.root / "comparison"
        self.config = {
            "schema_version": "benchmark-comparison-protocol-0.1.0",
            "status": "frozen", "purpose": "development_engineering",
            "independent_external_claim": False,
            "models": {"a": {"registry_id": "chexzero", "checkpoint_sha256": "a" * 64},
                       "b": {"registry_id": "medclip", "checkpoint_sha256": "e" * 64}},
            "dataset": {key: fixture.config["dataset"][key] for key in (
                "registry_id", "variant", "split", "source", "label_map_sha256", "selection_rule_sha256"
            )},
            "labels": list(PRIMARY_LABELS),
            "bootstrap": {"iterations": 2000, "seed": 19, "confidence_level": 0.95,
                          "min_groups": 2, "min_class_groups": 1, "min_usable_fraction": 0.2},
            "equivalence_margin": None, "equivalence_margin_justification": None,
        }
        self.approved = self.write_protocol()

    def write_protocol(self):
        data = yaml.safe_dump(self.config).encode()
        self.protocol.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def compare(self):
        return compare_benchmark_runs(self.run_a, self.run_b, self.protocol, self.output,
                                      approved_protocol_sha256=self.approved)

    def rewrite_artifact(self, name, transform):
        path = self.run_b / name
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        payload = "".join(json.dumps(row) + "\n" for row in transform(rows)).encode()
        path.write_bytes(payload)
        manifest_path = self.run_b / "run-manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["artifacts"][name].update(bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())
        manifest_path.write_text(json.dumps(manifest))

    def assert_blocked(self, message):
        with self.assertRaisesRegex(BenchmarkComparisonError, message):
            self.compare()
        self.assertFalse(self.output.exists())

    def test_clean_control_and_reordered_rows(self):
        self.rewrite_artifact("study-predictions.jsonl", reversed)
        self.rewrite_artifact("image-predictions.jsonl", reversed)
        self.assertEqual(self.compare()["status"], "complete")
        result = json.loads((self.output / "primary-comparison.json").read_text())
        self.assertEqual(result["point_estimate"]["difference_model_a_minus_model_b"], 0)

    def test_wrong_checkpoint(self):
        self.config["models"]["b"]["checkpoint_sha256"] = "f" * 64
        self.approved = self.write_protocol()
        self.assert_blocked("model artifact")

    def test_wrong_dataset_release(self):
        self.config["dataset"]["variant"] = "different synthetic release"
        self.approved = self.write_protocol()
        self.assert_blocked("frozen dataset")

    def test_altered_protocol_precedes_missing_evidence(self):
        self.protocol.write_bytes(self.protocol.read_bytes() + b"# mutated\n")
        (self.run_b / "study-predictions.jsonl").unlink()
        self.assert_blocked("approved SHA-256")

    def test_missing_prediction_evidence(self):
        (self.run_b / "study-predictions.jsonl").unlink()
        self.assert_blocked("prediction artifact is unavailable")

    def test_existing_output_is_not_overwritten(self):
        self.output.mkdir()
        sentinel = self.output / "keep"
        sentinel.write_text("clean")
        with self.assertRaisesRegex(BenchmarkComparisonError, "already exists"):
            self.compare()
        self.assertEqual(sentinel.read_text(), "clean")

    def test_changed_reference_or_patient_with_recomputed_hash(self):
        for field in ("reference_label", "patient_group_id"):
            with self.subTest(field=field):
                def modify(rows):
                    if field == "reference_label":
                        rows[0]["outputs"][0][field] ^= 1
                    else:
                        rows[0][field], rows[1][field] = rows[1][field], rows[0][field]
                    return rows
                self.rewrite_artifact("study-predictions.jsonl", modify)
                self.assert_blocked("patient, image membership or reference")
                self.rewrite_artifact("study-predictions.jsonl", modify)

    def test_rehashed_study_scores_disagreeing_with_images_are_blocked(self):
        def swap(rows):
            for left, right in zip(rows[0]["outputs"], rows[1]["outputs"]):
                left["score"], right["score"] = right["score"], left["score"]
            return rows
        self.rewrite_artifact("study-predictions.jsonl", swap)
        self.assert_blocked("image scores")

    def test_ranking_score_cannot_be_spoofed_as_probability(self):
        def modify(rows):
            rows[0]["outputs"][0]["probability"] = 0.25
            return rows
        self.rewrite_artifact("image-predictions.jsonl", modify)
        self.assert_blocked("probability semantics")

    def test_declared_patient_support_is_enforced(self):
        self.config["bootstrap"]["min_class_groups"] = 2
        self.approved = self.write_protocol()
        self.assertEqual(self.compare()["status"], "insufficient_evidence")


    def test_clean_control(self):
        self.assertEqual(self.compare()["status"], "complete")

    def test_symlink_output_does_not_escape(self):
        destination = self.output.parent / "external-fixture"
        destination.mkdir()
        self.output.symlink_to(destination, target_is_directory=True)
        with self.assertRaisesRegex(BenchmarkComparisonError, "already exists"):
            self.compare()
        self.assertEqual(list(destination.iterdir()), [])
