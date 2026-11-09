# Contrato de archivos de CheXpert original

_Revisión de fuentes primarias para el adaptador local de CXR-AuditBench; 9 de noviembre de 2026. No se descargaron imágenes ni se incorporaron filas clínicas al repositorio._

---

## 📋 Esquemas observados

| Entrada | Unidad de la fila | Clave | Evidencia y alcance |
| --- | --- | --- | --- |
| Original `train.csv` | Imagen, con etiquetas derivadas del informe del estudio | `Path` | El procesador oficial Stanford-AIMI lee este archivo y sus columnas `Path`, `Frontal/Lateral` y `AP/PA`; el header completo del archivo original restringido no se recuperó en esta revisión.[^1] |
| Original `valid.csv` | Imagen, con referencia de lectores para el estudio | `Path` | El sample publicado por el laboratorio confirma los cinco campos de metadata y las 14 etiquetas; no prueba por sí solo la identidad de un archivo local completo.[^2] |
| Test público `groundtruth.csv` | Estudio | `Study` | El repositorio oficial publica la referencia agregada de los lectores; se revisó el archivo completo en memoria y se emitieron únicamente sus agregados.[^3] |

El sample oficial de validación tiene este header, por orden: `Path`, `Sex`, `Age`, `Frontal/Lateral`, `AP/PA`, seguido de las 14 observaciones. `groundtruth.csv` sustituye esos cinco campos por `Study` y no contiene demografía ni columna de proyección.[^2][^3]

Las columnas de observaciones, en el orden del archivo agregado de test, son:

1. `No Finding`
2. `Enlarged Cardiomediastinum`
3. `Cardiomegaly`
4. `Lung Opacity`
5. `Lung Lesion`
6. `Edema`
7. `Consolidation`
8. `Pneumonia`
9. `Atelectasis`
10. `Pneumothorax`
11. `Pleural Effusion`
12. `Pleural Other`
13. `Fracture`
14. `Support Devices`

Las etiquetas deben leerse por nombre. Tener las mismas 14 columnas no hace intercambiables los archivos ni la construcción de su referencia.

## 🏷️ Estados de etiquetas

La documentación oficial define `1` positivo, `0` negativo, `-1` incierto y vacío como no mencionado para la extracción de informes. El adaptador preservará esa distinción; una política posterior debe decidir exclusión o mapeo antes del análisis.[^4]

El archivo agregado de test fijado a commit contiene **500 filas**, 15 columnas y únicamente valores `0` o `1` en las 14 columnas de observaciones. La comprobación en memoria no encontró filas con un número de campos distinto al header. Esos agregados describen ese archivo público; no acreditan que una copia local tenga el mismo contenido ni que todas sus imágenes estén presentes.[^3]

Para una comprobación opcional de identidad binaria, los bytes del archivo fijado al commit se recuperaron mediante la API del conector GitHub en base64 y se decodificaron y se calculó su hash en memoria: **SHA-256 `307325997d3260cf2a08b7d6314bb5707391fa255cf83cd9427f6d49b15867c0`**, 33,692 bytes, LF y sin salto de línea final. El blob SHA de GitHub es `9a588dad52c32a08200266ae162d93e285195299`. Un archivo reserializado con otras terminaciones de línea puede representar las mismas celdas y tener un hash distinto; en ese caso no se debe afirmar identidad binaria sin conservar el cambio y revisar la equivalencia.[^3]

La referencia del test procede de lecturas de estudios y voto de cinco radiólogos; validación usa tres lectores en 200 estudios. En ambos procesos se binarizaron las lecturas inciertas según el protocolo descrito por los autores. Los estados binarios de esa referencia no deben sustituirse por las salidas NLP de `labeler/chexpert_labels.csv` o `labeler/chexbert_labels.csv`.[^5][^6]

## 🔗 Vincular estudios e imágenes

`Study` representa una ruta de estudio con la forma general `CheXpert-v1.0/test/patient<id>/study<id>`, sin nombre de imagen. El README de CheXzero documenta el archivo `view1_frontal.jpg` dentro de cada estudio para su replicación del test.[^3][^7]

Su script fijado a commit busca JPG, filtra las rutas que contienen `view1`, las ordena y exige 500 entradas. Después el lector de referencias conserva el orden de filas; no hace un join explícito entre predicciones y `Study`.[^8][^9] Para el adaptador se propone conservar la selección documentada, pero emparejar por la clave de estudio y validar cada ruta. La igualdad de conteos por sí sola no demuestra alineación.

```mermaid
flowchart LR
    accTitle: Vinculación explícita de CheXpert test
    accDescr: El adaptador valida cada clave Study y la vincula con una imagen frontal declarada, conservando la referencia y rechazando rutas faltantes o ambiguas.
    reference["Leer Study y etiquetas"] --> study_key["Validar clave de estudio"]
    study_key --> image_path["Resolver imagen frontal declarada"]
    image_path --> check_path{"¿Ruta única y presente?"}
    check_path -->|Sí| aligned_case["Caso vinculado por clave"]
    check_path -->|No| stop_case["Registrar barrera de datos"]
```

Para el primer contrato de replicación se recomienda el nombre exacto `view1_frontal.jpg`, declarado en configuración. Si falta, se debe informar la barrera; sustituir silenciosamente otra vista cambia el protocolo. El adaptador también debe mantener separadas las unidades imagen, estudio y paciente para evitar contar varias imágenes del mismo estudio como observaciones independientes.

## 🗂️ Variantes y nombres de archivo

El paquete oficial CheXlocalize documenta `CheXpert/val_labels.csv` y `CheXpert/test_labels.csv`, con imágenes bajo `CheXpert/val/` y `CheXpert/test/`. Son nombres de otro paquete oficial, cuyo README describe 234 y 668 imágenes, respectivamente. No se recuperó aquí el header de los CSV incluidos en ese archivo descargable.[^10] Por tanto, el nombre `test_labels.csv` no es inválido en general, pero no es el nombre del archivo agregado publicado en `cheXpert-test-set-labels`.

CheXpert original full, original small, el paquete CheXlocalize y CheXpert Plus deben registrarse como artefactos distintos. El procesador de Stanford-AIMI observa el prefijo `CheXpert-v1.0-small/`; el sample del laboratorio y el test agregado observan `CheXpert-v1.0/`.[^1][^2][^3] El adaptador debe declarar el prefijo que normaliza y rechazar mezclas inesperadas, sin identificar una variante solo por el nombre de una carpeta elegida por el usuario.

## 🔍 Verificaciones pendientes en la copia local

- Obtener ruta y partición descargada; calcular hash del CSV y registrar variante/release física.
- Verificar el header completo de `train.csv` si se usa ese archivo; la evidencia de `valid.csv` no sustituye esa lectura.
- Comprobar claves únicas, correspondencia de imágenes, extensión, vista declarada y ausencia de rutas fuera de la raíz permitida.
- Preservar vacío e incierto de forma distinta y registrar la referencia exacta elegida.
- Comparar pacientes/estudios entre particiones si se combinan archivos.
- Validar decodificación, dimensiones y preprocesamiento en una etapa posterior; que un archivo exista no demuestra que la imagen sea válida.

Estas comprobaciones preparan una replicación documentada. El acceso autorizado declarado por el usuario no convierte CheXpert en una fuente independiente del desarrollo de un checkpoint que ya lo utilizó.

## 📚 Fuentes consultadas

[^1]: Stanford-AIMI. `CheXagent`, procesador `chexpert_public.py`, commit `e4f31e6e517f442620fe816f90c846cbcb28b746`, blob `de359519d3c097f4a733c46092e6042b399d8450`. https://github.com/Stanford-AIMI/CheXagent/blob/e4f31e6e517f442620fe816f90c846cbcb28b746/data_chexinstruct/dataset_processors/chexpert_public.py
[^2]: Rajpurkar Lab. `cheXlocalize/sample/valid.csv`, commit `2a79492e9ecdf1c3cad74d968134cadc16be4a70`, header verificado, blob `a4c63ec98c4697bc65e596af5461fe3a388b5756`. https://github.com/rajpurkarlab/cheXlocalize/blob/2a79492e9ecdf1c3cad74d968134cadc16be4a70/sample/valid.csv
[^3]: Rajpurkar Lab. `cheXpert-test-set-labels/groundtruth.csv`, commit `a03eb3438ca55c28eb4379dd0dd09e3b38c0c414`, blob `9a588dad52c32a08200266ae162d93e285195299`. https://github.com/rajpurkarlab/cheXpert-test-set-labels/blob/a03eb3438ca55c28eb4379dd0dd09e3b38c0c414/groundtruth.csv
[^4]: Stanford ML Group. CheXpert, explicación del labeler y estados. https://stanfordmlgroup.github.io/competitions/chexpert/
[^5]: Irvin et al. CheXpert: A Large Chest Radiograph Dataset with Uncertainty Labels and Expert Comparison, secciones de validación y test. https://arxiv.org/html/1901.07031
[^6]: Rajpurkar Lab. Test set label release README, commit `a03eb3438ca55c28eb4379dd0dd09e3b38c0c414`. https://github.com/rajpurkarlab/cheXpert-test-set-labels/blob/a03eb3438ca55c28eb4379dd0dd09e3b38c0c414/README.md
[^7]: Rajpurkar Lab. CheXzero README, estructura de test para replicación, commit `5c341db0fe0db2f663a2c136c7120a8b303f1d11`. https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/README.md
[^8]: Rajpurkar Lab. CheXzero `run_preprocess.py`, commit `5c341db0fe0db2f663a2c136c7120a8b303f1d11`, blob `2c01667f24ed91d44ff7a802804262e46cf16798`. https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/run_preprocess.py
[^9]: Rajpurkar Lab. CheXzero `zero_shot.py`, función `make_true_labels`, commit `5c341db0fe0db2f663a2c136c7120a8b303f1d11`, blob `ac5b60b2c691f551ecfc6bc820b26227c264f75b`. https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/zero_shot.py
[^10]: Rajpurkar Lab. CheXlocalize README, descripción del paquete descargable, commit `2a79492e9ecdf1c3cad74d968134cadc16be4a70`. https://github.com/rajpurkarlab/cheXlocalize/blob/2a79492e9ecdf1c3cad74d968134cadc16be4a70/README.md
