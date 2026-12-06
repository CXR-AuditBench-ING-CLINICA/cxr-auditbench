"""Run fixed synthetic fault and clean controls against a specified source revision."""

import argparse
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter
import unittest


CASES = {
    "clean_frozen_bundle": "benchmark_integrity.BenchmarkIntegrityTests.test_clean_control",
    "clean_permuted_keyed_bundle": "benchmark_integrity.BenchmarkIntegrityTests.test_clean_control_and_reordered_rows",
    "prediction_misalignment": "benchmark_integrity.BenchmarkIntegrityTests.test_rehashed_study_scores_disagreeing_with_images_are_blocked",
    "wrong_checkpoint": "benchmark_integrity.BenchmarkIntegrityTests.test_wrong_checkpoint",
    "unsupported_output": "model_integration.XRVIntegrationTests.test_unsupported_model_output_stops_before_tensor_load",
    "corrupted_image": "cohort_manifest.PreparedCohortTests.test_wrong_image_hash_and_missing_corrupt_images_are_rejected",
    "unknown_lineage": "registry.RegistryTests.test_non_external_lineage_states_block_even_ready_records",
    "development_overlap": "registry.RegistryTests.test_known_development_overlap_overrides_external_csv_claim",
    "altered_protocol": "benchmark_integrity.BenchmarkIntegrityTests.test_altered_protocol_precedes_missing_evidence",
    "invalid_label_map_digest": "torchxrayvision_adapter.TorchXRayVisionAdapterTests.test_mapping_digest_and_native_collisions",
    "missing_evidence": "benchmark_integrity.BenchmarkIntegrityTests.test_missing_prediction_evidence",
    "probability_semantics": "benchmark_integrity.BenchmarkIntegrityTests.test_ranking_score_cannot_be_spoofed_as_probability",
    "insufficient_subgroup_support": "evaluation_comparisons.SubgroupTests.test_small_group_is_not_silently_removed_from_complete_range",
    "unauthorized_output_path": "benchmark_integrity.BenchmarkIntegrityTests.test_symlink_output_does_not_escape",
}


def auc(y, scores):
    positives = [s for label, s in zip(y, scores) if label]
    negatives = [s for label, s in zip(y, scores) if not label]
    return sum((a > b) + 0.5 * (a == b) for a in positives for b in negatives) / (len(positives) * len(negatives))


def run_case(name, test, repeats):
    durations, statuses, diagnostics = [], [], []
    clean = name.startswith("clean_")
    for _ in range(repeats):
        start = perf_counter()
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromName("tests.test_" + test).run(result)
        durations.append(perf_counter() - start)
        if result.errors or result.skipped:
            statuses.append("INCONCLUSIVE")
        elif result.wasSuccessful():
            statuses.append("CLEAN_ACCEPTED" if clean else "EXPECTED_CONTROL")
        elif clean:
            statuses.append("CLEAN_REJECTED")
        elif all("not raised" in detail for _, detail in result.failures):
            statuses.append("FAULT_ACCEPTED")
        else:
            statuses.append("INCONCLUSIVE")
        for _, item in result.errors + result.failures:
            last = item.strip().splitlines()[-1]
            if last not in diagnostics:
                diagnostics.append(last)
    return {"case": name, "status": statuses[0] if len(set(statuses)) == 1 else "INCONSISTENT",
            "diagnostics": diagnostics, "median_wall_seconds": statistics.median(durations), "repeats": repeats}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    harness = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(args.source_root.resolve() / "src"), str(harness)]
    rows = [run_case(name, test, args.repeats) for name, test in CASES.items()]
    y, a, b = [0, 1] * 4, [0.1, 0.8, 0.2, 0.9, 0.4, 0.7, 0.3, 0.95], [i / 10 for i in range(1, 9)]
    bound = dict(zip(range(8), b))
    keyed = dict(zip(reversed(range(8)), reversed(b)))
    print(json.dumps({
        "scope": "synthetic controls; timing includes fixture creation; errors are inconclusive",
        "results": rows,
        "counts": {status: sum(row["status"] == status for row in rows)
                   for status in sorted({row["status"] for row in rows})},
        "alignment_oracle": {"clean_delta": auc(y, a) - auc(y, [bound[i] for i in range(8)]),
                             "wrong_positional_delta": auc(y, a) - auc(y, b[::-1]),
                             "keyed_permutation_delta": auc(y, a) - auc(y, [keyed[i] for i in range(8)])},
    }, indent=2))
    return 0 if all(row["status"] in ("CLEAN_ACCEPTED", "EXPECTED_CONTROL") for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
