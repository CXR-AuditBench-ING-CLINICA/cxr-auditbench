"""CLI exit codes distinguish structural validity from scientific readiness."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json

from cxr_auditbench.cli import main
from tests.helpers import SyntheticRegistryTestCase


class CliTests(SyntheticRegistryTestCase):
    def invoke(self, *arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["registry", *arguments, "--root", str(self.root), "--format", "json"])
        return code, json.loads(output.getvalue())

    def test_structurally_valid_pending_registry_returns_zero(self):
        self.fixture.model["status"] = "candidate"
        self.fixture.save()
        code, report = self.invoke("validate")
        self.assertEqual(code, 0)
        self.assertTrue(report["structurally_valid"])

    def test_complete_ready_pair_returns_zero(self):
        code, report = self.invoke(
            "eligibility", "--model", "synthetic_model", "--dataset", "synthetic_dataset"
        )
        self.assertEqual(code, 0)
        self.assertEqual(report["eligible_pairs"], 1)

    def test_blocked_pair_returns_three_with_json_reasons(self):
        self.fixture.lineage[0]["lineage_state"] = "UNKNOWN"
        self.fixture.save()
        code, report = self.invoke("eligibility", "--all")
        self.assertEqual(code, 3)
        self.assertEqual(report["eligible_pairs"], 0)
        self.assertTrue(report["assessments"][0]["blockers"])

    def test_structural_error_returns_two(self):
        self.fixture.lineage.clear()
        self.fixture.save()
        for action in (("validate",), ("eligibility", "--all")):
            with self.subTest(action=action):
                code, report = self.invoke(*action)
                self.assertEqual(code, 2)
                self.assertFalse(report["structurally_valid"])

    def test_missing_registry_returns_two_instead_of_traceback(self):
        (self.root / "registry/models.yaml").unlink()
        code, report = self.invoke("validate")
        self.assertEqual(code, 2)
        self.assertFalse(report["structurally_valid"])

    def test_cli_rejects_unpaired_model_argument(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            main(["registry", "eligibility", "--model", "synthetic_model"])
        self.assertEqual(raised.exception.code, 2)

    def test_cli_rejects_dataset_alongside_all(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            main(["registry", "eligibility", "--all", "--dataset", "synthetic_dataset"])
        self.assertEqual(raised.exception.code, 2)
