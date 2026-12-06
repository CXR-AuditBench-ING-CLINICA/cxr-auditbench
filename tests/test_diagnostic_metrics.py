"""Independent numerical fixtures for new task-compatible audit metrics."""
import math
import unittest

from cxr_auditbench.evaluation.diagnostics import (
    box_iou, summarize_attribution_controls, summarize_attribution_roi, summarize_mask_pair, summarize_ood,
    summarize_logistic_calibration, summarize_pathology_intervention, summarize_uncertainty_error,
)
from cxr_auditbench.evaluation.reproducibility import _summary_differences
from cxr_auditbench.evaluation.selective_prediction import summarize_selective_binary


class DiagnosticMetricsTests(unittest.TestCase):
    def test_ood_direction_ties_and_support(self):
        result = summarize_ood([.1, .2, .4], [.4, .9], score_direction="higher_is_ood", min_per_domain=2)
        self.assertAlmostEqual(result["auroc_ood"], 11/12)
        self.assertAlmostEqual(result["auprc_ood_ap"], 5/6)
        self.assertAlmostEqual(result["fpr_at_95_tpr"], 1/3)
        self.assertEqual(result["achieved_tpr"], 1)
        inverse = summarize_ood([-.1, -.2, -.4], [-.4, -.9], score_direction="higher_is_id", min_per_domain=2)
        self.assertEqual(result["auroc_ood"], inverse["auroc_ood"])
        self.assertIsNone(summarize_ood([], [.4], score_direction="higher_is_ood", min_per_domain=1)["auroc_ood"])

    def test_error_discrimination_uses_supplied_uncertainty(self):
        result = summarize_uncertainty_error([0, 1, 1, 0], [.7, .3, .9, .2], [.7, .9, .1, .3],
                                             decision_threshold=.5)
        self.assertEqual(result["auroc"], 1)
        self.assertEqual(result["positives"], 2)
        self.assertIsNone(result["brier"])

    def test_otri_reduces_each_label_before_averaging(self):
        baseline = {"b": {"T": 3, "x": 4, "y": 1},
                    "a": {"T": 2, "x": 4, "y": 1},
                    "c": {"T": 1, "x": 4, "y": 1},
                    "unreviewed": {}}
        edited = {"a": {"T": 4, "x": 6, "y": 0},
                  "b": {"T": 5, "x": 3, "y": 6},
                  "c": {"T": 3, "x": 20, "y": 3},
                  "unreviewed": {}}
        review = {k: k != "unreviewed" for k in baseline}
        report = summarize_pathology_intervention(baseline, edited, target="T", direction="add",
                                                  validity=review, min_pairs=3)
        self.assertEqual(report["off_target_median_by_label"], {"x": 2, "y": 2})
        self.assertEqual(report["otri"], 2)
        self.assertEqual(report["signed_target_median"], 2)
        self.assertEqual(report["n_excluded"], 1)
        with self.assertRaisesRegex(ValueError, "keys"):
            summarize_pathology_intervention(baseline, {}, target="T", direction="add",
                                             validity=review, min_pairs=3)

    def test_spatial_metrics_spacing_empty_masks_and_frame(self):
        self.assertAlmostEqual(box_iou((0, 0, 2, 2), (1, 0, 3, 2)), 1/3)
        comparison = summarize_mask_pair([(0, 0), (0, 1)], [(0, 1), (0, 2)],
                                         frame_shape=(3, 4), pixel_spacing=(2, 1))
        self.assertEqual(comparison["dice"], .5)
        self.assertAlmostEqual(comparison["iou"], 1/3)
        self.assertAlmostEqual(comparison["hd95"], .95)
        diagonal = summarize_mask_pair([(0, 0)], [(1, 1)], frame_shape=(3, 4), pixel_spacing=(2, 1))
        self.assertAlmostEqual(diagonal["hd95"], math.sqrt(5))
        empty = summarize_mask_pair([], [(0, 1)], frame_shape=(3, 4), pixel_spacing=(2, 1))
        self.assertEqual(empty["dice"], 0)
        self.assertIsNone(empty["hd95"])
        with self.assertRaisesRegex(ValueError, "frame"):
            summarize_mask_pair([(3, 0)], [], frame_shape=(3, 4), pixel_spacing=(2, 1))

    def test_attribution_mass_and_tied_top_points(self):
        result = summarize_attribution_roi({(0, 0): -2, (0, 1): 2, (1, 1): 1}, [(0, 0), (1, 1)],
                                           frame_shape=(2, 2))
        self.assertAlmostEqual(result["mass_in_roi"], 3/5)
        self.assertEqual(result["top_pixel_fraction_in_roi"], .5)
        self.assertIsNone(summarize_attribution_roi({}, [(0, 0)], frame_shape=(2, 2))["mass_in_roi"])

    def test_rpd_pooled_oracle_and_percentile(self):
        # Two repeats against one reference; maximum of their medians is 3.
        result = _summary_differences([0, 0, 0, 0, 3, 4])
        self.assertEqual(result["rpd_median_absolute_drift"], 0)
        self.assertAlmostEqual(result["p95_absolute_drift"], 3.75)
        self.assertEqual(result["max_absolute_drift"], 4)

    def test_selective_prespecified_points_respect_ties_and_support(self):
        result = summarize_selective_binary([0, 1, 0, 1], [.1, .7, .8, .6], [.9, .8, .8, .2],
                                             decision_threshold=.5, max_risk=.3, min_coverage=.5)
        self.assertEqual(result["coverage_at_risk"]["accepted"], 4)
        self.assertEqual(result["risk_at_coverage"]["accepted"], 3)
        self.assertAlmostEqual(result["risk_at_coverage"]["risk"], 1/3)
        missing = summarize_selective_binary([1], [.55], [.9], decision_threshold=.5, min_coverage=.5)
        self.assertIsNone(missing["risk_at_coverage"])


    def test_calibration_recovers_two_exact_empirical_probabilities(self):
        result = summarize_logistic_calibration([0, 0, 0, 1, 0, 1, 1, 1],
                                                [.25]*4 + [.75]*4, min_class_count=2)
        self.assertAlmostEqual(result["intercept"], 0)
        self.assertAlmostEqual(result["slope"], 1)
        separation = summarize_logistic_calibration([0, 0, 1, 1], [.1, .2, .8, .9], min_class_count=2)
        self.assertEqual(separation["reason"], "complete_or_quasi_separation")
        self.assertIsNone(separation["slope"])


    def test_attribution_controls_check_signed_repeat_and_randomized_maps(self):
        result = summarize_attribution_controls(
            {(0, 0): -1}, {(0, 0): -3}, {(0, 1): 4}, frame_shape=(2, 2),
            provenance={"attribution_method": "synthetic", "reference_run": "reference",
                        "repeat_run": "repeated", "parameter_randomization_run": "randomized"})
        self.assertEqual(result["repeat_cosine"], 1)
        self.assertEqual(result["randomization_cosine"], 0)
