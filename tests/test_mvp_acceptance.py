import copy
import hashlib
from pathlib import Path
import tempfile
import unittest

from cxr_auditbench.evaluation.acceptance import evaluate_acceptance


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "evidence.txt").write_bytes(b"synthetic evidence")
        self.ref = {
            "path": "evidence.txt",
            "sha256": hashlib.sha256(b"synthetic evidence").hexdigest(),
        }
        self.contract = {
            "benchmark_version": "1", "protocol_sha256": "a" * 64,
            "previous_version": "1", "previous_protocol_sha256": "a" * 64,
            "primary_entries": ["model", "dataset"], "checkpoints": {"model": self.ref["sha256"]},
            "external_pairs": ["model:dataset"], "audit_cases": ["study"],
            "primary_metrics": ["macro_auc"], "critical_artifacts": ["predictions", "analysis"],
            "decisions": ["card:row"], "rpd_tolerance": 0.001,
        }
        self.evidence = {
            "bibliography": {k: {"doi": "10.1000/test", "verification": self.ref}
                             for k in ("model", "dataset")},
            "checkpoints": {"model": self.ref},
            "lineage": {"model:dataset": {"state": "EXTERNAL_ELIGIBLE",
                        "granularity": "checkpoint_specific", "verification": self.ref}},
            "replay": {"study": {"matched": True, "verification": self.ref}},
            "metrics": {"macro_auc": {"passed": True, "verification": self.ref}},
            "artifacts": {k: self.ref for k in ("predictions", "analysis")},
            "rpd": {"value": 0.002, "measurement": self.ref, "investigation": self.ref},
            "decisions": {"card:row": {"status": "PASS", "verification": self.ref}},
            "protocol": {"benchmark_version": "1", "protocol_sha256": "a" * 64,
                         "previous_version": "1", "previous_protocol_sha256": "a" * 64,
                         "version_record": self.ref},
        }

    def test_all_nine_pass_with_complete_synthetic_evidence(self):
        result = evaluate_acceptance(self.root, self.contract, self.evidence)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(result["gates"]), 9)

    def test_each_criterion_fails_on_its_own_mutation(self):
        mutations = (
            ("C01", "bibliography", {}),
            ("C02", "checkpoints", {"model": dict(self.ref, sha256="b" * 64)}),
            ("C03", "lineage", {"model:dataset": {"state": "UNKNOWN",
             "granularity": "publication_family", "verification": self.ref}}),
            ("C04", "replay", {}),
            ("C05", "metrics", {"macro_auc": {"passed": False, "verification": self.ref}}),
            ("C06", "artifacts", {"analysis": self.ref}),
            ("C07", "rpd", {"value": 0.002, "measurement": self.ref}),
            ("C08", "decisions", {"card:row": {"status": "WARN", "verification": None}}),
            ("C09", "protocol", dict(self.evidence["protocol"], previous_protocol_sha256="b" * 64)),
        )
        for gate, name, value in mutations:
            with self.subTest(gate=gate):
                evidence = dict(self.evidence, **{name: value})
                result = evaluate_acceptance(self.root, self.contract, evidence)
                self.assertEqual(result["status"], "FAIL")
                self.assertEqual([key for key, value in result["gates"].items() if value == "FAIL"], [gate])

    def test_rejects_path_escape_even_for_matching_digest(self):
        evidence = copy.deepcopy(self.evidence)
        evidence["artifacts"]["predictions"]["path"] = "../evidence.txt"
        self.assertEqual(evaluate_acceptance(self.root, self.contract, evidence)["gates"]["C06"], "FAIL")


    def test_c09_binds_predecessor_to_frozen_contract(self):
        version_record = self.evidence["protocol"]
        omitted = {key: value for key, value in version_record.items()
                   if not key.startswith("previous_")}
        evidence = dict(self.evidence, protocol=omitted)
        self.assertEqual(evaluate_acceptance(self.root, self.contract, evidence)["gates"]["C09"], "FAIL")

        contract = dict(self.contract, protocol_sha256="b" * 64)
        revised = dict(version_record, protocol_sha256="b" * 64)
        evidence = dict(self.evidence, protocol=revised)
        self.assertEqual(evaluate_acceptance(self.root, contract, evidence)["gates"]["C09"], "FAIL")

        contract["benchmark_version"] = revised["benchmark_version"] = "2"
        self.assertEqual(evaluate_acceptance(self.root, contract, evidence)["gates"]["C09"], "PASS")
