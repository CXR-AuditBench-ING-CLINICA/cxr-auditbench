"""Project verified source measurements into an aggregate scientific evidence register."""
from collections import Counter
import csv
from hashlib import sha256
import io
import json
import math

from cxr_auditbench.reporting.audit_card import _decision

MODELS = {
    "mimic_ch": "XRV · MIMIC CheXpert",
    "mimic_nb": "XRV · MIMIC NegBio",
    "chexzero_single": "CheXzero · single checkpoint",
    "chexzero_published_ensemble_10": "CheXzero · 10-member ensemble",
    "medclip": "MedCLIP · ResNet50",
    "cxr_clip": "CXR-CLIP · ResNet50",
}
XRV = ("mimic_ch", "mimic_nb")
COHORTS = {"pilot": "NIH archive001", "expanded": "NIH official test", "fixture": "Generated PNG16 device fixture"}
DIMENSIONS = {
    "discrimination": "Discrimination", "uncertainty": "Uncertainty", "estimand": "Estimand sensitivity",
    "reference": "Reference sensitivity", "calibration": "Calibration", "abstention": "Selective prediction",
    "subgroups": "Subgroup heterogeneity", "acquisition": "Acquisition robustness",
    "attribution": "Attribution and localization", "efficiency": "Computational efficiency",
    "reproducibility": "Reproducibility", "generalization": "Generalization and lineage",
    "ood": "Out-of-distribution detection", "shortcuts": "Shortcut reliance",
    "counterfactual": "Counterfactual specificity", "prompts": "Prompt robustness", "adversarial": "Optional adversarial robustness",
}
LABELS = ("Atelectasis","Cardiomegaly","Consolidation","Edema","Pleural Effusion")
SOURCE_HEAD = "85f28118bdf76202f87f3c1929c3b09b05de2751"
XRV_COMMIT = "ee645a046d0777bc620408de4f20a83d2603077d"
PILOT_COMMIT = "7bd56e6d5297d5b5b9cabf2a6076a6583a07ac88"
WEAK = "NIH released weak image labels"
BOUNDARY = "Research feasibility under the declared source, endpoint and condition. Independent external and clinical claims require separate evidence."
DEFINITIONS = {
    "AUROC": "Area under the receiver operating characteristic curve.",
    "AP": "Average precision, weighted by the increase in recall at each score threshold.",
    "paired AUROC difference": "Paired difference of areas under the receiver operating characteristic curves.",
    "paired AP difference": "Paired difference of average precision.",
    "balanced error": "Mean of false-negative and false-positive rates in the accepted subset.",
    "reader discordance": "Fraction of binary reader pairs that disagree.",
    "mass above uniform": "Attribution mass within the box minus the area-proportional uniform baseline.",
}

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()

def support(summary=None, label=None, **extras):
    fields = ("images", "patients", "positive_images", "negative_images", "positive_patients", "negative_patients")
    result = {key: (summary or {}).get(key, (label or {}).get(key)) for key in fields}
    result.update(extras)
    denominator = result["images"]
    result["prevalence"] = result["positive_images"] / denominator if denominator and result["positive_images"] is not None else None
    return result

class Register:
    def __init__(self, sources, identities, bindings):
        self.sources, self.identities, self.bindings = sources, identities, bindings
        self.records = {}

    def add(self, model, cohort, dimension, label, metric, value, source, pointer, *,
            interval=None, counts=None, condition="Frozen evaluation", estimand="Image-equal",
            reference=WEAK, comparator=None, category="MEASURED_MODEL_LIMITATION", rule=None,
            boundary=BOUNDARY, applicable=True, protocol=None, points=None, unit="unitless"):
        if value is not None and (not isinstance(value, (int,float)) or not math.isfinite(value)):
            raise ValueError("Non-finite quantitative evidence.")
        interval = interval or {}
        limits = interval.get("interval")
        if limits is not None and (len(limits) != 2 or not all(math.isfinite(v) for v in limits)
                                   or limits[0] > limits[1] or value is None):
            raise ValueError("Invalid evidence interval.")
        counts = counts or support()
        availability = "AVAILABLE" if value is not None or points is not None else "UNAVAILABLE"
        statistical = ("SUPPORTED_INTERVAL" if limits is not None else "INSUFFICIENT_SUPPORT"
                       if interval.get("status") == "INSUFFICIENT_EVIDENCE" else
                       "DESCRIPTIVE_ONLY" if availability == "AVAILABLE" else "UNASSESSED")
        if statistical == "INSUFFICIENT_SUPPORT" and category == "MEASURED_MODEL_LIMITATION":
            category = "STATISTICAL_INSUFFICIENCY"
        if not applicable:
            category = "TASK_INCOMPATIBILITY"
        binding = self.bindings[(cohort, model)]
        proto, config, commit, cohort_hash = binding
        if protocol is not None:
            proto = protocol
        if source in ("robust", "expert", "repro", "map_ch", "map_nb"):
            commit = SOURCE_HEAD
        artifact = dict(self.sources.records[source], id=source, pointer=pointer)
        record = dict(model=model, checkpoint_sha256=self.identities[model]["checkpoint_sha256"],
                      configuration_sha256=config, dataset="nih_chestxray14" if cohort != "fixture" else "generated_png16",
                      cohort=cohort, cohort_sha256=cohort_hash, experiment=f"{cohort}/{source}",
                      dimension=dimension, limitation_category=category, metric=metric,
                      metric_definition=DEFINITIONS.get(metric, f"{metric} under the stated protocol and condition."),
                      label=label, point_estimate=value, interval_95=limits, support=counts, unit=unit,
                      bootstrap=dict(attempted=interval.get("attempted_replicates"), valid=interval.get("valid_replicates")),
                      statistical_assumptions=("Patient clusters are resampled as units; the point estimate follows the declared estimand."
                                               if interval.get("attempted_replicates") is not None else "Descriptive measurement."),
                      multiplicity="Nominal intervals; cross-label and subgroup analyses are exploratory.",
                      estimand=estimand, comparator=comparator, reference=reference,
                      experimental_condition=condition, protocol_sha256=proto,
                      source_commit=commit, sources=[artifact], measurement_availability=availability,
                      statistical_sufficiency=statistical, applicable=applicable, decision_rule=rule,
                      interpretation_boundary=boundary)
        decision, _, why = _decision(dict(applicable=applicable, n=counts["images"] or counts["patients"] or 0,
                                          estimate=value, artifacts=[artifact["name"]], rule=rule,
                                          lower_95_ci=limits[0] if limits else None, upper_95_ci=limits[1] if limits else None))
        record.update(decision_status=decision, decision_reason=why,
                      scientific_decision_eligibility="ELIGIBLE" if decision in ("PASS","WARN","FAIL") else "INELIGIBLE")
        if points is not None:
            record["series"] = points
        key = sha256(canonical({k:record[k] for k in (
            "model","checkpoint_sha256","configuration_sha256","cohort_sha256","experiment","dimension",
            "metric","label","reference","estimand","experimental_condition","protocol_sha256","comparator")})).hexdigest()
        if key in self.records:
            raise ValueError(f"Evidence identity collision: {dimension}, {metric}, {label}.")
        self.records[key] = dict(evidence_id=key, **record)
        return key

def _bindings(s):
    models = s.json("models")
    repro = s.json("repro")
    identities = {row["variant"]: dict(checkpoint_sha256=row["converted_sha256"], source=row["publisher_repo"])
                  for row in models["TorchXRayVision"]["checkpoints"]}
    for m in MODELS.keys() - identities.keys():
        result = s.json(m)
        checkpoint = result.get("checkpoint_sha256") or result.get("ensemble_artifact_sha256")
        if checkpoint is None:
            member_hashes = [item["sha256"] for item in models["CheXzero"]["members"]]
            checkpoint = sha256(canonical(member_hashes)).hexdigest()
        source_key = {"medclip":"MedCLIP", "cxr_clip":"CXR_CLIP"}.get(m, "CheXzero")
        identities[m] = dict(checkpoint_sha256=checkpoint, source=models[source_key]["source"])
    bindings = {}
    for cohort in ("pilot","expanded"):
        analysis = s.json(cohort)["analysis"]
        for m in (MODELS if cohort=="pilot" else XRV):
            run = repro["expanded_runs"][m] if cohort=="expanded" else {}
            old = s.json(m) if m not in XRV else {}
            pilot_run = s.json("pilot_cfg_"+m) if cohort=="pilot" and m in XRV else {}
            config = run.get("configuration_sha256") or pilot_run.get("configuration_sha256") or old.get("protocol_sha256") or old.get("ensemble_artifact_sha256")
            if not config:
                raise ValueError(f"Missing configuration digest for {m}.")
            commit = XRV_COMMIT if cohort=="expanded" else PILOT_COMMIT if m in XRV else SOURCE_HEAD
            bindings[(cohort,m)] = (old.get("protocol_sha256") or analysis["protocol_sha256"],config,commit,analysis["cohort_sha256"])
    drift_hash = s.records["drift"]["sha256"]
    for m in XRV:
        bindings[("fixture",m)] = (drift_hash,drift_hash,"808ede639a985cf4644108f8e2f9bfc5f6fb9681",drift_hash)
    return identities, bindings

def _xrv(r, s):
    for cohort in ("pilot","expanded"):
        data = s.json(cohort)
        contexts = [(("primary",),data["primary"],"discrimination","Image-equal"),
                    (("patient_weighted",),data["patient_weighted"],"estimand","Patient-equal"),
                    (("common_positive_reference_sensitivity",),data["common_positive_reference_sensitivity"],"reference","Image-equal")]
        contexts.extend((("per_projection",k),v,"subgroups","Image-equal") for k,v in data["per_projection"].items())
        contexts.extend((("subgroups",k),v,"subgroups","Image-equal") for k,v in data["subgroups"].items() if isinstance(v,dict))
        for path, group, dim, estimand in contexts:
            condition = {"primary":"All eligible images", "patient_weighted":"All eligible images",
                         "common_positive_reference_sensitivity":"At least one shared positive label"}.get(path[0],path[-1])
            pointer = "/"+"/".join(path)
            for label, item in group.get("labels",{}).items():
                counts = support(group,item)
                for m, entry in item["models"].items():
                    for metric,key,ci in (("AUROC","auroc","auroc_interval"),("AP","average_precision","ap_interval")):
                        r.add(m,cohort,dim,label,metric,entry[key],cohort,f"{pointer}/labels/{label}/models/{m}/{key}",
                              interval=entry[ci],counts=counts,estimand=estimand,condition=condition)
                    if dim=="discrimination":
                        for target,row in entry.get("risk_coverage",{}).items():
                            r.add(m,cohort,"abstention",label,"balanced error",row["balanced_error"],cohort,
                                  f"{pointer}/labels/{label}/models/{m}/risk_coverage/{target}",
                                  counts=support(images=row["accepted"],positive_images=row["positive"],
                                                 negative_images=row["negative"]),condition=f"Target coverage {target}",
                                  points=[dict(x=row["coverage"],y=row["balanced_error"])],
                                  boundary="Uncalibrated ranking scores. Threshold at 0.5 in this selective-prediction experiment only.")
                for metric, key, ci in (("paired AUROC difference","paired_auc_difference","paired_auc_interval"),
                                        ("paired AP difference","paired_ap_difference","paired_ap_interval")):
                    r.add("mimic_ch",cohort,"uncertainty" if dim=="discrimination" else dim,label,metric,item[key],
                          "weighted" if dim=="estimand" and cohort=="expanded" else cohort,
                          f"{'/patient_equal' if dim=='estimand' and cohort=='expanded' else pointer}/labels/{label}/{key}",
                          interval=item[ci],counts=counts,estimand=estimand,condition=condition,comparator="mimic_nb",
                          category="MEASURED_EVALUATION_METHOD_LIMITATION")
            macro = group.get("primary_macro")
            if macro:
                r.add("mimic_ch",cohort,"uncertainty" if dim=="discrimination" else dim,"All","paired macro-AUROC difference",
                      macro["descriptive_point_difference"],cohort,pointer+"/primary_macro",interval=macro,
                      counts=support(group),condition=condition,estimand=estimand,comparator="mimic_nb")
        for label,metrics in data["paired_projection_contrasts"].items():
            for key,interval in metrics.items():
                left,right = (data["per_projection"][view]["labels"][label][f"paired_{key}_difference"] for view in ("AP","PA"))
                r.add("mimic_ch",cohort,"subgroups",label,f"AP minus PA paired {key.upper()}",
                      left-right if left is not None and right is not None else None,cohort,
                      f"/paired_projection_contrasts/{label}/{key}",interval=interval,counts=support(data["primary"]),
                      comparator="mimic_nb",condition="Shared patient bootstrap across projections",
                      boundary="Projection groups can share patients. This contrast does not identify a causal projection effect.")

def _originals(r,s):
    for model in MODELS.keys() - set(XRV):
        result, uncertain = s.json(model),s.json(model+"_interval")
        if uncertain["source_result_sha256"] != s.records[model]["sha256"]:
            raise ValueError("The original-model interval artifact refers to a different result.")
        for label, raw in result["metrics"].items():
            ci = uncertain["labels"][label]
            counts = support(result,ci,positive_images=raw["positives"],negative_images=raw["negatives"])
            for name,key in (("AUROC","auroc"),("AP","average_precision")):
                if abs(raw[key]-ci[key]["point"])>1e-12:
                    raise ValueError("Original-model point estimate differs from the interval artifact.")
                evidence_id = r.add(model,"pilot","discrimination",label,name,raw[key],model,f"/metrics/{label}/{key}",
                                    interval=ci[key],counts=counts,condition="Frozen Q95 JPEG derivative")
                r.records[evidence_id]["sources"].append(dict(s.records[model+"_interval"],id=model+"_interval",
                                                              pointer=f"/labels/{label}/{key}"))
        if "runtime_seconds" in result:
            r.add(model,"pilot","efficiency","All","run time",result["runtime_seconds"],model,"/runtime_seconds",
                  counts=support(result),unit="s")

def build_register(s):
    identities,bindings = _bindings(s)
    r = Register(s,identities,bindings)
    _xrv(r,s)
    _originals(r,s)
    from .secondary import add_secondary
    add_secondary(r,s)
    for cohort in ("pilot","expanded"):
        for m in MODELS:
            if (cohort,m) not in bindings:
                continue
            recorded = {row["dimension"] for row in r.records.values() if row["cohort"]==cohort and row["model"]==m}
            for dim in DIMENSIONS.keys() - recorded:
                experimental = dim in ("attribution","acquisition","reference","abstention","subgroups","uncertainty","efficiency","reproducibility")
                r.add(m,cohort,dim,"All","Evidence availability",None,cohort,"/analysis",
                      category="UNRESOLVED_INDEPENDENCE" if dim=="generalization" else "MISSING_EXPERIMENTAL_VALIDATION",
                      condition="No eligible measurement in this cohort" if experimental else "Validation remains open",
                      boundary={"generalization":"Exact checkpoint-specific external independence remains unresolved.",
                                "calibration":"No admissible patient-disjoint fitting and evaluation evidence is available.",
                                "counterfactual":"CCR and OTRI require validated reference-preserving or target-changing interventions."}.get(dim,BOUNDARY))
    lineage = [{k:row[k] for k in ("model_id","dataset_id","lineage_state","evidence_granularity")}
               for row in csv.DictReader(io.StringIO(s.contents["lineage"].decode("utf-8-sig")))]
    cohorts = {c:dict(name=COHORTS[c],images=s.json(c)["primary"]["images"],patients=s.json(c)["primary"]["patients"],
                      protocol_sha256=s.json(c)["analysis"]["protocol_sha256"]) for c in ("pilot","expanded")}
    cohorts["fixture"] = dict(name=COHORTS["fixture"],images=24,patients=None)
    return dict(schema="cxr-observatory-evidence-1", cohorts=cohorts,
                models={key:dict(value,name=MODELS[key],cohorts=[c for c,m in bindings if m==key]) for key,value in identities.items()},
                dimensions=DIMENSIONS, labels=LABELS, artifacts=s.records, lineage=lineage,
                records=sorted(r.records.values(),key=lambda x:(x["cohort"],x["dimension"],x["label"],x["model"],x["metric"],x["experimental_condition"])))
