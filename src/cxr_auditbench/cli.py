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
    if not args.execute:
        print(json.dumps({
            "ok": False, "error": "Execution is disabled by default. Prepare the job, then launch it explicitly on the intended compute host using --execute."
        }))
        return 2
    from .inference import EngineeringRunError, run_engineering
    try:
        result = run_engineering(
            args.config, args.location, args.checkpoint,
            args.source_dir, args.output, args.key_file,
            approved_protocol_sha256=args.approved_protocol_sha256,
            progress_dir=args.progress_dir,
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


def _paired_image_research(args: argparse.Namespace) -> int:
    from .evaluation.image_research import digest, run_paired_image_analysis
    try:
        secondary = {}
        for name, location, expected in args.secondary:
            path = Path(location)
            if not name.endswith(".json") or Path(name).name != name or name in secondary or digest(path) != expected:
                raise ValueError("Secondary evidence name or digest differs.")
            secondary[name] = path
        result = run_paired_image_analysis(
            args.first, args.second, args.selection_protocol, args.selection_sha256,
            args.analysis_protocol, args.analysis_sha256, args.output,
            args.demographics, args.demographics_sha256, secondary,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"ok":False,"error":str(error)},ensure_ascii=False))
        return 2
    print(json.dumps(result,indent=2))
    return 0


def _prepare_hpc(args: argparse.Namespace) -> int:
    from .hpc import HPCPreparationError, prepare_hpc_bundle
    try:
        result = prepare_hpc_bundle(args.profile, args.output)
    except HPCPreparationError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _protocol(args: argparse.Namespace) -> int:
    from .protocols import ProtocolPreparationError, freeze_protocol, validate_protocol
    try:
        result = (freeze_protocol(args.template, args.output) if args.action == "freeze"
                  else validate_protocol(args.config))
    except ProtocolPreparationError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


def _evaluation(args: argparse.Namespace) -> int:
    if args.action == "run" and not args.execute:
        print(json.dumps({"ok": False, "error": "Prediction analysis requires explicit --execute on the intended compute host."}))
        return 2
    from .evaluation.pipeline import AnalysisError, analyze_run, prepare_analysis
    try:
        result = (prepare_analysis(args.protocol, args.output) if args.action == "prepare"
                  else analyze_run(args.run_dir, args.protocol, args.output, approved_protocol_sha256=args.approved_protocol_sha256))
    except AnalysisError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


def _benchmark_comparison(args: argparse.Namespace) -> int:
    if not args.execute:
        print(json.dumps({"ok": False, "error": "Paired analysis requires explicit --execute after the frozen protocol digest is approved."}))
        return 2
    from .evaluation.benchmark import BenchmarkComparisonError, compare_benchmark_runs
    try:
        result = compare_benchmark_runs(
            args.model_a_run, args.model_b_run, args.protocol, args.output,
            approved_protocol_sha256=args.approved_protocol_sha256,
        )
    except BenchmarkComparisonError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _benchmark_validate(args: argparse.Namespace) -> int:
    from .evaluation.benchmark import BenchmarkComparisonError, validate_benchmark_protocol
    try:
        result = validate_benchmark_protocol(args.protocol)
    except BenchmarkComparisonError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _challenge(args: argparse.Namespace) -> int:
    if not args.execute:
        print(json.dumps({"ok": False, "error": "Image transformations require explicit --execute on the intended compute host."}))
        return 2
    from .challenges import ChallengeError, generate_challenge
    try:
        result = generate_challenge(args.protocol, args.manifest, args.image_root, args.output)
    except ChallengeError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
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
    engineering = run_actions.add_parser("engineering", help="Run a frozen model/cohort contract on the compute host.")
    engineering.add_argument("--config", type=Path, required=True)
    engineering.add_argument("--location", type=Path, default=Path("data/local-chexpert.json"))
    engineering.add_argument("--checkpoint", type=Path, required=True)
    engineering.add_argument("--source-dir", type=Path, default=Path("checkpoints/chexzero-source/pinned"))
    engineering.add_argument("--output", type=Path, required=True)
    engineering.add_argument("--key-file", type=Path, default=Path("data/pseudonym.key"))
    engineering.add_argument(
        "--approved-protocol-sha256", required=True,
        help="Exact protocol.yaml SHA-256 returned by protocol validate; checked before reading location or weights.",
    )
    engineering.add_argument("--format", choices=("text", "json"), default="text")
    engineering.add_argument("--execute", action="store_true", help="Explicitly execute on the intended compute host; omitted by preparation commands.")
    engineering.add_argument("--progress-dir", type=Path)
    compare = run_actions.add_parser("compare", help="Compare repeatability of completed engineering evidence.")
    compare.add_argument("--runs", type=Path, nargs="+", required=True)
    research = commands.add_parser("research", help="Analyze verified NIH image-level research results.")
    research_actions = research.add_subparsers(dest="action", required=True)
    paired_images = research_actions.add_parser("pair-images", help="Estimate paired patient-clustered image endpoints.")
    for argument in ("first", "second", "selection-protocol", "analysis-protocol", "output"):
        paired_images.add_argument("--"+argument,type=Path,required=True)
    for argument in ("selection-sha256", "analysis-sha256"):
        paired_images.add_argument("--"+argument,required=True)
    paired_images.add_argument("--demographics",type=Path)
    paired_images.add_argument("--demographics-sha256")
    paired_images.add_argument("--secondary",action="append",nargs=3,metavar=("NAME","PATH","SHA256"),default=[])
    hpc = commands.add_parser("hpc", help="Prepare remote job files without connecting or executing.")
    hpc_actions = hpc.add_subparsers(dest="action", required=True)
    prepare = hpc_actions.add_parser("prepare", help="Render a manual Bash, Slurm or PBS job bundle.")
    prepare.add_argument("--profile", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    protocol = commands.add_parser("protocol", help="Validate or freeze declarations without reading data or loading models.")
    protocol_actions = protocol.add_subparsers(dest="action", required=True)
    freeze = protocol_actions.add_parser("freeze")
    freeze.add_argument("--template", type=Path, required=True)
    freeze.add_argument("--output", type=Path, required=True)
    validate_protocol = protocol_actions.add_parser("validate")
    validate_protocol.add_argument("--config", type=Path, required=True)
    evaluate = commands.add_parser("evaluate", help="Prepare analysis metadata or explicitly analyze completed prediction runs.")
    evaluate_actions = evaluate.add_subparsers(dest="action", required=True)
    for action in ("prepare", "run"):
        evaluation = evaluate_actions.add_parser(action)
        evaluation.add_argument("--protocol", type=Path, required=True)
        evaluation.add_argument("--output", type=Path, required=True)
        if action == "run":
            evaluation.add_argument("--run", dest="run_dir", type=Path, required=True)
            evaluation.add_argument("--execute", action="store_true")
            evaluation.add_argument("--approved-protocol-sha256")
    benchmark = commands.add_parser("benchmark", help="Run a keyed paired comparison over saved model predictions.")
    benchmark_actions = benchmark.add_subparsers(dest="action", required=True)
    benchmark_validate = benchmark_actions.add_parser("validate", help="Validate only a frozen comparison protocol and print its exact digest.")
    benchmark_validate.add_argument("--protocol", type=Path, required=True)
    benchmark_compare = benchmark_actions.add_parser("compare", help="Compute paired macro-AUROC and patient-bootstrap uncertainty.")
    benchmark_compare.add_argument("--model-a-run", type=Path, required=True)
    benchmark_compare.add_argument("--model-b-run", type=Path, required=True)
    benchmark_compare.add_argument("--protocol", type=Path, required=True)
    benchmark_compare.add_argument("--approved-protocol-sha256", required=True)
    benchmark_compare.add_argument("--output", type=Path, required=True)
    benchmark_compare.add_argument("--execute", action="store_true")
    challenge = commands.add_parser("challenge", help="Prepare paired image interventions only during explicit remote execution.")
    challenge_actions = challenge.add_subparsers(dest="action", required=True)
    generate = challenge_actions.add_parser("generate")
    generate.add_argument("--protocol", type=Path, required=True)
    generate.add_argument("--manifest", type=Path, required=True)
    generate.add_argument("--image-root", type=Path, required=True)
    generate.add_argument("--output", type=Path, required=True)
    generate.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "protocol":
        return _protocol(args)
    if args.command == "evaluate":
        return _evaluation(args)
    if args.command == "benchmark":
        return _benchmark_validate(args) if args.action == "validate" else _benchmark_comparison(args)
    if args.command == "challenge":
        return _challenge(args)
    if args.command == "research":
        if (args.demographics is None) != (args.demographics_sha256 is None):
            parser.error("Provide demographic evidence and its SHA-256 together.")
        return _paired_image_research(args)
    if args.command == "hpc":
        return _prepare_hpc(args)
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
