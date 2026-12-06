"""Synthetic, hash-bound engineering-repeat fixtures; no clinical data."""

from __future__ import annotations

import copy
import hashlib
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest

from cxr_auditbench.evaluation.reproducibility import (
    ReproducibilityError, compare_engineering_runs,
)


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def json_bytes(value) -> bytes:
    return (json.dumps(value, allow_nan=False, indent=2) + "\n").encode()


class ReproducibilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directories = [self.root / f"run-{index}" for index in range(3)]
        self.labels = ["Atelectasis", "Edema"]
        self.manifests = []
        self.rows = []
        for index, directory in enumerate(self.directories):
            directory.mkdir()
            run_id = f"cxr-engineering-{index:016x}"
            self.manifests.append({
                "schema_version": "engineering-run-0.1.0", "status": "complete",
                "run_id": run_id, "purpose": "development_engineering",
                "independent_external_claim": False,
                "canonical_configuration_sha256": "a" * 64,
                "configuration_sha256": str(index) * 64,
                "cohort_sha256": "b" * 64, "pseudonym_key_sha256": "c" * 64,
                "model": {
                    "registry_id": "chexzero", "checkpoint_id": "synthetic.pt",
                    "checkpoint_sha256": "d" * 64, "source_commit": "e" * 40,
                    "source_hashes": {"model.py": "f" * 64},
                },
                "dataset": {
                    "registry_id": "chexpert", "variant": "CheXpert-v1.0-small",
                    "split": "valid", "lineage_state": "PRETRAIN_DEVELOPMENT",
                    "label_csv_sha256": "1" * 64, "image_inventory_sha256": "2" * 64,
                    "source": "Synthetic fixture; no patient data.",
                },
                "task": {
                    "primary_native_labels": list(self.labels), "selection": "all_frontal",
                    "aggregation": "mean_score_per_study", "reference_policy": "Require binary labels.",
                },
                "preprocessing": {"resize": 224, "normalization": "frozen"},
                "execution": {
                    "device": "cpu", "batch_size": 2, "threads": 1, "seed": 42,
                    "software_versions": {"python": "3.11.0", "torch": "2.8.0"},
                },
                "implementation": {
                    "file_sha256": {"inference.py": "3" * 64},
                    "git_commit": str(index) * 40, "git_worktree_dirty": bool(index),
                },
                "counts": {"studies": 2, "patients": 2, "selected_images": 2},
                "runtime_seconds": 10.0 + index,
                "started_at_utc": f"2026-11-09T00:0{index}:00+00:00",
                "artifacts": {},
            })
            self.rows.append([
                {
                    "schema_version": "engineering-prediction-0.1.0", "run_id": run_id,
                    "unit": "study", "case_id": f"private-case-{study}",
                    "patient_group_id": f"private-patient-{study}", "n_images": 1,
                    "image_case_ids": [f"private-image-{study}"],
                    "outputs": [
                        {"label_id": label, "score": 0.1 * (2 * study + label_index + 1), "reference_label": study}
                        for label_index, label in enumerate(self.labels)
                    ],
                }
                for study in range(2)
            ])
            self.save(index)

    def save_manifest(self, index):
        (self.directories[index] / "run-manifest.json").write_bytes(json_bytes(self.manifests[index]))

    def save(self, index):
        directory = self.directories[index]
        image_rows = [
            {
                "schema_version": "engineering-prediction-0.1.0", "unit": "image",
                "run_id": record["run_id"], "case_id": record["image_case_ids"][0],
                "study_id": record["case_id"], "patient_group_id": record["patient_group_id"],
                "image_sha256": digest(str(position).encode()),
                "outputs": [dict(output, probability=output.get("score")) for output in record["outputs"]],
            }
            for position, record in enumerate(self.rows[index])
        ]
        for name, rows in (("image-predictions.jsonl", image_rows), ("study-predictions.jsonl", self.rows[index])):
            snapshot = b"".join((json.dumps(row, separators=(",", ":")) + "\n").encode() for row in rows)
            (directory / name).write_bytes(snapshot)
            self.manifests[index]["artifacts"][name] = {"sha256": digest(snapshot), "bytes": len(snapshot)}
        self.save_manifest(index)

    def compare(self, count=2):
        return compare_engineering_runs(self.directories[:count])

    def assert_safe_failure(self, count=2):
        with self.assertRaises(ReproducibilityError) as caught:
            self.compare(count)
        message = str(caught.exception)
        for private in ("private-case", "private-patient", "private-image", str(self.root)):
            self.assertNotIn(private, message)
        return message

    def test_identical_predictions_have_zero_drift(self):
        result = self.compare()
        self.assertEqual((result["n_runs"], result["n_repeats"], result["n_studies"], result["n_labels"]), (2, 1, 2, 2))
        comparison = result["comparisons"][0]
        self.assertEqual(comparison["rpd_median_absolute_drift"], 0)
        self.assertEqual(comparison["mean_absolute_drift"], 0)
        self.assertEqual(comparison["max_absolute_drift"], 0)
        self.assertEqual(comparison["n_differences"], 0)
        self.assertEqual(comparison["n_compared_scores"], 4)

    def test_frozen_replay_compares_three_distinct_repetitions(self):
        from cxr_auditbench.evaluation.replay_cache import verify_prediction_replay

        folder = self.root / "run-3"
        folder.mkdir()
        self.directories.append(folder)
        self.manifests.append(deepcopy(self.manifests[0]))
        self.rows.append(deepcopy(self.rows[0]))
        run_id = "cxr-engineering-0000000000000003"
        self.manifests[3]["run_id"] = run_id
        for row in self.rows[3]:
            row["run_id"] = run_id
        self.save(3)
        expected = digest((self.directories[0] / "run-manifest.json").read_bytes())
        verified = verify_prediction_replay(self.directories, expected_reference_sha256=expected, tolerable_absolute_drift=0)
        self.assertEqual(verified["n_repeats"], 3)
        self.assertTrue(verified["replay_within_tolerance"])

    def test_known_prediction_deltas(self):
        for output, value in zip(
            [output for row in self.rows[1] for output in row["outputs"]], (0.2, 0.2, 0.6, 0),
        ):
            output["score"] = value
        self.save(1)
        item = self.compare()["comparisons"][0]
        self.assertAlmostEqual(item["rpd_median_absolute_drift"], 0.2)
        self.assertAlmostEqual(item["mean_absolute_drift"], 0.2)
        self.assertAlmostEqual(item["max_absolute_drift"], 0.4)
        self.assertEqual(item["n_differences"], 3)

    def test_each_repeat_uses_first_run_as_reference(self):
        for index, value in ((1, 0.5), (2, 0.7)):
            for row in self.rows[index]:
                for output in row["outputs"]:
                    output["score"] = value
            self.save(index)
        items = self.compare(3)["comparisons"]
        self.assertEqual([item["reference_run_index"] for item in items], [0, 0])
        self.assertEqual([item["run_index"] for item in items], [1, 2])
        self.assertAlmostEqual(items[0]["mean_absolute_drift"], 0.25)
        self.assertAlmostEqual(items[1]["mean_absolute_drift"], 0.45)

    def test_record_and_output_order_do_not_change_matching(self):
        self.rows[1].reverse()
        for row in self.rows[1]:
            row["outputs"].reverse()
        self.save(1)
        self.assertEqual(self.compare()["comparisons"][0]["n_differences"], 0)

    def test_odd_number_of_compared_scores_uses_middle_drift(self):
        for index in (0, 1):
            self.manifests[index]["task"]["primary_native_labels"] = self.labels[:1]
            self.manifests[index]["counts"].update(studies=3, patients=3, selected_images=3)
            for row in self.rows[index]:
                row["outputs"] = row["outputs"][:1]
            third = copy.deepcopy(self.rows[index][0])
            third.update(case_id="private-case-2", patient_group_id="private-patient-2", image_case_ids=["private-image-2"])
            self.rows[index].append(third)
            for row in self.rows[index]:
                row["outputs"][0]["score"] = 0.0
        for row, value in zip(self.rows[1], (0.1, 0.7, 0.3)):
            row["outputs"][0]["score"] = value
        for index in (0, 1):
            self.save(index)
        self.assertAlmostEqual(self.compare()["comparisons"][0]["rpd_median_absolute_drift"], 0.3)

    def test_copied_execution_identity_is_not_a_repeat(self):
        self.manifests[1]["run_id"] = self.manifests[0]["run_id"]
        for row in self.rows[1]:
            row["run_id"] = self.manifests[0]["run_id"]
        self.save(1)
        self.assert_safe_failure()

    def test_identity_comparison_preserves_json_numeric_types(self):
        self.manifests[1]["preprocessing"]["resize"] = 224.0
        self.save_manifest(1)
        self.assert_safe_failure()

    def test_runtime_manifest_binds_input_manifest_snapshot(self):
        result = self.compare(3)
        expected = [
            {"run_index": index, "manifest_sha256": digest((directory / "run-manifest.json").read_bytes()), "runtime_seconds": 10.0 + index}
            for index, directory in enumerate(self.directories)
        ]
        self.assertEqual(result["runtime_manifest"], expected)
        self.assertEqual(result["artifact_integrity"], "verified_against_each_manifest")

    def test_aggregate_has_no_observation_keys_paths_or_intervals(self):
        result = self.compare()
        text = json.dumps(result, allow_nan=False)
        for private in ("private-case", "private-patient", "private-image", str(self.root)):
            self.assertNotIn(private, text)
        self.assertEqual(result["uncertainty"]["status"], "not_estimated")
        self.assertNotIn("interval", result["uncertainty"])

    def test_configuration_bytes_git_metadata_and_runtime_can_differ(self):
        # These already vary in setUp, while canonical configuration stays fixed.
        self.assertNotEqual(self.manifests[0]["configuration_sha256"], self.manifests[1]["configuration_sha256"])
        self.assertEqual(self.compare()["comparisons"][0]["n_differences"], 0)

    def test_required_identity_mismatches_are_rejected(self):
        original = copy.deepcopy(self.manifests[1])
        changes = [
            (("canonical_configuration_sha256",), "9" * 64),
            (("cohort_sha256",), "9" * 64),
            (("pseudonym_key_sha256",), "9" * 64),
            (("model", "checkpoint_sha256"), "9" * 64),
            (("model", "source_hashes", "model.py"), "9" * 64),
            (("model", "source_commit"), "9" * 40),
            (("dataset", "variant"), "different-variant"),
            (("dataset", "label_csv_sha256"), "9" * 64),
            (("dataset", "image_inventory_sha256"), "9" * 64),
            (("task", "aggregation"), "different-aggregation"),
            (("preprocessing", "resize"), 320),
            (("execution", "device"), "cuda"),
            (("execution", "seed"), 43),
            (("execution", "threads"), 2),
            (("execution", "batch_size"), 4),
            (("execution", "software_versions", "torch"), "different-version"),
            (("implementation", "file_sha256", "inference.py"), "9" * 64),
        ]
        for path, value in changes:
            with self.subTest(path=path):
                self.manifests[1] = copy.deepcopy(original)
                target = self.manifests[1]
                for name in path[:-1]:
                    target = target[name]
                target[path[-1]] = value
                self.save_manifest(1)
                self.assert_safe_failure()

    def test_incomplete_failed_or_external_manifests_are_rejected(self):
        original = copy.deepcopy(self.manifests[1])
        for field, value in (("status", "running"), ("status", "failed"), ("purpose", "external_validation"), ("independent_external_claim", True), ("schema_version", "other")):
            with self.subTest(field=field, value=value):
                self.manifests[1] = copy.deepcopy(original)
                self.manifests[1][field] = value
                self.save_manifest(1)
                self.assert_safe_failure()

    def test_required_identity_sections_and_hashes_cannot_be_missing(self):
        original = copy.deepcopy(self.manifests[1])
        for field in ("canonical_configuration_sha256", "cohort_sha256", "pseudonym_key_sha256", "model", "dataset", "task", "preprocessing", "execution", "implementation", "counts"):
            with self.subTest(field=field):
                self.manifests[1] = copy.deepcopy(original)
                del self.manifests[1][field]
                self.save_manifest(1)
                self.assert_safe_failure()

    def test_both_prediction_artifacts_are_hash_verified(self):
        for name in ("image-predictions.jsonl", "study-predictions.jsonl"):
            with self.subTest(name=name):
                self.save(1)
                path = self.directories[1] / name
                data = bytearray(path.read_bytes())
                data[0] ^= 1
                path.write_bytes(data)
                self.assertIn("SHA-256", self.assert_safe_failure())

    def test_artifact_byte_count_and_sha_are_both_required(self):
        original = copy.deepcopy(self.manifests[1])
        for field, value in (("bytes", 1), ("sha256", "9" * 64), ("bytes", True), ("sha256", None)):
            with self.subTest(field=field, value=value):
                self.manifests[1] = copy.deepcopy(original)
                self.manifests[1]["artifacts"]["study-predictions.jsonl"][field] = value
                self.save_manifest(1)
                self.assert_safe_failure()

    def test_missing_artifact_and_symlink_are_rejected(self):
        path = self.directories[1] / "study-predictions.jsonl"
        path.unlink()
        self.assert_safe_failure()
        path.symlink_to(self.directories[0] / "study-predictions.jsonl")
        self.assert_safe_failure()

    def test_cases_must_align_without_leaking_missing_key(self):
        self.rows[1][0]["case_id"] = "private-case-different"
        self.save(1)
        self.assert_safe_failure()

    def test_duplicate_case_keys_are_rejected(self):
        self.rows[1][1]["case_id"] = self.rows[1][0]["case_id"]
        self.save(1)
        self.assert_safe_failure()

    def test_duplicate_label_keys_are_rejected(self):
        self.rows[1][0]["outputs"][1]["label_id"] = self.labels[0]
        self.save(1)
        self.assert_safe_failure()

    def test_missing_or_different_label_set_is_rejected(self):
        original = copy.deepcopy(self.rows[1])
        for replace in (False, True):
            with self.subTest(replace=replace):
                self.rows[1] = copy.deepcopy(original)
                if replace:
                    self.rows[1][0]["outputs"][0]["label_id"] = "Other"
                else:
                    self.rows[1][0]["outputs"].pop()
                self.save(1)
                self.assert_safe_failure()

    def test_missing_nonfinite_bool_and_nonnumeric_scores_are_rejected(self):
        for value in (None, math.nan, math.inf, -math.inf, True, "0.5", [0.5]):
            with self.subTest(value=value):
                self.rows[1][0]["outputs"][0]["score"] = value
                self.save(1)
                self.assert_safe_failure()
        del self.rows[1][0]["outputs"][0]["score"]
        self.save(1)
        self.assert_safe_failure()

    def test_inconsistent_study_metadata_or_references_are_rejected(self):
        original = copy.deepcopy(self.rows[1])
        for field, value in (("patient_group_id", "private-patient-different"), ("image_case_ids", ["private-image-different"]), ("n_images", 2)):
            with self.subTest(field=field):
                self.rows[1] = copy.deepcopy(original)
                self.rows[1][0][field] = value
                self.save(1)
                self.assert_safe_failure()
        self.rows[1] = copy.deepcopy(original)
        self.rows[1][0]["outputs"][0]["reference_label"] = 1
        self.save(1)
        self.assert_safe_failure()

    def test_support_must_match_manifest(self):
        self.rows[1].pop()
        self.save(1)
        self.assert_safe_failure()

    def test_row_unit_schema_and_run_identity_must_match(self):
        original = copy.deepcopy(self.rows[1])
        for field, value in (("unit", "image"), ("schema_version", "other"), ("run_id", "other")):
            with self.subTest(field=field):
                self.rows[1] = copy.deepcopy(original)
                self.rows[1][0][field] = value
                self.save(1)
                self.assert_safe_failure()

    def test_duplicate_json_fields_are_rejected_after_hash_verification(self):
        path = self.directories[1] / "study-predictions.jsonl"
        snapshot = path.read_bytes().replace(b'"unit":"study"', b'"unit":"study","unit":"study"', 1)
        path.write_bytes(snapshot)
        self.manifests[1]["artifacts"][path.name] = {"bytes": len(snapshot), "sha256": digest(snapshot)}
        self.save_manifest(1)
        self.assert_safe_failure()

    def test_runtime_must_be_present_finite_and_nonnegative(self):
        for runtime in (None, -1, True, "10"):
            with self.subTest(runtime=runtime):
                self.manifests[1]["runtime_seconds"] = runtime
                self.save_manifest(1)
                self.assert_safe_failure()

    def test_nonfinite_runtime_or_identity_metadata_is_rejected(self):
        original = copy.deepcopy(self.manifests[1])
        for invalid in (math.nan, math.inf, -math.inf):
            for section in ("runtime_seconds", "preprocessing"):
                with self.subTest(invalid=invalid, section=section):
                    manifest = copy.deepcopy(original)
                    if section == "runtime_seconds":
                        manifest[section] = invalid
                    else:
                        manifest[section]["resize"] = invalid
                    (self.directories[1] / "run-manifest.json").write_text(json.dumps(manifest))
                    self.assert_safe_failure()

    def test_finite_scores_with_unrepresentable_drift_are_rejected(self):
        for index, value in ((0, -1e308), (1, 1e308)):
            self.rows[index][0]["outputs"][0]["score"] = value
            self.save(index)
        self.assert_safe_failure()

    def test_at_least_two_distinct_ordered_directories_are_required(self):
        invalid = ([], self.directories[:1], str(self.directories[0]), {self.directories[0], self.directories[1]}, iter(self.directories), [self.directories[0], self.directories[0]])
        for directories in invalid:
            with self.subTest(directories=type(directories).__name__):
                with self.assertRaises(ReproducibilityError):
                    compare_engineering_runs(directories)


if __name__ == "__main__":
    unittest.main()
