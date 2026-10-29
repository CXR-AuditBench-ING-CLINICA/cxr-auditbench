# Protocolo de investigación — borrador v0.1

**Estado:** borrador para revisión. No es un protocolo congelado y no habilita resultados confirmatorios.

## Pregunta principal

¿Puede un marco auditable y agnóstico al modelo de radiografía de tórax identificar fallas de generalización externa, calibración, abstención, dependencia de atajos, comportamiento por subgrupo, robustez de adquisición y reproducibilidad que no aparecen en el rendimiento originalmente reportado?

## Alcance inicial

- **Tarea primaria:** clasificación multilabel de radiografías de tórax.
- **Extensiones condicionadas:** detección, localización o segmentación únicamente cuando el contrato del modelo y la referencia del dataset sean compatibles.
- **Modelos candidatos:** CheXzero, MedCLIP y CXR-CLIP; cada checkpoint requiere identificación y evaluación de linaje propios.
- **Datasets candidatos de clasificación:** MIMIC-CXR-JPG, CheXpert y PadChest.
- **Extensión candidata de localización:** VinDr-CXR.
- **Suites MVP propuestas:** generalización externa, calibración, abstención, atajos/contrafactuales, subgrupos y robustez de adquisición. La reproducibilidad se registra de forma transversal.

Estas son candidaturas del documento técnico de contexto, no una afirmación de que cada modelo pueda ejecutarse o compararse válidamente con cada dataset.

## Elegibilidad

1. Registrar la versión exacta del modelo y dataset.
2. Revisar las fuentes de entrenamiento, preentrenamiento, validación, selección y prueba del checkpoint.
3. Revisar la definición de cada etiqueta y su referencia estándar.
4. Definir el contrato de entrada/salida y la compatibilidad de la suite.
5. Excluir de una afirmación de externalidad los pares con contaminación conocida o relación UNKNOWN.
6. Guardar la razón de inclusión o exclusión antes de generar predicciones.

## Reglas de análisis

- Congelar cohortes, mapa de etiquetas, suites, métricas, intervalos y reglas antes del análisis principal.
- Separar análisis primarios y exploratorios.
- Reportar denominadores, prevalencia y soporte muestral junto con estimaciones.
- Usar intervalos de incertidumbre y métodos que respeten el emparejamiento o agrupamiento por paciente cuando corresponda.
- No forzar equivalencias de etiquetas ambiguas.
- No colapsar dimensiones en un puntaje único.

## Límite de las conclusiones

El MVP puede demostrar que la plataforma reproduce una ejecución y detecta/documenta fallas específicas bajo un protocolo definido. Por sí solo no demuestra seguridad clínica general, utilidad clínica, beneficio en resultados de pacientes, aprobación regulatoria ni ausencia de fallas no evaluadas.

## Decisiones pendientes antes de congelar

- Checkpoints exactos, hashes, licencias y accesibilidad.
- Linaje por checkpoint y dataset.
- Intersección primaria de etiquetas y política de incertidumbre.
- Cohortes, unidades de muestreo y estratificación.
- Definición operativa y umbrales de cada estado de auditoría.
- Métodos de intervalos de confianza y tamaños mínimos por subgrupo.
- Transformaciones de adquisición y validación de ediciones contrafactuales.
