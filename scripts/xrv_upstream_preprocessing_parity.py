"""Compare exact pinned XRV preprocessing units, the adapter and a FP64 oracle."""
import argparse
import ast
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from PIL import Image
from skimage.io import imread
import torch

from cxr_auditbench.adapters.torchxrayvision import preprocess_xrv_png16


PIN = "be1cefcc4967c1143520070fb7d760dc3d485e07"
SOURCE = {
    "xrv-utils.py": ("428158b8aeff4e1d71b5589c725808185a718998947ea6fde59eb76eace5c440",
                     {"normalize", "fix_resolution"}),
    "xrv-datasets.py": ("274b93f9957f1e8da7491c3e3be7e0bd78c046deb382ec5afe0f1b699a7a5e76",
                        {"XRayCenterCrop"}),
}
ATOL = .03


def load_units(root):
    namespace = {"np": np, "torch": torch, "warning_log": {}}
    for name, (expected, symbols) in SOURCE.items():
        raw = (root / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("Pinned XRV source blob digest mismatch.")
        tree = ast.parse(raw)
        parts = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in symbols]
        if {node.name for node in parts} != symbols:
            raise ValueError("Required original XRV preprocessing units are unavailable.")
        exec(compile(ast.Module(body=parts, type_ignores=[]), name, "exec"), namespace)
    return namespace


def summary(left, right):
    absolute = np.abs(left.astype(np.float64) - right)
    return {"max": float(absolute.max()), "p95": float(np.quantile(absolute, .95)),
            "p99": float(np.quantile(absolute, .99)), "pixels_over_atol": int((absolute > ATOL).sum())}


def fixture(rng, h, w, pattern):
    y, x = np.indices((h, w))
    if pattern == "checkerboard":
        data = ((x + y) % 2) * 65535
    elif pattern == "noise":
        data = rng.integers(0, 65536, (h, w))
    elif pattern == "smooth_ramp":
        data = (65535 * (x/(w-1) + y/(h-1)) / 2).round()
    else:
        # Stylized geometry only: attenuation fields with a central high-density
        # region, bilateral smooth regions, faint periodic texture and noise.
        a, b = (x-w/2)/(w/2), (y-h/2)/(h/2)
        data = (28000 + 20000*np.exp(-(a/.23)**2-(b/.68)**2)
                - 15000*np.exp(-((np.abs(a)-.45)/.23)**2-(b/.75)**2)
                + 1800*np.cos(b*36)*np.exp(-a*a/2) + rng.normal(0, 130, (h, w)))
    return np.clip(data, 0, 65535).astype(np.uint16)


def run(root):
    upstream = load_units(root)
    torch.set_num_threads(1)
    rng = np.random.default_rng(20261206)
    shapes = [(224, 224), (228, 226), (225, 227), (450, 448), (257, 221), (513, 511)]
    cases = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "synthetic.png"
        for height, width in shapes:
            for pattern in ("checkerboard", "noise", "smooth_ramp", "stylized_attenuation"):
                Image.fromarray(fixture(rng, height, width, pattern)).save(path)
                start = perf_counter()
                decoded = imread(path)
                normalized = upstream["normalize"](decoded, 65535, reshape=True)
                cropped = upstream["XRayCenterCrop"]()(normalized)
                with redirect_stdout(io.StringIO()):
                    actual_a = upstream["fix_resolution"](torch.from_numpy(cropped), 224, "synthetic")[0, 0].numpy()
                upstream_s = perf_counter() - start
                start = perf_counter()
                actual_b = preprocess_xrv_png16(path, expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest()).numpy()[0]
                adapter_s = perf_counter() - start
                with Image.open(path) as image:
                    decoded_b = np.array(image)
                normalized_b = ((torch.from_numpy(decoded_b.astype(np.float32)) / 65535) * 2 - 1) * 1024
                start = perf_counter()
                side = min(height, width)
                y, x = height//2-side//2, width//2-side//2
                raw_crop = decoded_b[y:y+side, x:x+side].astype(np.float64)
                centers = (2*np.arange(224) + 1) * side - 224
                distances = abs(centers[:, None] - 448*np.arange(side))
                radius = max(448, 2*side)
                weights = np.maximum(0, radius-distances).astype(np.float64)
                weights /= weights.sum(axis=1, keepdims=True)
                oracle = (weights @ raw_crop @ weights.T) * (2048/65535) - 1024
                oracle_s = perf_counter() - start
                cases.append({
                    "shape": [height, width], "pattern": pattern, "encoded_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "decoded_min": int(decoded.min()), "decoded_max": int(decoded.max()),
                    "decoded_dtypes": [str(decoded.dtype), str(decoded_b.dtype)],
                    "decoded_differences": int(np.count_nonzero(decoded != decoded_b)),
                    "normalization": summary(normalized[0], normalized_b.numpy()),
                    "crop": {"origin_yx": [y, x], "side": side,
                             "agreement": bool(np.array_equal(cropped[0], normalized_b[y:y+side, x:x+side].numpy()))},
                    "upstream_vs_adapter": summary(actual_a, actual_b),
                    "upstream_vs_oracle": summary(actual_a, oracle),
                    "adapter_vs_oracle": summary(actual_b, oracle),
                    "runtime_seconds": [upstream_s, adapter_s, oracle_s],
                })
    return dict(pinned_xrv_commit=PIN, source_blobs={name: row[0] for name, row in SOURCE.items()},
                atol=ATOL, runtime_order=["upstream_decode_and_transform", "adapter_with_integrity_audit", "oracle_after_decode"],
                precision=["FP32", "FP32", "FP64"], torch=torch.__version__, numpy=np.__version__,
                cases=cases, scope="synthetic PNG16 preprocessing; contains no checkpoints or real images")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pinned_source", type=Path)
    arguments = parser.parse_args()
    print(json.dumps(run(arguments.pinned_source), indent=2, allow_nan=False))
