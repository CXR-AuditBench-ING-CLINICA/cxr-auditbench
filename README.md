# CXR-AuditBench

Prototipo de ingeniería clínica para una evaluación reproducible y auditable de modelos de IA que analizan radiografías de tórax.

## Propósito

CXR-AuditBench busca documentar cómo cambian los modelos fuera de sus datos de desarrollo y qué fallas quedan ocultas por métricas agregadas. El MVP se centra en clasificación multilabel. Localización y segmentación se activarán solo cuando el contrato de salida del modelo y la referencia sean compatibles.

El proyecto informa evidencia por dimensión. No combina los resultados en una puntuación de seguridad ni certifica que un modelo esté listo para uso clínico.

## Cómo se organiza

- **registry/**: registros de modelos y datasets, ontología de etiquetas y matriz de linaje.
- **configs/**: definición versionada de cada ejecución del benchmark.
- **src/cxr_auditbench/adapters/**: interfaces para modelos y datasets.
- **src/cxr_auditbench/evaluation/**: suites científicas y métricas del benchmark.
- **src/cxr_auditbench/evidence/**: manifiestos, predicciones y evidencia trazable.
- **src/cxr_auditbench/reporting/**: tarjetas de auditoría y exportaciones.
- **schemas/**: contratos iniciales para manifiestos, predicciones y evidencia.
- **tests/**: pruebas de los registros y la elegibilidad con datos sintéticos.
- **docs/**: arquitectura, protocolo y guía de implementación.

## Estado

El repositorio incluye revisión documental de modelos y datasets, registros con fuentes y una CLI ejecutable de validación y elegibilidad. Los registros conservan barreras explícitas para versiones físicas, licencias, acceso, contratos de etiquetas y linaje del checkpoint exacto. El estado completo está en **docs/STATUS.md**.

El primer adaptador de datos inspecciona los CSV originales de CheXpert y su selección de imágenes. Preserva estados de etiqueta, agrupa por estudio y emite resúmenes sin identificadores. Uso y límites en **docs/CHEXPERT_ADAPTER.md**.

El ejecutor de ingeniería conecta el checkpoint fijado de CheXzero con 202 frontales de CheXpert valid, agrega scores por 200 estudios y guarda predicciones, métricas y manifiestos locales con hashes. Su protocolo, instalación opcional y alcance están en **docs/ENGINEERING_RUN.md**. La configuración exige identidad completa del checkpoint antes de ejecutar.

## Uso de la CLI

Requiere Python 3.11 o superior y uv. Desde la raíz:

    uv sync --frozen
    uv run --no-sync cxr-auditbench registry validate
    uv run --no-sync cxr-auditbench registry eligibility --all

La validación estructural puede pasar aunque ninguna comparación esté lista. La consulta de elegibilidad devuelve código 3 cuando encuentra barreras; es el resultado esperado para los registros actuales. Instrucciones, requisitos y códigos de salida en **docs/CLI.md**.

## Empezar

1. Lee **docs/IMPLEMENTATION_GUIDE.md** para ver qué hacemos en cada fase, por qué y cómo se decide que está completa.
2. Lee **docs/RESEARCH_PROTOCOL.md** antes de cambiar el alcance científico.
3. Completa **registry/** y resuelve las filas UNKNOWN de **registry/lineage.csv** antes de declarar una prueba externa.
4. Mantén radiografías, credenciales, checkpoints y resultados con datos sensibles fuera de Git.

La guía no asume que todos los modelos puedan ejecutarse en todos los datasets. Primero se determina elegibilidad; después se ejecuta únicamente cada par compatible y con linaje suficiente.

## Referencia inicial

La especificación técnica entregada al proyecto está en **Contexto/CXR_AuditBench_Technical_SpecificatioN.pdf**. La revisión posterior de fuentes primarias y sus limitaciones está en **docs/research/** y **registry/sources/**.

## Licencia

Pendiente de decisión. Las licencias de modelos y datasets son independientes de la licencia que se elija para este repositorio.
