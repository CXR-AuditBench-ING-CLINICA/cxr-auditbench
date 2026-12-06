"""Load hash-pinned upstream Python definitions for the exact XRV architecture."""
import ast
from collections import OrderedDict
from hashlib import sha256
from types import SimpleNamespace
from typing import List

def need(ok, message):
    if not ok:
        raise ValueError(message)


PIN = {
    "models": "3d359ee39db33ae4f9633d7cccc0756f63ad8e38b6d018776c5c2c18a0553af8",
    "utils": "428158b8aeff4e1d71b5589c725808185a718998947ea6fde59eb76eace5c440",
    "datasets": "274b93f9957f1e8da7491c3e3be7e0bd78c046deb382ec5afe0f1b699a7a5e76",
}
def _units(root, key, symbols, context, select_metadata=False):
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
    import numpy as np
    import torch

    util=_units(root,"utils",{"normalize","fix_resolution","warn_normalization"},
               {"np":np,"torch":torch,"warning_log":{}})
    ds=_units(root,"datasets",{"XRayCenterCrop"},{"np":np})
    modules=_units(root,"models",{"_DenseLayer","_DenseBlock","_Transition","DenseNet","op_norm"},
                  {"np":np,"torch":torch,"nn":torch.nn,"F":torch.nn.functional,
                   "OrderedDict":OrderedDict,"List":List,"utils":SimpleNamespace(**util),
                   "datasets":SimpleNamespace(default_pathologies=[None]*18),"model_urls":{}},True)
    return modules, util, ds["XRayCenterCrop"]()
