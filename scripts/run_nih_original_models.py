"""Run exact original configurations on one frozen NIH cohort, with restart-safe member archives."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
import json
from math import fsum
from pathlib import Path
from time import perf_counter

from PIL import Image
import torch

from cxr_auditbench.adapters.chexzero import CheXzeroModel
from cxr_auditbench.adapters.medclip import MedCLIPModel
from cxr_auditbench.adapters.cxr_clip import CXRClipModel

def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()

def save(path,value):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    tmp.replace(path)

def main(a):
    if digest(a.cohort)!=a.sha256:
        raise ValueError("Unexpected cohort bytes.")
    a.output.mkdir(mode=0o700,parents=True,exist_ok=True)
    rows=[json.loads(line) for line in a.cohort.read_bytes().splitlines()]
    keys=[row["source_image_sha256"] for row in rows]
    if len(rows)!=25530 or len(set(keys))!=25530 or len({r["patient_group_id"] for r in rows})!=2792:
        raise ValueError("Frozen official-test coverage differs.")
    a.jpeg.mkdir(mode=0o700)
    started=perf_counter()

    def convert(task):
        i,row=task
        path=a.images/row["relative_path"]
        expected=row["source_image_sha256"]
        if row["image_sha256"]!=expected or digest(path)!=expected:
            raise ValueError("PNG identity differs.")
        output=a.jpeg/f"{i:05d}.jpg"
        with Image.open(path,formats=["PNG"]) as image:
            if image.mode!="L":
                raise ValueError("Expected previously qualified PNG8 grayscale.")
            image.save(output,quality=95,subsampling=0,optimize=False,progressive=False)
        return output,digest(output)

    with ThreadPoolExecutor(max_workers=a.threads) as executor:
        jobs=list(executor.map(convert,enumerate(rows)))
    paths,derivatives=map(list,zip(*jobs))
    identity=digest(Path(__file__))
    jpeg_identity=sha256("".join(derivatives).encode()).hexdigest()
    print(json.dumps(dict(stage="jpeg",images=len(rows),elapsed=perf_counter()-started,
                          jpeg_inventory_sha256=jpeg_identity,libjpeg=Image.core.jpeglib_version)),flush=True)
    torch.use_deterministic_algorithms(True)
    device=a.device
    members_path=a.root/"chex/weights/frozen-member-manifest.json"
    members=json.loads(members_path.read_bytes())["members"]
    if len(members)!=10 or len({m["sha256"] for m in members})!=10:
        raise ValueError("Expected ten distinct official CheXzero members.")


    def build_chex_cache():
        import cv2
        import numpy as np
        directory=a.jpeg/"chex-cache.npy"
        torch.set_num_threads(1)
        cv2.setNumThreads(1)
        cache=np.lib.format.open_memmap(directory,mode="w+",dtype=np.float32,shape=(len(rows),224,224))
        start=perf_counter()
        from cxr_auditbench.adapters.chexzero import preprocess_jpeg
        def decoded(pair):
            position,(path,checksum)=pair
            tensor=preprocess_jpeg(path,expected_sha256=checksum)
            if not torch.equal(tensor[0],tensor[1]) or not torch.equal(tensor[0],tensor[2]):
                raise ValueError("Grayscale cache would change CheXzero input.")
            return position,tensor[0].numpy()
        with ThreadPoolExecutor(max_workers=a.threads) as executor:
            for offset in range(0,len(rows),256):
                subset=enumerate(jobs[offset:offset+256],start=offset)
                for index,value in executor.map(decoded,subset):
                    cache[index]=value
        cache.flush()
        torch.set_num_threads(a.threads)
        print(json.dumps(dict(stage="chex_exact_preprocess_cache",images=len(cache),
                              seconds=perf_counter()-start,bytes=directory.stat().st_size)),flush=True)
        return cache

    def cached_chex_scores(model,cache,offset,end):
        import numpy as np
        value=torch.from_numpy(np.array(cache[offset:end],copy=True)).unsqueeze(1).repeat(1,3,1,1).to(model.device)
        with torch.inference_mode():
            encoding=model.model.encode_image(value)
            cosine=(encoding/encoding.norm(dim=-1,keepdim=True))@model.text_features.T
            return torch.sigmoid(cosine[:,:5]-cosine[:,5:]).cpu().tolist()

    def evaluate(name,checkpoint,config,make_model,chex_cache=None):
        filename=a.output/(name+".json")
        expected=dict(cohort_sha256=a.sha256, checkpoint_sha256=checkpoint, configuration_sha256=config,
                      inference_source_sha256=identity,jpeg_inventory_sha256=jpeg_identity,torch=torch.__version__,
                      device=device,batch=a.batch)
        if filename.exists():
            saved=json.loads(filename.read_bytes())
            earlier=dict(expected,inference_source_sha256=a.resume_source_sha256)
            if saved["identity"] not in (expected,earlier) or len(saved["scores"])!=len(rows):
                raise ValueError("Existing member results differ from the requested run identity.")
            print(name,"verified resume",flush=True)
            return saved["scores"]
        start=perf_counter()
        model=make_model()
        values=[]
        if chex_cache is not None:
            check=model.predict_images(paths[:a.batch],expected_sha256=derivatives[:a.batch])
            if check!=cached_chex_scores(model,chex_cache,0,a.batch):
                raise ValueError("Cached CheXzero scores differ from the production path.")
        for offset in range(0,len(rows),a.batch):
            if chex_cache is None:
                batch_values=model.predict_images(paths[offset:offset+a.batch],
                                                  expected_sha256=derivatives[offset:offset+a.batch])
            else:
                batch_values=cached_chex_scores(model,chex_cache,offset,min(offset+a.batch,len(rows)))
            values.extend(batch_values)
            if offset%(a.batch*32)==0:
                print(name,len(values),flush=True)
        if len(values)!=len(rows):
            raise ValueError("Incomplete inference.")
        del model
        if device.startswith("cuda"):
            torch.cuda.empty_cache()
        save(filename,dict(identity=expected,scores=values,elapsed_seconds=perf_counter()-start))
        print(name,"complete",len(rows),flush=True)
        return values

    outputs={}
    for name,cls,wt,result_key,source in (
        ("medclip",MedCLIPModel,"medclip-pytorch_model.bin","medclip-nih-archive001-results.json","medclip-source"),
        ("cxr_clip",CXRClipModel,"r50_m-tensors.pt","cxrclip-nih-archive001-results.json","cxrclip-source")):
        asset=a.root/"assets"
        original=asset/f"{name}-exact-asset-contract.json"
        conf=json.loads(original.read_bytes())
        conf.update(asset_root=str(asset),source_dir=str(asset/source))
        checkpoint=json.loads((a.root/"prior"/result_key).read_bytes())["checkpoint_sha256"]
        outputs[name]=evaluate(name,checkpoint,digest(original),
             lambda:cls(asset/wt,checkpoint,conf,device=device,threads=a.threads))

    single=json.loads((a.root/"prior/chexzero-nih-archive001-results.json").read_bytes())["checkpoint_sha256"]
    pinned_ensemble=json.loads((a.root/"prior/chexzero-ensemble-nih-archive001-results.json").read_bytes())["ensemble_artifact_sha256"]
    if digest(members_path)!=pinned_ensemble:
        raise ValueError("Ensemble manifest differs from historical run.")
    observed={}
    cache=build_chex_cache() if a.cache_chex else None
    for member in members:
        checkpoint=member["sha256"]
        filename=member["filename"]
        observed[checkpoint]=evaluate("chex_"+checkpoint,checkpoint,pinned_ensemble,
            lambda:CheXzeroModel(a.root/"chex/source",a.root/"chex/weights"/filename,checkpoint,
                                device=device,threads=a.threads),chex_cache=cache)
    outputs["chexzero_single"]=observed[single]
    outputs["chexzero_published_ensemble_10"]=[
        [fsum(source[i][j] for source in observed.values())/len(observed) for j in range(5)] for i in range(len(rows))]
    for name,values in outputs.items():
        save(a.output/(name+"-keyed.json"),dict(cohort_sha256=a.sha256,
            records=[dict(source_image_sha256=k,derivative_sha256=d,scores=v) for k,d,v in zip(keys,derivatives,values)]))
    save(a.output/"complete.json",dict(images=len(rows),patients=2792,cohort_sha256=a.sha256,
                                      members=members,total_wall_seconds=perf_counter()-started,
                                      device=device,jpeg_inventory_sha256=jpeg_identity,libjpeg=Image.core.jpeglib_version))
if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    for name in ("cohort","images","jpeg","output","root"):
        cli.add_argument(name,type=Path)
    cli.add_argument("sha256")
    cli.add_argument("--device",default="cuda:0")
    cli.add_argument("--batch",type=int,default=64)
    cli.add_argument("--threads",type=int,default=8)
    cli.add_argument("--cache-chex",action="store_true")
    cli.add_argument("--resume-source-sha256")
    main(cli.parse_args())
