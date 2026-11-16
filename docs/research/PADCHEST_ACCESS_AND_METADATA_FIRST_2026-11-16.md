# Acceso a PadChest y revisión de metadata antes de imágenes

_Plan de acceso y datos — 16 de noviembre de 2026_

---

## 📍 Lo verificado

La página oficial de BIMCV publica una muestra y una descarga completa de PadChest, informa aproximadamente 1,02 TB para la release completa y pide una solicitud formal para acceder a la base clínica completa. El acuerdo permite uso de investigación, prohíbe redistribuir copias y enlaces de descarga fuera de la organización, y requiere evaluación/permiso separado para usos no académicos. No establece que deba usarse un supercomputador; sí exige confirmar que cualquier copia y procesamiento están dentro de la organización que cumple el acuerdo. [Portal oficial PadChest](https://bimcv.cipf.es/bimcv-projects/padchest/) · [Acuerdo de investigación de BIMCV](https://bimcv.cipf.es/bimcv-projects/padchest/padchest-dataset-research-use-agreement/)

**Bloqueo de términos:** la cláusula 7 también prohíbe modificar o crear obras derivadas del dataset, con una excepción que remite a la cláusula 2. Esa redacción es amplia y no permite asumir que metadata agregada, pseudónimos, manifiestos de cohorte o archivos preprocesados estén permitidos. Antes de descargar metadata o generar cualquier derivado, el investigador responsable debe obtener interpretación escrita de BIMCV y revisión institucional sobre el análisis propuesto, publicación de código/resultados y ubicación de cómputo. Hasta entonces, este repositorio contiene solo el plan y software genérico; no se procesará PadChest.

El portal actual lista la descarga completa y la muestra. La posibilidad de obtener primero solo el CSV debe confirmarse con el equipo BIMCV; la solicitud todavía no se ha enviado, el acuerdo no se ha aceptado y no se ha descargado ningún archivo.

## 🧮 Orden propuesto de procesamiento

1. Solicitar a BIMCV la release/versionado, el acuerdo aplicable, el diccionario de campos, acceso metadata-first y una interpretación escrita de la cláusula 7 para el procesamiento, los agregados, manifiestos y publicación planeados.
2. Obtener revisión institucional del acuerdo y confirmar la ubicación de cómputo autorizada antes de recibir o abrir archivos.
3. Solo si ambas revisiones autorizan la actividad, revisar metadata y diccionario: comprobar columnas, estados de fuente manual, IDs de estudio/paciente, proyección/posición, edad disponible y campos jerárquicos.
4. Si BIMCV y la institución autorizan los derivados necesarios, crear el informe agregado sin identificadores: informes/estudios/pacientes seleccionados, conteos positivos y negativos por etiqueta, prevalencia con y sin descendientes, proporción pediátrica, vistas y distribución del número de estudios por paciente.
5. Con conteos autorizados, estimar el ancho esperado del IC de Δ mediante escenarios preespecificados de tamaños de clúster, correlación y desempeño; registrar las hipótesis antes de ver scores.
6. Presentar los conteos y escenarios para firmar el denominador, el soporte mínimo y, si procede, el margen δ. δ requiere justificación científica; no se deriva de la prevalencia.
7. Solo después de autorización escrita, congelar la selección y solicitar/descargar/procesar lo permitido en la máquina institucional autorizada.

La solicitud no debe incluir el archivo CSV, imágenes, IDs, ni enlaces privados en Git, correo a terceros o informes compartibles. Las salidas de metadata serán agregadas y el material fuente permanecerá en el espacio autorizado.

## ✉️ Borrador de solicitud al proveedor

No se ha enviado este texto. Completar los campos entre corchetes y presentarlo por el canal oficial de BIMCV; la cuenta y la declaración de la institución deben pertenecer al usuario/investigador responsable.

> **Subject:** PadChest research access and metadata-first review
>
> Dear BIMCV-PadChest team,
>
> I am [name], a researcher at [institution / department]. We are preparing a non-commercial research study comparing chest-radiograph models on the manually annotated PadChest subset. We will not use the data for patient care, attempt re-identification, redistribute images, reports, download links, or other source files.
>
> Could you please confirm the current release/version, the applicable Research Use Agreement and formal access procedure? Before transferring image archives, is it possible to obtain or review the labels/metadata CSV and data dictionary first, so we can pre-specify cohort counts and statistical precision without opening images?
>
> Please also confirm which field/value identifies physician-reviewed reports in the current release, how parent/descendant labels and projection/position fields should be interpreted, and whether research processing on [institutionally managed local GPU / institution cluster] is permitted under the agreement. In particular, may we create a local cohort manifest, pseudonymous patient grouping, aggregate prevalence/precision summaries and model prediction outputs for this study under clauses 2 and 7, and publish aggregate findings and analysis code? The compute location will be [organization and country]; no copy will be made available outside the authorized organization.
>
> Thank you,
> [name, institutional email, affiliation]

## 🖥️ Cómputo: recomendación operativa

El supercomputador no es un requisito metodológico del contraste de AUROC ni aparece como requisito en el acuerdo consultado. Un equipo local con GPU podría bastar si BIMCV y la institución autorizan esa ubicación y si almacenamiento y rendimiento son suficientes. La elección no se cierra hasta tener la respuesta escrita sobre el acuerdo y los requisitos del entorno. El HPC queda como opción por política, volumen, almacenamiento, disponibilidad de GPU o calendario.

La descarga completa tiene un tamaño publicado de alrededor de 1,02 TB. No hay evidencia para copiar la release completa a un equipo personal ni para asumir que el supercomputador pendiente forma parte de la organización autorizada; ambos puntos requieren confirmación del investigador responsable y la institución.

## 🧾 Bloqueos actuales

- No se recibió confirmación de acceso ni se aceptaron términos.
- La interpretación de la cláusula 7 para metadata, cohortes derivadas, pseudónimos, preprocesamiento y publicación está pendiente; esto bloquea cualquier lectura o transformación de PadChest hasta recibir confirmación escrita y revisión institucional.
- No se sabe si BIMCV permite acceso metadata-only antes de la descarga.
- La ubicación institucional y la política de procesamiento local/remoto no están confirmadas.
- El archivo de etiquetas, el diccionario y los IDs exactos de la release no están disponibles para comprobar el esquema.
- CheXpert test requiere acceso a sus imágenes además de la etiqueta pública; ese conjunto tampoco se ha verificado localmente.
