"""Whole-cluster uncertainty tests using only synthetic in-memory inputs."""

from collections import Counter
import json
import math
import random
import unittest
from unittest.mock import patch

from cxr_auditbench.evaluation.classification import summarize_binary
from cxr_auditbench.evaluation.uncertainty import (
    _percentile, bootstrap_binary, bootstrap_paired_macro_auroc,
)


class ClusterBootstrapTests(unittest.TestCase):
    def fixture(self):
        return [0, 1] * 5, [0.1, 0.9, 0.2, 0.8, 0.3, 0.7, 0.4, 0.6, 0.45, 0.55], [f"private-patient-{index}" for index in range(5) for _ in range(2)]

    def test_seeded_results_are_reproducible_and_do_not_change_global_rng(self):
        inputs = self.fixture()
        random.seed(17)
        state = random.getstate()
        first = bootstrap_binary(*inputs, iterations=50, seed=123, probabilities=True)
        self.assertEqual(first, bootstrap_binary(*inputs, iterations=50, seed=123, probabilities=True))
        self.assertEqual(random.getstate(), state)
        self.assertEqual(first["status"], "estimated")
        self.assertNotIn("private-patient", json.dumps(first, allow_nan=False))

    def test_perfect_ranking_interval_and_probability_metrics(self):
        result = bootstrap_binary(*self.fixture(), iterations=40, probabilities=True)
        for metric in ("auroc", "average_precision"):
            self.assertEqual(result["intervals"][metric]["lower"], 1)
            self.assertEqual(result["intervals"][metric]["upper"], 1)
        for metric in ("brier", "ece"):
            interval = result["intervals"][metric]
            self.assertEqual(interval["status"], "estimated")
            self.assertTrue(0 <= interval["lower"] <= interval["upper"] <= 1)

    def test_entire_unequal_sized_groups_are_resampled_with_multiplicity(self):
        labels = [0, 1, 0, 1, 0, 1]
        scores = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
        groups = ["private-A", "private-A", "private-B", "private-B", "private-B", "private-C"]
        seen = []

        def capture(sampled_labels, sampled_scores, **kwargs):
            seen.append(tuple(sampled_scores))
            return summarize_binary(sampled_labels, sampled_scores, **kwargs)

        with patch("cxr_auditbench.evaluation.uncertainty.summarize_binary", side_effect=capture):
            result = bootstrap_binary(labels, scores, groups, iterations=80, min_groups=3, min_class_groups=1, min_usable_fraction=0.5)
        self.assertEqual(result["iterations_attempted"], 80)
        for sampled in seen[1:]:
            counts = Counter(sampled)
            self.assertEqual(counts[0.1], counts[0.2])
            self.assertEqual(counts[0.3], counts[0.4])
            self.assertEqual(counts[0.3], counts[0.5])
            self.assertEqual(counts[0.1] + counts[0.3] + counts[0.6], 3)
        self.assertGreater(len(set(map(len, seen[1:]))), 1)

    def test_group_order_is_canonical_not_first_occurrence(self):
        labels, scores, groups = self.fixture()
        order = list(reversed(range(len(labels))))
        first = bootstrap_binary(labels, scores, groups, iterations=30, seed=8, probabilities=True)
        second = bootstrap_binary([labels[i] for i in order], [scores[i] for i in order], [groups[i] for i in order], iterations=30, seed=8, probabilities=True)
        self.assertEqual(first, second)

    def test_single_class_draws_and_unusable_counts_are_reported_per_metric(self):
        result = bootstrap_binary([0, 1], [0.1, 0.9], ["private-A", "private-B"], iterations=100, seed=1, min_groups=2, min_class_groups=1, min_usable_fraction=0.8, probabilities=True)
        self.assertGreater(result["single_class_draws"], 0)
        auc = result["intervals"]["auroc"]
        self.assertEqual(auc["unusable_draws"], result["single_class_draws"])
        self.assertEqual(auc["usable_draws"] + auc["unusable_draws"], 100)
        self.assertEqual(auc["status"], "insufficient_evidence")
        self.assertIsNone(auc["lower"])
        self.assertEqual(result["intervals"]["brier"]["usable_draws"], 100)

    def test_probabilities_are_never_inferred(self):
        result = bootstrap_binary(*self.fixture(), iterations=20)
        self.assertIsNone(result["intervals"]["brier"]["estimate"])
        self.assertIsNone(result["intervals"]["ece"]["lower"])
        self.assertEqual(result["intervals"]["brier"]["usable_draws"], 0)

    def test_empty_single_class_and_small_cluster_support_have_no_intervals(self):
        cases = [([], [], []), ([1, 1, 1, 1, 1], [0.9] * 5, list(range(5))), ([0, 1], [0.1, 0.9], ["same", "same"])]
        for inputs in cases:
            with self.subTest(n=len(inputs[0])):
                result = bootstrap_binary(*inputs, iterations=20)
                self.assertEqual(result["status"], "insufficient_evidence")
                self.assertEqual(result["iterations_attempted"], 0)
                self.assertTrue(all(item["lower"] is None for item in result["intervals"].values()))

    def test_linear_percentile_has_declared_endpoints_and_interpolation(self):
        self.assertEqual(_percentile([4, 0, 2, 6], 0), 0)
        self.assertEqual(_percentile([4, 0, 2, 6], 1), 6)
        self.assertEqual(_percentile([4, 0, 2, 6], 0.25), 1.5)
        self.assertEqual(_percentile([1], 0.95), 1)

    def test_invalid_data_and_group_ids_fail_without_disclosing_identifiers(self):
        cases = [([0, 1], [0.1], ["private-A"]), ([0, 1], [0.1, math.nan], ["private-A", "private-B"]), ([0, 2], [0.1, 0.9], ["private-A", "private-B"]), ([0, 1], [0.1, 0.9], ["private-A"]), ([0, 1], [0.1, 0.9], ["private-A", None]), ([0, 1], [0.1, 0.9], ["private-A", True])]
        for inputs in cases:
            with self.subTest(inputs=type(inputs[0]).__name__):
                with self.assertRaises(ValueError) as caught:
                    bootstrap_binary(*inputs)
                self.assertNotIn("private-A", str(caught.exception))

    def test_invalid_bootstrap_configuration_is_rejected(self):
        for kwargs in ({"iterations": 1}, {"iterations": True}, {"seed": -1}, {"seed": True}, {"min_groups": 1}, {"min_class_groups": 0}, {"confidence_level": 1}, {"confidence_level": math.nan}, {"min_usable_fraction": 0}, {"min_usable_fraction": 1.1}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    bootstrap_binary(*self.fixture(), **kwargs)


class PairedMacroAurocBootstrapTests(unittest.TestCase):
    def fixture(self):
        labels = {"A": [0, 1, 0, 1, 0, 1, 0, 1]}
        scores_a = {"A": [0.1, 0.8, 0.2, 0.9, 0.4, 0.7, 0.3, 0.95]}
        scores_b = {"A": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]}
        study_ids = [f"study-{index}" for index in range(8)]
        patient_ids = [f"patient-{index // 2}" for index in range(8)]
        return labels, scores_a, scores_b, study_ids, study_ids, study_ids, patient_ids

    def test_paired_delta_is_deterministic_and_patient_ids_are_not_exported(self):
        inputs = self.fixture()
        options = {
            "label_names": ["A"],
            "model_a_id": "model_a",
            "model_b_id": "model_b",
            "iterations": 2000,
            "seed": 17,
            "min_groups": 4,
            "min_class_groups": 2,
            "min_usable_fraction": 0.5,
        }
        first = bootstrap_paired_macro_auroc(*inputs, **options)
        second = bootstrap_paired_macro_auroc(*inputs, **options)
        self.assertEqual(first, second)
        self.assertEqual(first["point_estimate"]["difference_model_a_minus_model_b"], 0.375)
        self.assertEqual(first["interval"]["status"], "estimated")
        self.assertNotIn("patient-0", json.dumps(first, allow_nan=False))
        self.assertNotIn("study-0", json.dumps(first, allow_nan=False))

    def test_model_rows_and_patient_groups_must_match(self):
        labels, scores_a, scores_b, study_ids, model_a_ids, model_b_ids, patient_ids = self.fixture()
        scores_b["A"] = scores_b["A"][:-1]
        with self.assertRaises(ValueError):
            bootstrap_paired_macro_auroc(
                labels, scores_a, scores_b, study_ids, model_a_ids, model_b_ids, patient_ids,
                label_names=["A"], model_a_id="model_a", model_b_id="model_b",
                iterations=2000, min_groups=4, min_class_groups=2,
                min_usable_fraction=0.5,
            )

    def test_minimum_bootstrap_iterations_and_required_support(self):
        labels, scores_a, scores_b, study_ids, model_a_ids, model_b_ids, patient_ids = self.fixture()
        for options in (
            {"iterations": 1999, "min_groups": 4, "min_class_groups": 2, "min_usable_fraction": 0.5},
            {"iterations": 2000, "min_groups": 1, "min_class_groups": 2, "min_usable_fraction": 0.5},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                bootstrap_paired_macro_auroc(
                    labels, scores_a, scores_b, study_ids, model_a_ids, model_b_ids, patient_ids,
                    label_names=["A"], model_a_id="model_a", model_b_id="model_b",
                    **options,
                )

    def test_keyed_permutation_restores_alignment_and_preserves_interval(self):
        labels, a, b, ids, a_ids, b_ids, patients = self.fixture()
        opts = dict(label_names=["A"], model_a_id="a", model_b_id="b",
                    min_groups=4, min_class_groups=2, min_usable_fraction=0.5)
        run = bootstrap_paired_macro_auroc
        correct = run(labels, a, b, ids, a_ids, b_ids, patients, **opts)
        reversed_scores = {"A": b["A"][::-1]}
        positional_distortion = run(labels, a, reversed_scores, ids, a_ids, b_ids, patients, **opts)
        self.assertNotEqual(correct["point_estimate"], positional_distortion["point_estimate"])
        self.assertEqual(correct, run(labels, a, reversed_scores, ids, a_ids, b_ids[::-1], patients, **opts))

    def test_duplicate_and_missing_model_keys_and_wrong_patient_length_are_rejected(self):
        labels, a, b, ids, a_ids, b_ids, patients = self.fixture()
        for bad_ids, groups in ((b_ids[:-1] + [b_ids[0]], patients),
                                (b_ids[:-1] + ["absent"], patients), (b_ids, patients[:-1])):
            with self.subTest(bad_ids=bad_ids, groups=groups), self.assertRaises(ValueError):
                bootstrap_paired_macro_auroc(labels, a, b, ids, a_ids, bad_ids, groups,
                    label_names=["A"], model_a_id="a", model_b_id="b",
                    min_groups=4, min_class_groups=2, min_usable_fraction=0.5)

    def test_support_counts_patients_and_blocks_both_rare_class_directions(self):
        _, a, b, ids, a_ids, b_ids, patients = self.fixture()
        for rare, name in ((1, "positive"), (0, "negative")):
            labels = {"A": [rare, rare] + [1 - rare] * 6}
            result = bootstrap_paired_macro_auroc(labels, a, b, ids, a_ids, b_ids, patients,
                label_names=["A"], model_a_id="a", model_b_id="b",
                min_groups=4, min_class_groups=2, min_usable_fraction=0.5)
            self.assertIn(f"{name}_patient_cluster_support_below_minimum:A", result["interval"]["reasons"])
            self.assertEqual(result["interval"]["usable_draws"], 0)


if __name__ == "__main__":
    unittest.main()
