# Flujo para completar los registros

## Modelos

Para cada checkpoint, completar **registry/models.yaml** a partir de publicación primaria, repositorio oficial, documentación de pesos y licencia. Guardar la versión exacta, SHA-256, commit de código, preprocesamiento y semántica de las salidas. Reconstruir las fuentes de entrenamiento, preentrenamiento, validación, selección y pruebas.

Un DOI de publicación no basta para identificar un checkpoint ni para resolver su linaje. Para modelos con varias configuraciones, crear un model_id por checkpoint.

## Datasets

Para cada dataset y versión, documentar DOI, procedencia, periodo, vistas, particiones por paciente, acceso, ontología, construcción de la referencia y limitaciones. Las variables demográficas o de adquisición se incluyen solo si están disponibles y son adecuadas para el análisis prespecificado.

## Mapa de etiquetas

Para cada etiqueta candidata, registrar etiqueta nativa, etiqueta canónica, regla de correspondencia y fuente. Clasificarla como coincidencia semántica exacta, mapeo clínicamente aceptable, ambigua/no equivalente o excluida. Si no existe justificación, dejarla sin mapear.

## Linaje

Usar exactamente uno de estos estados por relación modelo-checkpoint-dataset:

- TRAIN
- PRETRAIN_DEVELOPMENT
- REPORTED_TEST
- EXTERNAL_ELIGIBLE
- UNKNOWN

Registrar la fuente y la nota de evidencia junto con el estado. EXTERNAL_ELIGIBLE requiere evidencia positiva de independencia para la pregunta y versión concretas; no es el estado por defecto de una fuente que simplemente no aparece en un artículo.

## Bloqueo de ejecución

No iniciar una comparación confirmatoria si faltan versión, acceso, licencia, contrato de etiquetas o revisión de linaje. Los estudios exploratorios pueden planificarse aparte, pero deben etiquetarse como tales y conservar la incertidumbre.
