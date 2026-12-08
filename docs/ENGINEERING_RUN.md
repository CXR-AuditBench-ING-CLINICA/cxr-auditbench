# First execution of engineering

The configs/chexzero-chexpert-valid-engineering.yaml protocol prepares a local CheXzero execution on the front images of CheXpert valid. The file must contain the SHA-256 of the checkpoint obtained before running. A pending marker blocks the run.

The cohort is fixed before predictions: 234 audited images, selection of their front 202, coverage of the 200 studies and 200 patients, and a mean of scores per study. No cases are selected by label or used as a substitute for the 500 study test.

## Contrato

The configuration requires status frozen, purpose development_engineering and independent_external_claim fail. CSV and image audit hashes must match the local copy. All images are decoded, duplicate content rejected and complete front coverage verified. The model receives the expected hash of each JPEG and must be checked when reading the bytes for inference.

CheXpert valid participated in the development of CheXzero. The results are engineering observations on development data. They do not establish independent external validation, clinical safety, comparison between models or replication of the published ensemble.

Scores are the estimates of positivo/negativo softmax without scale factor. AUROC, average precision, Brier and ECE are reported for 10 bins per find. Brier/ECE's use declares the estimation semantics; it does not presuppose it is calibrated. The uncertainty is marked as not_estimated: no fictitious confidence intervals are created.

## API

run_engineering receives routes for configuration, local connection of the dataset, checkpoint, official source, new results directory and private password of pseudonyms. The results directory must be new; an existing directory is not overwritten. New executions emit `engineering-run-0.4.0` manifests, record the maximum RSS process and, when using CUDA, the maximum asignada/reservada memory reported by PyTorch. Time and memory are operational data, not a clinical performance assessment.

The CLI also requires `--approved-protocol-sha256`: it is the SHA-256 of the exact bytes of the frozen protocol, obtained with `protocol validate`. It is compared before opening the location of the dataset or construir/cargar model. Changing a byte requires revision and approval of the new digest.

Install optional units:

    uv sync --frozen --extra inference
    uv run --no-sync python scripts/fetch_chexzero_sources.py

The script recovers only five small official files set to commit and SHA-256, retaining LICENSE and NOTICE. Checkpoint is obtained from the public link documented in docs/research/CHEXZERO_EXECUTION_2026-11-09.md and must be checked against the protocol hash before loading it.

Run from the root:

    uv run --no-sync cxr-auditbench run engineering \
      --config configs/chexzero-chexpert-valid-engineering.yaml \
      --checkpoint checkpoints/chexzero/best_64_0.0001_original_16000_0.861.pt \
      --approved-protocol-sha256 <protocol_sha256> \
      --output runs/chexzero-valid-engineering-01

The local connection and the model source use the documented default routes. For another installation are provided --location and --source-dir. No clip.load is used or additional base weights are downloaded: the model is built from the complete checkpoint with torch.load (weights_only = True).

The local connection is data/local-chexpert.json, ignored by Git. The patient routes and the original identifiers are kept in memory. The tables export HMAC of image, study and patient with a random key of 32 bytes preserved locally and with private permits. To keep that key is necessary to rebuild the same pseudonyms.

## Primary comparison of MVP

The two executions are prepared separately with the same pseudonyms and label contract key. The runner verifies the hash of each representation and retains the hash of origin declared in the cohort builder manifesto. The loader does not authenticate that statement against a second copy of the original; that relationship must be generated and preserved in the authorized preparation `cxr-auditbench benchmark compare` on the complete directories; does not invoke models or open X-rays, but does read saved predictions and calculates the paired bootstrap [PRIMARY _ BENCHMARK _ COMPARISON.md](PRIMARY_BENCHMARK_COMPARISON.md).

## Evidence produced

- configuration.yaml: exact bytes of the configuration used for your hash.
- configuration.json: legible representation of the contract.
- data- audit.json: aggregate audit of decoding, identity and cohorts.
- image-predictions.jsonl: scores and image references with pseudonyms.
- study-predictions.jsonl: mean per study and links to image cases.
- metrics.json: descriptive metrics by finding and denominators.
- report.md: local table of results, scope and limits.
- run- manifest.json: configuration hashes, checkpoint, sources and artifacts, software versions, seed, device and times.

If the inference fails, the directory retains a healthy failure record. SIGTERM, SIGHUP and Ctrl + C are converted into `interrupted` state when Python can process the signal; a forced termination can leave the manifest in `running`. The analyzer only accepts `complete` state. There is no resumption: it retains the partial directory and uses a new destination to retry. No exceptions of bookstores that can contain routes or identifiers are serialized. The results, weights, key and data are kept out of Git.

The runtime_seconds field measures inference, aggregation and evidence generation; it excludes the preparation of the dataset and the load of the model. It does not amount to end-to-end latency or to a clinical measure of operational performance.
