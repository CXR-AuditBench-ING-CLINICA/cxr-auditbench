# Contrato ejecutable de CheXzero — 9 de noviembre de 2026

La carpeta pública enlazada por los autores se pudo enumerar mediante su HTML. Contiene diez checkpoints .pt. Se fijó **best_64_0.0001_original_16000_0.861.pt** como candidato explícito para una prueba de ingeniería de un solo modelo. La elección no se basa en escoger la mayor cifra del nombre y no reproduce el ensemble del artículo.

## Identidad y descarga

- Fuente original: [README del laboratorio](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/README.md).
- Carpeta de pesos: https://drive.google.com/drive/folders/1makFLiEMbSleYltaRxw81aBhEDMpVwno
- File ID del candidato: **1YCV_8fHTBzMMX3DKzhsBLK4Czrp03ju-**.
- URL pública de descarga comprobada por cabeceras: https://drive.usercontent.google.com/download?id=1YCV_8fHTBzMMX3DKzhsBLK4Czrp03ju-&export=download&authuser=0&confirm=t
- Content-Disposition devuelve el nombre esperado y Content-Length declara **353,548,709 bytes**; Content-Type es application/octet-stream.
- El archivo recuperado de 353,548,709 bytes tiene SHA-256 **8f5f2679d205476b2e8f8c5112d010008b85ee3d17286cf4d301e50857282006**. Esta huella se calculó tras la descarga y fija la identidad local; no es una firma publicada por los autores. La inspección tensorial y arquitectura se comprueban durante carga restringida.

La recuperación posterior de pesos se documentó en el manifiesto local checkpoints/chexzero/download-manifest.json y su procedencia publicable en registry/sources/chexzero-engineering.json. La inspección tensorial pertenece al manifiesto de ejecución.

## Fuente del modelo y tokenizer

CheXzero incluye su fork de CLIP como módulos raíz del mismo commit: model.py, clip.py y simple_tokenizer.py. No existe una carpeta clip con __init__.py en ese árbol. Los archivos oficiales consultados se conservaron localmente bajo checkpoints/chexzero-source/pinned/, con SHA-256 y Git blob SHA en source-manifest.json.

El BPE bpe_simple_vocab_16e6.txt.gz pertenece al mismo commit. Se recuperó el binario y se comprobó su Git blob SHA **7b5088a527f720063f044eb928eee315f63b2fc0**. Sus 1,356,917 bytes tienen SHA-256 **924691ac288e54409236115652ad4aa250f48203de50a9e4722a6ecd48d6804a**.

[model.build_model](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/model.py) infiere la arquitectura desde shapes del state_dict y carga sus pesos. Esto permite evitar clip.load, que descargaría un checkpoint base adicional. Es válido solo si el archivo recuperado resulta un state_dict completo y compatible. El constructor convierte capas a FP16; para la primera ejecución CPU se debe convertir de nuevo con float(), mantener eval() y registrar el dispositivo y runtime.

SimpleTokenizer puede usarse directamente, conservando el algoritmo oficial de tokenize: SOT, tokens del texto y EOT, relleno con ceros y context_length **77**. Sus dependencias directas son ftfy y regex; el archivo del BPE fija el vocabulario. No se necesita otro modelo lingüístico.

## Contrato de píxeles

La ruta oficial no utiliza el preprocesador estándar de CLIP. [data_process.py](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/data_process.py) hace lo siguiente:

1. Decodifica con OpenCV y convierte BGR a RGB.
2. Redimensiona con PIL ANTIALIAS, equivalente al enum LANCZOS moderno, manteniendo aspecto: el lado mayor pasa a 320 y cada dimensión se calcula con int(), truncando.
3. Centra la imagen sobre un canvas negro PIL de modo L y tamaño 320 × 320; el paste convierte a escala de grises.
4. Guarda esos valores en HDF5 bajo la clave cxr.

[zero_shot.py](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/zero_shot.py) repite el plano gris en tres canales, convierte a tensor y normaliza en escala 0–255 con media **101.48761** y desviación **83.43944**. Después aplica Resize a 224 con interpolación BICUBIC sobre el tensor.

Las dependencias históricas fijaban torchvision 0.11.3. Su [implementación tensorial](https://github.com/pytorch/vision/blob/v0.11.3/torchvision/transforms/functional_tensor.py) convierte antialias=None en False y usa align_corners=False para bicúbica. Al adaptar a torchvision moderno se debe especificar antialias=False, registrar la adaptación y verificarla con un ejemplo sintético de referencia. Normalizar como imagen CLIP estándar o aplicar directamente el resize PIL a 224 cambia el contrato.

## Prompts y scores

El [notebook fijado](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/notebooks/zero_shot.ipynb) define el par **("{}", "no {}")** y context_length 77. Los cinco nombres del experimento inicial son Atelectasis, Cardiomegaly, Consolidation, Edema y Pleural Effusion, conservando texto y capitalización.

La ruta run_softmax_eval normaliza embeddings y devuelve exp(cos_pos)/(exp(cos_pos)+exp(cos_neg)). No aplica logit_scale ni multiplica las similitudes por 100 en esa ruta. Ese resultado se registra como score del modelo; la transformación no demuestra calibración clínica. El ensemble promedia las predicciones de checkpoints; una corrida con uno solo debe declararse como tal.

## Licencia y carga

LICENSE declara MIT para el software del laboratorio y NOTICE conserva la atribución MIT de OpenAI. El README anuncia los checkpoints para inferencia pública, pero no se encontró un documento separado de licencia por peso. Se registra ese límite sin inferir permiso de redistribución de los binarios. No apareció una restricción adicional en el listado público consultado.

Para inspeccionar un checkpoint tensorial se usará torch.load con map_location="cpu" y weights_only=True, seguido de validación del tipo y claves. La [documentación de serialización de PyTorch](https://docs.pytorch.org/docs/2.15/notes/serialization.html) distingue esta carga restringida de la ejecución de objetos Python arbitrarios. Si el archivo no es compatible con esa ruta, debe inspeccionarse el motivo; no se cambia silenciosamente a deserialización sin restricciones.

El código oficial utiliza CPU en load_clip y su predict convierte a NumPy. Una adaptación MPS exige transferir explícitamente los resultados a CPU antes de NumPy y registrar la diferencia. La disponibilidad y equivalencia numérica en MPS no se establecen por la lectura del código.

## Alcance

CheXpert valid participó en desarrollo/selección. Este contrato prepara una ejecución de ingeniería sobre datos de desarrollo. No establece independencia externa, rendimiento clínico ni reproducción completa del artículo.
