"""Command-line entry point for the Phase I registry gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from . import __version__
from .registry import external_eligibility, load_registry


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cxr-auditbench")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    registry = commands.add_parser("registry", help="Inspect registries without loading clinical data.")
    actions = registry.add_subparsers(dest="action", required=True)
    validate = actions.add_parser("validate", help="Validate structure and cross references.")
    eligibility = actions.add_parser("eligibility", help="Assess independent external classification eligibility.")
    for command in (validate, eligibility):
        command.add_argument("--root", type=Path, default=Path.cwd(), help="Project root; defaults to the current directory.")
        command.add_argument("--format", choices=("text", "json"), default="text")
    selection = eligibility.add_mutually_exclusive_group(required=True)
    selection.add_argument("--all", action="store_true", help="Assess every registered pair.")
    selection.add_argument("--model")
    eligibility.add_argument("--dataset")
    args = parser.parse_args(argv)
    if args.action == "eligibility" and (
        (args.model and not args.dataset) or (args.all and args.dataset)
    ):
        parser.error("Use either --all or both --model and --dataset.")
    bundle = load_registry(args.root)
    if args.action == "validate":
        result = bundle.validation_report()
        exit_code = 0 if bundle.valid else 2
    else:
        pairs = (
            [(m, d) for m in bundle.models for d in bundle.datasets]
            if args.all else [(args.model, args.dataset)]
        )
        reports = [external_eligibility(bundle, m, d) for m, d in pairs]
        ready = sum(report["eligible"] for report in reports)
        result = {
            "structurally_valid": bundle.valid,
            "eligible_pairs": ready,
            "total_pairs": len(reports),
            "assessments": reports,
            "structural_issues": bundle.validation_report()["issues"],
        }
        exit_code = 2 if not bundle.valid else (0 if reports and ready == len(reports) else 3)
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif args.action == "validate":
        print(f"Structurally valid: {bundle.valid}; models={len(bundle.models)}, datasets={len(bundle.datasets)}, pairs={len(bundle.lineage)}")
        for issue in bundle.issues:
            print(f"  {issue.code}: {issue.path}: {issue.message}")
        print(result["scope"])
    else:
        print(f"External eligible: {result['eligible_pairs']}/{result['total_pairs']}")
        for report in result["assessments"]:
            print(f"{report['model_id']}/{report['dataset_id']}: {'ELIGIBLE' if report['eligible'] else 'BLOCKED'}")
            for blocker in report["blockers"]:
                print(f"  {blocker['code']}: {blocker['message']}")
    return exit_code
