"""Render one engineering audit card from measured XRV parity evidence."""
import argparse
import hashlib
import json
from pathlib import Path

from cxr_auditbench.reporting.audit_card import build_audit_card, write_audit_card


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def create(cpu_path, gpu_path, protocol_path, output):
    cpu=json.loads(cpu_path.read_text())
    policy=digest(protocol_path)
    if cpu["protocol_sha256"]!=policy:
        raise ValueError("CPU evidence uses a different frozen protocol.")
    artifacts={"cpu-parity.json":cpu_path,"parity-protocol.json":protocol_path}
    if gpu_path:
        gpu=json.loads(gpu_path.read_text())
        if any(cpu[key]!=gpu[key] for key in ("protocol_sha256","checkpoint_sha256","fixtures","variant")):
            raise ValueError("GPU evidence differs in artifact, protocol or fixture identity.")
        artifacts["gpu-parity.json"]=gpu_path
    else:
        gpu=None
    evidence=[]
    def add(dim,metric,estimate,n,applicable,rule,rationale,refs,label="all"):
        evidence.append(dict(dimension=dim,metric=metric,label=label,estimate=estimate,
                             lower_95_ci=None,upper_95_ci=None,n=n,artifacts=refs,
                             rule=rule,applicable=applicable,rationale=rationale))
    binary_rule={"direction":"higher_is_better","pass":1,"warn":1,"use_confidence_bound":False}
    for kind,result in (("cpu",cpu),("cuda",gpu)):
        add("numerical_parity",kind+"_upstream_match",float(result["status"]=="PASS") if result else None,
            len(result["fixtures"]) if result else 0,True,binary_rule,
            "Engineering gate only under frozen synthetic fixture tolerances.",
            [kind.replace("cuda","gpu")+"-parity.json","parity-protocol.json"] if result else [])
    for label,row in zip(cpu["output_labels"],cpu["ranking_a_vs_b"]):
        for metric in ("auroc","ap"):
            add("synthetic_discrimination",metric,row["comparison_"+metric],row["studies"],True,None,
                "Measured on generated patterns with fabricated references. Clinical estimand and threshold were not specified.",
                ["cpu-parity.json"],label)
    for method,value in cpu["throughput_images_s"].items():
        add("computational_efficiency",method+"_images_per_second",value,len(cpu["fixtures"]),True,None,
            "Harness throughput, including declared framework calls; no operating acceptance threshold.",
            ["cpu-parity.json"])
    unavailable=("external_generalization","calibration","subgroups","counterfactual_robustness","attribution")
    for dimension in unavailable:
        add(dimension,"admissible_research_evidence",None,0,True,None,
            "Requires separate admissible evidence and a relevant substrate.",[])
    add("segmentation","pixel_mask",None,0,False,None,
        "The admitted model is a classifier without a native segmentation head.",[])
    card=build_audit_card(dict(model_id="torchxrayvision_"+cpu["variant"],
                              dataset_id="generated-png16-fixtures",
                              benchmark_version="xrv-real-weight-qualification-1",protocol_sha256=policy,
                              claim_scope="Real pretrained numerical qualification on synthetic inputs only; no clinical evaluation."),
                         evidence)
    return write_audit_card(card,output,artifact_sources=artifacts)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu",type=Path,required=True)
    parser.add_argument("--gpu",type=Path)
    parser.add_argument("--protocol",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    create(args.cpu,args.gpu,args.protocol,args.output)
