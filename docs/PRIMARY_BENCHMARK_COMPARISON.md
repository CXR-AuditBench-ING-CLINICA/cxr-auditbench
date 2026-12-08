# Primary comparison of Benchmark

## Question and scope

The proposal for signature compares the published ensemble of ten CheXzero checkpoints with TorchXRayVision DenseNet121 `mimic_ch` in a common cohort of PadChest studies with manual reference. The candidate estimate is the difference of macro-AUROC per study, CheXzero minus XRV. The label selection, the PadChest version, the rule of view and the minimum support are still pending cli approvalnica/estadthe names in the templates do not amount to a frozen protocol.

PadChest was already evaluated in previous publications. Benchmark can estimate a matched and reproducible comparison in a shared cohort; it does not present it as a new or blind validation. The question also does not consider a causal effect of one family of models against another.

## Tour of each X-ray

```mermaid
flowchart TD
    access["Permission of the supplier and institution"] --> release["Set release, manual reference and selection rules"]
    release --> source["Original x-ray + source hash"]
    source --> xrv["Rama XRV: PNG16, fixed standardization and transformation"]
    source --> cxz["Rama CheXzero: JPEG under approved contract"]
    xrv --> inferx["XRV Inference: score sigmoid of raw logos"]
    cxz --> inferc["10 checkpoints: softmax prompt per member and a half"]
    inferx --> save["Predictions, references and hashed manifests"]
    inferc --> save
    save --> pair["Offline comparator: same image, study, patient and label"]
    pair --> estimate["Ο macro- AUROC + bootstrap per patient"]
    estimate --> card["Dimension card; no composite score"]
```

1. **Authorization and freezing of cohort.** Before reading metadata or images, the access, exact version, permitted use, derivative treatment, manual reference and custody must be documented. A front-to-face image per study is set with a deterministic rule, in addition to exclusions and resolution of duplicates. The runner requires the hash of a selection policy and exactly one front-to-front entry per study; the priorities of PA/AP, age exclusions, uncover and label policy remain unsigned.
2. **One source, two transformations.** The prepared manifesto declares the SHA-256 of each source X-ray and links both derivatives to that value; the current loader verifies the bytes of the derivative file it receives, but does not read a separate copy of the original to authenticate that declaration. The authorized preparation must produce and maintain that relationship. XRV receives 16-bit monochrome PNG and applies its normalization, central cut and resize according to the established contract. CheXzero today accepts JPEG and uses its own route of decoding, paving, and resizing. It is not approved and implemented the conversion of the original source of the Pest without a silent replacement of the equivalent.
3. **Inference separated by model.** Each execution saves scores at the image and study level, references, selection, hash of the checkpoint, source, transform, map of labels, software, seed and artifacts. CheXzero calculates the positivo/negativo prompt output in each member and averages the ten outputs. XRV applies sigmoid to raw logos to keep the order of AUROC; this output is not treated as a calibrated probability.
4. **Gathering before estimating.** The analysis opens only the saved manifests and predictions. It verifies their hash and size, that both executions declare the same set of source image hashes, view detail, estudios/pacientes/referencias, map, selection policy and primary list of labels. It aligns by keys, never by the order of the rows. The authenticity of the source hashes depends on the authorized step of preparation; if anything is missing or different, it stops the calculation.
5. **Estimate and uncertainty.** Calculates AUROC by label and its macro-mean with the same weight for each label; calculates the difference CheXzero − XRV on the same cohort. The bootstrap resamples complete patients and applies the same resampling to both models, with at least 2,000 replicates attempted. The minimum of patients, support by class and fraction of usable replicas should be fixed before freezing the protocol. Without sufficient support, the result is `INSUFFICIENT_EVIDENCE`.
6. **Interpretation and card.** The difference and its interval are reported together with denominators, support and lineage. No composite score is produced. An interval that crosses zero does not prove equivalence. The comparator may indicate whether an IC of the 95% falls within a previously justified margin, but does not perform a formal equivalence test.

## Audit States

The implemented cards use `PASS`, `WARN`, `FAIL`, `INSUFFICIENT_EVIDENCE` and `NOT_APPLICABLE`; `STOP` It's a workflow door, not a model score `PASS` only indicates that the metric meets the declared rule for that dimension. `WARN` meets the warning rule, but not the pass rule; `FAIL` is out of both. If support, interval, artifact or rule is missing, it is kept `INSUFFICIENT_EVIDENCE`. No state in itself can provide clinical safety, use permit or deployment ability.

The thresholds are not defined for this comparison. No statement of result should be assigned until scientific leaders justify and sign the rules. If a door of authorization, identity, reference or parity fails, the process stops before presenting results.

## Status of preparation

- Locally implemented: Runner routes for the CheXzero and XRV ensemble, XRV transform contract, mapas/manifiestos hashes, `engineering-run-0.4.0` manifest, key-shaped comparison and bootstrap per patient.
- Pending requirements: PadChest Reader approved, conversion of origin for CheXzero, binaries, hashes and licenses, sign-off on mappings, labels, views, and support and the policy of selection, parity test, access and custody, validation of the code and separate approval for the implementation phase.
- No models, experiments, scor analysis or X-ray reading have been performed here. `configs/` files completed in `.template.yaml` are incomplete templates and do not enable execution.

The analysis interface is `cxr-auditbench benchmark compare`; the use scheme and conditions are in [ENGINEERING_RUN.md](ENGINEERING_RUN.md). Scientific decisions for signature are in [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md).
