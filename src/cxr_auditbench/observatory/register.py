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
COHORTS.update(archive002="NIH archive002 · full partition", archive002_chex_shard="NIH archive002 · CheXzero operational shard", prompt_holdout="NIH archive003 · patient-disjoint holdout",border_control="NIH archive004 · controlled border signal")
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
            reference=WEAK, comparator=None, category="NEUTRAL_MEASUREMENT", rule=None,
            boundary=BOUNDARY, applicable=True, protocol=None, points=None, unit="unitless", confidence_level=.95, multiplicity=None):
        if value is not None and (not isinstance(value, (int,float)) or not math.isfinite(value)):
            raise ValueError("Non-finite quantitative evidence.")
        interval = interval or {}
        limits = interval.get("interval")
        if not 0 < confidence_level < 1:
            raise ValueError("Invalid confidence level.")
        if limits is not None and (len(limits) != 2 or not all(math.isfinite(v) for v in limits)
                                   or limits[0] > limits[1] or value is None):
            raise ValueError("Invalid evidence interval.")
        counts = counts or support()
        availability = "AVAILABLE" if value is not None or points is not None else "UNAVAILABLE"
        statistical = ("SUPPORTED_INTERVAL" if limits is not None else "INSUFFICIENT_SUPPORT"
                       if interval.get("status") == "INSUFFICIENT_EVIDENCE" else
                       "DESCRIPTIVE_ONLY" if availability == "AVAILABLE" else "UNASSESSED")
        if statistical == "INSUFFICIENT_SUPPORT" and category == "NEUTRAL_MEASUREMENT":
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
                      dimension=dimension, limitation_category=category,
                      limitation_validation="OBSERVED_ONLY" if category.startswith("OBSERVED_") else "NOT_CLAIMED",
                      metric=metric,
                      metric_definition=DEFINITIONS.get(metric, f"{metric} under the stated protocol and condition."),
                      label=label, point_estimate=value, interval=limits, confidence_level=confidence_level if limits is not None or interval else None,
                      support=counts, unit=unit,
                      bootstrap=dict(attempted=interval.get("attempted_replicates"), valid=interval.get("valid_replicates")),
                      statistical_assumptions=("Patient clusters are resampled as units; the point estimate follows the declared estimand."
                                               if interval.get("attempted_replicates") is not None else "Descriptive measurement."),
                      multiplicity=multiplicity or "Nominal intervals; cross-label and subgroup analyses are exploratory.",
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
    for cohort, info in s.json("archive002_cohorts").items():
        for model in info["models"]:
            bindings[(cohort,model)] = (info["protocol_sha256"],info["configuration_sha256"][model],
                                       "b3796063053e97c0cfde5ae6f05b042834934752",info["cohort_sha256"])
    if "prompt_holdout" in s.records:
        info=s.json("prompt_holdout_cohort")
        for model in info["models"]:
            config=sha256(canonical([info["protocol_sha256"],model,identities[model]["checkpoint_sha256"]])).hexdigest()
            bindings[("prompt_holdout",model)]=(info["protocol_sha256"],config,SOURCE_HEAD,info["cohort_sha256"])
    if "common_full" in s.records:
        info=s.json("common_full")
        for model in info["models"]:
            config=bindings[("pilot",model)][1]
            if "full_telemetry" in s.records:
                outputs=s.json("full_telemetry")["verified_outputs"]
                key=model if model in outputs else "chex_"+identities["chexzero_single"]["checkpoint_sha256"]
                config=outputs[key]["identity"]["configuration_sha256"]
            bindings[("expanded",model)]=(info["protocol_sha256"],config,None,s.json("common_xrv_reuse")["scientific_cohort_sha256"])
    if "border_control" in s.records:
        info=s.json("border_control")
        for model in info["models"]:
            config=sha256(canonical([info["protocol_sha256"],model,identities[model]["checkpoint_sha256"]])).hexdigest()
            bindings[("border_control",model)]=(info["protocol_sha256"],config,SOURCE_HEAD,info["cohort_sha256"])
    if "chexzero_holdout" in s.records:
        h=s.json("chexzero_holdout")
        for model in h["models"]:
            if ("prompt_holdout",model) not in bindings:
                config=sha256(canonical([h["protocol_sha256"],model,identities[model]["checkpoint_sha256"]])).hexdigest()
                bindings[("prompt_holdout",model)]=(h["protocol_sha256"],config,None,h["cohort_sha256"])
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
                          category="METHOD_SENSITIVITY_MEASUREMENT")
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
    _archive002(r,s)
    _new_experiments(r,s)
    _mvp_controls(r,s)
    _chex_holdout(r,s)
    _full_runtime(r,s)
    from .secondary import add_secondary
    add_secondary(r,s)
    for cohort in ("pilot","expanded","archive002","archive002_chex_shard"):
        for m in MODELS:
            if (cohort,m) not in bindings:
                continue
            recorded = {row["dimension"] for row in r.records.values() if row["cohort"]==cohort and row["model"]==m}
            for dim in DIMENSIONS.keys() - recorded:
                experimental = dim in ("attribution","acquisition","reference","abstention","subgroups","uncertainty","efficiency","reproducibility")
                r.add(m,cohort,dim,"All","Evidence availability",None,
                      "archive002_cohorts" if cohort.startswith("archive002") else cohort,
                      f"/{cohort}" if cohort.startswith("archive002") else "/analysis",
                      category="UNRESOLVED_INDEPENDENCE" if dim=="generalization" else "MISSING_EXPERIMENTAL_VALIDATION",
                      condition="No eligible measurement in this cohort" if experimental else "Validation remains open",
                      boundary={"generalization":"Exact checkpoint-specific external independence remains unresolved.",
                                "calibration":"No admissible patient-disjoint fitting and evaluation evidence is available.",
                                "counterfactual":"CCR and OTRI require validated reference-preserving or target-changing interventions."}.get(dim,BOUNDARY))
    lineage = [{k:row[k] for k in ("model_id","dataset_id","lineage_state","evidence_granularity")}
               for row in csv.DictReader(io.StringIO(s.contents["lineage"].decode("utf-8-sig")))]
    cohorts = {c:dict(name=COHORTS[c],images=s.json(c)["primary"]["images"],patients=s.json(c)["primary"]["patients"],
                      protocol_sha256=s.json(c)["analysis"]["protocol_sha256"]) for c in ("pilot","expanded")}
    cohorts["expanded"].update(cohort_sha256=s.json("common_xrv_reuse")["scientific_cohort_sha256"],
                               cohort_manifest_sha256=s.json("common_xrv_reuse")["manifest_sha256"])
    cohorts["fixture"] = dict(name=COHORTS["fixture"],images=24,patients=None)
    cohorts.update({key:dict(info,name=COHORTS[key]) for key,info in s.json("archive002_cohorts").items()})
    if "prompt_holdout" in s.records:
        cohorts["prompt_holdout"]=dict(s.json("prompt_holdout_cohort"),name=COHORTS["prompt_holdout"],
                                     models=[model for model in MODELS if ("prompt_holdout",model) in bindings])
    if "border_control" in s.records:
        border=s.json("border_control")
        cohorts["border_control"]={k:border[k] for k in ("images","patients","protocol_sha256","cohort_sha256")}
        cohorts["border_control"]["name"]=COHORTS["border_control"]
    if "validation_bootstrap" in s.records:
        from .validation import add_validation
        cohorts.update(add_validation(r, s))
    return dict(schema="cxr-observatory-evidence-2", cohorts=cohorts,
                models={key:dict(value,name=MODELS[key],cohorts=[c for c,m in bindings if m==key]) for key,value in identities.items()},
                dimensions=DIMENSIONS, labels=LABELS, artifacts=s.records, lineage=lineage,
                records=sorted(r.records.values(),key=lambda x:(x["cohort"],x["dimension"],x["label"],x["model"],x["metric"],x["experimental_condition"])))

def _archive002(r,s):
    source=s.json("common")
    parents=s.json("archive002_cohorts")
    confidence=source["analysis_policy"]["confidence_per_label"]
    correction=source["analysis_policy"]["multiplicity"]
    for model,digest in source["source_run_sha256"].items():
        s.records["archive002_run_"+model] = dict(id="archive002_run_"+model,
             name=f"Archived raw result for {model}",sha256=digest,bytes=None,
             ingress_status="HASH_REFERENCE_ONLY",included_in_exports=False)
    for i,block in enumerate(source["comparisons"]):
        cohort=("archive002","archive002_chex_shard")[i]
        frame=parents[cohort]
        if (frame["protocol_sha256"],frame["parent_cohort_sha256"],frame["images"],frame["patients"])!=(
                source["protocol_sha256"],source["source_cohort_sha256"],block["images"],block["patients"]):
            raise ValueError("Archive002 analysis and cohort receipt differ.")
        first,second=block["first"],block["second"]
        for label,summary in block["labels"].items():
            counts=support(block,summary)
            for metric,result in summary["metrics"].items():
                pointer=f"/comparisons/{i}/labels/{label}/metrics/{metric}"
                for comparator,model in (("first",first),("second",second)):
                    r.add(model,cohort,"discrimination",label,metric,result[comparator],"common",
                          pointer+"/"+comparator,counts=counts,condition=block["frame"])
                key=r.add(first,cohort,"uncertainty",label,"paired "+metric+" difference",result["difference"],"common",
                          pointer,interval=result,counts=counts,condition=block["frame"],comparator=second,
                          confidence_level=confidence,multiplicity=correction,
                          category="NEUTRAL_MEASUREMENT")
                r.records[key]["sources"].append(dict(s.records["archive002_cohorts"],id="archive002_cohorts",pointer="/"+cohort))
                for model in (("medclip","cxr_clip") if i==0 else ("chexzero",)):
                    artifact="archive002_run_"+model
                    r.records[key]["sources"].append(dict(s.records[artifact],pointer="/records"))

def _new_experiments(r,s):
    if "prompt_holdout" in s.records:
        data=s.json("prompt_holdout")
        context=s.json("prompt_holdout_cohort")
        if data["patient_overlap_with_archive001_archive002"] or data["protocol_sha256"]!=context["protocol_sha256"]:
            raise ValueError("Prompt holdout or disjointness receipt differs.")
        for model,conditions in data["models"].items():
            for condition, metrics in conditions.items():
                for label,row in metrics.items():
                    counts=support(context,row)
                    source=f"/models/{model}/{condition}/{label}"
                    dim="acquisition" if condition=="native_png" else "prompts"
                    r.add(model,"prompt_holdout",dim,label,"AUROC",row["auroc"],"prompt_holdout",source+"/auroc",
                          counts=counts,condition=condition,boundary=data["scope"])
                    if condition!="base":
                        r.add(model,"prompt_holdout",dim,label,"paired AUROC difference",row["paired_auroc_difference"],
                              "prompt_holdout",source+"/paired_auroc_difference",interval=row["auroc_interval"],counts=counts,
                              confidence_level=.99,condition=condition,comparator="frozen baseline condition",
                              multiplicity="99% per label; Bonferroni within each five-label contrast family.",
                              boundary=data["scope"])
                    if condition=="native_png":
                        r.add(model,"prompt_holdout",dim,label,"median absolute score change",
                              row["median_abs_score_difference"],"prompt_holdout",source+"/median_abs_score_difference",
                              counts=counts,condition="Original PNG8 versus frozen Q95 JPEG",boundary=data["scope"])
    if "common_full" in s.records:
        data=s.json("common_full")
        if (data["images"],data["patients"],data["cohort_sha256"])!=(25530,2792,s.json("cohort")["cohort_manifest_sha256"]):
            raise ValueError("Admitted full-cohort analysis differs from the official NIH freeze.")
        for model,group in data["models"].items():
            sid="full_original_raw_"+model
            s.records[sid]=dict(id=sid,name=f"Archived CEDIA keyed original predictions for {model}",
                                sha256=group["source_result_sha256"],bytes=None,ingress_status="HASH_REFERENCE_ONLY",
                                included_in_exports=False)
            for label,row in group["labels"].items():
                for key in ("AUROC","AP"):
                    evidence_id=r.add(model,"expanded","discrimination",label,key,row[key],"common_full",
                                      f"/models/{model}/labels/{label}/{key}",counts=support(data,row["support"]),
                                      condition="Frozen official-test Q95 JPEG derivative",
                                      protocol=data["protocol_sha256"])
                    r.records[evidence_id]["sources"].append(dict(s.records[sid],pointer="/records"))
        for pair,labels in data["comparisons"].items():
            first,second=pair.split("/")
            for label,row in labels.items():
                for metric in ("AUROC","AP"):
                    item=row[metric]
                    r.add(first,"expanded","uncertainty",label,"paired "+metric+" difference",item["point"],
                          "common_full",f"/comparisons/{pair.replace('/', '~1')}/{label}/{metric}",
                          interval=item,counts=support(data,row["support"]),comparator=second,
                          confidence_level=data["policy"]["confidence_level"],multiplicity=data["policy"]["correction"],
                          condition="Frozen official-test Q95 JPEG derivative",protocol=data["protocol_sha256"])

def _mvp_controls(r,s):
    attribution=s.json("attribution_controls")
    if attribution["source_artifact_sha256"]!=s.records["robust"]["sha256"]:
        raise ValueError("Attribution analysis does not refer to the admitted maps.")
    for model, labels in attribution["models"].items():
        for label,row in labels.items():
            for metric,result in row["metrics"].items():
                r.add(model,"pilot","attribution",label,metric,result["point"],"attribution_controls",
                      f"/models/{model}/{label}/metrics/{metric}",counts=support(row),interval=result,
                      protocol=attribution["protocol_sha256"],condition="Frozen classifier-reset and spatial controls",
                      boundary=attribution["scope"])
    if "border_control" in s.records:
        data=s.json("border_control")
        for model,contrasts in data["models"].items():
            for condition, labels in contrasts.items():
                for label,row in labels.items():
                    r.add(model,"border_control","shortcuts",label,"signed mean score difference",row["signed_mean"],
                          "border_control",f"/models/{model}/{condition}/{label}",interval=row["interval"],
                          counts=support(data),condition=condition,category="CONTROLLED_SENSITIVITY_MEASUREMENT",
                          boundary=data["scope"])

def _chex_holdout(r,s):
    if "chexzero_holdout" not in s.records:
        return
    data=s.json("chexzero_holdout")
    cohort=s.json("prompt_holdout_cohort")
    if data["cohort_sha256"]!=cohort["cohort_sha256"]:
        raise ValueError("CheXzero acquisition holdout membership differs.")
    for model,conditions in data["models"].items():
        for condition,labels in conditions.items():
            for label,item in labels.items():
                dim="acquisition" if condition=="native_png" else "prompts"
                scope=data["scope"]
                pointer=f"/models/{model}/{condition}/{label}"
                counts=support(cohort,item)
                r.add(model,"prompt_holdout",dim,label,"AUROC",item["auroc"],"chexzero_holdout",pointer+"/auroc",
                      counts=counts,protocol=data["protocol_sha256"],condition=condition,boundary=scope)
                if condition!="base":
                    r.add(model,"prompt_holdout",dim,label,"paired AUROC difference",item["paired_auroc_difference"],
                          "chexzero_holdout",pointer+"/paired_auroc_difference",counts=counts,interval=item["auroc_interval"],
                          protocol=data["protocol_sha256"],condition=condition,confidence_level=.99,
                          multiplicity="99% per label within each five-label contrast family.",
                          comparator="verified CheXzero frozen baseline condition",boundary=scope)
                if condition=="native_png":
                    r.add(model,"prompt_holdout",dim,label,"median absolute score change",
                          item["median_abs_score_difference"],"chexzero_holdout",pointer+"/median_abs_score_difference",
                          counts=counts,protocol=data["protocol_sha256"],condition="CheXzero PNG8 versus Q95 JPEG",
                          boundary=scope)

def _full_runtime(r,s):
    if "full_telemetry" not in s.records:
        return
    telemetry=s.json("full_telemetry")
    accepted=s.json("common_full")
    if telemetry["complete"]["cohort_sha256"]!=accepted["cohort_sha256"] or telemetry["complete"]["images"]!=accepted["images"]:
        raise ValueError("Full-cohort telemetry identity differs.")
    outputs=telemetry["verified_outputs"]
    model_files={"medclip":["medclip"],"cxr_clip":["cxr_clip"],
                 "chexzero_single":["chex_"+r.identities["chexzero_single"]["checkpoint_sha256"]],
                 "chexzero_published_ensemble_10":[key for key in outputs if key.startswith("chex_")]}
    if len(model_files["chexzero_published_ensemble_10"])!=10:
        raise ValueError("Expected ten distinct CheXzero timing records.")
    for model,keys in model_files.items():
        if any(outputs[key]["images"]!=accepted["images"] for key in keys):
            raise ValueError("Runtime coverage differs.")
        elapsed=sum(outputs[key]["elapsed_seconds"] for key in keys)
        evidence_id=r.add(model,"expanded","efficiency","All","observed model-phase time",elapsed,"full_telemetry",
                          f"/verified_outputs/{keys[0]}",counts=support(accepted),unit="s",
                          condition="Full official NIH test, verified GPU execution",
                          boundary="Model-phase wall time including inference-side preparation held in that phase. Shared staging and cache construction are outside this measure. The ensemble sums member phases across the verified execution attempts.")
        for key in keys[1:]:
            r.records[evidence_id]["sources"].append(dict(s.records["full_telemetry"],id="full_telemetry",pointer=f"/verified_outputs/{key}"))
