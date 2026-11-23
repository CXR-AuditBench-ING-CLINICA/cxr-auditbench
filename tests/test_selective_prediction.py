"""Synthetic risk-coverage arithmetic and tie invariance."""

import itertools
import json
import math
import unittest

from cxr_auditbench.evaluation.selective_prediction import summarize_selective_binary


class SelectivePredictionTests(unittest.TestCase):
    def test_perfect_predictions_have_zero_risk_and_aurc(self):
        result = summarize_selective_binary([0, 1, 0, 1], [0.1, 0.9, 0.2, 0.8], [4, 3, 2, 1], decision_threshold=0.5)
        self.assertEqual(result["aurc"], 0)
        self.assertEqual(result["full_coverage_risk"], 0)
        self.assertEqual(result["curve"][-1]["coverage"], 1)
        self.assertIsNone(result["coverage_zero_risk"])
        json.dumps(result, allow_nan=False)

    def test_known_right_endpoint_step_area(self):
        # Descending confidence yields cumulative risks 0, 1/2, 1/3, 1/2.
        result = summarize_selective_binary([0, 1, 0, 1], [0.1, 0.1, 0.1, 0.1], [4, 3, 2, 1], decision_threshold=0.5)
        self.assertAlmostEqual(result["aurc"], (0 + 0.5 + 1 / 3 + 0.5) / 4)
        self.assertEqual(result["full_coverage_risk"], 0.5)

    def test_confidence_ties_are_accepted_as_whole_groups(self):
        labels, scores, confidence = [0, 1, 0, 1], [0.1] * 4, [2, 2, 1, 1]
        reference = summarize_selective_binary(labels, scores, confidence, decision_threshold=0.5)
        self.assertEqual([point["accepted"] for point in reference["curve"]], [2, 4])
        self.assertEqual(reference["aurc"], 0.5)
        for order in itertools.permutations(range(4)):
            actual = summarize_selective_binary([labels[i] for i in order], [scores[i] for i in order], [confidence[i] for i in order], decision_threshold=0.5)
            self.assertEqual(reference, actual)

    def test_all_confidence_tied_has_only_full_coverage(self):
        result = summarize_selective_binary([0, 1], [0.1, 0.1], [-3, -3], decision_threshold=0.5)
        self.assertEqual(len(result["curve"]), 1)
        self.assertEqual(result["aurc"], 0.5)

    def test_threshold_equality_predicts_positive(self):
        result = summarize_selective_binary([0, 1], [0.5, 0.5], [1, 1], decision_threshold=0.5)
        self.assertEqual(result["curve"][0]["errors"], 1)
        other = summarize_selective_binary([0, 1], [0.5, 0.5], [1, 1], decision_threshold=0.6)
        self.assertEqual(other["curve"][0]["errors"], 1)

    def test_no_implicit_probability_or_confidence_transform(self):
        result = summarize_selective_binary([0, 1], [-10, 10], [100, -50], decision_threshold=0)
        self.assertEqual(result["aurc"], 0)
        self.assertEqual(result["curve"][0]["confidence_threshold"], 100)

    def test_empty_single_class_and_small_support_are_insufficient(self):
        for labels, scores, confidence, kwargs in (([], [], [], {}), ([1, 1], [1, 1], [2, 1], {}), ([0, 1], [0, 1], [2, 1], {"min_samples": 3})):
            result = summarize_selective_binary(labels, scores, confidence, decision_threshold=0.5, **kwargs)
            self.assertEqual(result["status"], "insufficient_evidence")
            self.assertIsNone(result["aurc"])

    def test_invalid_inputs_and_configuration_are_rejected(self):
        cases = [([0, 1], [0, 1], [1]), ([0, 1], [0, 1], [1, math.inf]), ([0, 1], [0, math.nan], [1, 2]), ([0, 2], [0, 1], [1, 2])]
        for inputs in cases:
            with self.assertRaises(ValueError):
                summarize_selective_binary(*inputs, decision_threshold=0.5)
        for kwargs in ({"decision_threshold": None}, {"decision_threshold": math.inf}, {"decision_threshold": True}, {"decision_threshold": 0.5, "min_samples": 1}, {"decision_threshold": 0.5, "min_class_count": 0}):
            with self.assertRaises(ValueError):
                summarize_selective_binary([0, 1], [0, 1], [2, 1], **kwargs)
        with self.assertRaises(TypeError):
            summarize_selective_binary([0, 1], [0, 1], [2, 1])


if __name__ == "__main__":
    unittest.main()
