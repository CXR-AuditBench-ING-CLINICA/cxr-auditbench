#!/bin/bash
set -euo pipefail
umask 077
root="$1"
previous="$2"
run="$3"
mode="${4:-profile}"
cd "$run"
sha256sum -c profile.sha256
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
module load pytorch/2.2
scratch=$(mktemp -d "${SLURM_TMPDIR:-${TMPDIR:-/tmp}}/cxr-chex-profile.XXXXXXXX")
trap 'rm -r -- "$scratch"' EXIT
(cd "$root" && sha256sum -c code-cached.sha256 && sha256sum -c wheel-transfer.sha256)
python -m pip install --no-index --no-deps --target "$scratch/deps" "$root"/deps/*.whl
export PYTHONPATH="$root/code-cached/src:$scratch/deps"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
python -B "$run/profile_chexzero_nine_ten.py" "$root" "$previous" "$scratch"     "$run/NIH_GPU_REPLAY_PROFILE.json" "$mode"
