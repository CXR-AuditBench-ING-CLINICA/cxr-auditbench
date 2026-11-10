# Adaptador local de CheXpert original

El usuario confirmó acceso autorizado a CheXpert original. Se localizaron train y valid de la variante small en MIT/caché Kaggle, con resultados de inspección en docs/CHEXPERT_DATA_DISCOVERY.md. El adaptador trabaja con archivos locales y produce resúmenes agregados; no exporta rutas de pacientes, ejecuta modelos ni modifica datos.

## Contratos admitidos

- **train/valid**: CSV por imagen con Path, Frontal/Lateral, AP/PA y las 14 columnas originales de etiquetas. Preserva positivo, negativo, incierto (-1) y no mencionado (vacío) como estados diferentes.
- **test**: CSV por estudio con Study y las 14 etiquetas binarias. En la referencia oficial examinada los valores son 0/1. Cada Study selecciona explícitamente view1_frontal.jpg dentro de su directorio; se empareja por clave, no por posición entre listas.

Las etiquetas de un mismo estudio deben coincidir entre sus imágenes. Los conteos de etiquetas usan estudios como denominador; los conteos de vistas usan imágenes. Por ello un estudio con dos vistas no duplica la prevalencia observada.

Se exige declarar la partición. El adaptador rechaza rutas absolutas, traversal, escapes por symlink, selecciones duplicadas, aliases al mismo archivo, mezclas de carpetas de release, inconsistencias de vistas, claves CSV duplicadas y etiquetas inválidas. Los errores contienen número de fila y tipo de problema; omiten los identificadores originales.

## Inspeccionar una copia local

Ejemplo si las filas comienzan con CheXpert-v1.0/ y la raíz indicada ya apunta a esa carpeta:

    uv run --no-sync cxr-auditbench data inspect-chexpert \
      --csv /ruta/local/groundtruth.csv \
      --image-root /ruta/local/CheXpert-v1.0 \
      --path-prefix CheXpert-v1.0 \
      --split test --expected-studies 500 --check-images --format json

Si image-root apunta a la carpeta padre que contiene CheXpert-v1.0, se omite path-prefix. La eliminación de prefijo es exacta y explícita: no se intenta adivinar la organización del disco.

Para valid se usa --split valid y el CSV original correspondiente. No se deben intercambiar validación y test. El header de valid se contrastó con un sample oficial; el header completo de train se comprobará contra la copia local.

La opción --check-images comprueba presencia de archivos JPEG y aliases por identidad de archivo (dispositivo/inodo), incluidos hardlinks. La deduplicación de copias con contenido idéntico requerirá hashes de imágenes; esta etapa no verifica decodificación ni píxeles. Sin esa opción el resumen indica expresamente que las imágenes no se comprobaron. El código de salida es 0 para inspección consistente y 2 para entradas inválidas.

La opción --decode-images implica --check-images y añade verificación de JPEG, carga completa de píxeles sin tolerar truncados, límites de bytes/píxeles, dimensiones, modos, fingerprints de bytes y píxeles e inventario agregado vinculado a las rutas. No redimensiona ni modifica imágenes. Los duplicados exactos se informan por conteos; el ejecutor de ingeniería los bloquea antes de inferencia. El resumen solo contiene agregados y hashes, sin rutas de pacientes.

La copia local de valid pasó esta comprobación: sus 234 JPEG son modo L y no tienen duplicados exactos detectados por bytes o píxeles. El informe local está en outputs/local-chexpert/valid-decoded.json.

## Identidad de la referencia del test

La referencia pública fijada al commit a03eb3438ca55c28eb4379dd0dd09e3b38c0c414 tiene SHA-256:

    307325997d3260cf2a08b7d6314bb5707391fa255cf83cd9427f6d49b15867c0

Puede comprobarse añadiendo:

    --expected-csv-sha256 307325997d3260cf2a08b7d6314bb5707391fa255cf83cd9427f6d49b15867c0

reference_fingerprint_matched significa coincidencia binaria con el hash suministrado. Un hash arbitrario suministrado por el llamador no acredita procedencia. Cambiar saltos de línea o añadir un newline cambia el hash aunque el contenido tabular sea equivalente. Para este fingerprint concreto la procedencia está registrada en docs/research/CHEXPERT_FORMATS_2026-11-09.md.

La referencia pública se recuperó en data/chexpert-reference/groundtruth.csv, una ruta local ignorada por Git. Se inspeccionaron sus 500 estudios/500 pacientes sin acceso a imágenes. La igualdad del CSV, su header o su tamaño no prueba la identidad del archivo de imágenes ni una replicación de rendimiento.

## Primer experimento

configs/chexpert-original-replication.yaml prepara el alcance de una replicación de CheXzero sobre el test original. Sigue en borrador con inferencia deshabilitada: faltan pesos exactos, términos, SHA-256, prompts/ensemble, preprocesamiento y protocolo estadístico.

La confirmación de acceso se registra como declaración del usuario y no borra los hallazgos documentales de licencia o versiones pendientes. CheXpert conserva su relación de desarrollo en la matriz global.
