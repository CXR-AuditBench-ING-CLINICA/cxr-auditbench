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
- **tests/**: verificaciones del software; no contiene todavía pruebas implementadas.
- **docs/**: arquitectura, protocolo y guía de implementación.

## Estado

El repositorio contiene el esqueleto inicial. Los registros de modelos y datasets son candidatos provenientes de la especificación del proyecto; no habilitan ejecuciones hasta verificar versiones, licencias, acceso, contrato de etiquetas y linaje del checkpoint exacto.

## Empezar

1. Lee **docs/IMPLEMENTATION_GUIDE.md** para ver qué hacemos en cada fase, por qué y cómo se decide que está completa.
2. Lee **docs/RESEARCH_PROTOCOL.md** antes de cambiar el alcance científico.
3. Completa **registry/** y resuelve las filas UNKNOWN de **registry/lineage.csv** antes de declarar una prueba externa.
4. Mantén radiografías, credenciales, checkpoints y resultados con datos sensibles fuera de Git.

La guía no asume que todos los modelos puedan ejecutarse en todos los datasets. Primero se determina elegibilidad; después se ejecuta únicamente cada par compatible y con linaje suficiente.

## Referencia inicial

La especificación técnica entregada al proyecto está en **Contexto/CXR_AuditBench_Technical_SpecificatioN.pdf**. Los DOI y candidaturas iniciales del registro se transcribieron de ese documento y deben verificarse antes de usarlos como evidencia primaria.

## Licencia

Pendiente de decisión. Las licencias de modelos y datasets son independientes de la licencia que se elija para este repositorio.
