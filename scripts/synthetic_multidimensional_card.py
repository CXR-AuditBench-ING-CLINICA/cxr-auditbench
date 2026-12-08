"""Generate a reviewed-format audit card from synthetic diagnostic fixtures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cxr_auditbench.evaluation.diagnostics import summarize_mask_pair, summarize_ood, summarize_uncertainty_error
from cxr_auditbench.reporting.audit_card import build_audit_card, write_audit_card


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    protocol = {
        "scope": "synthetic demonstration", "benchmark_version": "synthetic-multidimensional-0.1",
        "rules": {"ood": (.90, .75), "spatial": (.80, .40), "error": (.30, .20)},
        "direction": "higher_is_better", "use_confidence_bound": False,
    }
    ood = summarize_ood([.05, .20, .31], [.73, .88], score_direction="higher_is_ood", min_per_domain=2)
    spatial = summarize_mask_pair([(0, 0), (0, 1)], [(0, 1), (0, 2)], frame_shape=(3, 4), pixel_spacing=(2, 1))
    error = summarize_uncertainty_error([0, 1, 1, 0], [.7, .3, .9, .2], [.1, .2, .8, .9], decision_threshold=.5)
    evidence_data = {"ood": ood, "spatial": spatial, "synthetic_error_discrimination": error,
                     "uncertainty": "not estimated for small demonstration fixtures"}
    entries = []
    for dimension, metric, value, n, applicable, rule in (
        ("ood", "auroc_ood", ood["auroc_ood"], 5, True, "ood"),
        ("spatial", "dice", spatial["dice"], 1, True, "spatial"),
        ("uncertainty", "error_discrimination_demo", error["auroc"], 4, True, "error"),
        ("generalization", "external_gap", None, 0, True, None),
        ("explainability", "randomization", None, 0, False, None),
    ):
        decision = None
        if rule:
            pass_value, warn_value = protocol["rules"][rule]
            decision = dict(direction=protocol["direction"], use_confidence_bound=False,
                            **{"pass": pass_value, "warn": warn_value})
        entries.append(dict(dimension=dimension, metric=metric, label="synthetic", estimate=value,
                            lower_95_ci=None, upper_95_ci=None, n=n, applicable=applicable,
                            artifacts=["synthetic-evidence.json", "synthetic-protocol.json"], rule=decision,
                            rationale="Synthetic illustrative thresholds and task applicability only."))
    with TemporaryDirectory() as root:
        files = {}
        for name, value in (("synthetic-evidence.json", evidence_data), ("synthetic-protocol.json", protocol)):
            path = Path(root) / name
            path.write_text(json.dumps(value, indent=2), encoding="utf-8")
            files[name] = path
        frozen_hash = sha256(files["synthetic-protocol.json"].read_bytes()).hexdigest()
        card = build_audit_card({
            "model_id": "synthetic-fixture", "dataset_id": "generated-fixture",
            "benchmark_version": protocol["benchmark_version"], "protocol_sha256": frozen_hash,
            "claim_scope": protocol["scope"],
        }, entries)
        write_audit_card(card, args.output, artifact_sources=files)


if __name__ == "__main__":
    main()
