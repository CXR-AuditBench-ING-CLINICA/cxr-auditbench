"""Independent synthetic examples for per-label classification summaries."""

from itertools import permutations
import json
import random
import unittest

from cxr_auditbench.evaluation.classification import summarize_binary


class ClassificationMetricsTests(unittest.TestCase):
    def test_perfect_ranking(self):
        result = summarize_binary([0, 1, 0, 1], [0.1, 0.9, 0.2, 0.8])
        self.assertEqual(result["auroc"], 1)
        self.assertEqual(result["average_precision"], 1)
        self.assertEqual((result["n"], result["positives"], result["negatives"]), (4, 2, 2))
        self.assertEqual(result["prevalence"], 0.5)

    def test_reversed_ranking(self):
        result = summarize_binary([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1])
        self.assertEqual(result["auroc"], 0)
        self.assertAlmostEqual(result["average_precision"], 5 / 12)

    def test_official_average_precision_example_uses_noninterpolated_area(self):
        result = summarize_binary([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8])
        self.assertEqual(result["auroc"], 0.75)
        self.assertAlmostEqual(result["average_precision"], 5 / 6)

    def test_all_ties_return_auc_half_and_ap_prevalence(self):
        result = summarize_binary([0, 0, 0, 1], [7.0] * 4)
        self.assertEqual(result["auroc"], 0.5)
        self.assertEqual(result["average_precision"], 0.25)

    def test_partial_ties_share_one_threshold(self):
        result = summarize_binary([1, 0, 1, 0], [0.8, 0.8, 0.3, 0.1])
        self.assertEqual(result["auroc"], 0.625)
        self.assertAlmostEqual(result["average_precision"], 7 / 12)

    def test_tie_results_do_not_depend_on_row_order(self):
        observations = [(1, 0.8), (0, 0.8), (1, 0.3), (0, 0.1)]
        expected = summarize_binary(*zip(*observations))
        for reordered in permutations(observations):
            result = summarize_binary(*zip(*reordered))
            self.assertEqual(result["auroc"], expected["auroc"])
            self.assertEqual(result["average_precision"], expected["average_precision"])

    def test_auc_matches_pairwise_probability_oracle_with_ties(self):
        rng = random.Random(29)
        for _ in range(30):
            labels = [0, 1] + [rng.randrange(2) for _ in range(18)]
            scores = [float(rng.randrange(5)) for _ in labels]
            positive = [score for label, score in zip(labels, scores) if label]
            negative = [score for label, score in zip(labels, scores) if not label]
            expected = sum(
                1 if high > low else 0.5 if high == low else 0
                for high in positive for low in negative
            ) / (len(positive) * len(negative))
            self.assertAlmostEqual(summarize_binary(labels, scores)["auroc"], expected)

    def test_ap_matches_independent_threshold_enumeration(self):
        labels = [1, 0, 1, 0, 0, 1, 0]
        scores = [1.0, 1.0, -2.0, -1.0, 0.0, 0.0, -2.0]
        previous_recall = 0
        expected = 0
        for threshold in sorted(set(scores), reverse=True):
            predicted = [label for label, score in zip(labels, scores) if score >= threshold]
            recall = sum(predicted) / sum(labels)
            precision = sum(predicted) / len(predicted)
            expected += (recall - previous_recall) * precision
            previous_recall = recall
        self.assertAlmostEqual(summarize_binary(labels, scores)["average_precision"], expected)

    def test_increasing_transform_preserves_ranking_metrics(self):
        labels, scores = [0, 1, 1, 0], [-10.0, 8.0, 2.0, 4.0]
        left = summarize_binary(labels, scores)
        right = summarize_binary(labels, [score * 7 + 100 for score in scores])
        self.assertEqual(left["auroc"], right["auroc"])
        self.assertEqual(left["average_precision"], right["average_precision"])

    def test_rank_scores_are_not_automatically_probability_metrics(self):
        result = summarize_binary([0, 1], [0.1, 0.9])
        self.assertIsNone(result["brier"])
        self.assertIsNone(result["ece"])
        self.assertIsNone(result["calibration_bins"])
        self.assertIn("probability_metrics", result["metric_notes"])
        self.assertEqual(result["score_semantics"], "ranking_score")

    def test_negative_and_unbounded_ranking_scores_are_supported(self):
        result = summarize_binary([0, 1], [-1000.0, 1234.0])
        self.assertEqual(result["auroc"], 1)
        self.assertIsNone(result["brier"])

    def test_binary_brier_matches_official_example(self):
        result = summarize_binary([0, 1, 1, 0], [0.1, 0.9, 0.8, 0.3], probabilities=True)
        self.assertAlmostEqual(result["brier"], 0.0375)
        self.assertEqual(result["score_semantics"], "declared_positive_class_probability")

    def test_perfect_binary_probabilities_have_zero_brier_and_ece(self):
        result = summarize_binary([0, 1], [0.0, 1.0], probabilities=True)
        self.assertEqual(result["brier"], 0)
        self.assertEqual(result["ece"], 0)

    def test_balanced_constant_half_probability_has_ece_zero_brier_quarter(self):
        result = summarize_binary([0, 1], [0.5, 0.5], probabilities=True)
        self.assertEqual(result["brier"], 0.25)
        self.assertEqual(result["ece"], 0)

    def test_ece_uses_positive_fraction_not_thresholded_prediction_accuracy(self):
        result = summarize_binary([0, 1], [0.1, 0.9], probabilities=True, bins=1)
        self.assertEqual(result["ece"], 0)
        self.assertEqual(result["calibration_bins"][0]["fraction_positive"], 0.5)
        self.assertEqual(result["calibration_bins"][0]["mean_probability"], 0.5)

    def test_equal_width_bins_have_declared_boundary_convention(self):
        result = summarize_binary([0, 1, 1], [0.0, 0.5, 1.0], probabilities=True, bins=2)
        table = result["calibration_bins"]
        self.assertEqual([row["count"] for row in table], [1, 2])
        self.assertEqual([row["index"] for row in table], [0, 1])
        self.assertFalse(table[0]["upper_bound_inclusive"])
        self.assertTrue(table[1]["upper_bound_inclusive"])
        self.assertAlmostEqual(result["ece"], 1 / 6)

    def test_decimal_boundary_is_not_shifted_by_multiplication_rounding(self):
        result = summarize_binary([0, 1], [0.58, 0.59], probabilities=True, bins=100)
        self.assertEqual([row["index"] for row in result["calibration_bins"]], [58, 59])

    def test_empty_bins_are_omitted_without_losing_support(self):
        result = summarize_binary([0, 1, 0], [0.01, 0.99, 0.02], probabilities=True, bins=10)
        self.assertEqual([row["index"] for row in result["calibration_bins"]], [0, 9])
        self.assertEqual(sum(row["count"] for row in result["calibration_bins"]), 3)
        self.assertEqual(result["calibration_bin_count"], 10)

    def test_all_positive_support_retains_ap_but_omits_undefined_auroc(self):
        result = summarize_binary([1, 1], [0.1, 0.9], probabilities=True)
        self.assertIsNone(result["auroc"])
        self.assertIn("auroc", result["metric_notes"])
        self.assertEqual(result["average_precision"], 1)
        self.assertAlmostEqual(result["brier"], 0.41)

    def test_no_positive_support_reports_auc_and_ap_undefined(self):
        result = summarize_binary([0, 0], [0.1, 0.9], probabilities=True)
        self.assertIsNone(result["auroc"])
        self.assertIsNone(result["average_precision"])
        self.assertIn("average_precision", result["metric_notes"])
        self.assertAlmostEqual(result["brier"], 0.41)

    def test_single_observation_is_reported_without_fabricated_auc(self):
        result = summarize_binary([0], [0.25], probabilities=True)
        self.assertEqual(result["n"], 1)
        self.assertIsNone(result["auroc"])
        self.assertIsNone(result["average_precision"])
        self.assertEqual(result["brier"], 0.0625)
        self.assertEqual(result["ece"], 0.25)

    def test_no_uncertainty_interval_is_fabricated(self):
        result = summarize_binary([0, 1], [0.1, 0.9])
        self.assertEqual(result["uncertainty"]["status"], "not_estimated")
        self.assertNotIn("ci", result)
        self.assertNotIn("PASS", json.dumps(result))

    def test_result_is_finite_json_with_explicit_nulls(self):
        serialized = json.dumps(summarize_binary([0], [3]), allow_nan=False)
        self.assertIn("null", serialized)

    def test_empty_or_mismatched_sequences_are_rejected(self):
        for labels, scores in (([], []), ([0], []), ([0, 1], [0.5])):
            with self.subTest(labels=labels, scores=scores), self.assertRaises(ValueError):
                summarize_binary(labels, scores)

    def test_missing_nonbinary_and_noninteger_labels_are_rejected(self):
        for label in (None, "", "1", -1, 2, 0.0, True, float("nan"), float("inf")):
            with self.subTest(label=label), self.assertRaises(ValueError):
                summarize_binary([0, label], [0.1, 0.9])

    def test_missing_nonfinite_or_nonnumeric_scores_are_rejected(self):
        for score in (None, "", "0.9", True, [0.9], float("nan"), float("inf"), -float("inf"), 10**1000):
            with self.subTest(score=score), self.assertRaises(ValueError):
                summarize_binary([0, 1], [0.1, score])

    def test_out_of_range_declared_probabilities_are_rejected(self):
        for score in (-0.01, 1.01):
            with self.subTest(score=score), self.assertRaises(ValueError):
                summarize_binary([0, 1], [0.1, score], probabilities=True)

    def test_unordered_or_string_containers_are_rejected(self):
        for labels, scores in (("01", [0.1, 0.9]), ({0, 1}, [0.1, 0.9]), ({0: 0, 1: 1}, [0.1, 0.9]), ([0, 1], {0.1, 0.9})):
            with self.subTest(labels=labels, scores=scores), self.assertRaises(ValueError):
                summarize_binary(labels, scores)

    def test_nonsequence_generators_are_rejected(self):
        with self.assertRaises(ValueError):
            summarize_binary((x for x in (0, 1)), [0.1, 0.9])

    def test_invalid_calibration_configuration_is_rejected(self):
        for bins in (0, -1, True, 1.5, 10_001):
            with self.subTest(bins=bins), self.assertRaises(ValueError):
                summarize_binary([0, 1], [0.1, 0.9], bins=bins)
        for declaration in (1, "true", None):
            with self.subTest(declaration=declaration), self.assertRaises(ValueError):
                summarize_binary([0, 1], [0.1, 0.9], probabilities=declaration)


if __name__ == "__main__":
    unittest.main()
