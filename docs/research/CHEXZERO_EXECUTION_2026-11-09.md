# Contrato ejecutable de CheXzero — 9 de noviembre de 2026

The public folder linked by the authors could be listed using their HTML. It contains ten checkpoints .pt. It was set **best_64_0.0001_original_16000_0.861.pt** as an explicit candidate for a single model engineering test. The choice is not based on choosing the highest number of the name and does not reproduce the article ensemble.

## Identidad y descarga

- Original source: [Laboratory README](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/README.md).
- Carpeta de pesos: https://drive.google.com/drive/folders/1makFLiEMbSleYltaRxw81aBhEDMpVwno
- File ID of the candidate: **1YCV _ 8fHTBzMMX3DKzhsBLK4Czrp03ju-**.
- Public download URL checked by header: https://drive.usercontent.google.com/download?id=1YCV_8fHTBzMMX3DKzhsBLK4Czrp03ju-&export=download&authuser=0&confirm=t
- Content-Disposition devuelve el nombre esperado y Content-Length declara **353,548,709 bytes**; Content-Type es application/octet-stream.
- The recovered 353,548,709 bytes file has SHA-256 **8f5f2679d205476b2e8f8c512d010008b85e3d17286cf4d301e50857282006**. This print was calculated after the download and set the local identity; it is not a signature published by the authors. Tensory inspection and architecture are checked during restricted load.

The subsequent recovery of weights was documented in the local checkpoints/chexzero/download-manifest.json manifesto and its publicable provenance in registry/sources/chexzero-engineering.json.. Tensorial inspection belongs to the execution manifesto.

## Model source and tokenizer

CheXzero includes your CLIP fork as root modules of the same commit: model.py, clip.py and simple _ okenizer.py. There is no clip folder with _ _ init _ _ .py on that tree. Official files consulted were kept locally low checkpoints/chexzero-source/pinned/, with SHA-256 and Git blob SHA in source-manifest.json.

The BPE bpe_simple_vocab_16e6.txt.gz belongs to the same commit. The binary was recovered and its Git blob SHA **7b5088a527f720063f044eb928eeeee315f63b2fc0** * The 1,356,917 bytes have SHA-256 ** 924691ac288e54409236115652ad4222500f48203de50a9476dd4d480a *.

[model. build_model](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/model.py) inhale the architecture from state_dict shapes and load its weights. This allows you to avoid clip.load, which would download an additional base checkpoint. It is valid only if the recovered file is a complete and compatible state_dict. The builder converts layers to FP16; for the first CPU execution it must be converted back to float (), keep eval () and record the device and run time.

SimpleTokenizer can be used directly, by preserving the official tokenize algorithm: SOT, text tokens and EOT, filled with zeros and context_length **77**. Its direct dependencies are ftfy and regex; the BPE file sets the vocabulary. No other language model is needed.

## Pixel contract

The official route does not use the standard CLIP preprocessor. [data_process.py](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/data_process.py) does the following:

1. Decode with OpenCV and convert BGR to RGB.
2. Redimensione with PIL ANTIALIAS, equivalent to the modern LANCZOS enum, maintaining appearance: the larger side passes to 320 and each dimension is calculated with int (), truncating.
3. Focus the image on a black PIL L-mode and size 320 × 320; the paste converts to grey scale.
4. Guarda esos valores en HDF5 bajo la clave cxr.

[zero_shot.py](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/zero_shot.py) repeats the grey plane in three channels, converts to tensor and normalizes in scale 0 - 255 with mean * 101.48761 **and deviation** 83.43944 **. Then it applies Resize to 224 with BICUBIC interpolation over the tensor.

The historical units set 0.11.3 torchvision. Its [tensorial implementation](https://github.com/pytorch/vision/blob/v0.11.3/torchvision/transforms/functional_tensor.py) converts antialias = None into Fasse and uses align_corners = Fasse for bicubic. When adapting to modern torchvision it must be specified antialias = Fasse, record the adaptation and verify it with a synthetic reference example. Standardize as standard CLIP image or apply the PIL resize directly to 224 changes the contract.

## Prompts y scores

The [fixed notebook](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/notebooks/zero_shot.ipynb) defines the pair **("{}," "no {})** and context_length 77. The five names of the initial experiment are Atelececstasy, Cardiomegaly, Consolidation, Edema and Pleural Efusion, retaining text and capitalization.

The run_softmax_eval route normalizes embeddings and returns exp (cos_pos) / (exp (cos_pos) + exp (cos_neg). It does not apply logit_scale or multiply the similarities by 100 on that route. This result is recorded as a model score; the transformation does not show clinical calibration. The average ensemble of the checkpoints predictions; a run with only one should be declared as such.

## License and loading

LICENSE declares MIT for laboratory software and NOTICE retains OpenAI's MIT attribution. README announces the checkpoints for public inference, but no separate license document was found. This limit is recorded without inferring a binary redistribution permit. No additional restriction appeared in the public list consulted.

To inspect a tensorial checkpoint, torch.load will be used with map_location = "cpu" and weights_only = True, followed by type and key validation. The [PyTorch serialization documentation](https://docs.pytorch.org/docs/2.15/notes/serialization.html) distinguishes this restricted load from the execution of arbitrary Python objects. If the file is not compatible with that route, the motive must be inspected; it is not silently changed to unrestricted deerialization.

The official code uses CPU in load_clip and its predict converts to NumPy. A MPS adaptation requires explicit transfer of the results to CPU before NumPy and record the difference. The numerical availability and equivalence in MPS are not established by the reading of the code.

## Scope

CheXpert valid participated in desarrollo/selecci on. This contract prepares an engineering execution on development data. It does not establish external independence, clinical performance or complete reproduction of the article.
