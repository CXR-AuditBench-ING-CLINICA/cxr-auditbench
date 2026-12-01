# Seguimiento de hallazgos — revisión del 30 de noviembre de 2026

La revisión reportó 18 hallazgos técnicos y el Benchmark Integrity Challenge (BIC-01–10). La tabla conserva ese inventario y separa cambios de código aún no validados de requisitos científicos, legales o de acceso que no se pueden resolver por implementación. Ningún hallazgo se marca cerrado en esta etapa.

| ID | Corrección solicitada | Preparado en el repositorio | Estado y cierre pendiente |
| --- | --- | --- | --- |
| CXR-001 | Gate explícito antes de replicación/evaluación de confirmación. | Protocolo firmado por hash, validación previa y requisito de aprobación separada de fase de ejecución documentados. | Parcial. Falta la autorización futura y el gate exacto del responsable de investigación antes de la fase de ejecución. |
| CXR-002 | El runner debe despachar los modelos MVP elegidos. | Rutas para ensemble CheXzero de diez miembros y XRV `mimic_ch`/`mimic_nb`; plantillas de configuración. | Implementado localmente, sin validar; no se cargaron pesos. |
| CXR-003 | Lector PadChest que preserve unidad, vista, referencia manual y claves. | Contrato de cohortes JSONL preparados con hashes, detalle de vista opcional, regla de selección fingerprinted y PNG16. | Abierto. No se implementó lector desde PadChest; depende de acceso, release y formatos aprobados. |
| CXR-004 | No alinear modelos por posición de filas. | Comparador une por estudio, verifica pacientes/referencias/vista y comprueba el mismo conjunto de hashes de origen declarados en ambos manifiestos/artefactos. | Implementado localmente, sin validar con fixtures ni predicciones. La autenticidad del hash fuente depende del cohort builder autorizado. |
| CXR-005 | Verificar identidad del mapa de salidas XRV. | Hash canónico one-to-one del mapa y requisito de revisión en la configuración XRV. | Implementado localmente, sin decisión clínica del mapa final ni validación. |
| CXR-006 | Validar el SHA-256 aprobado del protocolo antes de abrir datos/pesos. | CLI de validación y comparación de protocolo; inference gate ya compara bytes antes de leer la ubicación o construir el modelo. | Código preparado, sin validar el orden operacional en el host objetivo. |
| CXR-007 | Documentar permiso institucional, custodia, host y egreso. | Gate G1 y notas de acceso/custodia mantenidas en el protocolo y roadmap. | Abierto. Requiere permisos reales y revisión institucional/proveedor. |
| CXR-008 | Transformaciones fieles por modelo para JPEG/PNG16 y geometría. | Contrato XRV para PNG16, centro-crop y resize; CheXzero conserva la ruta JPEG. | Parcial. Falta decidir/implementar y revisar la conversión original PNG16→JPEG de CheXzero, luego hacer paridad de ambos adaptadores. El SHA-256 fuente es una declaración del cohort builder, no se recalcula contra un segundo original en esta ruta. |
| CXR-009 | Identificar pesos exactos, hashes y licencias. | Plantilla con los diez nombres CheXzero y hashes pendientes; configuración XRV para export tensor-only fingerprinted. | Abierto. No se localizaron/stagearon pesos; términos de pesos y redistribución sin resolver. |
| CXR-010 | Distinguir linaje específico del checkpoint y de familia/publicación. | `lineage_evidence_granularity` declarado; los claims de familia/publicación no prueban independencia de un checkpoint. | Parcial. Falta evidencia de linaje específica de los archivos finales. |
| CXR-011 | Manejar soporte raro e incertidumbre explícitamente. | Macro-AUROC pareado por paciente, mínimo de 2.000 réplicas y parámetros explícitos de soporte en el protocolo de comparación. | Parcial. Mínimos y plan de precisión requieren firma y datos autorizados; no se analizó prevalencia real. |
| CXR-012 | Separar dependencias base y de inferencia; no ocultar fallas de extras. | Jobs separados de CI y dependencias opcionales. | Configurado, sin ejecutar CI ni revisar el resultado. |
| CXR-013 | Preservar el bundle histórico o declarar su ausencia. | El roadmap mantiene la ausencia de los JSONL/manifiestos como limitación. | Abierto. No reconstruir predicciones perdidas; localizar o documentar formalmente el bundle. |
| CXR-014 | Interrupciones, reintentos y recursos medidos. | Señales manejables terminan en `interrupted`; memoria peak registrada cuando disponible; no-resumible; análisis exige `complete`. | Parcial. `SIGKILL` puede dejar `running`; no se validó en scheduler. |
| CXR-015 | Fuente independiente por paciente para calibración transferida. | Calibración fuente→PadChest declarada `INSUFFICIENT` con la evidencia disponible. | Abierto por linaje. No usar split MIMIC sin prueba documental de separación de ambos modelos. |
| CXR-016 | Compatibilidad de sistemas y permisos de archivos. | Runner declara Linux; no acepta Windows silenciosamente. | Mitigación declarada, no soporte multiplataforma. Validar en Linux destino; Windows no implementado. |
| CXR-017 | Definir RPD y la métrica de intervenciones contrafactuales OTRI. | RPD usa mediana agrupada de diferencias absolutas estudio-etiqueta sobre repeticiones. | Parcial. OTRI permanece sin implementar hasta definir pares válidos y estimando. |
| CXR-018 | Decidir licencia del repositorio y revisar licencias de terceros. | README registra que la licencia del proyecto está pendiente; fuentes mantienen estados separados para código, pesos y datos. | Abierto. Decisión de titulares y revisión de cada permiso. |
| BIC-01–10 | Probar controles frente a escenarios inválidos y controles limpios con oráculo independiente. | Requisitos y alcance están en la hoja de remediación. | No realizado. No se añadieron/ejecutaron fixtures ni se generó resultado BIC. |

## Correcciones científicas relacionadas

- El estimando primario propuesto es la diferencia pareada de macro-AUROC en una misma cohorte y con bootstrap por paciente. Los umbrales de PASS/WARN/FAIL no están firmados.
- Una ausencia de diferencia estadística no se interpreta como equivalencia. El comparador puede evaluar si un IC del 95% cae en un margen declarado, pero no implementa una prueba formal de equivalencia.
- La calibración transferida en MIMIC queda `INSUFFICIENT`; no se ajusta temperatura o Platt hasta probar una fuente independiente por paciente.
- La etiqueta de edema, el conjunto final de etiquetas, edad, sexo, vista y exclusiones requieren justificación/firma clínica. Las perturbaciones sintéticas y OTRI se conservan como fases secundarias.
- Se mantienen los tres objetivos de proyecto. Este primer MVP no sustituye las suites de calibración, abstención, subgrupos, atajos, shift, adquisición, localización/XAI o repetibilidad.

## Alcance de esta actualización

Todo el código nuevo descrito arriba es solo preparación. No se ejecutaron tests, CI, BIC, experimentos, inferencias ni análisis de resultados. No se abrieron imágenes o metadata de PadChest, no se cargaron checkpoints y no se completaron hashes ficticios.
