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
               source_commit="998d88925db48e7701dcfa0c1d4f4e3742b69c2a")
        for model, labels in source["models"].items():
            for label, row in labels.items():
                for metric, summary in row["metrics"].items():
                    add(cohort, model, "attribution", label, metric.replace("_", " "), summary["point"],
                        art, f"/models/{model}/{label}/metrics/{metric}", counts=row,
                        condition="Expanded patient-disjoint box controls",
                        reference="NIH radiologist bounding boxes", interval=summary,
                        boundary="Classification attribution against boxes. The cohort excludes patients from archive001.")
    art = "validation_metric_oracle"
    if art in sources.records:
        oracle = sources.json(art)
        cohort = "nih_metric_oracle"
        attach(cohort, "NIH official test · independent metric implementation", art, oracle["models"],
               {key: oracle[key] for key in ("images", "patients")}, membership=oracle["cohorts_sha256"])
        for model, labels in oracle["models"].items():
            for label, row in labels.items():
                for metric, delta in row["delta"].items():
                    add(cohort, model, "reproducibility", label, metric + " implementation difference", delta,
                        art, f"/models/{model}/{label}/delta/{metric}",
                        condition="scikit-learn minus CXR-AuditBench on verified fixed scores", reference=weak,
                        boundary="Identical-input numerical agreement. This is a comparison of metric implementations.")

    for artifact, cohort, title in (
        ("validation_gpu_profile", "nih_gpu_replay_profile", "NIH archive005 · GPU matched profile"),
        ("validation_gpu_diagnostic", "nih_gpu_historical_runtime", "NIH archive005 · historical-runtime replay"),
    ):
        if artifact not in sources.records:
            continue
        profile = sources.json(artifact)
        counts = {key: profile[key] for key in ("images", "patients")}
        attach(cohort, title, artifact, (ENSEMBLE,), counts, membership=profile["subset_sha256"],
               source_commit=None)
        for i, trial in enumerate(profile["trials"]):
            for size, observations in trial["profiles"].items():
                condition = f"SLURM {profile['slurm_job_id']}, trial {i+1}, {size} members"
                for field, metric, unit, dim in (
                    ("seconds", "Elapsed time", "s", "efficiency"),
                    ("peak_cuda_allocated_bytes", "Peak CUDA tensor allocation", "bytes", "efficiency"),
                    ("image_to_member_max_absolute_delta", "Maximum absolute member score drift", "unitless", "reproducibility"),
                    ("ensemble_max_absolute_delta", "Maximum absolute ensemble score drift", "unitless", "reproducibility"),
                ):
                    exhibit = register.add(ENSEMBLE, cohort, dim, "All", metric, observations[field],
                        artifact, f"/trials/{i}/profiles/{size}/{field}", counts=support(counts),
                        condition=condition, reference="Historical verified CheXzero scores",
                        unit=unit, estimand="Engineering measurement on one GPU allocation",
                        boundary="Off-configuration replay exceeded the per-member tolerance."
                        if not profile["replay_pass"] else
                        "Historical-runtime replay matched the selected subset. Full-cohort reproduction remains unverified.")
                    record = register.records[exhibit]
                    if dim == "reproducibility":
                        record["engineering_replay"] = {
                            "status": "PASS" if profile["replay_pass"] else "FAILED_TOLERANCE",
                            "per_member_atol": profile["atol"], "slurm_job_id": profile["slurm_job_id"]}
            if "9" in trial["profiles"] and "10" in trial["profiles"]:
                register.add(ENSEMBLE, cohort, "efficiency", "All", "Paired time difference",
                             trial["profiles"]["10"]["seconds"] - trial["profiles"]["9"]["seconds"],
                             artifact, f"/trials/{i}/profiles", counts=support(counts), unit="s",
                             condition=f"Trial {i+1}, ten minus nine members", reference="Matched A100 profile",
                             estimand="Observed within-allocation paired wall-clock difference",
                             boundary="Three matched trials characterize this allocation and workflow.")

    art = "validation_projection_scores"
    if art in sources.records:
        projection = sources.json(art)
        cohort = "nih_matched_projection_scores"
        counts = dict(images=2 * projection["pairs"], patients=projection["patients"], pairs=projection["pairs"])
        attach(cohort, "NIH official test · matched-pair AP/PA score sensitivity", art, XRV, counts,
               membership=projection["membership_sha256"])
        for model, labels in projection["models"].items():
            for label, row in labels.items():
                for name, metric, bounds in (
                    ("signed_mean", "Mean paired AP minus PA score", row),
                    ("median_absolute_change", "Median absolute paired score change", None),
                ):
                    add(cohort, model, "acquisition", label, metric, row[name], art,
                        f"/models/{model}/{label}/{name}", counts=counts, interval=bounds,
                        confidence=projection["confidence_level"], reference="Matched NIH records with the same weak-reference vector",
                        multiplicity=projection["multiplicity"], estimand="Pair-equal observational comparison",
                        condition="AP versus PA within patient",
                        boundary="Observational acquisition sensitivity. Projection was observed without an assigned intervention.")
    return cohorts
