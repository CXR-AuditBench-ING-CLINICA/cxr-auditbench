"""Static HPC preparation tests using synthetic profiles and no experiments."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import yaml

from cxr_auditbench.hpc import HPCPreparationError, prepare_hpc_bundle


class HPCPreparationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.profile_path = self.root / "synthetic-profile.yaml"
        self.destination = self.root / "bundle"
        self.profile = {
            "schema_version": "hpc-profile-0.2.0", "status": "ready",
            "scheduler": "bash", "name": "cxr-synthetic",
            "device": "cuda:0", "repeats": 3,
            "approved_protocol_sha256": "a" * 64,
            "paths": {
                "project_root": "/workspace/cxr-auditbench",
                "python": "/workspace/cxr-auditbench/.venv/bin/python",
                "config": "/workspace/cxr-auditbench/configs/frozen-remote.yaml",
                "location": "/workspace/cxr-auditbench/data/remote-location.json",
                "checkpoint": "/workspace/cxr-auditbench/checkpoints/model.pt",
                "source_dir": "/workspace/cxr-auditbench/checkpoints/pinned",
                "output_root": "/scratch/cxr-new-series",
                "key_file": "/workspace/cxr-auditbench/data/pseudonym.key",
                "dataset_root": "/datasets/CheXpert-v1.0-small",
                "valid_csv": "/datasets/CheXpert-v1.0-small/valid.csv",
            },
            "resources": {"cpus": 8, "memory_gb": 32, "walltime": "02:00:00", "gpus": 1},
        }

    def save(self):
        self.profile_path.write_text(yaml.safe_dump(self.profile, sort_keys=False), encoding="utf-8")

    def prepare(self):
        self.save()
        return prepare_hpc_bundle(self.profile_path, self.destination)

    def assert_blocked(self):
        with self.assertRaises(HPCPreparationError) as caught:
            self.prepare()
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertFalse(self.destination.exists())

    def test_preparation_only_writes_static_bundle(self):
        self.save()
        with patch("subprocess.Popen", side_effect=AssertionError("Must not launch a process")):
            result = prepare_hpc_bundle(self.profile_path, self.destination)
        self.assertEqual(result["status"], "prepared_not_executed")
        self.assertFalse(result["experiments_executed"])
        self.assertFalse(result["jobs_submitted"])
        self.assertEqual(result["scheduler"], "bash")
        self.assertEqual(result["repeats"], 3)
        self.assertFalse((self.destination / "submit.slurm").exists())
        self.assertFalse((self.destination / "submit.pbs").exists())
        self.assertTrue((self.destination / "run.sh").is_file())
        for file in self.destination.iterdir():
            self.assertEqual(file.stat().st_mode & 0o111, 0)

    def test_plan_and_artifact_fingerprints_match_bytes(self):
        result = self.prepare()
        plan_path = self.destination / "run-plan.json"
        self.assertEqual(result["run_plan_sha256"], hashlib.sha256(plan_path.read_bytes()).hexdigest())
        plan = json.loads(plan_path.read_text())
        self.assertFalse(plan["remote_connections_opened"])
        self.assertFalse(plan["remote_inputs_validated"])
        self.assertFalse(plan["scientific_protocol_frozen_by_preparation"])
        self.assertFalse(plan["data_weights_and_credentials_packaged"])
        for filename, entry in plan["artifacts"].items():
            payload = (self.destination / filename).read_bytes()
            self.assertEqual(entry["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(entry["bytes"], len(payload))

    def test_preparation_is_deterministic_for_the_same_profile(self):
        first = self.prepare()
        self.destination = self.root / "another-bundle"
        second = self.prepare()
        self.assertEqual(first["run_plan_sha256"], second["run_plan_sha256"])
        self.assertEqual(first["profile_sha256"], second["profile_sha256"])

    def test_script_repeats_require_explicit_execute_and_shared_private_key(self):
        self.prepare()
        body = (self.destination / "run.sh").read_text()
        self.assertEqual(body.count("run engineering --execute"), 3)
        self.assertEqual(body.count('--key-file "$KEY_FILE"'), 3)
        self.assertIn('run compare --runs', body)
        for index in (1, 2, 3):
            self.assertIn(f'--output "$OUTPUT_ROOT/run-{index:02d}"', body)
        self.assertIn("CUBLAS_WORKSPACE_CONFIG=:4096:8", body)
        self.assertIn("config.get('status') == 'frozen'", body)
        self.assertIn("execution.get('device') == sys.argv[2]", body)
        self.assertIn('Output root already exists', body)
        self.assertNotIn("nvidia-smi", body)
        self.assertNotIn("pip install", body)
        self.assertNotIn("brev ", body)

    def test_one_repeat_does_not_generate_comparison(self):
        self.profile["repeats"] = 1
        self.prepare()
        self.assertNotIn("run compare", (self.destination / "run.sh").read_text())

    def test_prepared_manifest_location_uses_declared_manifest_paths_only(self):
        self.profile["cohort_format"] = "prepared_manifest"
        del self.profile["paths"]["dataset_root"]
        del self.profile["paths"]["valid_csv"]
        self.profile["paths"].update(manifest_path="/datasets/staged/cohort.jsonl", image_root="/datasets/staged/images")
        self.prepare()
        location = json.loads((self.destination / "location.example.json").read_text())
        self.assertEqual(location["manifest_path"], "/datasets/staged/cohort.jsonl")
        self.assertEqual(location["image_root"], "/datasets/staged/images")
        self.assertNotIn("valid_csv", location)
        self.assertNotIn("root", location)
        body = (self.destination / "run.sh").read_text()
        self.assertIn("EXPECTED_COHORT_FORMAT=prepared_manifest", body)
        self.assertIn("sys.argv[4]", body)

    def test_cohort_format_rejects_mixed_paths_and_unknown_format(self):
        self.profile["cohort_format"] = "prepared_manifest"
        self.assert_blocked()
        self.profile["cohort_format"] = "other"
        self.assert_blocked()

    def test_slurm_header_and_body_are_self_contained(self):
        self.profile["scheduler"] = "slurm"
        self.profile["resources"].update(partition="gpu", account="research-123", gpu_type="a100")
        self.prepare()
        text = (self.destination / "submit.slurm").read_text()
        self.assertIn("#SBATCH --partition=gpu", text)
        self.assertIn("#SBATCH --account=research-123", text)
        self.assertIn("#SBATCH --gres=gpu:a100:1", text)
        self.assertIn("#SBATCH --cpus-per-task=8", text)
        self.assertIn("#SBATCH --mem=32G", text)
        self.assertIn("#SBATCH --time=02:00:00", text)
        self.assertIn('run engineering --execute', text)
        self.assertNotIn('dirname -- "$0"', text)
        self.assertNotIn("bash run.sh", text)

    def test_pbs_header_and_body_are_self_contained(self):
        self.profile["scheduler"] = "pbs"
        self.profile["resources"].update(queue="accelerated", account="research-123")
        self.prepare()
        text = (self.destination / "submit.pbs").read_text()
        self.assertIn("#PBS -q accelerated", text)
        self.assertIn("#PBS -A research-123", text)
        self.assertIn("#PBS -l select=1:ncpus=8:mem=32gb:ngpus=1", text)
        self.assertIn("#PBS -l walltime=02:00:00", text)
        self.assertIn("run engineering --execute", text)
        self.assertNotIn('dirname -- "$0"', text)

    def test_cpu_profile_never_requests_a_gpu(self):
        self.profile.update(scheduler="slurm", device="cpu")
        self.profile["resources"]["gpus"] = 0
        self.prepare()
        self.assertNotIn("--gres", (self.destination / "submit.slurm").read_text())

    @unittest.skipUnless(shutil.which("bash"), "Bash is needed only for static syntax parsing.")
    def test_all_rendered_scripts_parse_without_running_commands(self):
        original = copy.deepcopy(self.profile)
        for scheduler in ("bash", "slurm", "pbs"):
            with self.subTest(scheduler=scheduler):
                self.profile = copy.deepcopy(original)
                self.profile["scheduler"] = scheduler
                self.destination = self.root / scheduler
                self.prepare()
                for name in ("run.sh", "submit.slurm", "submit.pbs"):
                    path = self.destination / name
                    if path.exists():
                        result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0, result.stderr)

    def test_remote_paths_are_shell_quoted(self):
        value = "/workspace/project with space; literal ' quote $(touch marker)"
        self.profile["paths"]["project_root"] = value
        self.prepare()
        body = (self.destination / "run.sh").read_text()
        self.assertIn("PROJECT_ROOT=" + shlex.quote(value), body)
        self.assertFalse((self.root / "marker").exists())

    def test_templates_do_not_prepare_until_configured(self):
        self.profile["status"] = "template"
        self.assert_blocked()

    def test_unknown_or_missing_fields_are_rejected(self):
        original = copy.deepcopy(self.profile)
        for change in ("missing", "extra"):
            with self.subTest(change=change):
                self.profile = copy.deepcopy(original)
                if change == "missing":
                    del self.profile["resources"]
                else:
                    self.profile["password"] = "do-not-save"
                self.assert_blocked()

    def test_unresolved_local_relative_and_traversal_paths_are_rejected(self):
        original = copy.deepcopy(self.profile)
        for value in ("/REQUIRED/project", "/Users/name/project", "/System/Volumes/Data/project", "relative/path", "~/project", "/workspace/../other", "/"):
            with self.subTest(value=value):
                self.profile = copy.deepcopy(original)
                self.profile["paths"]["project_root"] = value
                self.assert_blocked()

    def test_newline_path_injection_is_rejected(self):
        self.profile["paths"]["project_root"] = "/workspace/project\nrun something"
        self.assert_blocked()

    def test_scheduler_directive_injection_is_rejected(self):
        original = copy.deepcopy(self.profile)
        for scheduler, key in (("slurm", "partition"), ("slurm", "account"), ("pbs", "queue"), ("slurm", "gpu_type")):
            with self.subTest(scheduler=scheduler, field=key):
                self.profile = copy.deepcopy(original)
                self.profile["scheduler"] = scheduler
                self.profile["resources"][key] = "gpu\n#SBATCH --extra"
                self.assert_blocked()

    def test_malformed_resource_types_are_rejected(self):
        original = copy.deepcopy(self.profile)
        for key, value in (("cpus", True), ("memory_gb", 0), ("gpus", -1), ("gpus", True), ("walltime", "00:00:00"), ("walltime", "02:61:00"), ("cpus", "8")):
            with self.subTest(field=key, value=value):
                self.profile = copy.deepcopy(original)
                self.profile["resources"][key] = value
                self.assert_blocked()

    def test_device_and_gpu_count_must_agree(self):
        original = copy.deepcopy(self.profile)
        for device in ("cpu", "cuda:1", "cuda:00", "mps", "REQUIRED"):
            with self.subTest(device=device):
                self.profile = copy.deepcopy(original)
                self.profile["device"] = device
                self.assert_blocked()

    def test_resource_fields_cannot_be_silently_ignored(self):
        original = copy.deepcopy(self.profile)
        for scheduler, field, value in (("bash", "account", "project"), ("bash", "queue", "queue"), ("pbs", "partition", "partition")):
            with self.subTest(scheduler=scheduler, field=field):
                self.profile = copy.deepcopy(original)
                self.profile["scheduler"] = scheduler
                self.profile["resources"][field] = value
                self.assert_blocked()

    def test_repeat_count_rejects_bool_zero_and_excess(self):
        original = copy.deepcopy(self.profile)
        for value in (True, 0, 101):
            with self.subTest(value=value):
                self.profile = copy.deepcopy(original)
                self.profile["repeats"] = value
                self.assert_blocked()

    def test_output_input_alias_paths_are_rejected(self):
        self.profile["paths"]["output_root"] = self.profile["paths"]["project_root"]
        self.assert_blocked()

    def test_existing_destination_is_preserved(self):
        self.destination.mkdir()
        marker = self.destination / "keep"
        marker.write_text("unchanged")
        with self.assertRaises(HPCPreparationError):
            self.prepare()
        self.assertEqual(marker.read_text(), "unchanged")

    def test_duplicate_yaml_keys_and_unsafe_tags_are_rejected(self):
        self.save()
        text = self.profile_path.read_text()
        self.profile_path.write_text(text + "\nstatus: ready\n")
        with self.assertRaises(HPCPreparationError):
            prepare_hpc_bundle(self.profile_path, self.destination)
        self.profile_path.write_text("!!python/object/apply:os.system ['touch forbidden']")
        with self.assertRaises(HPCPreparationError):
            prepare_hpc_bundle(self.profile_path, self.destination)
        self.assertFalse(self.destination.exists())

    def test_missing_profile_is_sanitized(self):
        with self.assertRaises(HPCPreparationError) as caught:
            prepare_hpc_bundle(self.root / "absent.yaml", self.destination)
        self.assertNotIn(str(self.root), str(caught.exception))
