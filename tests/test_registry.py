"""Regression checks for evidence eligibility and malformed registry inputs."""

from __future__ import annotations

import copy

from cxr_auditbench.registry import external_eligibility, load_registry
from tests.helpers import SyntheticRegistryTestCase


class RegistryTests(SyntheticRegistryTestCase):
    def report(self):
        self.fixture.save()
        return external_eligibility(load_registry(self.root), "synthetic_model", "synthetic_dataset")

    def assertBlockedBy(self, code):
        report = self.report()
        self.assertFalse(report["eligible"])
        self.assertIn(code, {item["code"] for item in report["blockers"]})

    def test_complete_synthetic_reviewed_registry_is_eligible(self):
        bundle = load_registry(self.root)
        self.assertTrue(bundle.valid, bundle.validation_report())
        self.assertTrue(external_eligibility(bundle, "synthetic_model", "synthetic_dataset")["eligible"])

    def test_non_external_lineage_states_block_even_ready_records(self):
        for state in ("UNKNOWN", "TRAIN", "PRETRAIN_DEVELOPMENT", "REPORTED_TEST"):
            with self.subTest(state=state):
                self.fixture.lineage[0]["lineage_state"] = state
                self.assertBlockedBy("lineage_not_external")

    def test_checkpoint_and_release_must_match_lineage(self):
        for field_name in ("checkpoint_id", "dataset_version"):
            with self.subTest(field=field_name):
                saved = self.fixture.lineage[0][field_name]
                self.fixture.lineage[0][field_name] = "different-version"
                self.assertBlockedBy("lineage_version_mismatch")
                self.fixture.lineage[0][field_name] = saved

    def test_external_state_without_evidence_is_structurally_invalid(self):
        self.fixture.lineage[0]["evidence_source"] = ""
        self.fixture.save()
        self.assertIn("missing_lineage_evidence", {i.code for i in load_registry(self.root).issues})

    def test_duplicate_yaml_keys_are_rejected(self):
        path = self.root / "registry/models.yaml"
        path.write_text(path.read_text() + "\nmodels: []\n", encoding="utf-8")
        self.assertIn("invalid_document", {i.code for i in load_registry(self.root).issues})

    def test_unsafe_yaml_tags_are_not_constructed(self):
        (self.root / "registry/models.yaml").write_text(
            "models: !!python/name:builtins.str ''\n", encoding="utf-8"
        )
        self.assertFalse(load_registry(self.root).valid)

    def test_duplicate_model_id_is_rejected(self):
        import yaml
        (self.root / "registry/models.yaml").write_text(
            yaml.safe_dump({"models": [self.fixture.model, copy.deepcopy(self.fixture.model)]}),
            encoding="utf-8",
        )
        self.assertIn("duplicate_id", {i.code for i in load_registry(self.root).issues})

    def test_duplicate_pair_is_rejected(self):
        self.fixture.lineage.append(copy.deepcopy(self.fixture.lineage[0]))
        self.fixture.save()
        self.assertIn("duplicate_pair", {i.code for i in load_registry(self.root).issues})

    def test_missing_matrix_pair_is_rejected(self):
        self.fixture.lineage.clear()
        self.fixture.save()
        self.assertIn("missing_pair", {i.code for i in load_registry(self.root).issues})

    def test_unknown_csv_reference_is_rejected(self):
        self.fixture.lineage[0]["model_id"] = "nonexistent_model"
        self.fixture.save()
        self.assertIn("unknown_pair", {i.code for i in load_registry(self.root).issues})

    def test_csv_wrong_column_count_is_rejected(self):
        path = self.root / "registry/lineage.csv"
        lines = path.read_text().splitlines()
        lines[1] += ",unexpected"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertIn("invalid_csv_row", {i.code for i in load_registry(self.root).issues})

    def test_invalid_record_status_type_reports_error(self):
        self.fixture.model["status"] = ["ready"]
        self.fixture.save()
        self.assertFalse(load_registry(self.root).valid)

    def test_invalid_mapping_status_type_reports_error(self):
        self.fixture.labels["mappings"][0]["status"] = ["exact_semantic_match"]
        self.fixture.save()
        self.assertFalse(load_registry(self.root).valid)

    def test_invalid_access_status_type_does_not_raise(self):
        self.fixture.dataset["access_status"] = ["granted"]
        self.assertFalse(self.report()["eligible"])

    def test_invalid_dataset_candidate_type_reports_error(self):
        self.fixture.benchmark["candidate_datasets"]["classification"] = {"bad": "shape"}
        self.fixture.save()
        self.assertFalse(load_registry(self.root).valid)

    def test_unknown_model_candidate_reports_error(self):
        self.fixture.benchmark["candidate_models"].append("nonexistent")
        self.fixture.save()
        self.assertIn("invalid_candidates", {i.code for i in load_registry(self.root).issues})

    def test_unknown_requested_model_blocks_without_key_error(self):
        result = external_eligibility(load_registry(self.root), "nonexistent", "synthetic_dataset")
        self.assertFalse(result["eligible"])
        self.assertIn("unknown_model", {item["code"] for item in result["blockers"]})

    def test_ambiguous_mapping_cannot_support_external_claim(self):
        self.fixture.labels["mappings"][0]["status"] = "ambiguous_or_non_equivalent"
        self.assertBlockedBy("label_mapping_pending")

    def test_mapping_without_source_cannot_support_external_claim(self):
        self.fixture.labels["mappings"][0]["evidence_source"] = ""
        self.assertBlockedBy("label_mapping_pending")

    def test_similarity_score_cannot_be_treated_as_probability(self):
        self.fixture.model["output_contract"]["score_type"] = "similarity"
        self.assertBlockedBy("probability_semantics_pending")

    def test_probability_conversion_must_be_documented(self):
        self.fixture.model["output_contract"]["probability_method"] = "pending"
        self.assertBlockedBy("probability_semantics_pending")

    def test_output_label_order_must_match_frozen_contract(self):
        self.fixture.model["output_contract"]["label_ids"] = ["other_label"]
        self.assertBlockedBy("output_labels_mismatch")

    def test_protocol_draft_blocks_confirmatory_claim(self):
        self.fixture.benchmark["status"] = "draft"
        self.assertBlockedBy("protocol_not_frozen")

    def test_pending_record_status_is_not_execution_ready(self):
        self.fixture.model["status"] = "metadata_reviewed"
        self.assertBlockedBy("model_not_ready")

    def test_string_true_does_not_count_as_verified_doi(self):
        self.fixture.model["doi_verified"] = "true"
        self.assertBlockedBy("model_doi_unverified")

    def test_pending_input_fields_cannot_pass_as_truthy_strings(self):
        self.fixture.model["input_contract"]["image_size"] = "pending"
        self.fixture.model["input_contract"]["normalization"] = "pending"
        self.assertBlockedBy("input_contract_pending")

    def test_input_review_is_required(self):
        self.fixture.model["input_contract"]["review_status"] = "pending"
        self.assertBlockedBy("input_contract_pending")

    def test_empty_native_labels_cannot_support_dataset_ready(self):
        self.fixture.dataset["native_labels"] = []
        self.assertFalse(self.report()["eligible"])

    def test_missing_patient_split_cannot_support_dataset_ready(self):
        self.fixture.dataset["patient_split"] = "pending"
        self.assertFalse(self.report()["eligible"])

    def test_whitespace_does_not_hide_pending_metadata(self):
        self.fixture.model["output_contract"]["probability_method"] = " pending-review"
        self.assertBlockedBy("probability_semantics_pending")

    def test_empty_canonical_label_is_not_a_valid_task(self):
        self.fixture.labels["canonical_labels"] = [""]
        self.fixture.labels["mappings"][0]["canonical_label"] = ""
        self.fixture.model["output_contract"]["label_ids"] = [""]
        self.assertFalse(self.report()["eligible"])

    def test_mapping_cannot_invent_a_native_dataset_label(self):
        self.fixture.labels["mappings"][0]["native_label"] = "nonexistent_native_label"
        self.assertFalse(self.report()["eligible"])

    def test_known_development_overlap_overrides_external_csv_claim(self):
        self.fixture.model["known_training_or_pretraining_sources"] = [{
            "dataset_id": "synthetic_dataset",
            "relation": "PRETRAIN_DEVELOPMENT",
        }]
        self.assertBlockedBy("development_overlap")

    def test_similarity_is_allowed_when_task_explicitly_requests_scores(self):
        self.fixture.benchmark["task"]["output_type"] = "multilabel-scores"
        self.fixture.model["output_contract"]["score_type"] = "similarity"
        del self.fixture.model["output_contract"]["probability_method"]
        self.assertTrue(self.report()["eligible"])

    def test_score_task_still_requires_declared_score_semantics(self):
        self.fixture.benchmark["task"]["output_type"] = "multilabel-scores"
        del self.fixture.model["output_contract"]["score_type"]
        self.assertBlockedBy("output_score_semantics_pending")
