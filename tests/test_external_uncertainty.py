import unittest

from cxr_auditbench.evaluation.external_uncertainty import bootstrap_external_auroc_gap


class ExternalUncertaintyTests(unittest.TestCase):
    # Each patient contributes both classes, so all draws are estimable.
    labels = [0, 1, 0, 1, 0, 1]
    groups = ["a", "a", "b", "b", "c", "c"]
    options = dict(seed=44, iterations=2000, min_class_patients=2, min_usable_fraction=.99)

    def test_paired_identical_cohort_has_exact_zero_interval(self):
        cohort = self.labels, [.1, .9, .3, .2, .5, .7], self.groups
        result = bootstrap_external_auroc_gap(cohort, cohort, design="paired_clusters", **self.options)
        self.assertEqual((result["egg"], result["lower"], result["upper"]), (0, 0, 0))
        self.assertEqual(result["usable_draws"], 2000)
        self.assertNotIn("patient cluster IDs", str(result))

    def test_independent_perfect_and_reversed_rankings_have_unit_gap(self):
        reference = self.labels, [0, 1] * 3, self.groups
        other = self.labels, [1, 0] * 3, ["x", "x", "y", "y", "z", "z"]
        result = bootstrap_external_auroc_gap(reference, other, design="independent_clusters", **self.options)
        self.assertEqual((result["egg"], result["lower"], result["upper"]), (1, 1, 1))
        with self.assertRaisesRegex(ValueError, "membership"):
            bootstrap_external_auroc_gap(reference, reference, design="independent_clusters", **self.options)
