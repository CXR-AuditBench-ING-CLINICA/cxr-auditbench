# Copia local de CheXpert encontrada — 9 de noviembre de 2026

La búsqueda en la carpeta MIT encontró un ZIP de CheXpert-v1.0-small y referencias de los scripts a una copia extraída en el caché de Kaggle, dataset ashery/chexpert, versión 1. Las ubicaciones concretas están en data/local-chexpert.json, un archivo local ignorado por Git. No se modificaron los proyectos MIT ni el caché.

## Qué se comprobó

| Elemento | Resultado observado | Alcance |
| --- | --- | --- |
| ZIP | 11,557,753,157 bytes; directorio central legible | No se verificó el CRC de todas las imágenes |
| CSV de train y valid | SHA-256 idéntico entre ZIP y caché | CRC de los dos CSV del ZIP leído satisfactoriamente |
| Validación | 234 imágenes seleccionadas, 200 estudios y 200 pacientes | Todas las rutas existen; sin aliases de archivo detectados; imágenes sin decodificar |
| Vistas de validación | 202 frontales y 32 laterales | Conteos por imagen; etiquetas contadas por estudio |
| Entrenamiento | 223,414 filas, 187,641 estudios y 64,540 pacientes | Auditoría de CSV; presencia y decodificación de sus imágenes pendientes |
| Proyecciones de entrenamiento | 16 LL y una RL fuera del contrato AP/PA del adaptador | La inspección estricta se detuvo; requieren revisión explícita del contrato |
| Inventario del ZIP | Todas las rutas de imágenes de los CSV están en el archivo; un JPG adicional no referenciado | El JPG adicional queda fuera de las cohortes definidas por CSV |
| Test | No se localizaron imágenes ni un split test en estas dos copias | La referencia pública de 500 estudios del proyecto es solo un archivo de etiquetas |

Los CSV de entrenamiento no muestran rutas duplicadas ni etiquetas contradictorias entre imágenes de un mismo estudio. Esto no prueba ausencia de duplicados por contenido de imagen.

Los valores LL/RL pueden representar metadata de proyección legítima o inconsistente; esta auditoría solo establece que quedan fuera del contrato actual. No se convirtieron a AP/PA ni se eliminaron filas. La política de soporte, exclusión o revisión se debe declarar antes de usar entrenamiento en un análisis.

## Huellas de los CSV

- train.csv: b4bcd3d7942de23349bbe922a2389185d639cb06a24e700efb4980caae80b8e8
- valid.csv: aa43403f7bb183a35ae3bb9152896c1fe9a5b297635e0b541e363b776830ec4a

La coincidencia entre las dos copias locales no demuestra equivalencia con un archivo Stanford independiente ni cambia el origen operativo del caché. El registro canónico de CheXpert conserva pendiente la versión física del test original.

## Artefactos locales

- data/local-chexpert.json: rutas de la copia encontrada y la selección disponible.
- outputs/local-chexpert/discovery.json: comparación de hashes entre ZIP y caché.
- outputs/local-chexpert/valid-inspection.json: resultado agregado de la CLI con comprobación de archivos.
- outputs/local-chexpert/train-inspection.json: barrera emitida por el adaptador estricto.
- outputs/local-chexpert/train-metadata-audit.json: conteos de la auditoría exploratoria del CSV de entrenamiento.

No se versionan esos archivos locales. Los resúmenes omiten identificadores y filas originales.

## Consecuencia para el siguiente recorrido

La partición valid puede usarse para comprobar la integración de entradas una vez identificado el checkpoint y su preprocesamiento. Es un recorrido de ingeniería sobre datos de desarrollo; no equivale a reproducir el test original de 500 estudios ni a validación externa independiente.

La selección de 202 frontales, una imagen por estudio o todas las 234 imágenes produce cohortes diferentes. La agregación de varias imágenes y la política de vistas siguen pendientes para inferencia. El primer chequeo realizado aquí usa todas las filas del CSV únicamente para inspección.

No se encontraron checkpoints de las tres familias candidatas en la búsqueda limitada a MIT. La ejecución del modelo sigue pendiente de identificar y obtener pesos autorizados, sus hashes y el contrato exacto.
