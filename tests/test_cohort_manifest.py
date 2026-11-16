"""Prepared-cohort integrity tests using generated JPEGs and temporary files only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from cxr_auditbench.adapters.cohort_manifest import CohortManifestError, load_prepared_cohort
from cxr_auditbench.adapters.image_audit import audit_jpeg, audit_png16


def pseudonym(text):
    return hashlib.sha256(text.encode()).hexdigest()


class PreparedCohortTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = self.root / "private-source-manifest.jsonl"
        self.rows = []
        for index in range(2):
            filename = f"private-patient-view-{index}.jpg"
            with Image.new("L", (16, 12)) as image:
                image.putdata([(x * 7 + y * 11 + index * 41) % 256 for y in range(12) for x in range(16)])
                image.save(self.root / filename, format="JPEG", quality=98)
            self.rows.append({
                "case_id": pseudonym(f"case{index}"), "study_id": pseudonym("study"),
                "patient_group_id": pseudonym("patient"), "relative_path": filename,
                "image_sha256": hashlib.sha256((self.root / filename).read_bytes()).hexdigest(),
                "view": "frontal" if index == 0 else "lateral",
                "reference_labels": {"Edema": 1, "Atelectasis": 0},
            })

    def write(self, rows=None):
        self.manifest.write_text("".join(json.dumps(row) + "\n" for row in (self.rows if rows is None else rows)))
        return hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def load(self, **kwargs):
        return load_prepared_cohort(self.manifest, self.root,
            expected_manifest_sha256=kwargs.pop("expected_manifest_sha256", self.write()),
            labels=kwargs.pop("labels", ["Atelectasis", "Edema"]), **kwargs)

    def assert_invalid(self, **kwargs):
        with self.assertRaises(CohortManifestError) as caught:
            self.load(**kwargs)
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertNotIn("private-patient", str(caught.exception))

    def test_cases_follow_label_order_and_audit_is_aggregate_only(self):
        cases, audit = self.load(expected_studies=1)
        self.assertEqual(cases[0]["references"], [0, 1])
        self.assertIsInstance(cases[0]["path"], Path)
        self.assertEqual((audit["n_images"], audit["n_studies"], audit["n_patients"]), (2, 1, 1))
        expected = sorted([[row["relative_path"], row["image_sha256"],
                            audit_jpeg(self.root / row["relative_path"])["decoded_sha256"]] for row in self.rows])
        digest = hashlib.sha256(json.dumps(expected, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
        self.assertEqual(audit["image_audit"]["inventory_sha256"], digest)
        public = json.dumps(audit)
        for row in self.rows:
            for key in ("relative_path", "case_id", "patient_group_id", "study_id"):
                self.assertNotIn(row[key], public)

    def test_declared_16bit_png_is_loaded_and_included_in_aggregate_audit(self):
        png = self.root / "private-patient-view-0.png"
        with Image.new("I;16", (16, 12)) as image:
            image.putdata([(index * 257) % 65536 for index in range(16 * 12)])
            image.save(png, format="PNG")
        row = self.rows[0]
        row["relative_path"] = png.name
        row["image_format"] = "png16_grayscale"
        row["image_sha256"] = audit_png16(png)["encoded_sha256"]
        cases, audit = self.load(expected_studies=1)
        self.assertEqual(cases[0]["image_format"], "png16_grayscale")
        self.assertEqual(audit["image_formats"], {"png16_grayscale": 1, "jpeg": 1})
        self.assertEqual(audit["image_audit"]["decoded_images"], 2)

    def test_unsupported_declared_image_format_is_rejected(self):
        self.rows[0]["image_format"] = "png8"
        self.assert_invalid()

    def test_wrong_manifest_hash_rejected_before_images(self):
        self.assert_invalid(expected_manifest_sha256="f" * 64)

    def test_invalid_expected_hash_and_counts(self):
        for value in (None, "", "no-hash", 5):
            with self.subTest(value=value): self.assert_invalid(expected_manifest_sha256=value)
        for value in (0, -1, True, 1.5, 2):
            with self.subTest(count=value): self.assert_invalid(expected_studies=value)

    def test_wrong_image_hash_and_missing_corrupt_images_are_rejected(self):
        self.rows[0]["image_sha256"] = "0" * 64
        self.assert_invalid()
        for value in (None, "not-sha256"):
            self.rows[0]["image_sha256"] = value
            self.assert_invalid()
        self.rows[0]["image_sha256"] = "f" * 64
        (self.root / self.rows[0]["relative_path"]).write_bytes(b"invalid JPEG")
        self.assert_invalid()
        (self.root / self.rows[0]["relative_path"]).unlink()
        self.assert_invalid()

    def test_unsafe_paths_and_escaping_symlink_rejected(self):
        for value in ("/absolute.jpg", "../outside.jpg", "x/../a.jpg", "x//a.jpg", "x\\a.jpg", "C:a.jpg", "x\n.jpg", 2):
            with self.subTest(value=value):
                self.rows[0]["relative_path"] = value
                self.assert_invalid()
        with tempfile.TemporaryDirectory() as other:
            target = Path(other) / "elsewhere.jpg"
            target.write_bytes(b"x")
            (self.root / "link.jpg").symlink_to(target)
            self.rows[0]["relative_path"] = "link.jpg"
            self.assert_invalid()

    def test_duplicate_case_path_file_bytes_and_pixels_rejected(self):
        original = json.loads(json.dumps(self.rows))
        for key in ("case_id", "relative_path"):
            self.rows = json.loads(json.dumps(original))
            self.rows[1][key] = self.rows[0][key]
            self.assert_invalid()
        self.rows = json.loads(json.dumps(original))
        first = self.root / self.rows[0]["relative_path"]
        second = self.root / self.rows[1]["relative_path"]
        second.write_bytes(first.read_bytes())
        self.rows[1]["image_sha256"] = self.rows[0]["image_sha256"]
        self.assert_invalid()
        # A JPEG comment changes bytes but preserves decoded pixels.
        payload = first.read_bytes()
        comment = b"private metadata"
        second.write_bytes(payload[:2] + b"\xff\xfe" + (len(comment) + 2).to_bytes(2, "big") + comment + payload[2:])
        self.rows[1]["image_sha256"] = hashlib.sha256(second.read_bytes()).hexdigest()
        self.assert_invalid()

    def test_same_inode_alias_rejected(self):
        second = self.root / self.rows[1]["relative_path"]
        second.unlink()
        second.hardlink_to(self.root / self.rows[0]["relative_path"])
        self.rows[1]["image_sha256"] = self.rows[0]["image_sha256"]
        self.assert_invalid()

    def test_label_and_study_inconsistency_rejected(self):
        for value in ({"Edema": True, "Atelectasis": 0}, {"Edema": -1, "Atelectasis": 0}, {"Edema": 1}):
            self.rows[0]["reference_labels"] = value
            self.assert_invalid()
        self.rows[0]["reference_labels"] = {"Edema": 1, "Atelectasis": 0}
        self.rows[1]["patient_group_id"] = pseudonym("other-patient")
        self.assert_invalid()
        self.rows[1]["patient_group_id"] = self.rows[0]["patient_group_id"]
        self.rows[1]["reference_labels"]["Edema"] = 0
        self.assert_invalid()

    def test_identifiers_and_view_are_canonical(self):
        for key in ("case_id", "study_id", "patient_group_id"):
            original = self.rows[0][key]
            for value in ("patient123", original.upper(), None):
                self.rows[0][key] = value
                self.assert_invalid()
            self.rows[0][key] = original
        self.rows[0]["view"] = "unknown"
        self.assert_invalid()

    def test_boxes_are_optional_explicit_and_bounded(self):
        self.rows[0]["boxes"] = [[0, 0, 4, 5]]
        cases, _ = self.load()
        self.assertEqual(cases[0]["boxes"], [[0, 0, 4, 5]])
        for value in ([], [[0, 0, 17, 5]], [[0, 0, 0, 5]], [[True, 0, 2, 2]], [[0, 0, 4, 5]] * 2):
            self.rows[0]["boxes"] = value
            self.assert_invalid()

    def test_duplicate_json_keys_unknown_fields_blank_nonfinite_and_invalid_utf8(self):
        valid = self.write()
        original = self.manifest.read_bytes()
        invalid = [original.replace(b'"view": "frontal"', b'"view": "frontal", "view": "lateral"', 1),
                   original + b"\n", b"{\"value\":NaN}\n", b"\xff\n", b"[]\n", b""]
        for payload in invalid:
            self.manifest.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            with self.assertRaises(CohortManifestError):
                load_prepared_cohort(self.manifest, self.root, expected_manifest_sha256=digest, labels=["Edema"])
        self.rows[0]["private_patient_id"] = "secret"
        self.assert_invalid()

    def test_manifest_size_and_row_bounds(self):
        digest = self.write()
        with patch("cxr_auditbench.adapters.cohort_manifest.MAX_MANIFEST_BYTES", 1):
            self.assert_invalid()
        with patch("cxr_auditbench.adapters.cohort_manifest.MAX_MANIFEST_ROWS", 1):
            self.assert_invalid()

    def test_invalid_label_order_contract(self):
        for labels in ("Edema", [], ["Edema", "Edema"], ["Edema", 3], ["missing"]):
            with self.subTest(labels=labels): self.assert_invalid(labels=labels)

    def test_missing_manifest_or_image_root_is_sanitized(self):
        with self.assertRaises(CohortManifestError) as caught:
            load_prepared_cohort(self.root / "private-missing.jsonl", self.root,
                                 expected_manifest_sha256="0" * 64, labels=["Edema"])
        self.assertNotIn("private-missing", str(caught.exception))
        digest = self.write()
        with self.assertRaises(CohortManifestError):
            load_prepared_cohort(self.manifest, self.root / "missing-root", expected_manifest_sha256=digest, labels=["Edema"])


if __name__ == "__main__":
    unittest.main()
