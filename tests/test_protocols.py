"""Configuration-only protocol preparation; no clinical files or model runtimes."""

from contextlib import ExitStack
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from cxr_auditbench.protocols import (
    ProtocolPreparationError, freeze_protocol, validate_protocol,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
HPC_TEMPLATE = PROJECT_ROOT / "configs/chexzero-chexpert-hpc.template.yaml"


class ProtocolPreparationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.template = self.root / "synthetic.yaml"
        self.destination = self.root / "frozen"
        self.config = yaml.safe_load(HPC_TEMPLATE.read_text())
        # Public configuration only; these invented declarations identify no files.
        self.config["dataset"].update(
            csv_sha256="a" * 64, expected_image_inventory_sha256="b" * 64,
            expected_images=4, expected_selected_images=4, expected_studies=4, expected_patients=4,
        )
        self.config["model"].update(checkpoint_id="synthetic-never-loaded.pt", checkpoint_sha256="c" * 64)
        self.save()

    def save(self):
        self.template.write_text(yaml.safe_dump(self.config, sort_keys=False))

    def test_repository_hpc_example_freezes_declarations_without_verifying_assets(self):
        original = HPC_TEMPLATE.read_bytes()
        result = freeze_protocol(HPC_TEMPLATE, self.destination)
        self.assertEqual(result["status"], "prepared_not_executed")
        self.assertFalse(result["experiments_executed"])
        self.assertEqual(HPC_TEMPLATE.read_bytes(), original)
        frozen = yaml.safe_load((self.destination / "protocol.yaml").read_text())
        self.assertEqual(frozen["status"], "frozen")
        self.assertEqual(frozen["execution"]["device"], "cuda:0")
        self.assertEqual(set(self.destination.iterdir()), {self.destination / "protocol.yaml", self.destination / "preparation.json"})

    def test_freeze_and_validate_preserve_hashes_and_configuration_only_scope(self):
        original = self.template.read_bytes()
        result = freeze_protocol(self.template, self.destination)
        frozen_path = self.destination / "protocol.yaml"
        snapshot = frozen_path.read_bytes()
        config = yaml.safe_load(snapshot)
        canonical = json.dumps(config, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        self.assertEqual(result["protocol_sha256"], hashlib.sha256(snapshot).hexdigest())
        self.assertEqual(result["canonical_sha256"], hashlib.sha256(canonical).hexdigest())
        self.assertEqual(json.loads((self.destination / "preparation.json").read_text()), result)
        report = validate_protocol(frozen_path)
        self.assertEqual(report["status"], "configuration_valid")
        self.assertEqual(report["protocol_sha256"], result["protocol_sha256"])
        self.assertEqual(report["canonical_sha256"], result["canonical_sha256"])
        self.assertFalse(report["experiments_executed"])
        self.assertIn("not been inspected", report["scope"])
        self.assertEqual(self.template.read_bytes(), original)

    def test_template_draft_and_frozen_inputs_produce_the_same_frozen_protocol(self):
        fingerprints = []
        for status in ("template", "draft", "frozen"):
            with self.subTest(status=status):
                self.config["status"] = status
                self.save()
                result = freeze_protocol(self.template, self.root / status)
                fingerprints.append(result["protocol_sha256"])
        self.assertEqual(len(set(fingerprints)), 1)

    def test_validate_rejects_unfrozen_and_unknown_statuses(self):
        for status in ("template", "draft", "ready", "", None):
            with self.subTest(status=status):
                self.config["status"] = status
                self.save()
                with self.assertRaises(ProtocolPreparationError):
                    validate_protocol(self.template)

    def test_freeze_rejects_unknown_or_missing_preparation_status(self):
        for status in ("ready", "executed", "", None):
            with self.subTest(status=status):
                self.config["status"] = status
                self.save()
                with self.assertRaises(ProtocolPreparationError):
                    freeze_protocol(self.template, self.destination)
                self.assertFalse(self.destination.exists())

    def test_incomplete_and_inconsistent_declarations_do_not_create_outputs(self):
        original = deepcopy(self.config)
        mutations = (
            lambda config: config.pop("model"),
            lambda config: config["dataset"].pop("csv_sha256"),
            lambda config: config["dataset"].update(expected_images=0),
            lambda config: config["model"].update(checkpoint_sha256="REQUIRED"),
            lambda config: config["model"].update(checkpoint_id="unknown.pt"),
            lambda config: config["execution"].update(device="auto"),
            lambda config: config["execution"].update(allow_tf32=True),
            lambda config: config.update(independent_external_claim=True),
        )
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                self.config = deepcopy(original)
                mutate(self.config)
                self.save()
                with self.assertRaises(ProtocolPreparationError):
                    freeze_protocol(self.template, self.destination)
                self.assertFalse(self.destination.exists())

    def test_no_overwrite_even_before_reading_a_template(self):
        self.destination.mkdir()
        marker = self.destination / "keep.txt"
        marker.write_text("unchanged")
        with patch("cxr_auditbench.protocols._read_mapping", side_effect=AssertionError("Do not read input for an existing output")):
            with self.assertRaises(ProtocolPreparationError):
                freeze_protocol(self.template, self.destination)
        self.assertEqual(marker.read_text(), "unchanged")
        self.assertEqual(list(self.destination.iterdir()), [marker])
        with self.assertRaises(ProtocolPreparationError):
            freeze_protocol(self.template, marker)
        self.assertEqual(marker.read_text(), "unchanged")

    def test_dangling_output_symlinks_are_not_followed(self):
        target = self.root / "absent"
        self.destination.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ProtocolPreparationError):
            freeze_protocol(self.template, self.destination)
        self.assertTrue(self.destination.is_symlink())
        self.assertFalse(target.exists())

    def test_bad_yaml_duplicate_fields_and_missing_paths_are_sanitized(self):
        for content in ("status: frozen\nstatus: template\n", "not: [valid", "- not-a-mapping\n"):
            self.template.write_text(content)
            with self.subTest(content=content):
                for operation in (lambda: freeze_protocol(self.template, self.destination), lambda: validate_protocol(self.template)):
                    with self.assertRaises(ProtocolPreparationError) as caught:
                        operation()
                    self.assertNotIn(str(self.root), str(caught.exception))
                self.assertFalse(self.destination.exists())
        self.template.unlink()
        with self.assertRaises(ProtocolPreparationError):
            validate_protocol(self.template)

    def test_configuration_preparation_never_reads_clinical_files_or_constructs_models(self):
        original_open = Path.open
        permitted = {self.template, self.destination / "protocol.yaml", self.destination / "preparation.json"}
        opened = []

        def configuration_only_open(path, *args, **kwargs):
            self.assertIn(path, permitted, "Unexpected filesystem input during configuration preparation")
            opened.append(path)
            return original_open(path, *args, **kwargs)

        with ExitStack() as stack:
            guards = [stack.enter_context(patch(target, side_effect=AssertionError("A runtime/data operation was called"))) for target in (
                "cxr_auditbench.inference._cohort", "cxr_auditbench.inference._create_model",
                "cxr_auditbench.inference.inspect_chexpert", "cxr_auditbench.inference.audit_jpeg",
                "cxr_auditbench.inference._digest", "subprocess.Popen",
            )]
            stack.enter_context(patch.object(Path, "open", configuration_only_open))
            freeze_protocol(self.template, self.destination)
            validate_protocol(self.destination / "protocol.yaml")
            for guard in guards:
                guard.assert_not_called()
        self.assertEqual(set(opened), permitted)


if __name__ == "__main__":
    unittest.main()
