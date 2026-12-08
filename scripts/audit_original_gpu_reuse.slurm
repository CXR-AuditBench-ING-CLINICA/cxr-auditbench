#!/bin/bash
set -euo pipefail
umask 077
root="$1"
prev="$2"
src=$(mktemp -d "${SLURM_TMPDIR:-${TMPDIR:-/tmp}}/nih-node-audit.XXXXXXXX")
trap 'rm -r -- "$src"' EXIT
module load pytorch/2.2
export PYTHONPATH="$root/code-cached/src:$src/deps" CUBLAS_WORKSPACE_CONFIG=:4096:8 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
cd "$root"
sha256sum -c wheel-transfer.sha256
python -m pip install --no-index --no-deps --target "$src/deps" "$root"/deps/*.whl
nvidia-smi --query-gpu=name,driver_version --format=csv
manifest="$prev/frozen-official-test/cohort.jsonl"
printf '%s  %s\n' 35157ed38ac7f77d9a720773337515a1557c30d71bd2864448e003c0be5056b8 "$manifest" | sha256sum -c -
python - "$manifest" "$src/list.txt" <<'PY'
import json,sys
with open(sys.argv[1]) as stream, open(sys.argv[2],"w") as out:
    for i,line in enumerate(stream):
        if i==64:
            break
        name=json.loads(line)["relative_path"]
        assert name.startswith("archive-001/images/")
        print(name,file=out)
PY
tar -xf "$prev/acquisition/local-stage/archive-001.tar" -C "$src" -T "$src/list.txt"
python -B "$root/audit/audit_original_gpu_reuse.py" "$root" "$manifest" "$src" "$root/results/cross-node-audit.json"
(cd "$root/results"; sha256sum cross-node-audit.json > cross-node-audit.sha256)
