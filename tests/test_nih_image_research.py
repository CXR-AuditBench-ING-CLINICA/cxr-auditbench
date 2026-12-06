import contextlib
from hashlib import sha256
import importlib.util
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cxr_auditbench.cli import main


@unittest.skipUnless(importlib.util.find_spec("numpy"), "inference dependencies are optional")
class ResearchImageTests(unittest.TestCase):
    def test_weighted_ties_and_missing_support(self):
        import numpy as np
        from cxr_auditbench.evaluation.image_research import interval, rank_metrics

        scores = np.array([0.9, 0.9, 0.1, 0.1])
        labels = np.array([1, 0, 1, 0])
        one_cluster_per_row = np.arange(4)
        repeated = np.array([[1, 1, 1, 1], [2, 0, 0, 1], [1, 0, 1, 0]])
        result = rank_metrics(labels, scores, repeated, one_cluster_per_row, np.ones(4))
        np.testing.assert_allclose(result[:2], [[.5, .5], [1., 1.]])
        self.assertTrue(np.isnan(result[2, 0]))
        self.assertEqual(interval(result[:, 0], True, .95, .95)["status"], "INSUFFICIENT_EVIDENCE")

    def test_cli_checks_protocol_before_trying_prediction_paths(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            protocol = root / "protocol.json"
            protocol.write_text("{}", encoding="utf-8")
            prefix = ["research", "pair-images", "--first", str(root/"missing-first"),
                      "--second", str(root/"missing-second"), "--selection-protocol", str(protocol),
                      "--analysis-protocol", str(protocol), "--selection-sha256", "0"*64,
                      "--analysis-sha256", sha256(protocol.read_bytes()).hexdigest(),
                      "--output", str(root/"output")]
            with contextlib.redirect_stdout(StringIO()) as output:
                ret = main(prefix)
            self.assertEqual(ret, 2)
            self.assertIn("Frozen research input SHA-256 differs", output.getvalue())
            self.assertFalse((root/"output").exists())
