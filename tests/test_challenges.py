"""Matched-challenge software tests with synthetic pixels only; no model execution."""

from __future__ import annotations

import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from cxr_auditbench.adapters.cohort_manifest import load_prepared_cohort
from cxr_auditbench.adapters.image_audit import audit_jpeg
from cxr_auditbench.challenges import ChallengeError, generate_challenge


class ChallengeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "private-source"
        self.source.mkdir()
        self.manifest = self.root / "private-cohort.jsonl"
        self.protocol_path = self.root / "protocol.yaml"
        self.destination = self.root / "prepared"
        self.rows = []
        for index in range(2):
            filename = f"private-source-id-{index}.jpg"
            with Image.new("RGB", (32, 24)) as image:
                image.putdata([((x * 9 + index * 37) % 256, (y * 11 + index * 51) % 256,
                                (x * 7 + y * 17 + index * 23) % 256)
                               for y in range(24) for x in range(32)])
                image.save(self.source / filename, format="JPEG", quality=99,
                           comment=b"private-patient-raw-id", exif=b"private-exif")
            self.rows.append({
                "case_id": self.hmac(f"case{index}"), "study_id": self.hmac(f"study{index}"),
                "patient_group_id": self.hmac(f"patient{index}"), "relative_path": filename,
                "image_sha256": hashlib.sha256((self.source / filename).read_bytes()).hexdigest(),
                "view": "frontal", "reference_labels": {"Edema": index, "Atelectasis": 0},
                "boxes": [[0, 0, 8, 10]],
            })
        self.protocol = {
            "schema_version": "challenge-protocol-0.1.0", "status": "frozen",
            "source_manifest_sha256": self.write_manifest(), "labels": ["Edema"],
            "expected_studies": 2, "seed": 42,
            "transform": {"kind": "jpeg_compression", "quality": 40},
            "validation": {"reviewed": True, "preserves_target": True,
                           "rationale": "Synthetic software fixture only; private-source-id rationale."},
        }

    @staticmethod
    def hmac(text):
        # Hash-shaped fixture values only; these are not real participant pseudonyms.
        return hashlib.sha256(text.encode()).hexdigest()

    def write_manifest(self):
        self.manifest.write_text("".join(json.dumps(row) + "\n" for row in self.rows))
        return hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def run_challenge(self, destination=None):
        self.protocol_path.write_text(yaml.safe_dump(self.protocol))
        return generate_challenge(self.protocol_path, self.manifest, self.source,
                                  self.destination if destination is None else destination)

    def assert_failed(self, destination=None):
        destination = self.destination if destination is None else destination
        with self.assertRaises(ChallengeError) as caught:
            self.run_challenge(destination)
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertNotIn("private-source", str(caught.exception))
        failed = json.loads((destination / "run-manifest.json").read_text())
        self.assertEqual(failed["status"], "failed")
        self.assertFalse(failed["inference_executed"])
        self.assertNotIn("private-source", json.dumps(failed))
        return failed

    def test_matched_cohorts_keep_identity_references_and_views(self):
        with patch("subprocess.Popen", side_effect=AssertionError("No subprocess permitted")):
            result = self.run_challenge()
        self.assertEqual(result["status"], "complete")
        self.assertFalse(result["inference_executed"])
        self.assertFalse(result["jobs_submitted"])
        self.assertEqual(result["progress"], {"control_images_written": 2, "transformed_images_written": 2})
        controls = [json.loads(line) for line in (self.destination / "controls.jsonl").read_text().splitlines()]
        changed = [json.loads(line) for line in (self.destination / "transformed.jsonl").read_text().splitlines()]
        for original, control, transformed in zip(self.rows, controls, changed):
            for key in ("case_id", "study_id", "patient_group_id", "reference_labels", "view"):
                self.assertEqual(control[key], original[key])
                self.assertEqual(transformed[key], original[key])
            self.assertNotEqual(control["relative_path"], transformed["relative_path"])
            self.assertNotEqual(control["image_sha256"], transformed["image_sha256"])
            self.assertEqual(Path(control["relative_path"]).name, original["case_id"] + ".jpg")
        for variant in ("control", "transformed"):
            cohort = result["cohorts"][variant]
            self.assertEqual(hashlib.sha256((self.destination / cohort["manifest"]).read_bytes()).hexdigest(),
                             cohort["manifest_sha256"])
            cases, audit = load_prepared_cohort(self.destination / cohort["manifest"], self.destination,
                expected_manifest_sha256=cohort["manifest_sha256"], labels=["Edema"])
            self.assertEqual(len(cases), 2)
            self.assertEqual(audit, cohort["audit"])

    def test_control_is_explicit_quality95_reencode_and_metadata_is_removed(self):
        self.run_challenge()
        for row in self.rows:
            source = self.source / row["relative_path"]
            with Image.open(source) as image:
                image.load()
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=95, subsampling=0, optimize=False,
                           progressive=False, comment=b"", exif=b"", icc_profile=None, xmp=None)
            control = self.destination / "control" / (row["case_id"] + ".jpg")
            self.assertEqual(control.read_bytes(), buffer.getvalue())
            self.assertNotEqual(control.read_bytes(), source.read_bytes())
            for variant in ("control", "transformed"):
                output = self.destination / variant / (row["case_id"] + ".jpg")
                self.assertNotIn(b"private", output.read_bytes())
                with Image.open(output) as image:
                    self.assertNotIn("comment", image.info)
                    self.assertNotIn("exif", image.info)

    def test_synthetic_brightness_and_field_crop_preserve_reviewed_case_identity(self):
        for transform in ({"kind": "brightness", "factor": .5},
                          {"kind": "center_field_crop", "retained_fraction": .5}):
            with self.subTest(kind=transform["kind"]):
                self.protocol["transform"] = transform
                destination = self.root / transform["kind"]
                self.assertEqual(self.run_challenge(destination)["status"], "complete")
                with Image.open(destination / "control" / (self.rows[0]["case_id"] + ".jpg")) as control, \
                     Image.open(destination / "transformed" / (self.rows[0]["case_id"] + ".jpg")) as changed:
                    self.assertEqual(control.size, changed.size)
                    self.assertNotEqual(control.tobytes(), changed.tobytes())
                    if transform["kind"] == "brightness":
                        point = (10, 10)
                        self.assertTrue(all(a > b for a, b in zip(control.getpixel(point), changed.getpixel(point))))
                row = json.loads((destination / "transformed.jsonl").read_text().splitlines()[0])
                self.assertEqual(row["case_id"], self.rows[0]["case_id"])
                self.assertEqual(row["reference_labels"]["Edema"], self.rows[0]["reference_labels"]["Edema"])

    def test_public_outputs_do_not_contain_raw_source_paths_or_rationale(self):
        result = self.run_challenge()
        for filename in ("controls.jsonl", "transformed.jsonl", "run-manifest.json"):
            payload = (self.destination / filename).read_text()
            self.assertNotIn(str(self.root), payload)
            self.assertNotIn("private-source", payload)
            self.assertNotIn("private-patient-raw-id", payload)
        self.assertIn("rationale_sha256", result["validation"])
        self.assertEqual(result["validation"]["scope"],
                         "Caller declaration only; clinical target preservation is not automatically validated.")

    def test_resolution_reduces_then_restores_original_dimensions(self):
        self.protocol["transform"] = {"kind": "resolution", "long_side": 12}
        self.run_challenge()
        for row in self.rows:
            output = self.destination / "transformed" / (row["case_id"] + ".jpg")
            self.assertEqual((audit_jpeg(output)["width"], audit_jpeg(output)["height"]), (32, 24))
            self.assertNotEqual(audit_jpeg(output)["decoded_sha256"],
                                audit_jpeg(self.destination / "control" / output.name)["decoded_sha256"])

    def test_contrast_and_mask_are_deterministic_explicit_transforms(self):
        for index, transform in enumerate(({"kind": "contrast", "factor": 0.5}, {"kind": "mask_boxes", "fill": 0})):
            self.protocol["transform"] = transform
            first = self.run_challenge(self.root / f"first-{index}")
            second = self.run_challenge(self.root / f"second-{index}")
            self.assertEqual(first, second)
            self.assertEqual(first["transform"], transform)
            for variant in ("control", "transformed"):
                manifest = first["cohorts"][variant]["manifest"]
                self.assertEqual((self.root / f"first-{index}" / manifest).read_bytes(),
                                 (self.root / f"second-{index}" / manifest).read_bytes())

    def test_grayscale_images_remain_grayscale(self):
        for row in self.rows:
            path = self.source / row["relative_path"]
            with Image.open(path) as source:
                with source.convert("L") as image:
                    image.save(path, format="JPEG", quality=99)
            row["image_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.protocol["source_manifest_sha256"] = self.write_manifest()
        self.protocol["transform"] = {"kind": "mask_boxes", "fill": 255}
        self.run_challenge()
        for row in self.rows:
            self.assertEqual(audit_jpeg(self.destination / "transformed" / (row["case_id"] + ".jpg"))["mode"], "L")

    def test_existing_destination_is_never_overwritten(self):
        self.destination.mkdir()
        sentinel = self.destination / "sentinel"
        sentinel.write_text("keep")
        with self.assertRaises(ChallengeError): self.run_challenge()
        self.assertEqual(sentinel.read_text(), "keep")
        self.assertFalse((self.destination / "run-manifest.json").exists())

    def test_partial_failure_records_counts_and_sanitized_failed_status(self):
        from cxr_auditbench.challenges import _save_jpeg
        calls = 0
        def fail_second(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("private-source absolute /secret/path failure")
            return _save_jpeg(*args)
        with patch("cxr_auditbench.challenges._save_jpeg", side_effect=fail_second):
            failed = self.assert_failed()
        self.assertEqual(failed["progress"], {"control_images_written": 1, "transformed_images_written": 0})
        self.assertEqual(len(list((self.destination / "control").iterdir())), 1)

    def test_invalid_and_unreviewed_protocols_are_rejected(self):
        baseline = copy.deepcopy(self.protocol)
        changes = [("status", "template"), ("schema_version", "unknown"), ("source_manifest_sha256", "REQUIRED"),
                   ("seed", True), ("seed", -1), ("seed", 2**32), ("labels", []), ("expected_studies", True)]
        for index, (key, value) in enumerate(changes):
            self.protocol = copy.deepcopy(baseline)
            self.protocol[key] = value
            self.assert_failed(self.root / f"invalid-{index}")
        for index, key in enumerate(("reviewed", "preserves_target", "rationale")):
            self.protocol = copy.deepcopy(baseline)
            self.protocol["validation"][key] = False if key != "rationale" else ""
            self.assert_failed(self.root / f"unreviewed-{index}")
        self.protocol = copy.deepcopy(baseline)
        self.protocol["credentials"] = "secret"
        self.assert_failed(self.root / "unknown-field")

    def test_invalid_transform_parameters_are_rejected(self):
        transforms = [
            {"kind": "unknown", "quality": 5}, {"kind": "jpeg_compression", "quality": 95},
            {"kind": "jpeg_compression", "quality": True}, {"kind": "jpeg_compression", "quality": 0},
            {"kind": "resolution", "long_side": 0}, {"kind": "resolution", "long_side": 8193},
            {"kind": "contrast", "factor": 1}, {"kind": "contrast", "factor": float("nan")},
            {"kind": "contrast", "factor": -1}, {"kind": "mask_boxes", "fill": 256},
            {"kind": "mask_boxes", "fill": False}, {"kind": "mask_boxes", "fill": 0, "inferred_roi": True},
        ]
        for index, transform in enumerate(transforms):
            self.protocol["transform"] = transform
            self.assert_failed(self.root / f"transform-{index}")

    def test_nonreducing_resolution_and_missing_boxes_are_rejected(self):
        self.protocol["transform"] = {"kind": "resolution", "long_side": 32}
        self.assert_failed(self.root / "same-size")
        self.rows[0].pop("boxes")
        self.protocol["source_manifest_sha256"] = self.write_manifest()
        self.protocol["transform"] = {"kind": "mask_boxes", "fill": 0}
        self.assert_failed(self.root / "missing-boxes")

    def test_source_manifest_and_image_fingerprints_are_enforced(self):
        self.protocol["source_manifest_sha256"] = "0" * 64
        self.assert_failed(self.root / "wrong-manifest")
        self.protocol["source_manifest_sha256"] = self.write_manifest()
        (self.source / self.rows[0]["relative_path"]).write_bytes(b"corrupt")
        self.assert_failed(self.root / "changed-image")

    def test_source_change_between_audit_and_transform_is_detected(self):
        from cxr_auditbench.challenges import load_prepared_cohort as actual_load
        def changing_load(*args, **kwargs):
            result = actual_load(*args, **kwargs)
            (self.source / self.rows[0]["relative_path"]).write_bytes(b"changed-after-audit")
            return result
        with patch("cxr_auditbench.challenges.load_prepared_cohort", side_effect=changing_load):
            self.assert_failed()

    def test_mask_that_collapses_distinct_cases_is_rejected_by_output_audit(self):
        for row in self.rows:
            row["boxes"] = [[0, 0, 32, 24]]
        self.protocol["source_manifest_sha256"] = self.write_manifest()
        self.protocol["transform"] = {"kind": "mask_boxes", "fill": 0}
        self.assert_failed()

    def test_unchanged_pair_is_not_claimed_as_a_completed_challenge(self):
        self.protocol["transform"] = {"kind": "contrast", "factor": 0.9999999999999999}
        self.assert_failed()

    def test_unsafe_duplicate_yaml_and_missing_protocol_are_sanitized(self):
        for index, text in enumerate(("schema_version: 1\nschema_version: 2\n", "!!python/object/apply:os.system ['echo bad']")):
            self.protocol_path.write_text(text)
            with self.assertRaises(ChallengeError):
                generate_challenge(self.protocol_path, self.manifest, self.source, self.root / f"yaml-{index}")
        with self.assertRaises(ChallengeError) as caught:
            generate_challenge(self.root / "private-missing.yaml", self.manifest, self.source, self.destination)
        self.assertNotIn("private-missing", str(caught.exception))

    def test_outputs_have_private_file_permissions(self):
        self.run_challenge()
        for path in self.destination.rglob("*"):
            self.assertEqual(path.stat().st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
