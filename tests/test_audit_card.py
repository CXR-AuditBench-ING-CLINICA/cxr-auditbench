"""Audit-card checks use invented aggregates and temporary local directories only."""

from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest

from cxr_auditbench.reporting import (
    AuditCardError, build_audit_card, render_html, render_markdown, write_audit_card,
)


def metadata(**changes):
    return dict({
        "model_id": "synthetic-model", "dataset_id": "synthetic-dataset",
        "benchmark_version": "test-0.1", "protocol_sha256": "a" * 64,
        "claim_scope": "Synthetic software verification of aggregate reporting",
    }, **changes)


def evidence(**changes):
    return dict({
        "dimension": "classification", "metric": "invented_metric", "label": "all",
        "estimate": 0.9, "lower_95_ci": 0.85, "upper_95_ci": 0.95,
        "n": 40, "artifacts": ["metrics.json"],
        "rule": {"direction": "higher_is_better", "pass": 0.8, "warn": 0.6, "use_confidence_bound": False},
        "applicable": True, "rationale": "Invented example; thresholds have no clinical interpretation.",
    }, **changes)


def record(card):
    return card["dimensions"][0]["evidence"][0]


class ElementInventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class AuditCardTests(unittest.TestCase):
    def test_higher_thresholds_are_inclusive(self):
        for value, status in ((0.8, "PASS"), (0.799, "WARN"), (0.6, "WARN"), (0.599, "FAIL")):
            with self.subTest(value=value):
                result = record(build_audit_card(metadata(), [evidence(estimate=value)]))
                self.assertEqual(result["status"], status)
                self.assertEqual(result["decision_value"], value)

    def test_lower_thresholds_are_inclusive(self):
        rule = {"direction": "lower_is_better", "pass": 0.1, "warn": 0.2, "use_confidence_bound": False}
        for value, status in ((0.1, "PASS"), (0.101, "WARN"), (0.2, "WARN"), (0.201, "FAIL")):
            with self.subTest(value=value):
                self.assertEqual(record(build_audit_card(metadata(), [evidence(estimate=value, rule=rule)]))["status"], status)

    def test_bound_rule_uses_conservative_endpoint_for_each_direction(self):
        higher = evidence()
        higher["rule"]["use_confidence_bound"] = True
        higher.update(estimate=0.95, lower_95_ci=0.7, upper_95_ci=0.99)
        result = record(build_audit_card(metadata(), [higher]))
        self.assertEqual((result["status"], result["decision_value"]), ("WARN", 0.7))
        lower = evidence(estimate=0.01, lower_95_ci=0.001, upper_95_ci=0.3,
                         rule={"direction": "lower_is_better", "pass": 0.1, "warn": 0.2, "use_confidence_bound": True})
        result = record(build_audit_card(metadata(), [lower]))
        self.assertEqual((result["status"], result["decision_value"]), ("FAIL", 0.3))

    def test_percentile_interval_can_exclude_observed_estimate(self):
        item = evidence(estimate=0.7, lower_95_ci=0.81, upper_95_ci=0.95)
        item["rule"]["use_confidence_bound"] = True
        result = record(build_audit_card(metadata(), [item]))
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["decision_value"], 0.81)

    def test_missing_support_estimate_rule_or_artifact_is_insufficient(self):
        for changes in ({"n": 0}, {"estimate": None}, {"rule": None}, {"artifacts": []}):
            with self.subTest(changes=changes):
                result = record(build_audit_card(metadata(), [evidence(**changes)]))
                self.assertEqual(result["status"], "INSUFFICIENT_EVIDENCE")
                self.assertIsNone(result["decision_value"])
                self.assertTrue(result["decision_rationale"])

    def test_required_missing_ci_is_insufficient_but_optional_ci_is_not(self):
        item = evidence(lower_95_ci=None, upper_95_ci=None)
        self.assertEqual(record(build_audit_card(metadata(), [item]))["status"], "PASS")
        item["rule"]["use_confidence_bound"] = True
        result = record(build_audit_card(metadata(), [item]))
        self.assertEqual(result["status"], "INSUFFICIENT_EVIDENCE")
        self.assertIn("confidence bound", result["decision_rationale"])

    def test_not_applicable_requires_explicit_boolean_and_retains_rationale(self):
        item = evidence(applicable=False, n=0, estimate=None, rule=None, artifacts=[])
        card = build_audit_card(metadata(), [item])
        self.assertEqual(card["dimensions"][0]["status"], "NOT_APPLICABLE")
        self.assertEqual(record(card)["status"], "NOT_APPLICABLE")
        self.assertEqual(record(card)["rationale"], item["rationale"])

    def test_dimension_uses_worst_state_without_compensating_failures(self):
        passing = evidence(label="passing")
        warning = evidence(label="warning", estimate=0.7)
        failing = evidence(label="failing", estimate=0.3)
        missing = evidence(label="missing", estimate=None)
        excluded = evidence(label="excluded", applicable=False)
        for items, expected in (([passing, excluded], "PASS"), ([passing, missing], "INSUFFICIENT_EVIDENCE"),
                                ([passing, warning, missing], "WARN"), ([passing, warning, failing, missing], "FAIL")):
            with self.subTest(expected=expected):
                self.assertEqual(build_audit_card(metadata(), items)["dimensions"][0]["status"], expected)
        card = build_audit_card(metadata(), [passing, failing, evidence(dimension="calibration")])
        self.assertIsNone(card["composite_safety_score"])
        self.assertNotIn("overall_status", card)
        self.assertNotIn("ranking", card)

    def test_multiple_nonapplicable_records_aggregate_as_nonapplicable(self):
        card = build_audit_card(metadata(), [evidence(label="one", applicable=False), evidence(label="two", applicable=False)])
        self.assertEqual(card["dimensions"][0]["status"], "NOT_APPLICABLE")

    def test_rule_order_unknown_fields_and_policy_types_are_rejected(self):
        invalid = [
            {"direction": "higher_is_better", "pass": 0.6, "warn": 0.8, "use_confidence_bound": False},
            {"direction": "lower_is_better", "pass": 0.8, "warn": 0.6, "use_confidence_bound": False},
            {"direction": "other", "pass": 0.8, "warn": 0.6, "use_confidence_bound": False},
            {"direction": "higher_is_better", "pass": 0.8, "warn": 0.6, "use_confidence_bound": 1},
            {"direction": "higher_is_better", "pass": 0.8, "warn": 0.6},
        ]
        for rule in invalid:
            with self.subTest(rule=rule), self.assertRaises(AuditCardError):
                build_audit_card(metadata(), [evidence(rule=rule)])

    def test_equal_pass_and_warn_thresholds_are_valid(self):
        item = evidence()
        item["rule"]["warn"] = item["rule"]["pass"]
        self.assertEqual(record(build_audit_card(metadata(), [item]))["status"], "PASS")

    def test_numeric_fields_require_finite_numbers_and_integral_support(self):
        for key in ("estimate", "lower_95_ci", "upper_95_ci"):
            for invalid in (float("nan"), float("inf"), float("-inf"), True, "0.5"):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(AuditCardError):
                    build_audit_card(metadata(), [evidence(**{key: invalid})])
        for invalid in (-1, 1.0, True, "2", None):
            with self.subTest(n=invalid), self.assertRaises(AuditCardError):
                build_audit_card(metadata(), [evidence(n=invalid)])
        item = evidence()
        item["rule"]["pass"] = float("nan")
        with self.assertRaises(AuditCardError):
            build_audit_card(metadata(), [item])

    def test_intervals_require_two_ordered_limits(self):
        for lower, upper in ((None, 0.9), (0.1, None), (0.9, 0.1)):
            with self.subTest(lower=lower, upper=upper), self.assertRaises(AuditCardError):
                build_audit_card(metadata(), [evidence(lower_95_ci=lower, upper_95_ci=upper)])

    def test_input_contract_rejects_extra_fields_empty_data_and_duplicate_keys(self):
        for items in ([], [evidence(), evidence()], [dict(evidence(), status="PASS")]):
            with self.subTest(items=items), self.assertRaises(AuditCardError):
                build_audit_card(metadata(), items)
        for bad in (metadata(protocol_sha256="short"), dict(metadata(), patient_id="forbidden"), metadata(claim_scope="")):
            with self.subTest(metadata=bad), self.assertRaises(AuditCardError):
                build_audit_card(bad, [evidence()])
        for changes in ({"label": ""}, {"rationale": ""}, {"dimension": "x\ny"}, {"applicable": 1}):
            with self.subTest(changes=changes), self.assertRaises(AuditCardError):
                build_audit_card(metadata(), [evidence(**changes)])

    def test_normalization_is_deterministic_and_does_not_mutate_inputs(self):
        meta = metadata(protocol_sha256="AB" * 32)
        items = [evidence(dimension="z"), evidence(dimension="a", label="z"), evidence(dimension="a", label="a")]
        original_meta, original_items = deepcopy(meta), deepcopy(items)
        first = build_audit_card(meta, items)
        second = build_audit_card(meta, list(reversed(items)))
        self.assertEqual(first, second)
        self.assertEqual((meta, items), (original_meta, original_items))
        self.assertEqual(first["metadata"]["protocol_sha256"], "ab" * 32)
        self.assertEqual([x["dimension"] for x in first["dimensions"]], ["a", "z"])
        self.assertEqual([x["label"] for x in first["dimensions"][0]["evidence"]], ["a", "z"])
        self.assertEqual(len(record(first)["evidence_id"]), 64)

    def test_artifact_references_reject_parent_absolute_scheme_and_control_paths(self):
        for ref in ("../metrics.json", "/metrics.json", "nested/../metrics.json", "./metrics.json", "nested//metrics.json",
                    "https://example.invalid/results", "javascript:alert(1)", "C:\\metrics.json", "nested\\file.json", "a\nb", ""):
            with self.subTest(ref=ref), self.assertRaises(AuditCardError):
                build_audit_card(metadata(), [evidence(artifacts=[ref])])
        with self.assertRaises(AuditCardError):
            build_audit_card(metadata(), [evidence(artifacts=["metrics.json", "metrics.json"])])

    def test_html_escapes_all_untrusted_text_and_encodes_links(self):
        attack = '<script>alert("x")</script><img src=x onerror=alert(1)>'
        item = evidence(dimension=attack, label=attack, metric=attack, rationale=attack,
                        artifacts=['aggregates/a" onmouseover="alert(1).json'])
        result = render_html(build_audit_card(metadata(model_id=attack, dataset_id=attack, claim_scope=attack), [item]))
        self.assertNotIn("<script>", result)
        self.assertIn("&lt;script&gt;", result)
        parser = ElementInventory()
        parser.feed(result)
        self.assertFalse(any(tag in ("script", "img", "iframe", "object") for tag, _ in parser.elements))
        self.assertFalse(any(key.startswith("on") for _, attrs in parser.elements for key in attrs))
        links = [attrs["href"] for tag, attrs in parser.elements if tag == "a"]
        self.assertEqual(links, ["aggregates/a%22%20onmouseover%3D%22alert%281%29.json"])
        self.assertIn("Content-Security-Policy", result)
        self.assertIn("scope=\"col\"", result)

    def test_markdown_escapes_html_pipes_and_injected_links(self):
        attack = '<script>x</script> | [click](javascript:alert(1))'
        item = evidence(label=attack, rationale=attack, artifacts=["nested/a b(1).json"])
        result = render_markdown(build_audit_card(metadata(claim_scope=attack), [item]))
        self.assertNotIn("<script>", result)
        self.assertNotIn("[click](javascript:", result)
        self.assertIn("\\|", result)
        self.assertIn("\\[click\\]", result)
        self.assertIn("(nested/a%20b%281%29.json)", result)

    def test_renderers_and_writer_reject_forged_decisions(self):
        for mutate in (
            lambda card: card["dimensions"][0].update(status="FAIL"),
            lambda card: record(card).update(status="FAIL"),
            lambda card: record(card).update(decision_value=-1),
            lambda card: card.update(claims_boundary="Approved for clinical deployment"),
        ):
            with self.subTest(mutate=mutate):
                card = build_audit_card(metadata(), [evidence()])
                mutate(card)
                with self.assertRaises(AuditCardError):
                    render_html(card)
                with self.assertRaises(AuditCardError):
                    render_markdown(card)
                with tempfile.TemporaryDirectory() as tmp:
                    destination = Path(tmp) / "not-created"
                    with self.assertRaises(AuditCardError):
                        write_audit_card(card, destination)
                    self.assertFalse(destination.exists())

    def test_bundle_has_machine_and_human_formats_with_verifiable_hashes(self):
        card = build_audit_card(metadata(), [evidence()])
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "new" / "card"
            source = Path(tmp) / "source.json"
            source.write_text('{"synthetic_aggregate": true}\n')
            result = write_audit_card(card, destination, artifact_sources={"metrics.json": source})
            self.assertEqual(result["status"], "written")
            self.assertTrue(Path(result["directory"]).is_absolute())
            self.assertEqual(set(result["files"]), {"card.json", "card.md", "card.html", "card-manifest.json", "metrics.json"})
            manifest_bytes = (destination / "card-manifest.json").read_bytes()
            manifest = json.loads(manifest_bytes)
            self.assertEqual(result["manifest_sha256"], hashlib.sha256(manifest_bytes).hexdigest())
            for filename, details in manifest["artifacts"].items():
                payload = (destination / filename).read_bytes()
                self.assertEqual(details, {"sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload)})
                self.assertTrue(Path(result["files"][filename]).is_absolute())
            self.assertEqual(json.loads((destination / "card.json").read_text()), card)
            self.assertEqual((destination / "card.md").read_text(), render_markdown(card))
            self.assertEqual((destination / "card.html").read_text(), render_html(card))
            self.assertEqual((destination / "metrics.json").read_bytes(), source.read_bytes())

    def test_nested_selected_artifacts_are_copied_with_working_relative_references(self):
        card = build_audit_card(metadata(), [evidence(artifacts=["aggregates/metrics.json"])])
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "synthetic.json"
            source.write_text('{"n": 40}\n')
            destination = Path(tmp) / "bundle"
            result = write_audit_card(card, destination, artifact_sources={"aggregates/metrics.json": source})
            self.assertEqual((destination / "aggregates/metrics.json").read_bytes(), source.read_bytes())
            self.assertIn('href="aggregates/metrics.json"', (destination / "card.html").read_text())
            self.assertIn("aggregates/metrics.json", result["files"])

    def test_writer_requires_exact_artifact_coverage_without_reading_unselected_files(self):
        card = build_audit_card(metadata(), [evidence()])
        with tempfile.TemporaryDirectory() as tmp:
            for sources in (None, {}, {"extra.json": Path(tmp) / "missing"}):
                with self.subTest(sources=sources), self.assertRaises(AuditCardError):
                    write_audit_card(card, Path(tmp) / "bundle", artifact_sources=sources)
                self.assertFalse((Path(tmp) / "bundle").exists())

    def test_artifact_targets_cannot_collide_with_reports_or_each_other(self):
        for refs in (["card.json"], ["CARD.HTML"], ["card.md/metrics.json"], ["x.json", "X.json"], ["x", "x/y.json"]):
            with self.subTest(refs=refs), tempfile.TemporaryDirectory() as tmp:
                sources = {}
                for index, ref in enumerate(refs):
                    source = Path(tmp) / f"source-{index}.json"
                    source.write_text("{}")
                    sources[ref] = source
                card = build_audit_card(metadata(), [evidence(artifacts=refs)])
                with self.assertRaises(AuditCardError):
                    write_audit_card(card, Path(tmp) / "bundle", artifact_sources=sources)
                self.assertFalse((Path(tmp) / "bundle").exists())

    def test_artifact_sources_reject_symlinks_missing_directories_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            source.write_text("{}")
            symlink = Path(tmp) / "symlink.json"
            symlink.symlink_to(source)
            card = build_audit_card(metadata(), [evidence()])
            for invalid in (symlink, Path(tmp) / "absent.json", Path(tmp)):
                with self.subTest(source=invalid), self.assertRaises(AuditCardError):
                    write_audit_card(card, Path(tmp) / "bundle", artifact_sources={"metrics.json": invalid})
                self.assertFalse((Path(tmp) / "bundle").exists())
            card = build_audit_card(metadata(), [evidence(artifacts=["one.json", "two.json"])])
            with self.assertRaises(AuditCardError):
                write_audit_card(card, Path(tmp) / "bundle", artifact_sources={"one.json": source, "two.json": source})
            self.assertFalse((Path(tmp) / "bundle").exists())

    def test_writer_never_overwrites_an_existing_directory_or_file(self):
        card = build_audit_card(metadata(), [evidence(artifacts=[])])
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "existing"
            destination.mkdir()
            marker = destination / "keep.txt"
            marker.write_text("unchanged")
            with self.assertRaises(AuditCardError):
                write_audit_card(card, destination)
            self.assertEqual(marker.read_text(), "unchanged")
            self.assertEqual(list(destination.iterdir()), [marker])
            with self.assertRaises(AuditCardError):
                write_audit_card(card, marker)
            self.assertEqual(marker.read_text(), "unchanged")

    def test_writer_rejects_symlink_destination_including_dangling_link(self):
        card = build_audit_card(metadata(), [evidence(artifacts=[])])
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "link"
            target = Path(tmp) / "absent"
            destination.symlink_to(target, target_is_directory=True)
            with self.assertRaises(AuditCardError):
                write_audit_card(card, destination)
            self.assertTrue(destination.is_symlink())
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
