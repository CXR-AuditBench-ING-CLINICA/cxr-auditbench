"""Real-weight XRV qualification on generated PNG16 fixtures; no clinical inputs."""
import argparse
import ast
from collections import OrderedDict
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from typing import List

import numpy as np
from PIL import Image
import torch
from safetensors.torch import load_file

from cxr_auditbench.adapters.torchxrayvision import TorchXRayVisionModel, _verified_checkpoint, preprocess_xrv_png16
from cxr_auditbench.evaluation.classification import summarize_binary
from xrv_upstream_preprocessing_parity import fixture, summary as preprocessing_summary

PIN = {
    "models": "3d359ee39db33ae4f9633d7cccc0756f63ad8e38b6d018776c5c2c18a0553af8",
    "utils": "428158b8aeff4e1d71b5589c725808185a718998947ea6fde59eb76eace5c440",
    "datasets": "274b93f9957f1e8da7491c3e3be7e0bd78c046deb382ec5afe0f1b699a7a5e76",
}
SHAPES = [(224,224),(228,226),(225,227),(450,448),(257,221),(513,511)]
PATTERNS = ("checkerboard","noise","smooth_ramp","stylized_attenuation")


def need(ok,message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def units(root, key, symbols, context, select_metadata=False):
    raw = (root/f"upstream-{key}.py").read_bytes()
    need(sha256(raw).hexdigest()==PIN[key],f"Upstream {key} is not the pinned blob.")
    tree=ast.parse(raw)
    nodes=[node for node in tree.body if getattr(node,"name",None) in symbols]
    need({node.name for node in nodes}==symbols,"Pinned definitions differ.")
    if select_metadata:
        for node in tree.body:
            if isinstance(node,ast.Assign) and len(node.targets)==1:
                target=node.targets[0]
                if isinstance(target,ast.Subscript) and isinstance(target.value,ast.Name) and (
                    target.value.id=="model_urls" and isinstance(target.slice,ast.Constant)
                    and target.slice.value in ("mimic_ch","mimic_nb")
                ):
                    nodes.append(node)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),f"pinned-{key}.py","exec"),context)
    return context


def architecture(root):
    util=units(root,"utils",{"normalize","fix_resolution","warn_normalization"},
               {"np":np,"torch":torch,"warning_log":{}})
    ds=units(root,"datasets",{"XRayCenterCrop"},{"np":np})
    modules=units(root,"models",{"_DenseLayer","_DenseBlock","_Transition","DenseNet","op_norm"},
                  {"np":np,"torch":torch,"nn":torch.nn,"F":torch.nn.functional,
                   "OrderedDict":OrderedDict,"List":List,"utils":SimpleNamespace(**util),
                   "datasets":SimpleNamespace(default_pathologies=[None]*18),"model_urls":{}},True)
    return modules, util, ds["XRayCenterCrop"]()


def compare(left,right,tolerance):
    a=left.detach().cpu().numpy()
    b=right.detach().cpu().numpy()
    need(a.shape==b.shape and np.isfinite(a).all() and np.isfinite(b).all(),"Nonfinite output or shape mismatch.")
    error=np.abs(a.astype(np.float64)-b)
    allowed=tolerance["atol"]+tolerance["rtol"]*np.abs(a)
    return {"max_abs":float(error.max()),"p99_abs":float(np.quantile(error,.99)),
            "outside":int((error>allowed).sum()),"compared":int(error.size)}


def original_state(proof,original,converted,expected):
    if original is None:
        source=None
    else:
        source=original.read_bytes()
        need(sha256(source).hexdigest()==proof["original_sha256"],"Original source differs.")
    state={}
    need(set(proof["tensors"])==set(converted)==set(expected),"Tensor inventory or architecture mismatch.")
    for name,item in proof["tensors"].items():
        candidate=converted[name]
        identity=candidate.numpy().tobytes(order="C")
        need(sha256(identity).hexdigest()==item["sha256"],"Independent SafeTensors reader disagrees.")
        need(candidate.dtype==expected[name].dtype and candidate.shape==expected[name].shape,"Architecture shape or dtype differs.")
        if source is None:
            state[name]=candidate
        else:
            offset=item["source_offset"]
            span=source[offset:offset+item["bytes"]]
            need(span==identity,"Original byte span differs from independently read tensor.")
            dtype={"F32":"<f4","I64":"<i8"}[item["dtype"]]
            state[name]=torch.from_numpy(np.frombuffer(span,dtype=dtype).copy().reshape(item["shape"]))
        need(torch.isfinite(candidate).all(),"Checkpoint contains nonfinite values.")
    return state


def data(root,upstream,crop,independent_decode,fixture_directory=None):
    gen=np.random.default_rng(20261206)
    files, rows, a,b,c=[],[],[],[],[]
    for h,w in SHAPES:
        for pattern in PATTERNS:
            path=(fixture_directory or root)/f"{len(files):02d}.png"
            generated=fixture(gen,h,w,pattern)
            if not path.exists():
                need(independent_decode,"A prequalified GPU fixture is missing.")
                Image.fromarray(generated).save(path)
            with Image.open(path) as img:
                decoded=np.asarray(img).copy()
            need(np.array_equal(decoded,generated),"Generated fixture differs from the frozen pixel sequence.")
            if independent_decode:
                from skimage.io import imread
                reference=imread(path)
                need(np.array_equal(reference,decoded),"Independent decoder differs.")
            else:
                reference=decoded
            with redirect_stdout(io.StringIO()):
                a.append(upstream["fix_resolution"](torch.from_numpy(crop(upstream["normalize"](reference,65535,reshape=True))),224,"fixture")[0])
            b.append(preprocess_xrv_png16(path,expected_sha256=digest(path)))
            side=min(h,w)
            y,x=h//2-side//2,w//2-side//2
            pixels=decoded[y:y+side,x:x+side].astype(np.float64)
            centers=(2*np.arange(224)+1)*side-224
            weights=np.maximum(0,max(448,2*side)-abs(centers[:,None]-448*np.arange(side))).astype(np.float64)
            weights/=weights.sum(axis=1,keepdims=True)
            oracle=(weights @ pixels @ weights.T)*(2048/65535)-1024
            c.append(torch.from_numpy(oracle[None]))
            files.append(path)
            rows.append({"encoded_sha256":digest(path),"shape":[h,w],"pattern":pattern,
                         "labels":[int((len(files)+index)%4<2) for index in range(18)]})
    # C is computed in FP64; cast just once at the FP32 network boundary.
    return files,rows,torch.stack(a),torch.stack(b),torch.stack(c)


def rank_report(first,second,labels, tolerance):
    result=[]
    for index in range(first.shape[1]):
        a=first[:,index].tolist()
        b=second[:,index].tolist()
        refs=[row[index] for row in labels]
        ma,mb=(summarize_binary(refs,s) for s in (a,b))
        inversions=near=ties=0
        for i,left in enumerate(a):
            for j in range(i+1,len(a)):
                gap=left-a[j]
                if gap==0:
                    ties+=1
                elif gap*(b[i]-b[j])<0:
                    if abs(gap) > 2*(tolerance["atol"]+tolerance["rtol"]*max(abs(left),abs(a[j]))):
                        inversions+=1
                    else:
                        near+=1
        result.append({"label_index":index,"positives":sum(refs),"studies":len(refs),
                       "abs_auroc_delta":abs(ma["auroc"]-mb["auroc"]),
                       "abs_ap_delta":abs(ma["average_precision"]-mb["average_precision"]),
                       "reference_auroc":ma["auroc"],"reference_ap":ma["average_precision"],
                       "comparison_auroc":mb["auroc"],"comparison_ap":mb["average_precision"],
                       "resolvable_inversions":inversions,"near_tie_inversions":near,"reference_ties":ties})
    return result


def run(args):
    source,tmp,out=args.source,args.weights,args.output
    proof=json.loads(args.proof.read_text())
    protocol=args.protocol.read_bytes()
    need(sha256(protocol).hexdigest()==args.protocol_sha256,"Numerical tolerances are not the frozen protocol.")
    config=json.loads(protocol)
    need(proof["variant"]==args.variant,"Variant within proof differs.")
    device=torch.device(args.device)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.allow_tf32=False
    if device.type=="cuda":
        need(torch.cuda.is_available() and torch.version.cuda=="12.8","Operational CUDA profile differs.")
        torch.cuda.reset_peak_memory_stats()
    m,u,crop=architecture(source)
    info=m["model_urls"][args.variant]
    mask=[bool(label and np.isfinite(threshold)) for label,threshold in zip(info["labels"],info["op_threshs"])]
    labels=[label for label,supported in zip(info["labels"],mask) if supported]
    ids=[i for i,supported in enumerate(mask) if supported]
    reference=m["DenseNet"](weights=None,apply_sigmoid=False)
    verified=_verified_checkpoint(tmp,proof["output_sha256"])
    state=original_state(proof,args.original,load_file(tmp),reference.state_dict())
    reference.load_state_dict(state,strict=True)
    reference.input_resolution=224
    reference.eval().to(device)
    adapter=TorchXRayVisionModel.__new__(TorchXRayVisionModel)
    adapter.variant=args.variant
    adapter.labels=adapter.native_labels=tuple(labels)
    adapter.device=device
    adapter._install_tensor_model(m["DenseNet"],m["model_urls"],verified)
    need(tuple(ids)==adapter.output_indexes and list(adapter.model.targets)==info["labels"],"Output ordering/support differs.")
    thresholds=torch.tensor(info["op_threshs"],device=device)
    tolerance=config[("gpu" if device.type=="cuda" else "cpu")+"_fp32_a_vs_b"]
    timings={}
    def measure(label,model,matrix,use_forward=False):
        feats,logits,native=[],[],[]
        if device.type=="cuda":
            torch.cuda.synchronize()
        start=perf_counter()
        with torch.inference_mode(),redirect_stdout(io.StringIO()):
            for batch in matrix.split(4):
                x=batch.to(device=device,dtype=torch.float32)
                features=model.features2(x)
                logits_at=model(x) if use_forward else model.classifier(features)
                feats.append(features.cpu())
                logits.append(logits_at.cpu())
                native.append(m["op_norm"](logits_at.sigmoid(),thresholds).cpu())
        if device.type=="cuda":
            torch.cuda.synchronize()
        timings[label]=perf_counter()-start
        logits=torch.cat(logits)
        return dict(intermediate_features=torch.cat(feats),raw_logits=logits,
                    sigmoid=logits.sigmoid(),native_normalized=torch.cat(native)[:,ids])

    with TemporaryDirectory(prefix="cxr-xrv-real-") as folder:
        files,fixtures,a,b,c=data(Path(folder),u,crop,args.original is not None,args.fixture_directory)
        if args.cpu_reference:
            cpu=json.loads(args.cpu_reference.read_text())
            need(cpu["status"]=="PASS" and cpu["fixtures"]==fixtures and cpu["checkpoint_sha256"]==proof["output_sha256"],
                 "GPU fixtures differ from accepted CPU evidence.")
        a_v=measure("upstream_fp32",reference,a,use_forward=True)
        b_v=measure("adapter_fp32",adapter.model,b)
        c_v=measure("math_fp64_input",reference,c)
        with redirect_stdout(io.StringIO()):
            production=torch.tensor(adapter.predict_images(files,expected_sha256=[row["encoded_sha256"] for row in fixtures]))
        # Exercise the upstream native forward separately from the threshold
        # transform applied to production-path logits.
        reference.op_threshs=thresholds
        with torch.inference_mode(),redirect_stdout(io.StringIO()):
            upstream_native=torch.cat([reference(batch.to(device)).cpu()[:,ids] for batch in a.split(4)])
        pred=b_v["sigmoid"][:,ids]
        compare_native=compare(upstream_native,b_v["native_normalized"],tolerance["native_normalized"])
        production_diff=compare(a_v["sigmoid"][:,ids],production,tolerance["sigmoid"])
        reference_for_metrics=a_v["sigmoid"][:,ids]
        selected_labels=[[row["labels"][index] for index in ids] for row in fixtures]
        primary_rank=rank_report(reference_for_metrics,production,selected_labels,tolerance["sigmoid"])
        oracle_rank=rank_report(reference_for_metrics,c_v["sigmoid"][:,ids],selected_labels,tolerance["sigmoid"])
        pre=preprocessing_summary(a.numpy(),b.numpy())
        oracle=preprocessing_summary(a.numpy(),c.numpy())
        diffs={name:compare(a_v[name],b_v[name],tolerance[name]) for name in a_v}
        sensitivity={name:compare(a_v[name],c_v[name],tolerance[name]) for name in a_v}
        passed=pre["max"]==0 and production_diff["outside"]==0 and compare_native["outside"]==0 and (
            not any(row["outside"] for row in diffs.values()) and not any(row["resolvable_inversions"] for row in primary_rank)
        )
    result={"status":"PASS" if passed else "FAIL","variant":args.variant,"device":str(device),
            "torch":torch.__version__,"cuda_runtime":torch.version.cuda,"node":platform.node(),
            "decoded_pixel_crosscheck":"skimage vs Pillow" if args.original else "Pillow verified against CPU PNG digests",
            "original_sha256":proof["original_sha256"],"checkpoint_sha256":proof["output_sha256"],
            "protocol_sha256":args.protocol_sha256,"tensors_verified":len(state),
            "upstream_source_blobs":PIN,"fixtures":fixtures,"native_labels":info["labels"],
            "supported_label_mask":mask,"output_labels":labels,
            "preprocessing_a_vs_b":pre,"preprocessing_a_vs_c":oracle,
            "a_vs_b":diffs,"a_vs_c":sensitivity,"upstream_native_forward_vs_adapter_native":compare_native,
            "adapter_api_sigmoid_vs_upstream":production_diff,"ranking_a_vs_b":primary_rank,"ranking_a_vs_c":oracle_rank,
            "runtime_seconds":timings,"throughput_images_s":{k:len(fixtures)/v for k,v in timings.items()}}
    if device.type=="cuda":
        result["gpu"]=torch.cuda.get_device_name(device)
        result["torch_peak_allocated_vram_bytes"]=torch.cuda.max_memory_allocated(device)
        result["torch_peak_reserved_vram_bytes"]=torch.cuda.max_memory_reserved(device)
    try:
        import resource
        result["process_peak_rss_bytes"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
    except ImportError:
        from ctypes import byref, c_int, c_size_t, c_ulong, c_void_p, POINTER, sizeof, Structure, windll
        class Memory(Structure):
            _fields_=[("cb",c_ulong),("page_faults",c_ulong),*[(name,c_size_t) for name in
               ("peak","current","quota_peak_paged","quota_paged","quota_peak_nonpaged","quota_nonpaged","pagefile","peakpagefile")]]
        stats=Memory()
        stats.cb=sizeof(stats)
        current=windll.kernel32.GetCurrentProcess
        current.restype=c_void_p
        get_memory=windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes=(c_void_p,POINTER(Memory),c_ulong)
        get_memory.restype=c_int
        result["process_peak_rss_bytes"]=stats.peak if get_memory(current(),byref(stats),stats.cb) else None
    out.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf8")
    return 0 if passed else 1


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","weights","proof","protocol","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--protocol-sha256",required=True)
    parser.add_argument("--variant",choices=("mimic_ch","mimic_nb"),required=True)
    parser.add_argument("--device",choices=("cpu","cuda:0"),required=True)
    parser.add_argument("--original",type=Path)
    parser.add_argument("--cpu-reference",type=Path)
    parser.add_argument("--fixture-directory",type=Path)
    args=parser.parse_args()
    if args.device=="cpu" and args.original is None or args.device!="cpu" and args.cpu_reference is None:
        parser.error("CPU requires the original byte-span witness. CUDA requires accepted CPU results.")
    raise SystemExit(run(args))
