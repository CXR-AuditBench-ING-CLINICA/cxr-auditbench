# Cohortes preparadas y desafíos emparejados

El software de esta fase prepara datos de entrada para una futura ejecución en el supercomputador. No se han generado desafíos sobre imágenes clínicas ni ejecutado modelos. Las pruebas usan únicamente JPEGs sintéticos temporales. El estado de la máquina, sus credenciales y sus recursos siguen pendientes de confirmación por la institución.

## Contrato de cohorte preparada

`load_prepared_cohort(manifest_path, image_root, *, expected_manifest_sha256, labels, expected_studies=None)` devuelve `(cases, audit)`. `cases` contiene rutas resueltas e identificadores seudónimos para uso interno del runner. `audit` contiene únicamente recuentos, huellas y resultados agregados de integridad; no contiene rutas originales ni identificadores de casos, estudios o pacientes.

El manifiesto JSONL debe usar UTF-8, una fila por imagen, hasta 32 MiB y 100 000 filas. Se exige su SHA-256 antes de abrir imágenes. Cada registro admite exactamente estos campos y `boxes` opcional:

| Campo | Contrato |
|---|---|
| `case_id` | Identificador de imagen HMAC de 64 caracteres hexadecimales minúsculos, único. |
| `study_id` | Identificador de estudio con el mismo formato. |
| `patient_group_id` | Identificador de paciente con el mismo formato, estable para agrupar estudios. |
| `relative_path` | Ruta POSIX relativa bajo `image_root`, sin componentes vacíos, `.` o `..`, rutas absolutas, controles o escapes mediante enlaces. |
| `image_sha256` | SHA-256 de los bytes exactos del JPEG. |
| `view` | `frontal` o `lateral`. |
| `reference_labels` | Objeto con nombres nativos de etiquetas y valores enteros `0` o `1`; debe incluir todas las etiquetas solicitadas. No acepta incertidumbre, valores ausentes ni booleanos. |
| `boxes` | Opcional: lista de rectángulos `[x0, y0, x1, y1]` de coordenadas enteras, con borde derecho/inferior exclusivo. Deben quedar dentro de la imagen y tener área positiva. |

El formato hexadecimal no permite comprobar por sí solo que el custodio utilizó HMAC: la creación de seudónimos y la custodia de su clave permanecen bajo su responsabilidad. Este cargador no toma IDs originales y no genera seudónimos a partir de ellos.

Todas las imágenes de un estudio deben compartir paciente y todas sus referencias, incluidas las etiquetas no seleccionadas. Se rechazan casos o rutas repetidas, alias de un mismo archivo, bytes duplicados y píxeles decodificados duplicados, incluso si solo cambian los metadatos JPEG. La auditoría `image_audit.inventory_sha256` se calcula como SHA-256 del JSON de `sorted([[relative_path, encoded_sha256, decoded_sha256], ...])`, con `separators=(",", ":")` y `ensure_ascii=True`, igual que el inventario del adaptador CheXpert.

La decodificación usa `audit_jpeg`: únicamente JPEG completamente decodificable de modo `L` o `RGB`, hasta 64 MiB codificados y 64 millones de píxeles. No orienta, recorta ni normaliza imágenes. **Este contrato requiere JPEGs previamente preparados.** No equivale a soporte nativo completo de PadChest, DICOM, PNG de 16 bits ni de otras colecciones. La conversión de esas fuentes, la conservación de rango dinámico, la selección de imágenes, la autorización y el mapeo clínico de etiquetas requieren un adaptador y una revisión independientes; esa conversión no está implementada en esta fase.

Para usar la cohorte en el runner se declara `dataset.format: prepared_manifest` y se congela su huella y el contrato de etiquetas en el protocolo de ingeniería. El archivo local de ubicación tiene `authorized_access: user-reported`, `manifest_path` e `image_root`. Las rutas reales quedan en ese archivo local; no deben publicarse junto con credenciales. Revisar [MODEL_ADAPTERS.md](MODEL_ADAPTERS.md), [HPC.md](HPC.md) y el protocolo correspondiente antes de preparar una ejecución.

## Transformaciones implementadas

`generate_challenge(protocol_path, manifest_path, image_root, destination)` prepara dos cohortes, sin inferencia ni evaluación. Es procesamiento de imágenes y se reserva para la ejecución manual posterior en el equipo autorizado. Importar el módulo o preparar un bundle HPC no llama a esta función.

| `transform.kind` | Parámetro | Comportamiento |
|---|---|---|
| `jpeg_compression` | `quality`: entero 1–94 | Codifica la variante alterada con esa calidad JPEG. |
| `resolution` | `long_side`: entero 1–8192 | Reduce el lado mayor al valor declarado y restaura las dimensiones originales; ambas operaciones usan LANCZOS. Debe reducir cada imagen seleccionada. |
| `contrast` | `factor`: número finito 0–4 distinto de 1 | Aplica `Pillow.ImageEnhance.Contrast` al JPEG decodificado. |
| `mask_boxes` | `fill`: entero 0–255 | Rellena exclusivamente las cajas explícitas del manifiesto; para RGB repite el valor en sus tres canales. No infiere ni propone regiones anatómicas. |

El control también se decodifica y recodifica a JPEG de calidad 95. Las variantes alteradas usan calidad 95 salvo el desafío de compresión. Ambas pasan una vez por el mismo codificador, con submuestreo 0, sin optimización ni codificación progresiva. Se eliminan comentarios, EXIF y otros metadatos originales. Este control hace explícita la recodificación común; no demuestra por sí solo equivalencia clínica ni elimina todas las diferencias introducidas por cada transformación.

Las transformaciones actuales son deterministas y no usan un generador aleatorio. `seed` es un entero reservado entre 0 y 2³²−1, registrado como metadato con `randomness_used: false`. La reproducibilidad de los bytes depende también de la versión de Pillow y de su codificador JPEG, que se registra en la salida; las comparaciones entre entornos deben revisar esas versiones.

## Protocolo y revisión

Los cuatro ejemplos de [configs/challenges](../configs/challenges) tienen estado `template` y están bloqueados. Antes de generar imágenes, el responsable debe copiar el ejemplo, fijar `source_manifest_sha256`, revisar las etiquetas y los parámetros, documentar su justificación y cambiar el estado a `frozen`.

El esquema `challenge-protocol-0.1.0` exige `schema_version`, `status`, `labels`, `source_manifest_sha256`, `seed`, `transform` y `validation`; acepta además `expected_studies`. No admite campos extra. `validation` exige `reviewed: true`, `preserves_target: true` y una justificación no vacía. Es una declaración del responsable, no una validación clínica calculada por el software. Si la transformación puede borrar la patología objetivo o alterar su referencia, no se debe declarar preservación hasta revisarlo. El artefacto público registra la huella de la justificación, sin copiar su texto libre.

Las cajas se revisan por caso contra los píxeles decodificados de origen. El módulo comprueba únicamente sus dimensiones y límites. La elección de regiones y su relación con posibles atajos o contenido clínico requieren revisión externa al módulo.

## Artefactos de una generación futura

Un destino nuevo contiene `control/<case_id>.jpg`, `transformed/<case_id>.jpg`, `controls.jsonl`, `transformed.jsonl` y `run-manifest.json`. Ambos manifiestos mantienen las mismas identidades, referencias y vistas, con rutas y huellas de imagen propias. Se vuelven a cargar y auditar antes de declarar `status: complete`, para evitar cohortes generadas duplicadas o inválidas. Una transformación que deja bytes idénticos al control se rechaza.

La salida pública contiene únicamente nombres HMAC, rutas relativas generadas, recuentos, huellas y parámetros. No copia rutas originales ni el protocolo con su texto libre. Conserva las referencias nativas para alimentar posteriormente ejecuciones emparejadas del runner y el analizador de resultados. Preparar estas imágenes no produce puntuaciones de modelos ni métricas de robustez; esas métricas requieren ejecuciones posteriores separadas.

No se sobrescribe un destino existente. Si falla la generación después de crear el destino, `run-manifest.json` queda con `status: failed` y los recuentos de progreso. Los archivos parciales permanecen identificados como incompletos; no deben usarse como cohorte final ni reanudar su escritura dentro del mismo destino.

La CLI `challenge generate` requiere `--execute` explícito. Esa bandera autoriza el procesamiento de imágenes de ese comando; no se ha utilizado con datos reales durante esta preparación. Las llamadas directas a la API son responsabilidad del código que las invoque. Para verificar solo el software se usan `python -m unittest tests.test_cohort_manifest tests.test_challenges`, que crean y destruyen sus propias imágenes sintéticas.
