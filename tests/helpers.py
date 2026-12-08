"""Small, explicitly synthetic registries; never clinical or model data."""

from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest

import yaml


class SyntheticRegistry:
    def __init__(self, root: Path):
        self.root = root
        self.model = {
            "model_id": "synthetic_model",
            "status": "ready",
            "primary_publication_doi": "10.9999/synthetic-model",
            "doi_verified": True,
            "checkpoint_id": "synthetic-checkpoint-a",
            "checkpoint_sha256": "a" * 64,
            "code_repository": "https://example.org/synthetic-model",
            "code_commit": "b" * 40,
            "license": "CC0-1.0",
            "license_review_status": "verified",
            "input_contract": {
                "image_size": [224, 224],
                "channels": 3,
                "normalization": "Synthetic fixed mean/std normalization.",
                "supported_views": ["PA"],
                "source": "https://example.org/synthetic-model/input",
                "review_status": "verified",
            },
            "output_contract": {
                "task_id": "cxr-multilabel-classification",
                "label_ids": ["opacity"],
                "score_type": "probabilities",
                "probability_method": "Synthetic sigmoid conversion fixed before test.",
            },
        }
        self.dataset = {
            "dataset_id": "synthetic_dataset",
            "status": "ready",
            "doi": "10.9999/synthetic-dataset",
            "doi_verified": True,
            "version": "1.0.0",
            "license": "CC0-1.0",
            "license_review_status": "verified",
            "access_status": "not_required",
            "reference_standard": "Synthetic labels generated with no patient records.",
            "patient_split": "Synthetic group-disjoint split.",
            "native_labels": ["native_opacity"],
        }
        self.labels = {
            "status": "frozen",
            "task_id": "cxr-multilabel-classification",
            "uncertainty_policy": "exclude_uncertain",
            "canonical_labels": ["opacity"],
            "mappings": [{
                "dataset_id": "synthetic_dataset",
                "native_label": "native_opacity",
                "canonical_label": "opacity",
                "status": "exact_semantic_match",
                "evidence_source": "https://example.org/synthetic-mapping",
            }],
        }
        self.benchmark = {
            "status": "frozen",
            "task": {
                "id": "cxr-multilabel-classification",
                "modality": "chest-radiograph",
                "label_map": "registry/labels.yaml",
                "uncertainty_policy": "exclude_uncertain",
                "output_type": "multilabel-probabilities",
            },
            "candidate_models": ["synthetic_model"],
            "candidate_datasets": {"classification": ["synthetic_dataset"]},
        }
        self.lineage = [{
            "model_id": "synthetic_model",
            "dataset_id": "synthetic_dataset",
            "checkpoint_id": "synthetic-checkpoint-a",
            "dataset_version": "1.0.0",
            "lineage_state": "EXTERNAL_ELIGIBLE",
            "evidence_source": "https://example.org/synthetic-lineage",
            "evidence_note": "Synthetic review declaration for software tests only.",
            "evidence_granularity": "checkpoint_specific",
        }]

    def save(self):
        documents = {
            "registry/models.yaml": {"models": [self.model]},
            "registry/datasets.yaml": {"datasets": [self.dataset]},
            "registry/labels.yaml": self.labels,
            "configs/benchmark-mvp.yaml": {"benchmark": self.benchmark},
        }
        for relative, content in documents.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(yaml.safe_dump(content), encoding="utf-8")
        with (self.root / "registry/lineage.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[
                "model_id", "dataset_id", "checkpoint_id", "dataset_version",
                "lineage_state", "evidence_source", "evidence_note", "evidence_granularity",
            ])
            writer.writeheader()
            writer.writerows(self.lineage)


class SyntheticRegistryTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fixture = SyntheticRegistry(self.root)
        self.fixture.save()
