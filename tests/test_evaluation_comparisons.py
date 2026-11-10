"""Project-proposed comparison formulas on explicitly synthetic inputs."""

import json
import math
import unittest

from cxr_auditbench.evaluation.comparisons import (
    summarize_external_gap, summarize_paired_shift, summarize_subgroups,
)


def summary(value, *, metric="auroc", n=20, positives=10):
    return {"n": n, "positives": positives, "negatives": n - positives, metric: value}


class ExternalGapTests(unittest.TestCase):
    def call(self, reference=None, sites=None, **kwargs):
        options = dict(metric="auroc", higher_is_better=True, min_samples=10, min_class_count=3)
        options.update(kwargs)
        return summarize_external_gap(reference if reference is not None else summary(0.9), sites if sites is not None else {"site-A": summary(0.7), "site-B": summary(0.8)}, **options)

    def test_egg_and_worst_site_quality(self):
        result = self.call()
        self.assertAlmostEqual(result["sites"]["site-A"]["egg"], 0.2)
        self.assertEqual(result["wsp"], 0.7)
        self.assertIsNone(result["sites"]["site-A"]["prr"])
        self.assertEqual(result["metric_family"], "PROJECT_PROPOSED")
        self.assertEqual(result["status"], "descriptive")
        json.dumps(result, allow_nan=False)

    def test_improved_external_quality_has_negative_gap(self):
        self.assertAlmostEqual(self.call(sites={"better": summary(1)})["sites"]["better"]["egg"], -0.1)

    def test_lower_is_better_is_explicitly_oriented(self):
        result = self.call(summary(0.1, metric="brier"), {"site": summary(0.3, metric="brier")}, metric="brier", higher_is_better=False)
        self.assertAlmostEqual(result["sites"]["site"]["egg"], 0.2)
        self.assertEqual(result["wsp"], -0.3)
        self.assertEqual(result["q_orientation"], "negative_metric")

    def test_undefined_single_class_or_small_sites_make_complete_wsp_insufficient(self):
        for item in (summary(None), summary(0.8, n=4, positives=2), summary(0.8, n=20, positives=20)):
            result = self.call(sites={"supported": summary(0.7), "unsupported": item})
            self.assertEqual(result["status"], "insufficient_evidence")
            self.assertIsNone(result["wsp"])
            self.assertEqual(result["wsp_among_eligible_sites"], 0.7)
            self.assertIsNone(result["sites"]["unsupported"]["egg"])

    def test_empty_sites_or_missing_reference_metric_are_insufficient(self):
        self.assertEqual(self.call(sites={})["status"], "insufficient_evidence")
        result = self.call(reference=summary(None))
        self.assertIsNone(result["sites"]["site-A"]["egg"])

    def test_prr_only_for_explicit_meaningful_ratio_scale(self):
        result = self.call(summary(4, metric="utility"), {"site": summary(3, metric="utility")}, metric="utility", ratio_meaningful=True, ratio_basis="Synthetic utility with meaningful absolute zero.")
        self.assertEqual(result["sites"]["site"]["prr"], 0.75)
        self.assertIsNone(self.call(summary(0, metric="utility"), {"site": summary(1, metric="utility")}, metric="utility", ratio_meaningful=True, ratio_basis="Meaningful zero.")["sites"]["site"]["prr"])
        for metric in ("auroc", "average_precision"):
            with self.assertRaises(ValueError):
                self.call(metric=metric, ratio_meaningful=True, ratio_basis="Not a valid ratio-scale justification.")
        with self.assertRaises(ValueError):
            self.call(metric="utility", ratio_meaningful=True)

    def test_invalid_support_nonfinite_values_or_directions_are_rejected(self):
        for item in (summary(math.nan), summary(math.inf), summary(True), summary(1.1), {"n": 10, "positives": 3, "negatives": 8, "auroc": 0.8}):
            with self.assertRaises(ValueError):
                self.call(sites={"site": item})
        with self.assertRaises(ValueError):
            self.call(higher_is_better=False)


class SubgroupTests(unittest.TestCase):
    labels = [0, 1, 0, 1, 0, 1, 0, 1]
    scores = [0.1, 0.9, 0.2, 0.8, 0.9, 0.1, 0.8, 0.2]
    masks = {"group-A": [True] * 4 + [False] * 4, "group-B": [False] * 4 + [True] * 4}

    def call(self, **kwargs):
        options = dict(metric="auroc", higher_is_better=True, min_group_size=4, min_class_count=2)
        options.update(kwargs)
        return summarize_subgroups(self.labels, self.scores, self.masks, **options)

    def test_supported_subgroups_have_declared_support_and_range(self):
        result = self.call()
        self.assertEqual(result["spr"], 1)
        self.assertEqual(result["groups"]["group-A"]["positives"], 2)
        self.assertEqual(result["groups"]["group-B"]["q"], 0)
        self.assertEqual(result["n_unassigned"], 0)

    def test_small_group_is_not_silently_removed_from_complete_range(self):
        result = self.call(min_group_size=5)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["spr"])

    def test_empty_single_class_and_one_group_are_insufficient(self):
        for labels, scores, groups in (([], [], {"empty": []}), ([1, 1], [0.9, 0.8], {"positive": [True, True]}), ([0, 1], [0.1, 0.9], {"only": [True, True]})):
            result = summarize_subgroups(labels, scores, groups, metric="auroc", higher_is_better=True, min_group_size=2, min_class_count=1)
            self.assertEqual(result["status"], "insufficient_evidence")
            self.assertIsNone(result["spr"])

    def test_overlapping_masks_and_unassigned_rows_are_reported(self):
        masks = {"all": [True, True, True, False], "overlap": [True, True, False, False]}
        result = summarize_subgroups([0, 1, 0, 1], [0.1, 0.9, 0.2, 0.8], masks, metric="auroc", higher_is_better=True, min_group_size=2, min_class_count=1)
        self.assertEqual(result["n_unassigned"], 1)
        self.assertEqual(result["n_multiple_memberships"], 2)

    def test_probability_metrics_require_probability_contract(self):
        with self.assertRaises(ValueError):
            self.call(metric="brier", higher_is_better=False)
        result = self.call(metric="brier", higher_is_better=False, probabilities=True)
        self.assertGreater(result["spr"], 0)

    def test_nonboolean_or_misaligned_masks_and_nonfinite_scores_are_rejected(self):
        for groups in ({"bad": [1] * 8}, {"bad": [True]}, {"bad": [True] * 7 + [None]}):
            with self.assertRaises(ValueError):
                summarize_subgroups(self.labels, self.scores, groups, metric="auroc", higher_is_better=True, min_group_size=2, min_class_count=1)
        with self.assertRaises(ValueError):
            summarize_subgroups([0, 1], [0.1, math.inf], {}, metric="auroc", higher_is_better=True, min_group_size=2, min_class_count=1)


class PairedShiftTests(unittest.TestCase):
    labels = [0, 0, 1, 1]
    clean = [0.1, 0.4, 0.35, 0.8]

    def call(self, transformed=None, **kwargs):
        options = dict(decision_threshold=0.5, metric="auroc", higher_is_better=True, epsilon=0.01, min_samples=4, min_class_count=2, transformation_id="synthetic-marker-removal", transformation_validated=True, preserves_target=True)
        options.update(kwargs)
        return summarize_paired_shift(self.labels, self.clean, transformed if transformed is not None else [0.5] * 4, **options)

    def test_sri_uses_normalized_quality_difference_and_ccr_counts_pairs(self):
        result = self.call()
        self.assertEqual(result["clean_quality"]["q"], 0.75)
        self.assertEqual(result["transformed_quality"]["q"], 0.5)
        self.assertAlmostEqual(result["sri"], 1 / 3)
        self.assertEqual(result["ccr"], 0.25)
        self.assertEqual(result["metric_family"], "PROJECT_PROPOSED")
        json.dumps(result, allow_nan=False)

    def test_identical_pair_has_zero_sri_and_full_consistency(self):
        result = self.call(self.clean)
        self.assertEqual(result["sri"], 0)
        self.assertEqual(result["ccr"], 1)
        self.assertEqual(result["mean_absolute_score_drift"], 0)

    def test_zero_clean_quality_uses_explicit_epsilon(self):
        result = summarize_paired_shift([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1], [0.1, 0.2, 0.8, 0.9], decision_threshold=0.5, metric="auroc", higher_is_better=True, epsilon=0.1, min_samples=4, min_class_count=2, transformation_id="synthetic", transformation_validated=True, preserves_target=True)
        self.assertEqual(result["sri"], 10)
        self.assertEqual(result["ccr"], 0)
        self.assertEqual(result["error_rate_change"], -1)

    def test_unvalidated_or_target_changing_transforms_have_no_sri_or_ccr(self):
        for kwargs in ({"transformation_validated": False}, {"preserves_target": False}):
            result = self.call(**kwargs)
            self.assertEqual(result["status"], "insufficient_evidence")
            self.assertIsNone(result["sri"])
            self.assertIsNone(result["ccr"])
            self.assertIsNotNone(result["max_absolute_score_drift"])

    def test_empty_single_class_or_small_pairs_are_insufficient(self):
        for labels, scores in (([], []), ([1, 1], [0.8, 0.9]), ([0, 1], [0.1, 0.9])):
            result = summarize_paired_shift(labels, scores, scores, decision_threshold=0.5, metric="auroc", higher_is_better=True, epsilon=0.01, min_samples=4, min_class_count=1, transformation_id="synthetic", transformation_validated=True, preserves_target=True)
            self.assertEqual(result["status"], "insufficient_evidence")
            self.assertIsNone(result["sri"])

    def test_loss_metric_orientation_and_probability_contract(self):
        with self.assertRaises(ValueError):
            self.call(metric="brier", higher_is_better=False)
        result = self.call(metric="brier", higher_is_better=False, probabilities=True)
        self.assertEqual(result["q_orientation"], "negative_metric")
        self.assertGreaterEqual(result["sri"], 0)

    def test_invalid_pair_configuration_or_values_are_rejected(self):
        for kwargs in ({"epsilon": 0}, {"epsilon": math.nan}, {"decision_threshold": True}, {"transformation_validated": 1}, {"preserves_target": None}, {"transformation_id": ""}, {"metric": "unknown"}):
            with self.assertRaises(ValueError):
                self.call(**kwargs)
        for transformed in ([0.1], [0.1, 0.2, math.inf, 0.9], [0.1, 0.2, None, 0.9]):
            with self.assertRaises(ValueError):
                self.call(transformed)


if __name__ == "__main__":
    unittest.main()
