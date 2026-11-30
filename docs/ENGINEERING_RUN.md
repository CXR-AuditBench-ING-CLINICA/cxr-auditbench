# Primera ejecución de ingeniería

El protocolo de configs/chexzero-chexpert-valid-engineering.yaml prepara una ejecución local de CheXzero sobre las imágenes frontales de CheXpert valid. El archivo debe contener el SHA-256 del checkpoint obtenido antes de ejecutar. Un marcador pendiente bloquea el run.

La cohorte se fija antes de predicciones: 234 imágenes auditadas, selección de sus 202 frontales, cobertura de los 200 estudios y 200 pacientes, y media de scores por estudio. No se seleccionan casos por etiqueta ni se usa valid como sustituto del test de 500 estudios.

## Contrato

La configuración requiere status frozen, purpose development_engineering y independent_external_claim false. Los hashes del CSV y de la auditoría de imágenes deben coincidir con la copia local. Se decodifican todas las imágenes, se rechaza contenido duplicado y se verifica cobertura frontal completa. El modelo recibe el hash esperado de cada JPEG y debe comprobarlo al leer los bytes para inferencia.

CheXpert valid participó en el desarrollo de CheXzero. Los resultados son observaciones de ingeniería sobre datos de desarrollo. No establecen validación externa independiente, seguridad clínica, comparación entre modelos ni replicación del ensemble publicado.

Los scores son las estimaciones de softmax positivo/negativo sin factor de escala. Se informan AUROC, average precision, Brier y ECE de diez bins por hallazgo. El uso de Brier/ECE declara la semántica de la estimación; no presupone que esté calibrada. La incertidumbre se marca como not_estimated: no se crean intervalos de confianza ficticios.

## API

run_engineering recibe rutas para configuración, conexión local del dataset, checkpoint, fuente oficial, directorio nuevo de resultados y clave privada de pseudónimos. El directorio de resultados debe ser nuevo; un directorio existente no se sobrescribe.

La CLI además requiere `--approved-protocol-sha256`: es el SHA-256 de los bytes exactos del protocolo congelado, obtenido con `protocol validate`. Se compara antes de abrir la ubicación del dataset o construir/cargar el modelo. Cambiar un byte requiere revisar y aprobar el nuevo digest.

Instalar las dependencias opcionales:

    uv sync --frozen --extra inference
    uv run --no-sync python scripts/fetch_chexzero_sources.py

El script recupera únicamente cinco archivos pequeños oficiales fijados a commit y SHA-256, conservando LICENSE y NOTICE. El checkpoint se obtiene desde el enlace público documentado en docs/research/CHEXZERO_EXECUTION_2026-11-09.md y se debe verificar contra el hash del protocolo antes de cargarlo.

Ejecutar desde la raíz:

    uv run --no-sync cxr-auditbench run engineering \
      --config configs/chexzero-chexpert-valid-engineering.yaml \
      --checkpoint checkpoints/chexzero/best_64_0.0001_original_16000_0.861.pt \
      --approved-protocol-sha256 <protocol_sha256> \
      --output runs/chexzero-valid-engineering-01

La conexión local y la fuente del modelo usan las rutas predeterminadas documentadas. Para otra instalación se proporcionan --location y --source-dir. No se usa clip.load ni se descargan pesos base adicionales: el modelo se construye desde el checkpoint completo con torch.load(weights_only=True).

La conexión local es data/local-chexpert.json, ignorada por Git. Las rutas de pacientes y los identificadores originales se mantienen en memoria. Las tablas exportan HMAC de imagen, estudio y paciente con una clave aleatoria de 32 bytes conservada localmente y con permisos privados. Conservar esa clave es necesario para reconstruir los mismos pseudónimos.

## Evidencia producida

- configuration.yaml: bytes exactos de la configuración usados para su hash.
- configuration.json: representación legible del contrato.
- data-audit.json: auditoría agregada de decodificación, identidad y cohortes.
- image-predictions.jsonl: scores y referencias por imagen con pseudónimos.
- study-predictions.jsonl: media por estudio y enlaces a casos de imagen.
- metrics.json: métricas descriptivas por hallazgo y denominadores.
- report.md: tabla local de resultados, alcance y límites.
- run-manifest.json: hashes de configuración, checkpoint, fuentes y artefactos, versiones de software, seed, dispositivo y tiempos.

Si la inferencia falla, el directorio conserva un registro de fallo saneado. No se serializan excepciones de librerías que puedan contener rutas o identificadores. Los resultados, pesos, clave y datos se mantienen fuera de Git.

El campo runtime_seconds mide inferencia, agregación y generación de evidencia; excluye la preparación del dataset y la carga del modelo. No equivale a latencia de extremo a extremo ni a una medida clínica de rendimiento operativo.
