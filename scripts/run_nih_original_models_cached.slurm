#!/bin/bash
set -euo pipefail
umask 077
root="$1"
prev="$2"
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
module load pytorch/2.2
scratch=$(mktemp -d "${SLURM_TMPDIR:-${TMPDIR:-/tmp}}/nih-originals.XXXXXXXX")
trap 'rm -r -- "$scratch"' EXIT
cd "$root"
sha256sum -c code-cached.sha256
sha256sum -c predecessor-results.sha256
sha256sum -c wheel-transfer.sha256
python -m pip install --no-index --no-deps --target "$scratch/deps" "$root"/deps/*.whl
export PYTHONPATH="$root/code-cached/src:$scratch/deps"
python -c "import torch, torchvision, transformers, PIL; print(torch.__version__,torchvision.__version__,transformers.__version__,PIL.__version__,torch.cuda.get_device_name(0))"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
mkdir "$scratch/png"
(
  cd "$prev/frozen-official-test"
  sha256sum -c frozen-bundle.sha256
)
(
  cd "$prev/acquisition/local-stage"
  for part in 001 002 003 004 005 006 007; do
    sha256sum -c "archive-$part.sha256"
    tar -xf "archive-$part.tar" -C "$scratch/png"
  done
  sha256sum -c pack-008-009-010-011-012.sha256
  tar -xf pack-008-009-010-011-012.tar -C "$scratch/png"
)
cohort="$prev/frozen-official-test/cohort.jsonl"
python -B "$root/code-cached/scripts/run_nih_original_models.py" "$cohort" "$scratch/png" "$scratch/jpeg" "$root/results" "$root" \
  35157ed38ac7f77d9a720773337515a1557c30d71bd2864448e003c0be5056b8 --cache-chex --resume-source-sha256 6e301502a2c90e2eabfdc61ede8da6e66a5d5177ff799d6b8e9a0560d9843044
(cd "$root/results" && sha256sum complete.json *-keyed.json > deliverable.sha256)
