"""Command-line entry point for registries and local dataset inspection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from . import __version__
from .registry import external_eligibility, load_registry
from .adapters.chexpert import CheXpertError, inspect_chexpert


def _inspect(args: argparse.Namespace) -> int:
    try:
        result = inspect_chexpert(
            args.csv_path, args.image_root, args.split,
            path_prefix=args.path_prefix, check_images=args.check_images,
            decode_images=args.decode_images,
            expected_studies=args.expected_studies,
            expected_csv_sha256=args.expected_csv_sha256,
        )
    except CheXpertError as error:
        if args.format == "json":
            print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        else:
            print(f"Invalid cohort: {error}")
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"CheXpert {result['split']}: image selections={result['n_images']}, studies={result['n_studies']}, patients={result['n_patients']}")
        print(f"CSV SHA-256: {result['label_csv_sha256']}")
        print(f"Image file presence checked: {result['images_checked']}; decoding checked: {result['image_decode_checked']}")
        print("Label states preserved; label counts use studies as the denominator.")
        print(result["claim_scope"])
    return 0


def _run_engineering(args: argparse.Namespace) -> int:
    from .inference import EngineeringRunError, run_engineering
    try:
        result = run_engineering(
            args.config, args.location, args.checkpoint,
            args.source_dir, args.output, args.key_file,
        )
    except EngineeringRunError as error:
        if args.format == "json":
            print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        else:
            print(f"Engineering run blocked: {error}")
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print("Development engineering run completed.")
        print(f"Artifacts: {args.output}")
        print("This run uses development data; no independent external-validity claim.")
    return 0


def _compare_runs(args: argparse.Namespace) -> int:
    from .evaluation.reproducibility import ReproducibilityError, compare_engineering_runs
    try:
        result = compare_engineering_runs(args.runs)
    except ReproducibilityError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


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
    data = commands.add_parser("data", help="Inspect authorized local datasets.")
    data_actions = data.add_subparsers(dest="action", required=True)
    inspect = data_actions.add_parser("inspect-chexpert", help="Inspect original CSV schemas, study labels and optional image presence.")
    inspect.add_argument("--csv", dest="csv_path", type=Path, required=True)
    inspect.add_argument("--image-root", type=Path, required=True)
    inspect.add_argument("--split", choices=("train", "valid", "test"), required=True)
    inspect.add_argument("--path-prefix", help="Exact leading CSV directory to remove; no automatic guessing.")
    inspect.add_argument("--check-images", action="store_true", help="Check selected JPEG file presence without decoding.")
    inspect.add_argument("--decode-images", action="store_true", help="Verify JPEGs, decode unchanged pixels and fingerprint the cohort; implies --check-images.")
    inspect.add_argument("--expected-studies", type=int)
    inspect.add_argument("--expected-csv-sha256")
    inspect.add_argument("--format", choices=("text", "json"), default="text")
    run = commands.add_parser("run", help="Execute an explicitly scoped engineering protocol.")
    run_actions = run.add_subparsers(dest="action", required=True)
    engineering = run_actions.add_parser("engineering", help="Run pinned CheXzero on local CheXpert validation.")
    engineering.add_argument("--config", type=Path, required=True)
    engineering.add_argument("--location", type=Path, default=Path("data/local-chexpert.json"))
    engineering.add_argument("--checkpoint", type=Path, required=True)
    engineering.add_argument("--source-dir", type=Path, default=Path("checkpoints/chexzero-source/pinned"))
    engineering.add_argument("--output", type=Path, required=True)
    engineering.add_argument("--key-file", type=Path, default=Path("data/pseudonym.key"))
    engineering.add_argument("--format", choices=("text", "json"), default="text")
    compare = run_actions.add_parser("compare", help="Compare repeatability of completed engineering evidence.")
    compare.add_argument("--runs", type=Path, nargs="+", required=True)
    args = parser.parse_args(argv)
    if args.command == "data":
        return _inspect(args)
    if args.command == "run":
        return _compare_runs(args) if args.action == "compare" else _run_engineering(args)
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
