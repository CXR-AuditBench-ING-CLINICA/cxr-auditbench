"""Preparation commands and explicit execution gates use only synthetic paths."""

import builtins
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from cxr_auditbench.cli import main


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class PreparationCliTests(unittest.TestCase):
    def invoke(self, arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(arguments)
        return code, json.loads(output.getvalue())

    def test_execution_commands_refuse_before_importing_runtimes_or_opening_files(self):
        commands = (
            ["run", "engineering", "--config", "/never-existing/protocol.yaml", "--checkpoint", "/never-existing/weights.pt", "--output", "/never-existing/output"],
            ["evaluate", "run", "--protocol", "/never-existing/analysis.yaml", "--run", "/never-existing/predictions", "--output", "/never-existing/output"],
            ["challenge", "generate", "--protocol", "/never-existing/challenge.yaml", "--manifest", "/never-existing/manifest.jsonl", "--image-root", "/never-existing/images", "--output", "/never-existing/output"],
        )
        original_import = builtins.__import__

        def reject_runtime_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name in {"inference", "evaluation.pipeline", "challenges", "torch", "transformers", "PIL"} or name.startswith(("torch.", "transformers.", "PIL.")):
                raise AssertionError("Guarded command attempted to import an execution runtime")
            return original_import(name, globals, locals, fromlist, level)

        for command in commands:
            with self.subTest(command=command[:2]):
                with patch("builtins.__import__", reject_runtime_import), patch.object(Path, "open", side_effect=AssertionError("Guarded command attempted filesystem reads")):
                    code, result = self.invoke(command)
                self.assertEqual(code, 2)
                self.assertFalse(result["ok"])
                self.assertIn("--execute", result["error"])
                self.assertNotIn("never-existing", result["error"])

    def test_protocol_freeze_and_validate_are_configuration_only_cli_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            template = root / "synthetic.yaml"
            config = yaml.safe_load((PROJECT_ROOT / "configs/chexzero-chexpert-hpc.template.yaml").read_text())
            config["model"].update(checkpoint_id="synthetic-never-loaded.pt", checkpoint_sha256="a" * 64)
            config["dataset"].update(csv_sha256="b" * 64, expected_image_inventory_sha256="c" * 64)
            template.write_text(yaml.safe_dump(config))
            output = root / "protocol"
            with patch("cxr_auditbench.inference._cohort", side_effect=AssertionError("No dataset reads")) as cohort, patch("cxr_auditbench.inference._create_model", side_effect=AssertionError("No models")) as model:
                code, result = self.invoke(["protocol", "freeze", "--template", str(template), "--output", str(output)])
                self.assertEqual(code, 0)
                self.assertEqual(result["status"], "prepared_not_executed")
                self.assertFalse(result["experiments_executed"])
                code, validation = self.invoke(["protocol", "validate", "--config", str(output / "protocol.yaml")])
                self.assertEqual(code, 0)
                self.assertEqual(validation["status"], "configuration_valid")
                self.assertFalse(validation["experiments_executed"])
                cohort.assert_not_called()
                model.assert_not_called()

    def test_evaluation_prepare_reads_only_protocol_and_never_runs_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "analysis-plan"
            with patch("cxr_auditbench.evaluation.pipeline._load_run", side_effect=AssertionError("Do not load predictions")) as load_run, patch("cxr_auditbench.evaluation.pipeline.analyze_run", side_effect=AssertionError("Do not execute analysis")) as analyze:
                code, result = self.invoke([
                    "evaluate", "prepare", "--protocol", str(PROJECT_ROOT / "configs/analysis.example.yaml"), "--output", str(output),
                ])
                self.assertEqual(code, 0)
                self.assertEqual(result["status"], "prepared_not_executed")
                self.assertFalse(result["prediction_files_read"])
                load_run.assert_not_called()
                analyze.assert_not_called()
            self.assertEqual({path.name for path in output.iterdir()}, {"protocol.yaml", "analysis-plan.json"})

    def test_missing_metadata_paths_return_sanitized_errors_without_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing, output = Path(tmp) / "missing.yaml", Path(tmp) / "not-created"
            for command in (
                ["protocol", "validate", "--config", str(missing)],
                ["protocol", "freeze", "--template", str(missing), "--output", str(output)],
                ["evaluate", "prepare", "--protocol", str(missing), "--output", str(output)],
            ):
                with self.subTest(command=command[:2]):
                    code, result = self.invoke(command)
                    self.assertEqual(code, 2)
                    self.assertFalse(result["ok"])
                    self.assertNotIn(str(missing), result["error"])
                    self.assertFalse(output.exists())

    def test_parser_requires_complete_preparation_arguments(self):
        for command in (["protocol", "freeze"], ["protocol", "validate"], ["evaluate", "prepare"], ["challenge", "generate"]):
            with self.subTest(command=command), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                main(command)
            self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
