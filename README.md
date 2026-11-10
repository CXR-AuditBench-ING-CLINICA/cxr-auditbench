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
- **tests/**: pruebas sintéticas de contratos, adaptadores, métricas, tarjetas y preparación de trabajos.
- **docs/**: arquitectura, protocolo y guía de implementación.

## Estado

El alcance actual es preparar el software para que el usuario ejecute los experimentos en un supercomputador separado. **No se realizan nuevas inferencias ni análisis de resultados reales en esta entrega.** Las credenciales, scheduler, GPU/VRAM y CUDA siguen pendientes; los perfiles son configurables. El alcance verificable y sus límites están en [docs/DELIVERY_SCOPE.md](docs/DELIVERY_SCOPE.md), y el historial se conserva separado en [docs/STATUS.md](docs/STATUS.md).

El repositorio incluye revisión documental, registros con fuentes, contratos de tres adaptadores de modelos, bibliotecas para seis dimensiones de evaluación, análisis offline y tarjetas JSON/Markdown/HTML con artefactos y hashes. Los cambios actuales se comprueban con entradas sintéticas y stubs. Esto no confirma todavía compatibilidad de todos los checkpoints oficiales, ejecución en GPU ni resultados clínicos.

Los registros conservan barreras explícitas para versiones físicas, licencias, acceso, contratos de etiquetas y linaje del checkpoint exacto. Las bibliotecas no resuelven esas barreras por estar implementadas.

El primer adaptador de datos inspecciona los CSV originales de CheXpert y su selección de imágenes. Preserva estados de etiqueta, agrupa por estudio y emite resúmenes sin identificadores. Uso y límites en **docs/CHEXPERT_ADAPTER.md**.

El historial previo documenta un recorrido de ingeniería de CheXzero sobre CheXpert valid, con 202 frontales y 200 estudios. Se conserva como antecedente de desarrollo y no se reejecuta como parte de la preparación actual. Su protocolo y límites están en [docs/ENGINEERING_RUN.md](docs/ENGINEERING_RUN.md).

La preparación del supercomputador se describe en [docs/HPC.md](docs/HPC.md); las bibliotecas, en [docs/EVALUATION_SUITES.md](docs/EVALUATION_SUITES.md); los adaptadores adicionales, en [docs/MODEL_ADAPTERS.md](docs/MODEL_ADAPTERS.md); y las tarjetas, en [docs/AUDIT_CARDS.md](docs/AUDIT_CARDS.md).

## Uso de la CLI

Requiere Python 3.11 o superior y uv. Desde la raíz:

    uv sync --frozen
    uv run --no-sync cxr-auditbench registry validate
    uv run --no-sync cxr-auditbench registry eligibility --all

La validación estructural puede pasar aunque ninguna comparación esté lista. La consulta de elegibilidad devuelve código 3 cuando encuentra barreras; es el resultado esperado para los registros actuales. Instrucciones, requisitos y códigos de salida en **docs/CLI.md**.

## Empezar

1. Lee [docs/DELIVERY_SCOPE.md](docs/DELIVERY_SCOPE.md) para distinguir preparación actual, validación sintética y experimentos futuros. La guía de fases está en **docs/IMPLEMENTATION_GUIDE.md**.
2. Lee **docs/RESEARCH_PROTOCOL.md** antes de cambiar el alcance científico.
3. Completa **registry/** y resuelve las filas UNKNOWN de **registry/lineage.csv** antes de declarar una prueba externa.
4. Mantén radiografías, credenciales, checkpoints y resultados con datos sensibles fuera de Git.

La guía no asume que todos los modelos puedan ejecutarse en todos los datasets. Primero se determina elegibilidad; después se ejecuta únicamente cada par compatible y con linaje suficiente.

## Referencia inicial

La especificación técnica entregada al proyecto está en **Contexto/CXR_AuditBench_Technical_SpecificatioN.pdf**. La revisión posterior de fuentes primarias y sus limitaciones está en **docs/research/** y **registry/sources/**.

## Licencia

Pendiente de decisión. Las licencias de modelos y datasets son independientes de la licencia que se elija para este repositorio.
