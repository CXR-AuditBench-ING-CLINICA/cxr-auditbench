"""Synthetic PNG16 diagnostic; never loads model artifacts."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters.torchxrayvision import preprocess_xrv_png16


SIZES = [(227, 225), (228, 226), (259, 257), (450, 448), (450, 447), (451, 449), (511, 509)]
REFERENCE_ATOL = .03


def main():
    rng = np.random.default_rng(20261206)
    torch.set_num_threads(1)
    rows = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "synthetic.png"
        for height, width in SIZES:
            checker = (np.indices((height, width)).sum(axis=0) % 2 * 65535).astype(np.uint16)
            noise = rng.integers(0, 65536, (height, width), dtype=np.uint16)
            for pattern, pixels in (("checkerboard", checker), ("full_range_seeded_noise", noise)):
                Image.fromarray(pixels).save(path)
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                tensor = preprocess_xrv_png16(path, expected_sha256=digest).numpy()[0]
                size = min(height, width)
                y0, x0 = height // 2 - size // 2, width // 2 - size // 2
                crop = pixels[y0:y0+size, x0:x0+size].astype(np.float64)
                # Exact integer-scaled tent weights. Numerator denominator are
                # independent of PyTorch's coordinates and border implementation.
                center_numerator = (2*np.arange(224) + 1)*size - 224
                distance_numerator = abs(center_numerator[:, None] - 448*np.arange(size))
                radius_numerator = max(448, 2*size)
                weights = np.maximum(0, radius_numerator - distance_numerator).astype(np.float64)
                weights /= weights.sum(axis=1, keepdims=True)
                ideal = (weights @ crop @ weights.T) * (2048/65535) - 1024
                normalized = (crop * (2048/65535)) - 1024
                fp64 = torch.nn.functional.interpolate(
                    torch.tensor(normalized)[None, None], size=(224, 224),
                    mode="bilinear", antialias=True, align_corners=False,
                )[0, 0].numpy()
                difference = abs(tensor - ideal)
                rows.append(dict(shape=[height, width], pattern=pattern, fixture_sha256=digest,
                                 max_fp32_abs=float(np.max(difference)),
                                 p99_fp32_abs=float(np.quantile(difference, .99)),
                                 pixels_over_prespecified_atol=int(np.sum(difference > REFERENCE_ATOL)),
                                 max_fp64_abs=float(np.max(abs(fp64-ideal)))))
    print(json.dumps(dict(scope="synthetic preprocessing diagnosis only", torch=torch.__version__,
                          numpy=np.__version__, atol=REFERENCE_ATOL,
                          all_pairs_within_atol=all(row["pixels_over_prespecified_atol"] == 0 for row in rows),
                          cases=rows), indent=2))


if __name__ == "__main__":
    main()
