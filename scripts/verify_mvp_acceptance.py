"""Evaluate the Appendix C contract against local release evidence."""

import argparse
import hashlib
import json
from pathlib import Path

from cxr_auditbench.evaluation.acceptance import evaluate_acceptance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", required=True, type=Path)
    parser.add_argument("--contract", required=True, type=Path)
    parser.add_argument("--approved-contract-sha256", required=True)
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    try:
        snapshot = args.contract.read_bytes()
        if hashlib.sha256(snapshot).hexdigest() != args.approved_contract_sha256:
            raise ValueError("The contract differs from its independently supplied digest.")
        result = evaluate_acceptance(
            args.evidence_root, json.loads(snapshot), json.loads(args.evidence.read_bytes()),
        )
    except (OSError, ValueError, OverflowError) as exc:
        parser.exit(2, f"Acceptance validation failed: {exc}\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
