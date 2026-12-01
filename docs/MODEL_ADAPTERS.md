# Adaptadores de modelos

## MVP propuesto: CheXzero y TorchXRayVision

| Adaptador | Contrato local | Entrada/salida | Estado |
| --- | --- | --- | --- |
| `CheXzeroEnsembleModel` | Diez nombres de miembro fijados; valida un manifiesto local con el SHA-256 de cada archivo; promedia las diez salidas prompt positivo/negativo. Mantiene un miembro cargado a la vez. | JPEG; softmax prompt sin escalar; el promedio no se declara calibrado. | Ruta del runner integrada, sin pesos staged ni paridad numérica. La conversión de PNG16 de PadChest a JPEG no está decidida ni implementada. |
| `TorchXRayVisionModel` | Variantes `mimic_ch` y `mimic_nb`; carga tensor-only estricta y mapa uno-a-uno con huella canónica. | PNG monocromático unsigned 16-bit; contrato de normalización, centro-crop y resize fijado al commit registrado; sigmoid de logits nativos. | Ruta del runner y transform integrados localmente; checkpoint seguro, mapa clínico y paridad siguen pendientes. |

La lista de nombres y la agregación del ensemble están anotadas con las fuentes fijadas en `registry/sources/models.json`. Los nombres no prueban que los binarios locales correspondan a los artefactos publicados. El hash que se fija en la plantilla del ensemble corresponde al manifiesto exacto de los diez nombres y hashes. `mimic_ch` es el candidato primario y `mimic_nb` una sensibilidad propuesta, aún sin firma.

Las plantillas relacionadas son [manifiesto de miembros CheXzero](../configs/chexzero-ensemble-members.template.json), [política de selección PadChest](../configs/padchest-selection-policy.template.yaml), [protocolo CheXzero ensemble](../configs/chexzero-ensemble-padchest.template.yaml), [XRV mimic_ch](../configs/xrv-mimic-ch-padchest.template.yaml) y [comparación primaria](../configs/benchmark-comparison.template.yaml). Todas permanecen `template` y contienen valores pendientes; no se pueden congelar ni ejecutar tal como están.

## Adaptadores preparados: MedCLIP y CXR-CLIP

Los adaptadores contienen construcción real de arquitectura, carga estricta de pesos y preprocesamiento específico por modelo. **No se ha descargado, cargado ni ejecutado ningún checkpoint oficial.** Las pruebas usan bytes sintéticos y módulos stub; no prueban rendimiento clínico ni compatibilidad de un binario real. Los ejemplos permanecen `draft` y bloquean la construcción del modelo.

| Adaptador | Variante preparada | Salida nativa de este contrato | Estado de validación |
| --- | --- | --- | --- |
| `MedCLIPModel` | MedCLIP ResNet50 + Bio_ClinicalBERT | Similitudes escaladas, `probabilities=False`, `scaled_similarity_logits` | Contratos y fallos comprobados con stubs |
| `CXRClipModel` | CXR-CLIP ResNet50, candidato `r50_m.tar` | Softmax binario entre prompts negativo/positivo, `probabilities=True`, `binary_prompt_softmax` | Contratos y fallos comprobados con stubs |

Swin, modelos fine-tuned, ensembles de checkpoints y localización no están implementados en estos dos adaptadores. Las etiquetas, en orden, son `Atelectasis`, `Cardiomegaly`, `Consolidation`, `Edema`, `Pleural Effusion`.

## Interfaz del runner

```python
model = MedCLIPModel(  # o CXRClipModel
    checkpoint_path=checkpoint_path,
    checkpoint_sha256=frozen_checkpoint_sha256,
    asset_config=frozen_asset_config_path,  # también admite un mapping
    device="cpu",  # o cuda / cuda:0; elección explícita
    threads=4,
)
# Solo durante una ejecución autorizada en el entorno seleccionado (GPU local o clúster):
scores = model.predict_images(paths, expected_sha256=frozen_image_sha256)
```

El constructor no es un preflight: cuando se invoque en el futuro, cargará el checkpoint y preparará embeddings de texto. El preflight del proyecto debe leer y verificar contratos sin construir estos modelos. Importar los módulos no importa torch/transformers, no lee imágenes y no carga pesos. `source_hashes` registra SHA-256 del contrato, archivos HF locales, archivos oficiales relevantes y código nativo del adaptador; el runner debe conservar además el hash externo del YAML antes de construir el modelo. `checkpoint_sha256`, `labels`, `probabilities` y `score_semantics` forman parte de la interfaz.

Se aceptan `cpu`, `cuda` y `cuda:<índice>`, sin detección automática ni fallback. Un dispositivo solicitado pero ausente produce un error. Los errores no exponen nombres de imágenes ni identificadores clínicos.

## Assets offline y fases de preparación

1. **Congelar procedencia.** Copiar el ejemplo correspondiente de `configs/models/`, mantener `status: draft`, identificar el checkpoint concreto, sus términos y su procedencia. La revisión documental existente está en `registry/sources/models.json`; la relación modelo/dataset sigue siendo una decisión del registro, no del adaptador.
2. **Preparar assets en una estación autorizada, en una tarea futura.** Disponer del repositorio oficial en el commit indicado y de config/tokenizer de `emilyalsentzer/Bio_ClinicalBERT` a una revisión exacta. Los workers de cómputo reciben archivos locales, sin descargas automáticas. Esta sesión no realiza esa preparación binaria.
3. **Completar el contrato.** Fijar `asset_root`, `source_dir`, revisión HF de 40 caracteres y SHA-256 de todos los archivos de `text_encoder_dir`. Se requieren `config.json`, `tokenizer_config.json`, `vocab.txt`; si existen `special_tokens_map.json`, `tokenizer.json` u otros archivos, también deben figurar en `files`. No se permiten archivos adicionales sin huella, escapes `../` ni symlinks que salgan del directorio. El manifest `official_source_sha256` debe coincidir con las constantes revisadas del adaptador.
4. **Inspeccionar la configuración del binario, en una tarea futura.** Para CXR-CLIP, copiar el `model` completo y el `base.text_max_length` efectivos del checkpoint a `model_config` y `text_max_length`, registrar el método de inspección y establecer `checkpoint_config_verified: true`. El YAML público de entrenamiento usa 256 tokens; el contrato final debe reflejar el binario real, no asumir ese valor. Si una exportación conserva un `config` primitivo dentro del checkpoint, el adaptador compara ambas secciones relevantes con el sidecar.
5. **Cerrar entorno y contrato.** Crear y registrar un lock específico del entorno y del acelerador, resolver las condiciones de licencia y congelar el YAML como `status: frozen`. El runner verifica la huella del checkpoint y del contrato antes de construir el modelo. La autorización de ejecución y la programación en el clúster pertenecen a una fase posterior; no se realizan aquí.

Las rutas relativas de un YAML se interpretan desde su directorio. Un mapping Python necesita rutas absolutas. Los ejemplos incluyen todos los campos exigidos y placeholders explícitos; cambiar únicamente `draft` a `frozen` no los convierte en contratos válidos.

No hacen falta pesos base de ResNet/BERT adicionales en el worker: se construye la arquitectura desde `weights=None` y config local, y después se exige un checkpoint final completo con `strict=True`. Cada parámetro y buffer persistente debe quedar reemplazado. Una carga parcial aborta antes de producir embeddings o predicciones; no hay salida simulada ni fallback con inicialización aleatoria.

## Carga de checkpoints y exportación de CXR-CLIP

Los formatos preparados son un `state_dict` completo de tensores, un checkpoint CXR-CLIP con `model` tensorial y config primitiva, o un archivo `.safetensors` completo más el YAML congelado. Cualquier carga PyTorch especifica `map_location="cpu", weights_only=True`; nunca se reintenta con `weights_only=False`, `pickle`, `safe_globals` ni allowlists de objetos. La carga se hace sobre los mismos bytes cuya SHA-256 se comprobó.

Un `r50_m.tar` original puede contener `OmegaConf` u objetos que el cargador restringido no acepte. Eso es un **bloqueo explícito de formato**. La solución preferida es obtener del proveedor una exportación tensor-only y config JSON primitiva. Si el custodio decide convertir el archivo, debe hacerlo como preparación separada, revisada y aislada, conservando SHA-256 original, SHA-256 exportada, config exacta, herramienta/versión y trazabilidad entre ambos. Esa conversión no forma parte del runner ni se ha ejecutado en esta sesión. Un simple renombrado de extensión no convierte el archivo.

## Contrato numérico y preprocesamiento

**MedCLIP.** Se reproduce el `MedCLIPFeatureExtractor` de inferencia: canvas cuadrado en gris con padding negro y lado `max(224, ancho, alto)`, resize PIL bicúbico a 224, tres canales iguales y normalización `(pixel/255 - 0.5862785803043838) / 0.27950088968644304`. No se usa el transform de entrenamiento. Bio_ClinicalBERT promedia las capas 1, 2 y última y todos los tokens, incluidos los de padding; por eso cada clase se tokeniza por separado con longitud máxima 77. Los prompts se congelan explícitamente. `prompt_pooling: mean` corresponde a `PromptClassifier(ensemble=True)` y `max` a `ensemble=False`. Se usa `exp(clamp(logit_scale, 0, 4.6052))` por coseno. No se transforma esta salida en probabilidad, y el runner debe omitir Brier/ECE sobre ella. Los prompts simples del ejemplo son una elección de ingeniería; no representan por sí solos el ensemble publicado. La sustitución de `.cuda()` por `.to(device)` permite el dispositivo explícito conservando la operación numérica. [Fuente oficial del modelo](https://github.com/RyanWangZf/MedCLIP/blob/9c3396f20d5d54e4fae241b8cb06ca45848e98c9/medclip/modeling_medclip.py), [procesador](https://github.com/RyanWangZf/MedCLIP/blob/9c3396f20d5d54e4fae241b8cb06ca45848e98c9/medclip/dataset.py).

**CXR-CLIP ResNet.** Se reproduce el transform de test: JPEG convertido a RGB, `torchvision.Resize(224)` por el lado corto con interpolación PIL bilineal, `CenterCrop(224)`, `ToTensor` y normalización ImageNet. La arquitectura conserva ResNet50/SyncBatchNorm, Bio_ClinicalBERT, pooling del checkpoint y heads de proyección completos. Para cada clase se tokeniza el par exacto `["No " + clase, clase]`, se normalizan las proyecciones y se aplica softmax al coseno entre ambas columnas, reteniendo la positiva. No se multiplica por temperatura o `logit_scale`. `probabilities=True` indica una salida acotada por esa transformación; no afirma calibración. [Transforms oficiales](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/cxrclip/data/data_utils.py), [config test](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/configs/transform/default.yaml), [encoder y pooling](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/cxrclip/model/clip.py), [evaluator binario](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/cxrclip/evaluator.py).

El evaluator original aplica esa ruta binaria a determinados cohorts. Usarla para cinco etiquetas independientes de CheXpert original es una adaptación operativa que debe declararse en el protocolo. El resultado no reproduce el protocolo publicado de CheXpert5x200, que usa prompts múltiples y selección multiclase por similitud. No se debe comparar como si fueran la misma tarea.

## Entornos y límites de validación

Mantener entornos separados para CheXzero y cada familia si sus dependencias entran en conflicto. Estos puertos necesitan torch con soporte `weights_only` restringido (el proyecto exige >=2.6), torchvision compatible con esa versión de torch, transformers con `BertModel`, numpy y Pillow; `.safetensors` requiere además `safetensors`. El extra actual de CheXzero no instala por sí solo torchvision/transformers. No copiar sin revisión el entorno completo antiguo de los autores: CXR-CLIP fija torch 2.0.1 / torchvision 0.15.2 / transformers 4.26.1, mientras que el contrato actual exige carga restringida moderna. La pareja torch/torchvision y el build CUDA deben fijarse desde la [matriz oficial de versiones](https://pytorch.org/get-started/previous-versions/) y registrarse en el lock del supercomputador. [Requirements originales](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/requirements.txt).

Las pruebas de `tests/test_additional_models.py` comprueban inventario, hashes, bloqueo de contratos draft, dispositivos explícitos, flags offline de HF, `weights=None`, `weights_only=True` sin reintentos, `strict=True`, semántica de salidas y correspondencia de config del checkpoint usando stubs. No instancian modelos reales ni abren radiografías. Compatibilidad binaria, paridad numérica con el código original, GPU, memoria, rendimiento y métricas clínicas siguen sin verificarse y solo se comprobarán en una ejecución posterior autorizada.

**Licencias pendientes.** MedCLIP anuncia un clasificador BSD en `setup.py`, pero no se identificó una licencia raíz completa en el commit revisado. CXR-CLIP presenta una discrepancia: README declara CC BY-NC 4.0 y LICENSE declara CC BY-NC-SA 4.0. La preparación técnica no resuelve ni elude esos bloqueos del registro. [MedCLIP setup](https://github.com/RyanWangZf/MedCLIP/blob/9c3396f20d5d54e4fae241b8cb06ca45848e98c9/setup.py), [CXR-CLIP README](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/README.md), [CXR-CLIP LICENSE](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/LICENSE).
