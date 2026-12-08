# Adaptadores

This layer normalizes inference interfaces and cohort reading. Each adapter declares versions, expected inputs, outputs and dependencies. It does not solve lineage or eligibility: these decisions come from the records and the validated configuration.

chexpert.py implements the original CheXpert CSV inspection and the link of files by explicit keys. Your contract and use are in docs/CHEXPERT_ADAPTER.md. Keep reference by study, states inciertos/no and summaries without routes or identifiers.

`image_audit.py` and `cohort_manifest.py` retain the existing JPEG contract and also support PNG grey 16 bits by explicit declaration. The tests use synthetic images. This format support does not create a PadChest cohort or authorize processing of your data.

`torchxrayvision.py` builds the models `mimic_ch`/`mimic_nb` from the fixed source, requires the revised nativo-canonical map and loads a local checkpoint `safetensors` with `strict=True`. Produces `sigmoid(logit)` The loader of official weights and the conversion to safetensors are not implemented; they must be resolved in an isolated environment and only after a review of the origen/licencia.

The runner has local routes for XRV and the ten-member CheXzero ensemble, in addition to CheXzero's historical individual checkpoint. These routes and transformations are not yet validated with official weights or numerical parity. PadChest reader and the approved contract to convert his PNG16 source to JPEG for CheXzero are still pending.
