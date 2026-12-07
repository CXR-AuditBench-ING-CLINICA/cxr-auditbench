"""Project the verified NIH follow-up into the existing evidence register."""
from hashlib import sha256

from .register import XRV, canonical, support

BASE = "84ecffb5e4c3a07cc3ec881b11709c1389be32a0"
ENSEMBLE = "chexzero_published_ensemble_10"
FULL = {"images": 25530, "patients": 2792}


def add_validation(register, sources):
    """Return the follow-up cohort declarations after appending measurements."""
    cohorts = {}

    def attach(key, title, artifact, models, counts, *, membership=None, scope=None,
               procedure=None, source_commit=BASE):
        digest = sources.records[artifact]["sha256"]
        protocol = procedure or sources.records[artifact]["procedure_sha256"]
        # Where a source lacks a membership manifest, identify the analysis scope,
        # without implying that its digest can authenticate the underlying images.
        cohort_id = membership or sha256(canonical([key, digest, scope, counts])).hexdigest()
        cohorts[key] = dict(name=title, cohort_sha256=cohort_id, protocol_sha256=protocol,
                            identity_kind="MEMBERSHIP_DIGEST" if membership else "EVIDENCE_SCOPE_DIGEST",
                            models=list(models), **counts)
        for model in models:
            config = register.bindings[("expanded", model)][1]
            register.bindings[(key, model)] = (protocol, config, source_commit, cohort_id)

    def add(key, model, dim, label, metric, point, artifact, pointer, *,
            counts=None, condition, reference, interval=None, confidence=.95,
            category="NEUTRAL_MEASUREMENT", boundary, comparator=None, estimand="Image-equal",
            multiplicity=None):
        return register.add(model, key, dim, label, metric, point, artifact, pointer,
                            counts=support(cohorts[key]) if counts is None else dict(support(counts), **{
                                field: counts[field] for field in ("pairs", "fit_patients") if field in counts}),
                            condition=condition,
                            reference=reference, interval=interval, confidence_level=confidence,
                            category=category, boundary=boundary, comparator=comparator,
                            estimand=estimand, multiplicity=multiplicity)

    art = "validation_bootstrap"
    source = sources.json(art)
    original = sources.json("common_full")
    cohort = "nih_bootstrap_mc"
    comparisons = source["comparisons"]
    models = tuple(dict.fromkeys(m for comparison in comparisons for m in comparison.split("/")))
    attach(cohort, "NIH official test · bootstrap numerical replay", art, models, FULL,
           membership=source["source_cohort_sha256"])
    weak = "NIH released weak image labels"
    for pair, labels in comparisons.items():
        model, comparator = pair.split("/")
        for label, metrics in labels.items():
            for metric, value in metrics.items():
                point = original["comparisons"][pair][label][metric]["point"]
                label_support = dict(FULL, **original["comparisons"][pair][label]["support"])
                prefix = "/comparisons/" + pair.replace("/", "~1") + f"/{label}/{metric}"
                runs = [("replay", "Frozen 2,000 draws", 2000, value["replay"])]
                runs += [(f"independent_runs/{i}", f"Independent seed {seed}", source["draws_per_seed"], row)
                         for i, (seed, row) in enumerate(zip(source["independent_seeds"], value["independent_runs"], strict=True))]
                runs += [("pooled_40000", "Pooled independent streams", 40000, value["pooled_40000"])]
                for locator, condition, attempted, run in runs:
                    add(cohort, model, "uncertainty", label, "paired " + metric + " difference", point, art,
                        prefix + "/" + locator, counts=label_support, condition=condition,
                        reference=weak, comparator=comparator, confidence=.995,
                        interval=dict(interval=run["interval"], attempted_replicates=attempted,
                                      valid_replicates=run["valid_draws"]),
                        boundary="Fixed-score statistical replay. This interval describes patient-resampling uncertainty.",
                        multiplicity="Original 99.5% within-family intervals.")
                    for i, endpoint in enumerate(("Lower", "Upper")):
                        add(cohort, model, "uncertainty", label, endpoint + " endpoint Monte Carlo band",
                            run["interval"][i], art, prefix + f"/{locator}/endpoint_monte_carlo_95_bands/{i}",
                            counts=label_support, condition=condition + " · " + metric, reference=weak,
                            comparator=comparator, interval=dict(interval=run["endpoint_monte_carlo_95_bands"][i]),
                            estimand="Monte Carlo error of the bootstrap interval endpoint",
                            boundary="Binomial rank band conditional on frozen predictions. Statistical coverage and clinical validity are separate.")

    art = "validation_projection"
    source = sources.json(art)
    n = source["support"]
    attach("nih_projection_full", "NIH official test · AP versus PA", art, XRV,
           {"images": n["images"], "patients": n["patients"]}, membership=original["cohort_sha256"])
    attach("nih_projection_matched", "NIH official test · within-patient AP/PA pairs", art, XRV,
           {"images": 2*n["matched_pairs"], "patients": n["matched_patients"], "pairs": n["matched_pairs"]},
           scope=source["matched_rule"])
    for model, row in source["models"].items():
        for cohort, field, metric, ci, estimand in (
            ("nih_projection_full", "recognition_auc", "Projection recognition AUROC", "auc_uncertainty", "Image-equal"),
            ("nih_projection_matched", "matched_AP_higher_entropy_concordance", "AP higher-entropy concordance",
             "matched_uncertainty", "Pair-equal with patient-cluster uncertainty"),
        ):
            counts = (support(cohorts[cohort], positive_images=n["AP"], negative_images=n["PA"])
                      if cohort == "nih_projection_full" else support(cohorts[cohort], pairs=n["matched_pairs"]))
            add(cohort, model, "ood", "All", metric, row[field], art, f"/models/{model}/{field}",
                counts=counts, condition="AP target compared with PA", estimand=estimand,
                reference="Projection recorded in NIH metadata", interval=row[ci],
                boundary="Acquisition recognition within NIH. External OOD and causal effects of projection remain unvalidated.")

    art = "validation_border"
    source = sources.json(art)
    cohort = "nih_border_replication"
    attach(cohort, "NIH archives 005–007 · border-marker replication", art, source["models"],
           {f: source[f] for f in ("images", "patients")}, membership=source["cohort_sha256"],
           procedure=source["protocol_sha256"])
    for model, contrasts in source["models"].items():
        for contrast, labels in contrasts.items():
            for label, row in labels.items():
                pointer = f"/models/{model}/{contrast}/{label}"
                for field, metric in (("signed_mean", "Mean paired score change"),
                                      ("median_abs_shift", "Median absolute score change")):
                    add(cohort, model, "shortcuts", label, metric, row[field], art, pointer + "/" + field,
                        condition=contrast, reference="Same source radiograph with frozen corner intervention",
                        interval=row["interval"] if field == "signed_mean" else None,
                        category="OBSERVED_SHORTCUT_SENSITIVITY",
                        boundary="Measured response to an artificial marker and opposite-corner control. Clinical shortcut reliance and pathology counterfactuals remain unresolved.")

    art = "validation_spatial"
    source = sources.json(art)
    cohort = "nih_box_controls"
    spatial_counts = {field: sum(row[field] for row in source["models"][XRV[0]].values())
                      for field in ("images", "patients")}
    # Per-label patient strata can overlap. The union support is unspecified.
    spatial_counts["patients"] = None
    attach(cohort, "NIH archive001 · annotated box and classifier controls", art, XRV, spatial_counts,
           scope=source["scope"])
    for model, labels in source["models"].items():
        for label, row in labels.items():
            for metric, summary in row["metrics"].items():
                add(cohort, model, "attribution", label, metric.replace("_", " "), summary["point"],
                    art, f"/models/{model}/{label}/metrics/{metric}", counts=row,
                    condition="Area-matched box translation and classifier-reset controls",
                    reference="NIH radiologist bounding boxes", interval=summary,
                    boundary="Classification attribution against boxes. Segmentation and clinical explanation remain outside this measurement.")

    art = "validation_calibration"
    source = sources.json(art)
    cohort = "nih_calibration_refit"
    attach(cohort, "NIH official test · calibration refit split", art, XRV,
           {"images": None, "patients": source["evaluation_patients"], "fit_patients": source["fit_patients"]},
           scope=source["scope"])
    for model, labels in source["models"].items():
        for label, row in labels.items():
            for metric, summary in row["summary"].items():
                if metric in ("fixed_brier", "refit_brier"):
                    point = row["point_brier"]
                    interval = dict(interval=summary["interval"], attempted_replicates=source["replicates"],
                                    valid_replicates=source["replicates"])
                else:
                    point = summary["interval"][1] - summary["interval"][0]
                    interval = None
                name = metric.replace("_", " ") + ("" if interval else " interval width")
                add(cohort, model, "calibration", label, name, point, art,
                    f"/models/{model}/{label}/summary/{metric}", condition="Fixed versus independently refitted calibrator",
                    reference=weak, interval=interval, estimand="Image-equal Brier estimation" if interval else "Bootstrap interval width",
                    boundary="Patient-disjoint development and test subsets within NIH, using released weak labels.")

    art = "validation_ensemble"
    source = sources.json(art)
    cohort = "nih_ensemble_construction"
    attach(cohort, "NIH archives 005–007 · ensemble score construction", art, (ENSEMBLE,), source["secondary_support"],
           scope=source["scope"], procedure=source["protocol_sha256"])
    for label, row in source["score_construction_contrasts"].items():
        for variant, metrics in row["alternatives"].items():
            for metric, estimate in metrics.items():
                counts = dict(source["secondary_support"], positive_patients=row["positive_patients"],
                              negative_patients=row["negative_patients"])
                add(cohort, ENSEMBLE, "prompts", label, "paired " + metric + " difference", estimate["point"],
                    art, f"/score_construction_contrasts/{label}/alternatives/{variant}/{metric}",
                    counts=counts, condition=variant + " versus arithmetic mean", reference=weak, interval=estimate,
                    confidence=.995, multiplicity="Two constructions by five labels within each metric family.",
                    boundary="Secondary score-construction comparisons on a patient-disjoint NIH partition.")
    cohort = "nih_ensemble_omission"
    attach(cohort, "NIH official test · ensemble member omission", art, (ENSEMBLE,), FULL,
           membership=original["cohort_sha256"], procedure=source["protocol_sha256"])
    for member, labels in source["full_test_leave_one_member_out_descriptive"].items():
        for label, metrics in labels.items():
            for metric, value in metrics.items():
                add(cohort, ENSEMBLE, "efficiency", label, "Descriptive " + metric + " difference", value, art,
                    f"/full_test_leave_one_member_out_descriptive/{member}/{label}/{metric}",
                    condition="Omit " + member, reference=weak,
                    boundary="Descriptive omission analysis. Selecting an omission or inferring generalization requires an independent evaluation.")
    if "validation_spatial_expanded" in sources.records:
        art = "validation_spatial_expanded"
        source = sources.json(art)
        cohort = "nih_expanded_box_controls"
        attach(cohort, "NIH official test · expanded box attribution controls", art, XRV,
               {field: source[field] for field in ("images", "patients")}, membership=source["cohort_sha256"],
               source_commit=None)
        for model, labels in source["models"].items():
            for label, row in labels.items():
                for metric, summary in row["metrics"].items():
                    add(cohort, model, "attribution", label, metric.replace("_", " "), summary["point"],
                        art, f"/models/{model}/{label}/metrics/{metric}", counts=row,
                        condition="Expanded patient-disjoint box controls",
                        reference="NIH radiologist bounding boxes", interval=summary,
                        boundary="Classification attribution against boxes. The cohort excludes patients from archive001.")
    return cohorts
