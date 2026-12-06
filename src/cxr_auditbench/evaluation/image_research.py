"""Verified NIH image-level pairing and bounded-memory cluster inference."""
from __future__ import annotations

from hashlib import sha256
import hmac
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .classification import summarize_binary
from ..reporting.audit_card import build_audit_card, write_audit_card


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with Path(path).open("rb") as stream:
        return sha256_stream(stream)


def sha256_stream(stream):
    from hashlib import file_digest
    return file_digest(stream, "sha256").hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()


def verified_json(path, expected):
    payload = Path(path).read_bytes()
    require(isinstance(expected, str) and hmac.compare_digest(sha256(payload).hexdigest(), expected),
            "Frozen research input SHA-256 differs.")
    result = json.loads(payload)
    require(isinstance(result, dict), "Frozen research input must be an object.")
    return result


def load_run(folder):
    folder = Path(folder)
    manifest_path = folder / "run-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    require(manifest.get("status") == "complete" and manifest["task"].get("unit") == "image"
            and manifest["dataset"]["registry_id"] == "nih_chestxray14"
            and manifest.get("independent_external_claim") is False, "Expected a complete NIH research run.")
    artifacts = manifest["artifacts"]
    require({"image-predictions.jsonl","configuration.yaml","metrics.json","data-audit.json"} <= artifacts.keys(),
            "Missing required run evidence.")
    for name, expected in artifacts.items():
        path = folder / name
        require(path.parent == folder and path.is_file() and not path.is_symlink()
                and path.stat().st_size == expected["bytes"] and digest(path) == expected["sha256"],
                "Run artifact integrity differs.")
    require(digest(folder / "configuration.yaml") == manifest["configuration_sha256"], "Run protocol digest differs.")
    outputs, image_hashes, projection = {}, set(), []
    labels = manifest["task"]["primary_native_labels"]
    with (folder / "image-predictions.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            case, source = row["case_id"], row["source_image_sha256"]
            require(case not in outputs and source not in image_hashes and "study_id" not in row
                    and row["unit"] == "image" and row["run_id"] == manifest["run_id"]
                    and row["model_id"] == manifest["model"]["registry_id"]
                    and row["dataset_id"] == manifest["dataset"]["registry_id"], "Image identity or run binding differs.")
            entry = row["outputs"]
            require([v["label_id"] for v in entry] == labels and all(
                v["probability"] is None and type(v["reference_label"]) is int and v["reference_label"] in (0, 1)
                and type(v["score"]) in (int,float) and 0 <= v["score"] <= 1 for v in entry),
                "Score, label order or reference semantics differ.")
            outputs[case] = row
            image_hashes.add(source)
            projection.append(dict(source_image_sha256=source,patient_group_id=row["patient_group_id"],case_id=case,
                                   view=row["view"],view_detail=row["view_detail"],
                                   references=[v["reference_label"] for v in entry]))
    require(len(outputs) == manifest["counts"]["selected_images"]
            and len({r["patient_group_id"] for r in projection}) == manifest["counts"]["patients"],
            "Run counts differ from image artifacts.")
    projection.sort(key=lambda r: (r["source_image_sha256"], r["case_id"]))
    require(sha256(json_bytes(projection)).hexdigest() == manifest["cohort_sha256"], "Recomputed cohort digest differs.")
    return manifest, outputs, digest(manifest_path)


def paired_records(first, second):
    a, ar, ad = load_run(first)
    b, br, bd = load_run(second)
    require(a["cohort_sha256"] == b["cohort_sha256"] and a["dataset"] == b["dataset"] and a["task"] == b["task"]
            and ar.keys() == br.keys(), "Runs disagree on research cohort, keyed coverage or estimand.")
    require(a["model"]["registry_id"] == "torchxrayvision_mimic_ch" and
            b["model"]["registry_id"] == "torchxrayvision_mimic_nb", "Unexpected paired checkpoint variants.")
    columns = ([], [], [], [], [], [])
    for case in sorted(ar):
        left,right = ar[case],br[case]
        require(all(left[k] == right[k] for k in ("patient_group_id","image_sha256","source_image_sha256","view","view_detail")),
                "Paired source or patient identity differs.")
        refs = [v["reference_label"] for v in left["outputs"]]
        require(refs == [v["reference_label"] for v in right["outputs"]], "Paired reference values differ.")
        for column, value in zip(columns, (refs,[v["score"] for v in left["outputs"]],
                [v["score"] for v in right["outputs"]],left["patient_group_id"],left["view_detail"],left["source_image_sha256"])):
            column.append(value)
    return (a,b), (ad,bd), tuple(np.asarray(c) for c in columns)


def draw_patients(patients, count, seed):
    groups, index = np.unique(patients, return_inverse=True)
    rng = np.random.default_rng(seed)
    return rng.multinomial(len(groups), np.full(len(groups),1/len(groups)), size=count), index


def rank_metrics(y, scores, multiplicities, member, weight):
    """Compute weighted AUROC and AP respecting score ties, in bounded batches."""
    order = np.argsort(-scores, kind="stable")
    start = np.r_[0, np.flatnonzero(np.diff(scores[order]) != 0) + 1]
    ordered_y = y[order]
    results = []
    for begin in range(0,len(multiplicities),32):
        w = multiplicities[begin:begin+32,member[order]] * weight[order]
        pos = np.add.reduceat(w * ordered_y,start,axis=1)
        neg = np.add.reduceat(w * (1-ordered_y),start,axis=1)
        tp,fp = np.cumsum(pos,axis=1),np.cumsum(neg,axis=1)
        with np.errstate(divide="ignore",invalid="ignore"):
            precision = np.divide(tp,tp+fp,out=np.zeros_like(tp,dtype=float),where=tp+fp>0)
            ap = (precision*pos).sum(axis=1) / tp[:,-1]
            auc = ((tp-0.5*pos)*neg).sum(axis=1) / (tp[:,-1]*fp[:,-1])
        results.append(np.stack((auc,ap),axis=1))
    return np.concatenate(results)


def interval(values, support, min_fraction, confidence):
    valid = np.isfinite(values)
    count = int(valid.sum())
    eligible = bool(support and count >= len(values)*min_fraction)
    tail = (1-confidence)/2
    return dict(status="ESTIMATED" if eligible else "INSUFFICIENT_EVIDENCE",
                interval=np.quantile(values[valid],[tail,1-tail]).tolist() if eligible else None,
                attempted_replicates=len(values),valid_replicates=count)


def risk_coverage(y, score):
    order = np.argsort(-abs(score-.5),kind="stable")
    ref, guess = y[order],score[order]>=.5
    result = {}
    for c in (.25,.5,.75,1.):
        # Preserve whole confidence ties at each threshold.
        index = max(0,int(np.ceil(c*len(y)))-1)
        take = abs(score[order]-.5) >= abs(score[order[index]]-.5)
        used, prediction = ref[take],guess[take]
        pos, neg = used==1,used==0
        result[str(c)] = dict(coverage=float(np.mean(take)), accepted=int(take.sum()),
            positive=int(pos.sum()),negative=int(neg.sum()),
            balanced_error=float((np.mean(~prediction[pos])+np.mean(prediction[neg]))/2)
            if pos.any() and neg.any() else None)
    return result


def measure(reference, a, b, patients, indices, draws, labels, spec, *, patient_weighted=False):
    if not len(reference):
        return {"status":"INSUFFICIENT_EVIDENCE","images":0}, {}, {}
    group_count = len(set(patients))
    class_floor = spec.get("min_positive_patients",spec.get("minimum_positive_patients",15))
    neg_floor = spec.get("min_negative_patients",spec.get("minimum_negative_patients",15))
    min_fraction = spec.get("min_usable_fraction",.95)
    confidence = spec.get("confidence_level",spec.get("confidence",.95))
    weight = np.ones(len(reference),dtype=float)
    if patient_weighted:
        weight /= np.bincount(indices,minlength=draws.shape[1])[indices]
    rows, delta_arrays, support_flags, points = {}, {}, {}, {}
    for i,label in enumerate(labels):
        y = reference[:,i]
        positive = len(set(patients[y==1]))
        negative = len(set(patients[y==0]))
        adequate = group_count >= spec.get("min_groups",1) and positive >= class_floor and negative >= neg_floor
        replicates, model_results = [], []
        for score in (a[:,i],b[:,i]):
            point = rank_metrics(y,score,np.ones((1,draws.shape[1])),indices,weight)[0]
            sample = rank_metrics(y,score,draws,indices,weight)
            if not patient_weighted and 0 < y.sum() < len(y):
                independent = summarize_binary(y.tolist(),score.tolist(),probabilities=False)
                require(np.allclose(point,[independent["auroc"],independent["average_precision"]],atol=1e-12,rtol=0),
                        "Rank metrics failed point-estimate cross-check.")
            estimate = [float(x) if np.isfinite(x) else None for x in point]
            model_results.append(dict(auroc=estimate[0],average_precision=estimate[1],
                    auroc_interval=interval(sample[:,0],adequate,min_fraction,confidence),
                    ap_interval=interval(sample[:,1],adequate,min_fraction,confidence),
                    **({"risk_coverage":risk_coverage(y,score)} if not patient_weighted else {})))
            replicates.append(sample)
        delta = replicates[0]-replicates[1]
        simple_delta = [model_results[0][name]-model_results[1][name]
            if all(v[name] is not None for v in model_results) else None for name in ("auroc","average_precision")]
        rows[label] = dict(positive_patients=positive,negative_patients=negative,positive_images=int(y.sum()),
            negative_images=int(len(y)-y.sum()),models=dict(zip(("mimic_ch","mimic_nb"),model_results)),
            paired_auc_difference=simple_delta[0],paired_ap_difference=simple_delta[1],
            paired_auc_interval=interval(delta[:,0],adequate,min_fraction,confidence),
            paired_ap_interval=interval(delta[:,1],adequate,min_fraction,confidence))
        delta_arrays[label],support_flags[label],points[label] = delta,adequate,simple_delta
    macro = np.stack([delta_arrays[k][:,0] for k in labels],axis=1).mean(axis=1)
    primary = interval(macro,all(support_flags.values()),min_fraction,confidence)
    point = [points[k][0] for k in labels]
    primary["descriptive_point_difference"] = float(np.mean(point)) if None not in point else None
    primary["descriptive_auc_by_variant"] = {
        variant:float(np.mean([r["models"][variant]["auroc"] for r in rows.values()]))
        if all(r["models"][variant]["auroc"] is not None for r in rows.values()) else None
        for variant in ("mimic_ch","mimic_nb")}
    return dict(images=len(reference),patients=group_count,labels=rows,primary_macro=primary), delta_arrays,support_flags


def _audit_cards(destination, results, result_path, main_runs, secondary):
    for index,variant in enumerate(("mimic_ch","mimic_nb")):
        run_manifest = main_runs[index] / "run-manifest.json"
        artifacts = {"benchmark.json":result_path,"run-manifest.json":run_manifest,**secondary}
        rows = []
        def add(dimension, metric, estimate, n, reason, artifact="benchmark.json", label="all", ci=None):
            rows.append(dict(dimension=dimension,metric=metric,estimate=estimate,n=n,rationale=reason,
                artifacts=[artifact],label=label,applicable=True,rule=None,lower_95_ci=ci[0] if ci else None,
                upper_95_ci=ci[1] if ci else None))
        for label,info in results["primary"]["labels"].items():
            for metric, key in (("auroc","auroc"),("average_precision","ap")):
                data = info["models"][variant]
                add("discrimination",metric,data[metric],results["primary"]["images"],
                    f"Weak NIH reference. Positive patients: {info['positive_patients']}; negative patients: "
                    f"{info['negative_patients']}. Interval: {data[key+'_interval']['status']}.",
                    label=label,ci=data[key+"_interval"]["interval"])
        for name in secondary:
            add("secondary_experiment",name,None,0,"Separate artifact with its own estimand and limitations.",artifact=name)
        add("lineage","exact_independence",None,0,"Exact checkpoint-specific independence remains unestablished.")
        add("calibration","admissible_calibration",None,0,"Scores are uncalibrated and no separate eligible fitting cohort was used.")
        add("reproducibility","verified_keyed_predictions",1,results["primary"]["images"],
            "Original image and paired reference integrity verified.",artifact="run-manifest.json")
        card = build_audit_card(dict(model_id="torchxrayvision_"+variant,dataset_id="nih_chestxray14",
            benchmark_version="nih-image-level-2",protocol_sha256=results["analysis"]["protocol_sha256"],
            claim_scope="NIH research feasibility with weak image references. Clinical and independent external claims are unestablished."),rows)
        write_audit_card(card,destination / variant,artifact_sources=artifacts)


def run_paired_image_analysis(first, second, selection_path, selection_hash, analysis_path, analysis_hash,
                              output, demographics_path=None, demographics_hash=None, secondary=None):
    output = Path(output)
    require(not output.exists() and not output.is_symlink(),"Research output must be a new directory.")
    selection = verified_json(selection_path,selection_hash)
    analysis = verified_json(analysis_path,analysis_hash)
    require(analysis.get("schema") == "nih-image-analysis-2"
            and analysis.get("method") == "paired_patient_multinomial_percentile",
            "Unsupported frozen research analysis method.")
    (a,b),manifests,data = paired_records(first,second)
    require(a["dataset"]["selection_rule_sha256"] == selection_hash,"Executed cohort selection protocol differs.")
    require(a["dataset"]["variant"] == b["dataset"]["variant"],"Different dataset variants.")
    expected_models = analysis.get("checkpoint_sha256")
    require(isinstance(expected_models,dict) and all(
        m["model"]["checkpoint_sha256"] == expected_models.get(v)
        for v,m in zip(("mimic_ch","mimic_nb"),(a,b))),"Frozen research checkpoint digest differs.")
    refs,sa,sb,patients,views,source_keys = data
    labels = a["task"]["primary_native_labels"]
    require(labels == list(selection["labels"]) and refs.shape[1] == 5,"Frozen five-label endpoint differs.")
    spec = selection["bootstrap"]
    count = spec.get("iterations",spec.get("replicates"))
    require(type(count) is int and 1000 <= count <= 10000,"Unsupported bootstrap size.")
    draws,indices = draw_patients(patients,count,spec["seed"])
    full = np.full(len(refs),True)
    def evaluate(mask,weighted=False):
        return measure(refs[mask],sa[mask],sb[mask],patients[mask],indices[mask],draws,labels,spec,
                       patient_weighted=weighted)
    primary,_,_ = evaluate(full)
    weighted,_,_ = evaluate(full,weighted=True)
    ap,ap_reps,ap_supported = evaluate(views=="AP")
    pa,pa_reps,pa_supported = evaluate(views=="PA")
    projection_contrasts={}
    if ap_reps and pa_reps:
        for label in labels:
            projection_contrasts[label] = {
                name:interval(ap_reps[label][:,i]-pa_reps[label][:,i],ap_supported[label] and pa_supported[label],
                              spec.get("min_usable_fraction",.95),spec.get("confidence_level",.95))
                for i,name in enumerate(("auc","ap"))}
    group_results={}
    if demographics_path is not None:
        raw=verified_json(demographics_path,demographics_hash)
        require(set(raw)==set(source_keys.tolist()),"Demographic rows do not match the verified source-image set.")
        ages=np.asarray([raw[k]["age"] if type(raw[k]["age"]) is int else -1 for k in source_keys])
        sexes=np.asarray([raw[k]["sex"] for k in source_keys])
        for name,mask in (("18–39",(ages>=18)&(ages<=39)),("40–64",(ages>=40)&(ages<=64)),
                          ("65–100",(ages>=65)&(ages<=100)),("F",sexes=="F"),("M",sexes=="M")):
            group_results[name]=evaluate(mask)[0]
        group_results["excluded_age_rows"]=int(((ages<18)|(ages>100)).sum())
        group_results["excluded_sex_rows"]=int((~np.isin(sexes,["F","M"])).sum())
    masked = evaluate(refs.any(axis=1))[0]
    sources = dict(analysis_module_sha256=digest(Path(__file__)),protocol_sha256=analysis_hash,
                   selection_sha256=selection_hash,demographics_sha256=demographics_hash,
                   numpy=np.__version__,cohort_sha256=a["cohort_sha256"],
                   run_manifest_sha256=dict(zip(("mimic_ch","mimic_nb"),manifests)))
    secondary = secondary or {}
    require(not ({"benchmark.json","run-manifest.json"} & secondary.keys()),"Reserved card evidence filename.")
    result = dict(status="COMPLETE_RESEARCH_FEASIBILITY",unit="image",claim_scope="NIH weak-label research feasibility",
                primary=primary, patient_weighted=weighted,per_projection=dict(AP=ap,PA=pa),
                paired_projection_contrasts=projection_contrasts,subgroups=group_results,
                common_positive_reference_sensitivity=masked,analysis=sources,
                secondary_artifacts={name:digest(path) for name,path in secondary.items()})
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix="nih-image-analysis-",dir=output.parent) as staging:
        bundle = Path(staging)/"result"
        bundle.mkdir()
        destination=bundle/"NIH_EXPANDED_BENCHMARK_RESULTS.json"
        destination.write_bytes(json_bytes(result))
        (bundle/"PATIENT_WEIGHTED_SENSITIVITY.json").write_bytes(json_bytes(
            dict(scope="Patient-equal weighted metrics. Primary image-level endpoint remains separate.",
                 analysis=sources, primary_image_equal=primary["primary_macro"], patient_equal=weighted,
                 per_projection=result["per_projection"],paired_projection_contrasts=projection_contrasts)))
        _audit_cards(bundle/"MODEL_AUDIT_CARDS",result,destination,(Path(first),Path(second)),secondary)
        bundle.rename(output)
    return dict(status=result["status"],images=primary["images"],patients=primary["patients"],primary_macro=primary["primary_macro"],
                analysis=sources)
