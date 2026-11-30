"""Structural registry validation and conservative external-evaluation eligibility."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any

import yaml


LINEAGE_STATES = {
    "TRAIN", "PRETRAIN_DEVELOPMENT", "REPORTED_TEST", "EXTERNAL_ELIGIBLE", "UNKNOWN"
}
LINEAGE_EVIDENCE_GRANULARITIES = {
    "checkpoint_specific", "publication_family", "unknown",
}
RECORD_STATES = {"candidate", "metadata_reviewed", "ready"}
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
COMMIT_PATTERN = re.compile(r"^[0-9a-fA-F]{40}$")
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
MAPPING_STATES = {
    "exact_semantic_match", "clinically_acceptable_mapped_match",
    "ambiguous_or_non_equivalent", "excluded",
}


class StrictSafeLoader(yaml.SafeLoader):
    """Safe YAML with duplicate keys rejected instead of silently overwritten."""


def _unique_mapping(loader: StrictSafeLoader, node: Any, deep: bool = False) -> dict:
    loader.flatten_mapping(node)
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise ValueError(f"Duplicate YAML key: {key!r}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


StrictSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping
)


@dataclass(frozen=True)
class Issue:
    code: str
    path: str
    message: str


@dataclass
class Registry:
    models: dict[str, dict] = field(default_factory=dict)
    datasets: dict[str, dict] = field(default_factory=dict)
    lineage: dict[tuple[str, str], dict] = field(default_factory=dict)
    labels: dict = field(default_factory=dict)
    benchmark: dict = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.issues

    def issue(self, code: str, path: str, message: str) -> None:
        self.issues.append(Issue(code, path, message))

    def validation_report(self) -> dict:
        return {
            "structurally_valid": self.valid,
            "models": len(self.models),
            "datasets": len(self.datasets),
            "lineage_pairs": len(self.lineage),
            "issues": [asdict(issue) for issue in self.issues],
            "scope": "Structural validity does not authorize inference or external claims.",
        }


def _yaml_document(root: Path, relative: str, registry: Registry) -> dict:
    try:
        with (root / relative).open(encoding="utf-8") as stream:
            document = yaml.load(stream, Loader=StrictSafeLoader)
        if not isinstance(document, dict):
            raise ValueError("Expected a YAML mapping at the document root.")
        return document
    except (OSError, ValueError, TypeError, yaml.YAMLError) as error:
        registry.issue("invalid_document", relative, str(error))
        return {}


def _records(document: dict, kind: str, registry: Registry) -> dict[str, dict]:
    relative = f"registry/{kind}.yaml"
    rows = document.get(kind)
    if not isinstance(rows, list):
        registry.issue("invalid_records", relative, f"Expected a {kind} list.")
        return {}
    id_key = "model_id" if kind == "models" else "dataset_id"
    doi_key = "primary_publication_doi" if kind == "models" else "doi"
    records = {}
    for index, row in enumerate(rows):
        path = f"{relative}:{index + 1}"
        if not isinstance(row, dict):
            registry.issue("invalid_record", path, "Expected a mapping.")
            continue
        identifier = row.get(id_key)
        if not isinstance(identifier, str) or not ID_PATTERN.fullmatch(identifier):
            registry.issue("invalid_id", path, f"Invalid {id_key}.")
            continue
        if identifier in records:
            registry.issue("duplicate_id", path, identifier)
            continue
        records[identifier] = row
        if not isinstance(row.get("status"), str) or row["status"] not in RECORD_STATES:
            registry.issue("invalid_status", path, f"Unknown record status for {identifier}.")
        if not DOI_PATTERN.fullmatch(str(row.get(doi_key, ""))):
            registry.issue("invalid_doi", path, f"Invalid {doi_key} for {identifier}.")
    return records


def load_registry(root: Path | str) -> Registry:
    """Load only project registries; do not access models, images, or network services."""
    root = Path(root)
    registry = Registry()
    registry.models = _records(
        _yaml_document(root, "registry/models.yaml", registry), "models", registry
    )
    registry.datasets = _records(
        _yaml_document(root, "registry/datasets.yaml", registry), "datasets", registry
    )
    registry.labels = _yaml_document(root, "registry/labels.yaml", registry)
    config = _yaml_document(root, "configs/benchmark-mvp.yaml", registry)
    benchmark = config.get("benchmark")
    if not isinstance(benchmark, dict):
        registry.issue("invalid_benchmark", "configs/benchmark-mvp.yaml", "Expected benchmark mapping.")
    else:
        registry.benchmark = benchmark
        candidates = benchmark.get("candidate_models")
        datasets = benchmark.get("candidate_datasets")
        if not isinstance(candidates, list) or any(
            not isinstance(item, str) or item not in registry.models for item in candidates
        ):
            registry.issue("invalid_candidates", "configs/benchmark-mvp.yaml", "Unknown or invalid model candidates.")
        if not isinstance(datasets, dict) or any(
            not isinstance(group, list) or any(
                not isinstance(item, str) or item not in registry.datasets for item in group
            ) for group in datasets.values()
        ):
            registry.issue("invalid_candidates", "configs/benchmark-mvp.yaml", "Unknown or invalid dataset candidates.")
        if not isinstance(benchmark.get("task"), dict):
            registry.issue("invalid_task", "configs/benchmark-mvp.yaml", "Expected task mapping.")

    labels = registry.labels.get("canonical_labels")
    if not isinstance(labels, list) or any(
        not isinstance(label, str) or not ID_PATTERN.fullmatch(label) for label in labels
    ):
        registry.issue("invalid_labels", "registry/labels.yaml", "Expected a list of canonical label IDs.")
    elif len(set(labels)) != len(labels):
        registry.issue("duplicate_labels", "registry/labels.yaml", "Canonical labels must be unique.")
    mappings = registry.labels.get("mappings", [])
    seen_mappings = set()
    if not isinstance(mappings, list):
        registry.issue("invalid_mappings", "registry/labels.yaml", "Expected a mappings list.")
    else:
        for mapping in mappings:
            if not isinstance(mapping, dict):
                registry.issue("invalid_mapping", "registry/labels.yaml", "Each mapping must be a mapping.")
                continue
            dataset_id = mapping.get("dataset_id")
            canonical = mapping.get("canonical_label")
            native = mapping.get("native_label")
            if (not isinstance(dataset_id, str) or dataset_id not in registry.datasets
                    or not isinstance(native, str) or not native.strip() or not isinstance(canonical, str)
                    or not isinstance(labels, list) or canonical not in labels
                    or not isinstance(mapping.get("status"), str)
                    or mapping["status"] not in MAPPING_STATES):
                registry.issue("invalid_mapping", "registry/labels.yaml", "Invalid dataset, label or mapping status.")
                continue
            key = (dataset_id, native)
            if key in seen_mappings:
                registry.issue("duplicate_mapping", "registry/labels.yaml", f"Duplicate native label: {key}.")
            seen_mappings.add(key)

    relative = "registry/lineage.csv"
    required = {
        "model_id", "dataset_id", "checkpoint_id", "dataset_version",
        "lineage_state", "evidence_source", "evidence_note", "evidence_granularity",
    }
    try:
        with (root / relative).open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream, strict=True)
            if (not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames)
                    or set(reader.fieldnames) != required):
                raise ValueError(f"CSV columns must be exactly {sorted(required)}.")
            for line, row in enumerate(reader, 2):
                path = f"{relative}:{line}"
                if None in row or any(value is None for value in row.values()):
                    registry.issue("invalid_csv_row", path, "Wrong column count.")
                    continue
                row = {key: value.strip() for key, value in row.items()}
                pair = (row["model_id"], row["dataset_id"])
                if pair in registry.lineage:
                    registry.issue("duplicate_pair", path, str(pair))
                    continue
                if pair[0] not in registry.models or pair[1] not in registry.datasets:
                    registry.issue("unknown_pair", path, str(pair))
                    continue
                registry.lineage[pair] = row
                if row["lineage_state"] not in LINEAGE_STATES:
                    registry.issue("invalid_lineage_state", path, row["lineage_state"])
                if row["evidence_granularity"] not in LINEAGE_EVIDENCE_GRANULARITIES:
                    registry.issue("invalid_lineage_evidence_granularity", path, row["evidence_granularity"])
                if row["lineage_state"] != "UNKNOWN" and (
                    not row["evidence_source"] or not row["evidence_note"]
                    or row["evidence_granularity"] == "unknown"
                ):
                    registry.issue("missing_lineage_evidence", path, str(pair))
    except (OSError, ValueError, csv.Error) as error:
        registry.issue("invalid_document", relative, str(error))

    for model_id in registry.models:
        for dataset_id in registry.datasets:
            if (model_id, dataset_id) not in registry.lineage:
                registry.issue("missing_pair", relative, f"{model_id}/{dataset_id}")
    return registry


def _resolved(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    return not value.strip().casefold().startswith(("pending", "unknown", "tbd"))


def external_eligibility(registry: Registry, model_id: str, dataset_id: str) -> dict:
    """Gate an independent external classification claim, not general research use."""
    blockers: list[dict[str, str]] = []

    def block(code: str, message: str) -> None:
        blockers.append({"code": code, "message": message})

    if not registry.valid:
        block("invalid_registry", "Fix structural errors before assessing eligibility.")
    model = registry.models.get(model_id)
    dataset = registry.datasets.get(dataset_id)
    if model is None:
        block("unknown_model", model_id)
    if dataset is None:
        block("unknown_dataset", dataset_id)
    if not registry.valid or model is None or dataset is None:
        return {"model_id": model_id, "dataset_id": dataset_id, "eligible": False, "blockers": blockers}

    relation = registry.lineage[(model_id, dataset_id)]
    if relation["lineage_state"] != "EXTERNAL_ELIGIBLE":
        block("lineage_not_external", f"Recorded lineage state: {relation['lineage_state']}.")
    if relation["evidence_granularity"] != "checkpoint_specific":
        block(
            "lineage_evidence_not_checkpoint_specific",
            "Publication-family evidence cannot establish the exact checkpoint lineage required for external eligibility.",
        )
    known_sources = model.get("known_training_or_pretraining_sources", [])
    if isinstance(known_sources, list) and any(
        isinstance(source, dict) and source.get("dataset_id") == dataset_id
        and source.get("relation") in ("TRAIN", "PRETRAIN_DEVELOPMENT")
        for source in known_sources
    ):
        block("development_overlap", "Model provenance records development use of this dataset.")
    for field_name, expected in (
        ("checkpoint_id", model.get("checkpoint_id")),
        ("dataset_version", dataset.get("version")),
    ):
        if not _resolved(relation[field_name]) or relation[field_name] != expected:
            block("lineage_version_mismatch", f"Lineage must identify the exact {field_name}.")

    for kind, record in (("model", model), ("dataset", dataset)):
        if record.get("status") != "ready":
            block(f"{kind}_not_ready", f"{kind} status is {record.get('status')!r}.")
        if record.get("doi_verified") is not True:
            block(f"{kind}_doi_unverified", "DOI must be verified against a primary record.")
        if record.get("license_review_status") != "verified" or not _resolved(record.get("license")):
            block(f"{kind}_license_pending", "Document and review the applicable license.")
    if not isinstance(dataset.get("access_status"), str) or dataset["access_status"] not in {"granted", "not_required"}:
        block("dataset_access_pending", "Access must be recorded as granted or not_required.")
    for key in ("reference_standard", "patient_split"):
        if not _resolved(dataset.get(key)):
            block("dataset_contract_pending", f"Document the dataset {key}.")
    native_labels = dataset.get("native_labels")
    if not isinstance(native_labels, list) or not native_labels or any(not _resolved(label) for label in native_labels):
        block("dataset_contract_pending", "Document the dataset native labels.")
    if not _resolved(dataset.get("version")) or not _resolved(model.get("checkpoint_id")):
        block("identity_pending", "Select the exact checkpoint and dataset release.")
    if not SHA256_PATTERN.fullmatch(str(model.get("checkpoint_sha256", ""))):
        block("checkpoint_hash_pending", "Downloadable model weights need a SHA-256 fingerprint.")
    if not COMMIT_PATTERN.fullmatch(str(model.get("code_commit", ""))):
        block("code_commit_pending", "Pin the full 40-character inference code commit.")
    if not str(model.get("code_repository", "")).startswith("https://"):
        block("repository_pending", "Record the official inference repository.")
    inputs = model.get("input_contract")
    if not isinstance(inputs, dict):
        inputs = {}
    size = inputs.get("image_size")
    views = inputs.get("supported_views")
    if (
        inputs.get("review_status") != "verified"
        or not isinstance(size, list) or len(size) != 2
        or any(type(dimension) is not int or dimension <= 0 for dimension in size)
        or type(inputs.get("channels")) is not int or inputs["channels"] not in (1, 3)
        or not _resolved(inputs.get("normalization"))
        or not isinstance(views, list) or not views or any(not _resolved(view) for view in views)
        or not str(inputs.get("source", "")).startswith("https://")
    ):
        block("input_contract_pending", "Document image shape, channels, normalization, views and source.")

    benchmark = registry.benchmark
    task = benchmark["task"]
    if (
        task.get("modality") != "chest-radiograph"
        or task.get("output_type") not in ("multilabel-probabilities", "multilabel-scores")
        or not _resolved(task.get("id"))
    ):
        block("unsupported_task", "This gate supports chest-radiograph multilabel score or probability contracts.")
    if benchmark.get("status") != "frozen":
        block("protocol_not_frozen", "Freeze the confirmatory protocol before inference.")
    if model_id not in benchmark["candidate_models"]:
        block("model_out_of_scope", "Model is outside the configured primary cohort.")
    if dataset_id not in benchmark["candidate_datasets"].get("classification", []):
        block("dataset_out_of_scope", "Dataset is outside the configured classification cohort.")
    if task.get("label_map") != "registry/labels.yaml":
        block("unsupported_label_map", "This gate validates only registry/labels.yaml.")
    labels = registry.labels
    canonical = labels.get("canonical_labels", [])
    if labels.get("status") != "frozen" or not canonical:
        block("labels_not_frozen", "Freeze a non-empty canonical label set.")
    if not _resolved(labels.get("uncertainty_policy")) or labels.get("uncertainty_policy") != task.get("uncertainty_policy"):
        block("uncertainty_policy_pending", "Label and task uncertainty policies must agree.")
    if labels.get("task_id") != task.get("id"):
        block("task_mismatch", "Task and label-map identifiers must agree.")
    accepted = {
        item["canonical_label"] for item in labels.get("mappings", [])
        if item["dataset_id"] == dataset_id
        and item["status"] in {"exact_semantic_match", "clinically_acceptable_mapped_match"}
        and _resolved(item.get("evidence_source"))
        and isinstance(native_labels, list) and item["native_label"] in native_labels
    }
    if set(canonical) - accepted:
        block("label_mapping_pending", "Every canonical label needs an accepted, sourced dataset mapping.")
    outputs = model.get("output_contract")
    if not isinstance(outputs, dict) or outputs.get("task_id") != task.get("id"):
        block("output_contract_pending", "Record a task-compatible output contract.")
    else:
        if not isinstance(outputs.get("label_ids"), list) or outputs["label_ids"] != canonical:
            block("output_labels_mismatch", "Model outputs must match the frozen canonical label order.")
        if outputs.get("score_type") not in ("probabilities", "logits", "similarity", "prompt_softmax_scores"):
            block("output_score_semantics_pending", "Declare whether outputs are probabilities, logits or similarity scores.")
        if task.get("output_type") == "multilabel-probabilities" and (
            outputs.get("score_type") != "probabilities"
            or not _resolved(outputs.get("probability_method"))
        ):
            block("probability_semantics_pending", "Similarity scores are not validated probabilities.")
    return {
        "model_id": model_id,
        "dataset_id": dataset_id,
        "lineage_state": relation["lineage_state"],
        "lineage_evidence_granularity": relation["evidence_granularity"],
        "eligible": not blockers,
        "blockers": blockers,
    }
