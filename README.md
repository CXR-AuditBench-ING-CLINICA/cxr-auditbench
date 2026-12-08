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

El alcance actual es preparar el software para una futura ejecución autorizada. **No se ha ejecutado el benchmark PadChest ni se han analizado scores reales en esta preparación.** Las fases de preparación 1–4 están autorizadas; la inferencia requiere una segunda aprobación del protocolo congelado por commit/hash, además de acceso autorizado a datos y modelos. La inferencia está limitada a Linux; los manifiestos incompletos no se analizan y las ejecuciones no se reanudan. La revisión técnica del 30 de noviembre registró 397/397 comprobaciones Linux y 0/24 pares elegibles; el informe registró 18 hallazgos, que siguen siendo la línea base, no un conteo actualizado. Después de la revisión se añadieron controles de alineación por estudio, hash del mapa XRV, hash aprobado del protocolo, agregado RPD, alcance explícito de evidencia de linaje, reglas de interrupción y medición de memoria. La configuración de análisis solicita 2.000 réplicas bootstrap y CI separa entorno base de dependencias CPU de inferencia. Estos cambios aún no se han validado; ningún hallazgo se declara cerrado. El historial y sus límites están en [docs/STATUS.md](docs/STATUS.md), con la [hoja de remediación](docs/REMEDIATION_ROADMAP_2026-11-30.md).

El repositorio incluye registros con fuentes, contratos de adaptadores, bibliotecas de evaluación y tarjetas JSON/Markdown/HTML con artefactos y hashes. La propuesta aprobada conserva tres fases y el alcance multidimensional original. El ensemble CheXzero frente a XRV `mimic_ch` es el primer MVP; `mimic_nb` es una sensibilidad propuesta. MedCLIP, CXR-CLIP y suites sin evidencia suficiente están pausados en el hito activo, pero siguen dentro del alcance de expansión. Las comprobaciones sintéticas no confirman paridad de checkpoints, cobertura estadística en PadChest ni resultados clínicos.

El flujo de la radiografía, el emparejamiento de ambas ramas, la incertidumbre y los estados de auditoría se explican en [docs/PRIMARY_BENCHMARK_COMPARISON.md](docs/PRIMARY_BENCHMARK_COMPARISON.md). Las rutas de comparación ya existen en código, pero son nuevas y no están validadas; las plantillas de los modelos y del estimando siguen incompletas.

El protocolo y las decisiones propuestas para firma están en [docs/RESEARCH_PROTOCOL.md](docs/RESEARCH_PROTOCOL.md) y [docs/research/DECISIONS_FOR_SIGNATURE_2026-11-16.md](docs/research/DECISIONS_FOR_SIGNATURE_2026-11-16.md). La calibración transferida desde MIMIC queda `INSUFFICIENT` hasta demostrar que la fuente de ajuste es independiente de ambos artefactos.

El blueprint actualizado y la hoja de remediación para llegar al benchmark ejecutable están en [docs/PROJECT_BLUEPRINT.md](docs/PROJECT_BLUEPRINT.md) y [docs/REMEDIATION_ROADMAP_2026-11-30.md](docs/REMEDIATION_ROADMAP_2026-11-30.md). La hoja de ruta del 16 de noviembre se conserva como registro histórico.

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

## Scientific evidence and manuscript

See the [versioned evidence and reproducibility guide](docs/research/SCIENTIFIC_RELEASE.md), [Scientific Observatory](observatory/README.md), and [IEEE Access private manuscript source](manuscript/ieee-access/README.md). The approved scientific specification remains the scope authority.
