"""Offline orchestration on synthetic manifest-bound fixtures only."""

import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import yaml

from cxr_auditbench.evaluation.pipeline import AnalysisError, analyze_run, prepare_analysis
from tests import test_reproducibility as fixtures


class OfflinePipelineTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ReproducibilityTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        for index in range(3):
            template = self.fixture.rows[index][0]
            records = []
            for position in range(20):
                row = copy.deepcopy(template)
                row.update(case_id=f"private-case-{position}", patient_group_id=f"private-patient-{position}", image_case_ids=[f"private-image-{position}"])
                for output in row["outputs"]:
                    output.update(reference_label=position % 2, score=0.8 if position % 2 else 0.2)
                records.append(row)
            self.fixture.rows[index] = records
            self.fixture.manifests[index]["counts"].update(studies=20, patients=20, selected_images=20)
            self.fixture.save(index)
        self.run = self.fixture.directories[0]
        self.output = self.root / "analysis"
        self.protocol_path = self.root / "analysis.yaml"
        self.protocol = {
            "schema_version": "analysis-protocol-0.1.0", "status": "frozen",
            "purpose": "development_engineering", "independent_external_claim": False,
            "benchmark_version": "synthetic-0.1.0", "labels": list(self.fixture.labels), "probabilities": True,
            "calibration": {"bins": 10},
            "bootstrap": {"iterations": 20, "seed": 1, "confidence_level": 0.95, "min_groups": 5, "min_class_groups": 2, "min_usable_fraction": 0.8},
            "support": {"min_samples": 4, "min_class_count": 2},
            "selective": {"confidence": "distance_from_decision_threshold", "min_samples": 4, "min_class_count": 2, "decision_thresholds": {label: 0.5 for label in self.fixture.labels}},
            "paired": {"metric": "auroc", "epsilon": 0.001}, "decision_rules": {},
        }
        self.save_protocol()

    def save_protocol(self):
        self.protocol_path.write_text(yaml.safe_dump(self.protocol, sort_keys=False))

    def execute(self):
        self.save_protocol()
        return analyze_run(self.run, self.protocol_path, self.output)

    def safe_failure(self):
        with self.assertRaises(AnalysisError) as caught:
            self.execute()
        message = str(caught.exception)
        for private in ("private-case", "private-patient", "private-image", str(self.root)):
            self.assertNotIn(private, message)
        return message

    def test_prepare_only_reads_protocol_and_never_loads_runs_or_metadata(self):
        self.protocol.update(subgroup_metadata={"path": "/not-mounted/private-metadata.jsonl", "allowed_values": {"site": ["a", "b"]}}, reference_run="/not-mounted/reference", external_runs={"site_a": "/not-mounted/external"}, label_maps_reviewed=True, paired_runs={"synthetic": {"run_dir": "/not-mounted/pair", "kind": "shortcuts", "validated": True, "preserves_target": True}})
        self.save_protocol()
        with patch("cxr_auditbench.evaluation.pipeline._load_run", side_effect=AssertionError("Must not read runs")), patch("cxr_auditbench.evaluation.pipeline._metadata", side_effect=AssertionError("Must not read groups")):
            result = prepare_analysis(self.protocol_path, self.output)
        self.assertEqual(result["status"], "prepared_not_executed")
        self.assertFalse(result["prediction_files_read"])
        self.assertEqual(sorted(path.name for path in self.output.iterdir()), ["analysis-plan.json", "protocol.yaml"])
        self.assertFalse((self.output / "metrics.json").exists())

    def test_baseline_calibration_bootstrap_selective_and_card_are_connected(self):
        result = self.execute()
        self.assertEqual(result["status"], "complete")
        self.assertEqual((result["n_studies"], result["n_labels"]), (20, 2))
        metrics = json.loads((self.output / "metrics.json").read_text())
        self.assertEqual(metrics["baseline"]["Edema"]["auroc"], 1)
        self.assertEqual(metrics["uncertainty"]["Edema"]["intervals"]["auroc"]["lower"], 1)
        self.assertEqual(metrics["selective_prediction"]["Edema"]["aurc"], 0)
        self.assertTrue((self.output / "card" / "card.json").is_file())
        for name in ("metrics.json", "protocol.yaml", "provenance.json"):
            self.assertEqual((self.output / "card" / name).read_bytes(), (self.output / name).read_bytes())

    def test_missing_optional_suites_are_explicitly_insufficient_and_no_default_pass(self):
        self.execute()
        evidence = json.loads((self.output / "evidence.json").read_text())
        dimensions = {item["dimension"] for item in evidence}
        self.assertEqual(dimensions, {"external_generalization", "calibration", "selective_prediction", "shortcuts_counterfactuals", "subgroup", "acquisition_robustness", "reproducibility"})
        for item in evidence:
            self.assertIsNone(item["rule"])
        card = json.loads((self.output / "card" / "card.json").read_text())
        self.assertNotIn('"state": "PASS"', json.dumps(card))

    def test_declared_missing_optional_paths_are_configuration_errors(self):
        self.protocol.update(subgroup_metadata={"path": "missing.jsonl", "allowed_values": {"site": ["a", "b"]}}, reference_run="missing-reference", external_runs={"site_a": "missing-external"}, label_maps_reviewed=True, paired_runs={"synthetic": {"run_dir": "missing-pair", "kind": "shortcuts", "validated": True, "preserves_target": True}})
        self.safe_failure()

    def test_manifest_hash_provenance_and_no_observation_keys_exported(self):
        self.execute()
        provenance = json.loads((self.output / "provenance.json").read_text())
        self.assertEqual(provenance["protocol_sha256"], hashlib.sha256(self.protocol_path.read_bytes()).hexdigest())
        self.assertEqual(provenance["input_manifests"][0]["sha256"], hashlib.sha256((self.run / "run-manifest.json").read_bytes()).hexdigest())
        for path in self.output.rglob("*"):
            if path.is_file():
                for private in ("private-case", "private-patient", "private-image"):
                    self.assertNotIn(private, path.read_text())

    def test_allowlisted_subgroups_and_external_comparisons_are_computed(self):
        metadata = self.root / "groups.jsonl"
        metadata.write_text("".join(json.dumps({"case_id": f"private-case-{index}", "groups": {"site": "a" if index < 10 else "b"}}) + "\n" for index in range(20)))
        self.protocol.update(subgroup_metadata={"path": "groups.jsonl", "allowed_values": {"site": ["a", "b"]}}, reference_run=str(self.run), external_runs={"site_b": str(self.fixture.directories[1])}, label_maps_reviewed=True)
        self.execute()
        metrics = json.loads((self.output / "metrics.json").read_text())
        self.assertEqual(metrics["subgroup"]["Edema"]["spr"], 0)
        self.assertEqual(metrics["external_generalization"]["Edema"]["wsp"], 1)
        self.assertEqual(metrics["external_generalization"]["Edema"]["sites"]["site_b"]["egg"], 0)

    def test_unauthorized_or_duplicated_subgroup_metadata_is_rejected_without_values(self):
        metadata = self.root / "groups.jsonl"
        metadata.write_text("".join(json.dumps({"case_id": f"private-case-{index}", "groups": {"site": "private-unapproved" if index == 0 else "a"}}) + "\n" for index in range(20)))
        self.protocol["subgroup_metadata"] = {"path": "groups.jsonl", "allowed_values": {"site": ["a", "b"]}}
        self.assertNotIn("private-unapproved", self.safe_failure())

    def test_paired_shortcut_and_acquisition_runs_are_connected(self):
        self.protocol["paired_runs"] = {
            "marker_removed": {"run_dir": str(self.fixture.directories[1]), "kind": "shortcuts", "validated": True, "preserves_target": True},
            "acquisition_shift": {"run_dir": str(self.fixture.directories[2]), "kind": "acquisition_robustness", "validated": True, "preserves_target": True},
        }
        self.execute()
        metrics = json.loads((self.output / "metrics.json").read_text())
        self.assertEqual(metrics["paired"]["marker_removed"]["Edema"]["sri"], 0)
        self.assertEqual(metrics["paired"]["acquisition_shift"]["Edema"]["ccr"], 1)

    def test_paired_misalignment_or_model_mismatch_is_rejected(self):
        self.protocol["paired_runs"] = {"marker_removed": {"run_dir": str(self.fixture.directories[1]), "kind": "shortcuts", "validated": True, "preserves_target": True}}
        self.fixture.rows[1][0]["outputs"][0]["reference_label"] = 1
        self.fixture.save(1)
        self.safe_failure()
        self.fixture.rows[1][0]["outputs"][0]["reference_label"] = 0
        self.fixture.manifests[1]["model"]["checkpoint_sha256"] = "9" * 64
        self.fixture.save(1)
        self.safe_failure()

    def test_probabilities_labels_and_prediction_hashes_must_match(self):
        original = copy.deepcopy(self.protocol)
        for change in ({"probabilities": False}, {"labels": ["Edema"]}):
            self.protocol = copy.deepcopy(original)
            self.protocol.update(change)
            if "labels" in change:
                self.protocol["selective"]["decision_thresholds"] = {"Edema": 0.5}
            self.safe_failure()
        self.protocol = original
        with (self.run / "image-predictions.jsonl").open("ab") as stream:
            stream.write(b" ")
        self.safe_failure()

    def test_only_absent_legacy_probability_field_uses_chexzero_contract(self):
        self.fixture.manifests[0]["model"]["probabilities"] = None
        self.fixture.save_manifest(0)
        self.safe_failure()

    def test_new_output_is_required_for_prepare_and_execute(self):
        self.output.mkdir()
        marker = self.output / "keep"
        marker.write_text("unchanged")
        self.safe_failure()
        with self.assertRaises(AnalysisError):
            prepare_analysis(self.protocol_path, self.output)
        self.assertEqual(marker.read_text(), "unchanged")

    def test_protocol_requires_frozen_explicit_rules_and_95_percent_intervals(self):
        original = copy.deepcopy(self.protocol)
        for field, value in (("status", "draft"), ("independent_external_claim", True), ("purpose", "clinical")):
            self.protocol = copy.deepcopy(original)
            self.protocol[field] = value
            self.safe_failure()
        self.protocol = copy.deepcopy(original)
        self.protocol["bootstrap"]["confidence_level"] = 0.9
        self.safe_failure()
        self.protocol = copy.deepcopy(original)
        self.protocol["decision_rules"] = {"calibration.typo.Edema": {"direction": "lower_is_better", "pass": 0.1, "warn": 0.2, "use_confidence_bound": False}}
        self.safe_failure()

    def test_prespecified_rule_is_forwarded_to_card(self):
        rule = {"direction": "higher_is_better", "pass": 0.95, "warn": 0.8, "use_confidence_bound": True}
        self.protocol["decision_rules"] = {"external_generalization.egg.Edema": rule}
        self.execute()
        evidence = json.loads((self.output / "evidence.json").read_text())
        selected = [item for item in evidence if item["dimension"] == "external_generalization" and item["metric"] == "egg" and item["label"] == "Edema"]
        self.assertEqual(selected[0]["rule"], rule)

    def test_declared_support_suppresses_audit_estimate_even_for_point_rules(self):
        self.protocol["support"]["min_samples"] = 30
        self.protocol["decision_rules"] = {"calibration.brier.Edema": {"direction": "lower_is_better", "pass": 0.1, "warn": 0.2, "use_confidence_bound": False}}
        self.execute()
        evidence = json.loads((self.output / "evidence.json").read_text())
        selected = [item for item in evidence if item["dimension"] == "calibration" and item["metric"] == "brier" and item["label"] == "Edema"]
        self.assertIsNone(selected[0]["estimate"])

    def test_baseline_auroc_cannot_be_assigned_an_external_rule(self):
        self.protocol["decision_rules"] = {"external_generalization.auroc.Edema": {"direction": "higher_is_better", "pass": 0.9, "warn": 0.8, "use_confidence_bound": False}}
        self.safe_failure()

    def test_baseline_auroc_is_not_misrepresented_as_external_evidence(self):
        self.execute()
        evidence = json.loads((self.output / "evidence.json").read_text())
        selected = [item for item in evidence if item["dimension"] == "external_generalization" and item["metric"] in ("auroc", "average_precision")]
        self.assertEqual(selected, [])

    def test_example_protocol_can_be_prepared_without_reading_any_inputs(self):
        example = Path(__file__).resolve().parents[1] / "configs" / "analysis.example.yaml"
        result = prepare_analysis(example, self.output)
        self.assertEqual(result["status"], "prepared_not_executed")
        self.assertEqual(result["n_labels"] if "n_labels" in result else len(result["labels"]), 5)

    def test_controlled_repeats_add_aggregate_evidence_and_provenance(self):
        self.protocol["repeat_runs"] = [str(directory) for directory in self.fixture.directories]
        for row in self.fixture.rows[2]:
            for output in row["outputs"]:
                output["score"] += 0.1
        self.fixture.save(2)
        self.protocol["decision_rules"] = {"reproducibility.max_absolute_drift.all": {"direction": "lower_is_better", "pass": 0, "warn": 0.2, "use_confidence_bound": False}}
        self.execute()
        metrics = json.loads((self.output / "metrics.json").read_text())
        self.assertEqual(metrics["reproducibility"]["n_repeats"], 2)
        evidence = json.loads((self.output / "evidence.json").read_text())
        repeated = {item["metric"]: item for item in evidence if item["dimension"] == "reproducibility"}
        self.assertAlmostEqual(repeated["rpd_median_absolute_drift"]["estimate"], 0.05)
        self.assertAlmostEqual(repeated["max_absolute_drift"]["estimate"], 0.1)
        self.assertIsNone(repeated["max_absolute_drift"]["lower_95_ci"])
        provenance = json.loads((self.output / "provenance.json").read_text())
        self.assertEqual(len([item for item in provenance["input_manifests"] if item["role"].startswith("repeat:")]), 3)

    def test_present_but_tampered_optional_inputs_are_rejected(self):
        self.protocol["repeat_runs"] = [str(directory) for directory in self.fixture.directories[:2]]
        with (self.fixture.directories[1] / "study-predictions.jsonl").open("ab") as stream:
            stream.write(b" ")
        self.safe_failure()


if __name__ == "__main__":
    unittest.main()
