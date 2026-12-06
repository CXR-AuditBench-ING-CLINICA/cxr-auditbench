"""Compare positional and audited readers on generated in-memory fixtures only."""
from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
from random import Random
from statistics import median
from time import perf_counter_ns

from cxr_auditbench.evaluation.classification import summarize_binary


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def oracle_auc(labels, scores):
    wins = [(left > right) + .5*(left == right)
            for label, left in zip(labels, scores) if label
            for other, right in zip(labels, scores) if not other]
    return sum(wins) / len(wins)


def package(seed):
    rng = Random(seed)
    reference = [{"id": f"synthetic-{i}", "label": i % 2} for i in range(24)]
    scores = [{"id": row["id"], "value": rng.random() * .6 + .4 * row["label"]} for row in reference]
    return {"references": reference, "scores": scores, "checkpoint": "a"*64,
            "semantics": "binary_reference_probability", "complete": True, "digest": digest(scores)}


def control(bundle):
    labels = [row["label"] for row in bundle["references"]]
    scores = [row["value"] for row in bundle["scores"]]
    return oracle_auc(labels, scores)


def audited(bundle, *, external_score_binding=None):
    if not bundle["complete"]:
        raise ValueError("interrupted")
    if bundle["checkpoint"] != "a"*64 or bundle["semantics"] != "binary_reference_probability":
        raise ValueError("provenance_or_semantics")
    if digest(bundle["scores"]) != bundle["digest"]:
        raise ValueError("cache_digest")
    references = {row["id"]: row["label"] for row in bundle["references"]}
    scores = {row["id"]: row["value"] for row in bundle["scores"]}
    if len(scores) != len(bundle["scores"]) or len(references) != len(bundle["references"]) or references.keys() != scores.keys():
        raise ValueError("observation_keys")
    if any(type(value) is not int or value not in (0, 1) for value in references.values()):
        raise ValueError("unsupported_reference")
    if any(not isfinite(value) or not 0 <= value <= 1 for value in scores.values()):
        raise ValueError("score_semantics")
    if external_score_binding is not None and digest(scores) != external_score_binding:
        raise ValueError("independent_score_binding")
    return summarize_binary(tuple(references.values()), [scores[key] for key in references],
                            probabilities=True)["auroc"]


def mutate(bundle, fault):
    if fault in ("valid_permutation", "combined"):
        bundle["scores"].reverse()
        bundle["digest"] = digest(bundle["scores"])
    if fault in ("wrong_checkpoint", "combined"):
        bundle["checkpoint"] = "b"*64
    if fault == "cache_corruption":
        bundle["scores"][0]["value"] = .99
    if fault == "interrupted":
        bundle["complete"] = False
    if fault == "wrong_reference_semantics":
        bundle["semantics"] = "uncertain_as_negative"
    if fault == "unsupported_reference_value":
        bundle["references"][0]["label"] = 2
    if fault == "duplicate_case":
        bundle["scores"][0]["id"] = bundle["scores"][1]["id"]
        bundle["digest"] = digest(bundle["scores"])
    if fault == "consistent_identity_swap":
        values = [row["value"] for row in bundle["scores"]][::-1]
        for row, value in zip(bundle["scores"], values):
            row["value"] = value
        bundle["digest"] = digest(bundle["scores"])
    return bundle


def main():
    cases = ("clean", "valid_permutation", "wrong_checkpoint", "cache_corruption", "interrupted",
             "wrong_reference_semantics", "unsupported_reference_value", "duplicate_case",
             "consistent_identity_swap", "combined")
    results = []
    for seed in range(202612060, 202612080):
        clean = package(seed)
        true_auc = control(clean)
        anchor = digest({row["id"]: row["value"] for row in clean["scores"]})
        for case in cases:
            bundle = mutate(deepcopy(clean), case)
            paths = {"positional": control, "audited_internal": audited,
                     "audited_independent_anchor": lambda candidate: audited(candidate, external_score_binding=anchor)}
            for name, compare in paths.items():
                started = perf_counter_ns()
                try:
                    estimate = compare(bundle)
                    status = "accepted"
                except ValueError as exc:
                    estimate, status = None, str(exc)
                elapsed = perf_counter_ns()-started
                results.append(dict(seed=seed, case=case, reader=name, status=status,
                                    absolute_distortion=abs(estimate-true_auc) if estimate is not None else None,
                                    elapsed_ns=elapsed))
    summaries = {}
    for reader in ("positional", "audited_internal", "audited_independent_anchor"):
        observed = [row for row in results if row["reader"] == reader]
        clean = [row for row in observed if row["case"] in ("clean", "valid_permutation")]
        faults = [row for row in observed if row not in clean]
        summaries[reader] = {
            "clean": len(clean), "false_blocks": sum(row["status"] != "accepted" for row in clean),
            "faults": len(faults), "invalid_acceptances": sum(row["status"] == "accepted" for row in faults),
            "max_accepted_distortion": max(row["absolute_distortion"] for row in observed if row["status"] == "accepted"),
            "median_clean_ns": median(row["elapsed_ns"] for row in clean),
            "inconclusive": 0, "records_present": len(observed),
        }
    print(json.dumps({"scope": "isolated synthetic comparator harness; no production execution path",
                      "summaries": summaries, "observations": results}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
