# Alineación con la especificación aprobada

Fuente de autoridad: *CXR AuditBench Technical Specification*, 22 páginas, aprobada por el Dr. Fernando Villalba Meneses según el mandato del proyecto. SHA256 del PDF inspeccionado: `a465026ba8fb3d2d1dc090a28f504837dbc0bf273dfb60be26701d4911303a9c`. La paginación de la matriz corresponde al PDF físico. Los estados describen evidencia de esta revisión.

| Fase aprobada | Entrega preservada |
| --- | --- |
| I. Model Registry, Dataset Lineage and Benchmark Eligibility | Registro versionado de modelos y releases, granularidad de procedencia, elegibilidad por checkpoint, parejas y tarea, mapeo clínico y permisos. |
| II. Multidimensional Evaluation Engine | Evaluación con métricas por familia, incertidumbre por paciente, fixtures, contratos y evidencia reproducible. La aplicabilidad depende de la tarea y los datos. |
| III. Cross-Model Audit Benchmark and Model Audit Cards | Comparaciones válidas, informes y tarjetas por dimensión con evidencia, incertidumbre, motivos de bloqueo y límites de uso. Las tarjetas no llevan un puntaje compuesto de seguridad. |

CheXzero, MedCLIP y CXR-CLIP permanecen como objetivos originales. TorchXRayVision se documenta como comparador adicional. MIMIC-CXR-JPG, CheXpert, PadChest y VinDr-CXR permanecen en el programa, con elegibilidad específica por checkpoint y release, derechos de uso y correspondencia de tareas. PadChest CheXzero–XRV es un hito experimental inicial condicionado. El desafío sintético complementa el programa al probar los controles de auditoría.

El [registro de desviaciones](PROTOCOL_DEVIATIONS_REGISTER.md), la [matriz de requisitos](REQUIREMENTS_TRACEABILITY_MATRIX.csv), el [estado por dimensión](SCIENTIFIC_DIMENSION_STATUS.csv) y los [gates del Apéndice C](MVP_ACCEPTANCE_CRITERIA.md) se actualizan con cada cambio versionado. Las pruebas sintéticas verifican código y contratos. La validación científica externa requiere evidencia admisible y evaluación bajo protocolo aprobado. La preparación HPC se documenta con releases, runtime y artefactos de jobs.
