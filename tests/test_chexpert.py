"""CheXpert parser regressions using temporary, entirely synthetic records."""

from __future__ import annotations

import csv
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cxr_auditbench.adapters.chexpert import (
    LABELS,
    CheXpertError,
    inspect_chexpert,
)
from cxr_auditbench.cli import main


ORIGINAL_LABELS = (
    "No Finding",
    "Enlarged Cardiomediastinum",
    "Cardiomegaly",
    "Lung Opacity",
    "Lung Lesion",
    "Edema",
    "Consolidation",
    "Pneumonia",
    "Atelectasis",
    "Pneumothorax",
    "Pleural Effusion",
    "Pleural Other",
    "Fracture",
    "Support Devices",
)
IMAGE_COLUMNS = ("Path", "Sex", "Age", "Frontal/Lateral", "AP/PA", *ORIGINAL_LABELS)
STUDY_COLUMNS = ("Study", *ORIGINAL_LABELS)


class CheXpertAdapterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.images = self.root / "images"
        self.images.mkdir()
        self.csv_path = self.root / "labels.csv"

    def row(self, path=None, *, study=None, view="Frontal", projection="PA", labels=None):
        record = {label: "0" for label in ORIGINAL_LABELS}
        record.update(labels or {})
        if study is not None:
            record["Study"] = study
        else:
            record.update({
                "Path": path or "valid/patient12345/study1/view1_frontal.jpg",
                "Sex": "Female",
                "Age": "55",
                "Frontal/Lateral": view,
                "AP/PA": projection,
            })
        return record

    def write_csv(self, rows, *, columns=IMAGE_COLUMNS):
        with self.csv_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    def image(self, relative):
        path = self.images / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        # The inspection contract checks presence, not medical-image decoding.
        path.write_bytes(b"synthetic file; no clinical image")
        return path

    def inspect(self, split="valid", **kwargs):
        return inspect_chexpert(self.csv_path, self.images, split, **kwargs)

    def assert_private_error(self, operation):
        with self.assertRaises(CheXpertError) as caught:
            operation()
        message = str(caught.exception)
        self.assertNotIn(str(self.root), message)
        self.assertNotIn("patient12345", message)
        self.assertNotIn("patient99999", message)
        return message

    def test_label_contract_matches_fourteen_original_findings(self):
        self.assertEqual(tuple(LABELS), ORIGINAL_LABELS)

    def test_image_rows_are_counted_but_label_counts_are_per_study(self):
        labels = {"Edema": "1"}
        self.write_csv([
            self.row(labels=labels),
            self.row(
                "valid/patient12345/study1/view2_lateral.jpg",
                view="Lateral", projection="", labels=labels,
            ),
            self.row("valid/patient99999/study1/view1_frontal.jpg"),
        ])
        result = self.inspect()
        self.assertEqual(result["n_images"], 3)
        self.assertEqual(result["n_studies"], 2)
        self.assertEqual(result["n_patients"], 2)
        self.assertEqual(result["label_counts_unit"], "study")
        self.assertEqual(result["label_counts"]["Edema"], {
            "positive": 1, "negative": 1, "uncertain": 0, "unmentioned": 0,
        })
        self.assertEqual(result["views"].get("frontal"), 2)
        self.assertEqual(result["views"].get("lateral"), 1)
        for counts in result["label_counts"].values():
            self.assertEqual(sum(counts.values()), 2)

    def test_uncertain_and_unmentioned_are_preserved_separately(self):
        self.write_csv([self.row(labels={"Edema": "-1", "Pneumonia": ""})])
        result = self.inspect()
        self.assertEqual(result["label_counts"]["Edema"]["uncertain"], 1)
        self.assertEqual(result["label_counts"]["Edema"]["negative"], 0)
        self.assertEqual(result["label_counts"]["Pneumonia"]["unmentioned"], 1)
        self.assertEqual(result["label_counts"]["Pneumonia"]["negative"], 0)

    def test_original_float_label_spellings_are_accepted(self):
        self.write_csv([self.row(labels={
            "Edema": "1.0", "Pneumonia": "-1.0", "Atelectasis": "0.0",
        })])
        result = self.inspect()
        self.assertEqual(result["label_counts"]["Edema"]["positive"], 1)
        self.assertEqual(result["label_counts"]["Pneumonia"]["uncertain"], 1)
        self.assertEqual(result["label_counts"]["Atelectasis"]["negative"], 1)

    def test_csv_digest_identifies_exact_source_bytes(self):
        self.write_csv([self.row()])
        expected = hashlib.sha256(self.csv_path.read_bytes()).hexdigest()
        self.assertEqual(self.inspect()["label_csv_sha256"], expected)

    def test_train_partition_is_supported_explicitly(self):
        self.write_csv([self.row("train/patient12345/study1/view1_frontal.jpg")])
        result = self.inspect("train")
        self.assertEqual(result["split"], "train")
        self.assertEqual(result["n_images"], 1)

    def test_original_test_studies_select_first_frontal_file_by_key(self):
        self.write_csv([
            self.row(study="test/patient99999/study7", labels={"Edema": "1"}),
            self.row(study="test/patient12345/study2"),
        ], columns=STUDY_COLUMNS)
        self.image("test/patient12345/study2/view1_frontal.jpg")
        self.image("test/patient99999/study7/view1_frontal.jpg")
        result = self.inspect("test", check_images=True, expected_studies=2)
        self.assertEqual(result["n_images"], 2)
        self.assertEqual(result["n_studies"], 2)
        self.assertEqual(result["n_patients"], 2)
        self.assertTrue(result["images_checked"])
        self.assertEqual(result["label_counts"]["Edema"]["positive"], 1)
        self.assertEqual(result["views"].get("frontal"), 2)

    def test_test_study_directory_does_not_select_an_arbitrary_lateral_file(self):
        self.write_csv([self.row(study="test/patient12345/study1")], columns=STUDY_COLUMNS)
        self.image("test/patient12345/study1/view2_lateral.jpg")
        self.assert_private_error(lambda: self.inspect("test", check_images=True))

    def test_test_reference_rejects_uncertain_and_unmentioned_labels(self):
        for value in ("-1", ""):
            with self.subTest(value=value):
                self.write_csv([self.row(
                    study="test/patient12345/study1", labels={"Edema": value},
                )], columns=STUDY_COLUMNS)
                self.assert_private_error(lambda: self.inspect("test"))

    def test_explicit_prefix_is_stripped_exactly(self):
        prefix = "CheXpert-v1.0-small"
        self.write_csv([self.row(
            f"{prefix}/valid/patient12345/study1/view1_frontal.jpg",
        )])
        self.image("valid/patient12345/study1/view1_frontal.jpg")
        self.assertTrue(self.inspect(path_prefix=prefix, check_images=True)["images_checked"])

    def test_wrong_explicit_prefix_does_not_silently_rewrite_path(self):
        self.write_csv([self.row(
            "CheXpert-v1.0-small/valid/patient12345/study1/view1_frontal.jpg",
        )])
        self.assert_private_error(lambda: self.inspect(path_prefix="CheXpert-v1.0"))

    def test_unchecked_missing_images_are_reported_as_unchecked(self):
        self.write_csv([self.row()])
        result = self.inspect()
        self.assertFalse(result["images_checked"])
        self.assertFalse(result["reference_fingerprint_matched"])

    def test_check_images_requires_real_files_without_leaking_path(self):
        self.write_csv([self.row()])
        self.assert_private_error(lambda: self.inspect(check_images=True))

    def test_existing_image_file_can_be_checked_without_decoding(self):
        self.write_csv([self.row()])
        self.image("valid/patient12345/study1/view1_frontal.jpg")
        self.assertTrue(self.inspect(check_images=True)["images_checked"])

    def test_duplicate_image_path_is_rejected(self):
        self.write_csv([self.row(), self.row()])
        self.assert_private_error(self.inspect)

    def test_duplicate_test_study_is_rejected(self):
        row = self.row(study="test/patient12345/study1")
        self.write_csv([row, row], columns=STUDY_COLUMNS)
        self.assert_private_error(lambda: self.inspect("test"))

    def test_conflicting_reference_labels_within_one_study_are_rejected(self):
        self.write_csv([
            self.row(labels={"Edema": "1"}),
            self.row(
                "valid/patient12345/study1/view2_lateral.jpg",
                view="Lateral", projection="", labels={"Edema": "0"},
            ),
        ])
        self.assert_private_error(self.inspect)

    def test_patient_and_study_form_composite_keys(self):
        self.write_csv([
            self.row("valid/patient12345/study1/view1_frontal.jpg", labels={"Edema": "1"}),
            self.row("valid/patient99999/study1/view1_frontal.jpg", labels={"Edema": "0"}),
        ])
        result = self.inspect()
        self.assertEqual(result["n_studies"], 2)
        self.assertEqual(result["n_patients"], 2)

    def test_unsupported_label_values_are_rejected(self):
        for value in ("2", "NaN", "inf", "true", "uncertain"):
            with self.subTest(value=value):
                self.write_csv([self.row(labels={"Edema": value})])
                self.assert_private_error(self.inspect)

    def test_missing_required_label_column_is_rejected(self):
        columns = tuple(name for name in IMAGE_COLUMNS if name != "Edema")
        row = self.row()
        del row["Edema"]
        self.write_csv([row], columns=columns)
        self.assert_private_error(self.inspect)

    def test_duplicate_header_names_are_rejected(self):
        columns = (*IMAGE_COLUMNS, "Edema")
        values = [self.row().get(column, "") for column in columns]
        with self.csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(columns)
            writer.writerow(values)
        self.assert_private_error(self.inspect)

    def test_wrong_row_column_count_is_rejected(self):
        self.write_csv([self.row()])
        self.csv_path.write_text(
            self.csv_path.read_text().rstrip("\n") + ",unexpected\n", encoding="utf-8",
        )
        self.assert_private_error(self.inspect)

    def test_header_without_rows_is_rejected(self):
        self.write_csv([])
        self.assert_private_error(self.inspect)

    def test_test_and_image_reference_schemas_are_not_interchangeable(self):
        self.write_csv([self.row()])
        self.assert_private_error(lambda: self.inspect("test"))
        self.write_csv([self.row(study="test/patient12345/study1")], columns=STUDY_COLUMNS)
        self.assert_private_error(self.inspect)

    def test_unknown_partition_argument_is_rejected(self):
        self.write_csv([self.row()])
        self.assert_private_error(lambda: self.inspect("val"))

    def test_declared_partition_must_match_each_path(self):
        self.write_csv([self.row("train/patient12345/study1/view1_frontal.jpg")])
        self.assert_private_error(self.inspect)

    def test_unsafe_paths_are_rejected_without_identifier_leakage(self):
        for path in (
            "/valid/patient12345/study1/view1_frontal.jpg",
            "../valid/patient12345/study1/view1_frontal.jpg",
            "valid/patient12345/../study1/view1_frontal.jpg",
            r"valid\patient12345\study1\view1_frontal.jpg",
            "https://example.org/valid/patient12345/study1/view1_frontal.jpg",
        ):
            with self.subTest(path=path):
                self.write_csv([self.row(path)])
                self.assert_private_error(self.inspect)

    def test_symbolic_link_cannot_escape_the_image_root(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.images / "valid").symlink_to(outside, target_is_directory=True)
        self.write_csv([self.row()])
        self.assert_private_error(self.inspect)

    def test_non_jpeg_and_unknown_filename_views_are_rejected(self):
        for name in ("view1_frontal.png", "view1_oblique.jpg"):
            with self.subTest(name=name):
                self.write_csv([self.row(f"valid/patient12345/study1/{name}")])
                self.assert_private_error(self.inspect)

    def test_filename_and_view_metadata_must_agree(self):
        self.write_csv([self.row(view="Lateral", projection="")])
        self.assert_private_error(self.inspect)

    def test_unknown_view_or_projection_metadata_is_rejected(self):
        for change in ({"view": "Oblique"}, {"projection": "UNKNOWN"}):
            with self.subTest(change=change):
                self.write_csv([self.row(**change)])
                self.assert_private_error(self.inspect)

    def test_expected_study_count_is_an_explicit_assertion(self):
        self.write_csv([self.row()])
        self.assertEqual(self.inspect(expected_studies=1)["n_studies"], 1)
        self.assert_private_error(lambda: self.inspect(expected_studies=500))

    def test_summary_excludes_row_identifiers_and_local_paths(self):
        self.write_csv([self.row()])
        serialized = json.dumps(self.inspect())
        self.assertNotIn("patient12345", serialized)
        self.assertNotIn("study1", serialized)
        self.assertNotIn(str(self.root), serialized)
        self.assertNotIn("view1_frontal.jpg", serialized)

    def test_explicit_reference_fingerprint_accepts_matching_bytes(self):
        self.write_csv([self.row()])
        digest = hashlib.sha256(self.csv_path.read_bytes()).hexdigest()
        result = self.inspect(expected_csv_sha256=digest.upper())
        self.assertEqual(result["label_csv_sha256"], digest)
        self.assertEqual(result["n_studies"], 1)
        self.assertTrue(result["reference_fingerprint_matched"])

    def test_reference_fingerprint_mismatch_is_rejected(self):
        self.write_csv([self.row()])
        self.assert_private_error(lambda: self.inspect(expected_csv_sha256="0" * 64))

    def test_invalid_reference_fingerprint_format_is_rejected(self):
        self.write_csv([self.row()])
        self.assert_private_error(lambda: self.inspect(expected_csv_sha256="not-a-checksum"))

    def test_utf8_bom_is_accepted_and_preserved_in_source_hash(self):
        self.write_csv([self.row()])
        self.csv_path.write_bytes(b"\xef\xbb\xbf" + self.csv_path.read_bytes())
        result = self.inspect()
        self.assertEqual(result["n_studies"], 1)
        self.assertEqual(
            result["label_csv_sha256"],
            hashlib.sha256(self.csv_path.read_bytes()).hexdigest(),
        )

    def test_csv_size_bound_rejects_before_parsing_without_large_fixture(self):
        self.write_csv([self.row()])
        with patch("cxr_auditbench.adapters.chexpert.MAX_CSV_BYTES", 1):
            self.assert_private_error(self.inspect)

    def test_release_variants_cannot_be_mixed_inside_one_csv(self):
        self.write_csv([
            self.row("CheXpert-v1.0/valid/patient12345/study1/view1_frontal.jpg"),
            self.row("CheXpert-v1.0-small/valid/patient12345/study1/view1_frontal.jpg"),
        ])
        self.assert_private_error(self.inspect)

    def test_different_relative_paths_cannot_alias_one_selected_file(self):
        original = self.image("valid/patient12345/study1/view1_frontal.jpg")
        alias = self.images / "valid/patient99999/study1/view1_frontal.jpg"
        alias.parent.mkdir(parents=True)
        alias.symlink_to(original)
        self.write_csv([
            self.row("valid/patient12345/study1/view1_frontal.jpg"),
            self.row("valid/patient99999/study1/view1_frontal.jpg"),
        ])
        self.assert_private_error(lambda: self.inspect(check_images=True))

    def test_cli_inspection_returns_aggregate_json(self):
        self.write_csv([self.row(labels={"Edema": "-1"})])
        output = io.StringIO()
        with redirect_stdout(output):
            code = main([
                "data", "inspect-chexpert", "--csv", str(self.csv_path),
                "--image-root", str(self.images), "--split", "valid", "--format", "json",
            ])
        self.assertEqual(code, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["n_studies"], 1)
        self.assertEqual(report["label_counts"]["Edema"]["uncertain"], 1)
        self.assertFalse(report["images_checked"])
        self.assertNotIn("patient12345", output.getvalue())
        self.assertNotIn(str(self.root), output.getvalue())

    def test_cli_invalid_cohort_returns_two_with_sanitized_json(self):
        self.write_csv([self.row()])
        output = io.StringIO()
        with redirect_stdout(output):
            code = main([
                "data", "inspect-chexpert", "--csv", str(self.csv_path),
                "--image-root", str(self.images), "--split", "valid",
                "--check-images", "--format", "json",
            ])
        self.assertEqual(code, 2)
        report = json.loads(output.getvalue())
        self.assertFalse(report["ok"])
        self.assertIn("error", report)
        self.assertNotIn("patient12345", output.getvalue())
        self.assertNotIn(str(self.root), output.getvalue())

    def test_image_root_symlink_loop_is_a_sanitized_adapter_error(self):
        self.write_csv([self.row()])
        loop = self.root / "private-patient-root"
        loop.symlink_to(loop.name)
        self.assert_private_error(
            lambda: inspect_chexpert(self.csv_path, loop, "valid")
        )

    def test_cli_image_root_symlink_loop_returns_sanitized_error(self):
        self.write_csv([self.row()])
        loop = self.root / "private-patient-root"
        loop.symlink_to(loop.name)
        output = io.StringIO()
        with redirect_stdout(output):
            code = main([
                "data", "inspect-chexpert", "--csv", str(self.csv_path),
                "--image-root", str(loop), "--split", "valid", "--format", "json",
            ])
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(output.getvalue())["ok"])
        self.assertNotIn("private-patient-root", output.getvalue())
        self.assertNotIn(str(self.root), output.getvalue())

    def test_hardlinks_cannot_count_one_file_as_two_patients(self):
        original = self.image("valid/patient12345/study1/view1_frontal.jpg")
        alias = self.images / "valid/patient99999/study1/view1_frontal.jpg"
        alias.parent.mkdir(parents=True)
        alias.hardlink_to(original)
        self.write_csv([
            self.row("valid/patient12345/study1/view1_frontal.jpg"),
            self.row("valid/patient99999/study1/view1_frontal.jpg"),
        ])
        self.assert_private_error(lambda: self.inspect(check_images=True))
