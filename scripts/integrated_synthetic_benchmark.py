"""Reproduce the integrated scientific benchmark with generated JPEGs and injected adapters."""
import argparse
from contextlib import redirect_stdout
import io
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
import yaml

from cxr_auditbench.adapters.cohort_manifest import load_prepared_cohort
from cxr_auditbench.challenges import generate_challenge
from cxr_auditbench.cli import main as cli
from cxr_auditbench.evaluation.benchmark import compare_benchmark_runs
from cxr_auditbench.evaluation.integrated import registry_fingerprint
from cxr_auditbench.inference import EngineeringRunError, PRIMARY_LABELS, run_engineering

ROOT = Path(__file__).resolve().parents[1]
LABELS = list(PRIMARY_LABELS)
SELECTION = sha256(b"synthetic frontal selection rule").hexdigest()
LABEL_MAP = sha256(b"synthetic definite binary label map").hexdigest()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_protocol(path, protocol):
    path.write_text(yaml.safe_dump(protocol, sort_keys=False), encoding="utf-8")
    return digest(path)


def cohort(root, name, offset):
    folder = root / name
    folder.mkdir()
    rows = []
    for i in range(24):
        identity = offset + i
        values = (
            i % 4 < 2, i % 5 < 2, i % 6 < 3,
            i % 4 < 2 if i % 8 != 0 else False, i % 3 == 0,
        )
        filename = f"generated-{i}.jpg"
        with Image.new("L", (32, 24)) as image:
            image.putdata([(identity * 11 + x * 5 + y * 7) % 256 for y in range(24) for x in range(32)])
            image.save(folder / filename, "JPEG", quality=95)
        rows.append({
            "case_id": sha256(f"case-{identity}".encode()).hexdigest(),
            "study_id": sha256(f"study-{identity}".encode()).hexdigest(),
            "patient_group_id": sha256(f"patient-{offset + i//2}".encode()).hexdigest(),
            "relative_path": filename, "image_sha256": digest(folder / filename), "view": "frontal",
            "selection_rule_sha256": SELECTION,
            "reference_labels": dict(zip(LABELS, map(int, values))),
        })
    manifest = folder / "cohort.jsonl"
    manifest.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return manifest, folder


class SyntheticAdapter:
    """A stateless image-derived scoring fixture with explicit production semantics."""
    labels = PRIMARY_LABELS
    source_hashes = {"synthetic-adapter.py": digest(Path(__file__))}

    def __init__(self, model, interrupted=False):
        self.model = model
        self.probabilities = model == "chexzero"
        self.score_semantics = ("unscaled_positive_negative_prompt_softmax" if self.probabilities
                                else "scaled_similarity_logits")
        self.checkpoint_sha256 = sha256(("synthetic-" + model).encode()).hexdigest()
        self.interrupted = interrupted
        self.calls = 0

    def predict_images(self, paths, *, expected_sha256):
        self.calls += 1
        if self.interrupted and self.calls == 2:
            raise InterruptedError("synthetic controlled interruption")
        result = []
        for path, expected in zip(paths, expected_sha256):
            assert digest(path) == expected
            with Image.open(path) as image:
                px = image.getpixel((12, 12))
            scores = [((px * (label + 1) + 11 * label) % 230 + 12) / 255 for label in range(len(LABELS))]
            result.append(scores if self.probabilities else [2 - 4 * value for value in scores])
        return result


def infer(root, name, source, key, model="chexzero", progress=None, interrupted=False):
    path, images = source
    _, audit = load_prepared_cohort(path, images, expected_manifest_sha256=digest(path), labels=LABELS)
    config = yaml.safe_load((ROOT / "configs/chexzero-chexpert-valid-engineering.yaml").read_text())
    config["schema_version"] = "engineering-protocol-0.2.0"
    dataset = config["dataset"]
    dataset.pop("csv_sha256")
    dataset.update(format="prepared_manifest", split="synthetic", variant="synthetic-generated-jpeg",
                   source="Generated engineering fixture; no dataset access", lineage_state="PRETRAIN_DEVELOPMENT",
                   manifest_sha256=digest(path), selection_rule_sha256=SELECTION,
                   expected_image_inventory_sha256=audit["image_audit"]["inventory_sha256"],
                   expected_images=audit["n_images"], expected_selected_images=audit["n_images"],
                   expected_studies=audit["n_studies"], expected_patients=audit["n_patients"],
                   label_map_sha256=LABEL_MAP, label_map_reviewed=True)
    adapter = SyntheticAdapter(model, interrupted)
    config["model"].update(checkpoint_id=f"synthetic-{model}", checkpoint_sha256=adapter.checkpoint_sha256,
                           lineage_evidence_granularity="publication_family")
    if model == "medclip":
        config["model"].update(registry_id=model, source_commit="9c3396f20d5d54e4fae241b8cb06ca45848e98c9",
                               asset_config="synthetic.yml", asset_config_sha256="b"*64,
                               preprocessing={"contract_source": "asset_config"})
        config["evaluation"]["probability_method"] = adapter.score_semantics
    config["execution"].update(threads=1, deterministic_algorithms=True, allow_tf32=False)
    protocol = root / f"{name}.yaml"
    location = root / f"{name}-location.json"
    approved = write_protocol(protocol, config)
    dump(location, {"manifest_path": str(path), "image_root": str(images), "authorized_access": "user-reported"})
    output = root / name
    with patch("cxr_auditbench.inference._create_model", return_value=adapter):
        run_engineering(protocol, location, root / "synthetic-token", root, output, key,
                        approved_protocol_sha256=approved, progress_dir=progress)
    return adapter.calls


def analysis_contract(root, properties, anchors, *, probabilities=True):
    common = {
        "schema_version": "analysis-protocol-0.1.0", "status": "frozen",
        "purpose": "development_engineering", "independent_external_claim": False,
        "benchmark_version": "integrated-synthetic-1", "labels": LABELS, "probabilities": probabilities,
        "calibration": {"bins": 5},
        "bootstrap": {"iterations": 2000, "seed": 79, "confidence_level": .95,
                      "min_groups": 5, "min_class_groups": 2, "min_usable_fraction": .8},
        "support": {"min_samples": 6, "min_class_count": 2},
        "selective": {"confidence": "distance_from_decision_threshold", "min_samples": 6, "min_class_count": 2,
                      "decision_thresholds": dict.fromkeys(LABELS, .5 if probabilities else 0),
                      "max_risk": dict.fromkeys(LABELS, .3), "min_coverage": dict.fromkeys(LABELS, .5)},
        "paired": {"metric": "auroc", "epsilon": .001}, "decision_rules": {},
        "integration": {"registry_root": str(ROOT), "registry_sha256": registry_fingerprint(ROOT),
                        "manifest_sha256_by_role": anchors, **properties},
    }
    return common


def analyze(root, role, contract, output):
    protocol = root / f"analysis-{role}.yaml"
    digest_value = write_protocol(protocol, contract)
    args = ["evaluate", "run", "--execute", "--protocol", str(protocol),
            "--approved-protocol-sha256", digest_value, "--run", str(root / role), "--output", str(output)]
    assert cli(args) == 0


def exercise(root, destination):
    source = cohort(root, "generated-primary", 0)
    independent = cohort(root, "generated-independent", 48)
    key = root / "fixture-key"
    with key.open("xb") as stream:
        key.chmod(0o600)
        stream.write(sha256(b"synthetic-only-fixture-key-never-used-externally").digest())
    challenge = root / "challenge.yaml"
    write_protocol(challenge, dict(schema_version="challenge-protocol-0.1.0", status="frozen", labels=LABELS,
                    expected_studies=24, source_manifest_sha256=digest(source[0]), seed=73,
                    transform={"kind": "brightness", "factor": .7},
                    validation={"reviewed": True, "preserves_target": True, "rationale": "Generated labels fixed by construction."}))
    challenge_root = root / "challenge"
    challenge_report = generate_challenge(challenge, *source, challenge_root)
    progress = root / "progress"
    try:
        infer(root, "interrupted", source, key, progress=progress, interrupted=True)
    except EngineeringRunError:
        assert read(root / "interrupted/run-manifest.json")["status"] == "interrupted"
    else:
        raise AssertionError("Controlled interruption was not triggered")
    resumed_calls = infer(root, "resumed", source, key, progress=progress)
    full_calls = infer(root, "primary", source, key, progress=root / "uninterrupted-progress")
    assert (resumed_calls, full_calls) == (5, 6)
    for name in ("image-predictions.jsonl", "study-predictions.jsonl", "configuration.yaml"):
        assert digest(root / "primary" / name) == digest(root / "resumed" / name)
    infer(root, "independent", independent, key)
    infer(root, "brightness", (challenge_root / "transformed.jsonl", challenge_root), key)
    infer(root, "second-model", source, key, model="medclip")

    roles = {"primary": "primary", "reference": "primary", "external:simulated_shift": "independent",
             "paired:brightness": "brightness", "paired:synthetic_edit": "brightness"}
    repeats = ["primary", "repeat-1", "repeat-2", "repeat-3"]
    for role in repeats[1:]:
        infer(root, role, source, key)
    roles.update({f"repeat:{i}": role for i, role in enumerate(repeats)})
    anchors = {label: digest(root / role / "run-manifest.json") for label, role in roles.items()}
    rows = [json.loads(line) for line in (root / "primary/study-predictions.jsonl").read_text().splitlines()]
    subgroup = root / "subgroups.jsonl"
    subgroup.write_text("".join(json.dumps({"case_id": row["case_id"],
        "groups": {"partition": "small" if index == 0 else "remaining"}}) + "\n"
        for index, row in enumerate(rows)), encoding="utf-8")
    anchors["subgroup_metadata"] = digest(subgroup)
    quality = {row["case_id"]: {o["label_id"]: "positive" if o["reference_label"] else "negative"
                                for o in row["outputs"]} for row in rows}
    quality["synthetic-excluded"] = {label: "missing" if i % 2 else "uncertain" for i, label in enumerate(LABELS)}
    first = rows[0]["case_id"]
    supplement = root / "supplement.json"
    dump(supplement, {
        "label_quality": quality,
        "ood": {"partition": {row["case_id"]: "ood" if i >= 12 else "id" for i, row in enumerate(rows)},
                "label": "Edema", "score_direction": "higher_is_ood", "min_per_domain": 4},
        "spatial": {first: {"box_reference": [0, 0, 2, 2], "box_prediction": [1, 0, 3, 2],
                            "mask_reference": [[0, 0], [0, 1]], "mask_prediction": [[0, 1], [0, 2]],
                            "frame_shape": [3, 4], "spacing": [2, 1]}},
        "attribution": {first: {"reference": [[0, 0, -1]], "repeat": [[0, 0, -2]],
            "randomized": [[0, 1, 2]], "frame_shape": [3, 4], "roi": [[0, 0]],
            "provenance": dict(attribution_method="fixture", reference_run="map-a", repeat_run="map-b",
                               parameter_randomization_run="map-c")}},
        "interventions": {"synthetic_edit": {"target": "Edema", "direction": "add",
            "validity": {row["case_id"]: True for row in rows}, "min_pairs": 6}},
    })
    protocol = analysis_contract(root, {"supplement": {"path": str(supplement), "sha256": digest(supplement)},
        "external_design": {"simulated_shift": "independent_clusters"}, "replay_tolerance": 0}, anchors)
    protocol.update(reference_run="primary", external_runs={"simulated_shift": "independent"}, label_maps_reviewed=True,
        subgroup_metadata={"path": str(subgroup), "allowed_values": {"partition": ["small", "remaining"]}},
        paired_runs={"brightness": {"run_dir": "brightness", "kind": "acquisition_robustness", "validated": True, "preserves_target": True},
                     "synthetic_edit": {"run_dir": "brightness", "kind": "shortcuts", "validated": True, "preserves_target": True}},
        repeat_runs=repeats)
    destination.mkdir()
    analyze(root, "primary", protocol, destination / "model-a")
    second = analysis_contract(root, {}, {"primary": digest(root / "second-model/run-manifest.json")}, probabilities=False)
    analyze(root, "second-model", second, destination / "model-b")

    comparison = {
        "schema_version": "benchmark-comparison-protocol-0.1.0", "status": "frozen", "purpose": "development_engineering",
        "independent_external_claim": False,
        "models": {"a": {"registry_id": "chexzero", "checkpoint_sha256": SyntheticAdapter("chexzero").checkpoint_sha256},
                   "b": {"registry_id": "medclip", "checkpoint_sha256": SyntheticAdapter("medclip").checkpoint_sha256}},
        "dataset": {"registry_id": "chexpert", "variant": "synthetic-generated-jpeg", "split": "synthetic",
                    "source": "Generated engineering fixture; no dataset access", "label_map_sha256": LABEL_MAP,
                    "selection_rule_sha256": SELECTION},
        "labels": LABELS, "bootstrap": {"iterations": 2000, "seed": 79, "confidence_level": .95,
                    "min_groups": 5, "min_class_groups": 2, "min_usable_fraction": .8},
        "equivalence_margin": None, "equivalence_margin_justification": None,
    }
    pair_file = root / "pair.yml"
    pair_sha = write_protocol(pair_file, comparison)
    compare_benchmark_runs(root / "primary", root / "second-model", pair_file, destination / "paired-models",
                           approved_protocol_sha256=pair_sha)
    metrics = read(destination / "model-a/metrics.json")
    assert metrics["subgroup"]["Edema"]["status"] == "insufficient_evidence"
    assert metrics["task_specific"]["spatial"]["metrics"]["dice"]["estimate"] == .5
    assert metrics["reproducibility"]["n_repeats"] == 3 and metrics["reproducibility"]["replay_within_tolerance"]
    assert metrics["task_specific"]["reference_label_quality"]["excluded_cases"] == 1
    assert read(destination / "model-b/metrics.json")["baseline"]["Edema"]["brier"] is None
    assert metrics["external_generalization"]["Edema"]["cluster_intervals"]["simulated_shift"]["design"] == "independent_clusters"
    assert metrics["paired"]["brightness"]["Edema"]["paired_auroc_gap_interval"]["attempted_draws"] == 2000
    assert metrics["task_specific"]["otri"]["synthetic_edit"]["n_valid"] == 24
    assert metrics["macro_discrimination"]["attempted_draws"] == 2000
    assert metrics["selective_prediction"]["Edema"]["aurc_cluster_interval"]["attempted_draws"] == 2000

    # A locally consistent, recomputed ledger cannot impersonate an approved run.
    contaminated = deepcopy(read(root / "primary/run-manifest.json"))
    contaminated["runtime_seconds"] += 123
    substitute = root / "substitute"
    substitute.mkdir()
    dump(substitute / "run-manifest.json", contaminated)
    blocked_protocol = root / "bound.yml"
    blocked_sha = write_protocol(blocked_protocol, protocol)
    stream = io.StringIO()
    with redirect_stdout(stream):
        denied = cli(["evaluate", "run", "--execute", "--run", str(substitute), "--protocol",
                      str(blocked_protocol), "--approved-protocol-sha256", blocked_sha,
                      "--output", str(root / "substitution-output")])
    assert denied == 2 and "independently approved" in json.loads(stream.getvalue())["error"]
    assert not (root / "substitution-output").exists()
    primary_provenance = read(destination / "model-a/provenance.json")
    external_denied = primary_provenance["integrated_evidence"]["primary_eligibility"]["external_eligibility"]
    assert external_denied["eligible"] is False
    batch = sorted(progress.glob("*/*.json"))[0]
    batch.write_bytes(b"corrupted synthetic cache")
    try:
        infer(root, "bad-cache", source, key, progress=progress)
    except EngineeringRunError:
        assert read(root / "bad-cache/run-manifest.json")["status"] == "failed"
    else:
        raise AssertionError("The corrupted progress entry was accepted")


    # Coordinated byte changes can be internally consistent; the independent
    # manifest pin must stop substitution before the prediction reader is used.
    tampered = deepcopy(protocol)
    tampered["integration"]["manifest_sha256_by_role"]["primary"] = "0"*64
    blocked_protocol = root / "blocked.yml"
    blocked_sha = write_protocol(blocked_protocol, tampered)
    assert cli(["evaluate", "run", "--execute", "--run", str(root / "primary"), "--protocol",
                str(blocked_protocol), "--approved-protocol-sha256", blocked_sha, "--output", str(root / "blocked")]) == 2
    assert not (root / "blocked").exists()
    dump(destination / "INTEGRATED_BENCHMARK_RESULTS.json", {
        "scope": "synthetic only; adapter model identifiers indicate tested software contracts, not actual weights",
        "cohorts": {"shared_studies": 24, "patients": 12, "independent_studies": 24, "labels": 5},
        "recovery": {"interrupted": True, "full_model_calls": full_calls, "resumed_model_calls": resumed_calls,
                     "identical": ["image-predictions.jsonl", "study-predictions.jsonl", "configuration.yaml"],
                     "resume_manifest": read(root / "resumed/run-manifest.json")["recovery"],
                     "artifacts": {name: digest(root / "resumed" / name) for name in
                                   ("image-predictions.jsonl", "study-predictions.jsonl", "configuration.yaml")}},
        "controlled_acquisition": challenge_report["transform"], "false_anchor_rejected": True,
        "substitute_manifest_rejected": True, "corrupt_progress_rejected": True,
        "external_eligibility_withheld": external_denied,
        "model_a": {"metrics": "model-a/metrics.json", "card": "model-a/card/card.json"},
        "model_b": {"metrics": "model-b/metrics.json", "card": "model-b/card/card.json"},
        "paired_model_comparison": "paired-models/primary-comparison.json",
        "confirmatory_gate": "CLOSED",
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    options = parser.parse_args()
    with TemporaryDirectory(prefix="cxr-generated-") as tmp:
        exercise(Path(tmp), options.destination.resolve())
