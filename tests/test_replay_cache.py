from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cxr_auditbench.evaluation.replay_cache import cache_artifact, verify_prediction_replay


class ReplayCacheTests(unittest.TestCase):
    def test_commit_reuse_and_corruption(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b"synthetic predictions"
            digest = sha256(payload).hexdigest()
            (root / ".incomplete-other").write_bytes(b"interrupted")
            published = cache_artifact(root, "a"*64, digest, payload)
            self.assertEqual(published.read_bytes(), payload)
            self.assertEqual(cache_artifact(root, "a"*64, digest, payload), published)
            self.assertNotEqual(cache_artifact(root, "b"*64, digest, payload), published)
            published.write_bytes(b"corruption")
            with self.assertRaisesRegex(ValueError, "differ"):
                cache_artifact(root, "a"*64, digest, payload)
            self.assertEqual(published.read_bytes(), b"corruption")

    def test_replay_requires_reference_and_three_repetitions(self):
        with self.assertRaisesRegex(ValueError, "three"):
            verify_prediction_replay([1, 2, 3], expected_reference_sha256="a"*64, tolerable_absolute_drift=0)
        measured = {"runtime_manifest": [{"manifest_sha256": "a"*64}],
                    "aggregate": {"max_absolute_drift": .02}, "n_repeats": 3}
        with patch("cxr_auditbench.evaluation.replay_cache.compare_engineering_runs", return_value=measured):
            replay = verify_prediction_replay([1, 2, 3, 4], expected_reference_sha256="a"*64, tolerable_absolute_drift=.01)
            self.assertFalse(replay["replay_within_tolerance"])
            with self.assertRaisesRegex(ValueError, "frozen reference"):
                verify_prediction_replay([1, 2, 3, 4], expected_reference_sha256="b"*64, tolerable_absolute_drift=.03)
