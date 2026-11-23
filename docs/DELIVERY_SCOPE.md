# Alcance de la entrega de software

*Estado al 10 de noviembre de 2026. El usuario realizará los experimentos en un supercomputador separado; esta entrega prepara y comprueba software con entradas sintéticas.*

---

## 🎯 Qué significa preparado

La entrega reúne módulos, contratos, configuraciones de ejemplo, pruebas y documentación para organizar una ejecución futura. La comprobación actual cubre comportamiento de software con agregados inventados, archivos temporales y stubs. No se presentan métricas clínicas nuevas ni se afirma soporte confirmado de los binarios oficiales o del hardware remoto.

No se han iniciado nuevas inferencias, entrenamientos, conversiones de checkpoints, análisis de predicciones reales ni trabajos del scheduler durante esta preparación. Las credenciales del supercomputador todavía están pendientes. No es necesario compartir secretos para completar los campos públicos de hardware, scheduler y rutas cuando el usuario disponga de esa información.

El [historial del proyecto](STATUS.md) conserva los recorridos de CheXzero documentados antes de esta restricción. Esos antecedentes no se borran ni se cuentan como validación de los módulos recién incorporados; tampoco constituyen una evaluación externa independiente.

## 📦 Componentes y comprobación disponible

| Componente | Implementación preparada | Evidencia actual y límite |
| --- | --- | --- |
| Registros y elegibilidad | Modelos, datasets, linaje, acceso, etiquetas y barreras de comparación | Revisión documental previa y pruebas estructurales; las barreras científicas y de licencia siguen activas. |
| Entrada CheXpert original | Lectura de contratos CSV, preservación de etiquetas y agrupación por estudio | Pruebas de software e historial anterior; no se vuelven a abrir datos reales en esta entrega. |
| Tres adaptadores de modelos | CheXzero; MedCLIP ResNet50; CXR-CLIP ResNet50 con ruta binaria de prompts | Cambios actuales probados sintéticamente. MedCLIP/CXR-CLIP usan stubs y contratos `draft`; no hay carga de sus checkpoints oficiales. |
| Métricas y seis dimensiones | Bibliotecas de clasificación, incertidumbre, selectividad y comparaciones | Pruebas numéricas sintéticas. No se ha establecido suficiencia estadística ni validez clínica sobre cohortes reales. |
| Análisis offline | Preparación de protocolo y conexión explícita de agregados, evidencia y tarjeta | Integración mediante ejecuciones ficticias en directorios temporales; no se analizan resultados reales ahora. |
| Tarjetas de auditoría | Estados derivados, agregación por dimensión y JSON/Markdown/HTML | Pruebas sintéticas de umbrales, CI, texto malicioso, referencias, copias, hashes y no sobrescritura. Sin puntuación global de seguridad. |
| Preparación HPC | Perfiles Bash, Slurm y PBS; scripts, plan y huellas de archivos | Pruebas con perfiles ficticios y validación sintáctica. No se ha contactado ni probado un scheduler o GPU real. |

Los módulos de análisis no adquieren por sí mismos datos externos, anotaciones de subgrupos ni pares transformados. Esas entradas deberán prepararse bajo un protocolo autorizado. Las fuentes y los límites de cada implementación están en [CLASSIFICATION_METRICS.md](CLASSIFICATION_METRICS.md), [EVALUATION_SUITES.md](EVALUATION_SUITES.md), [MODEL_ADAPTERS.md](MODEL_ADAPTERS.md), [AUDIT_CARDS.md](AUDIT_CARDS.md) y [HPC.md](HPC.md).

## 📊 Las seis dimensiones

| Dimensión | Software disponible | Condición pendiente para interpretar evidencia real |
| --- | --- | --- |
| Generalización externa | Comparaciones por sitio, brecha EGG y peor sitio WSP | Cohortes elegibles, tarea y escala compatibles, ontología revisada y linaje suficiente para una afirmación externa. |
| Calibración | Brier y ECE cuando el contrato declara probabilidades | Semántica de salida verificada, bins y soporte preespecificados; una salida en `[0,1]` no demuestra calibración. |
| Predicción selectiva | Riesgo-cobertura y AURC con empates tratados conjuntamente | Regla de decisión, confianza, soporte y política de uso establecidos previamente. |
| Atajos y contrafactuales | Comparaciones emparejadas, SRI y CCR | Intervención validada, pares correctos y preservación del objetivo; no basta una transformación de imagen arbitraria. |
| Subgrupos | Soporte por grupo y disparidad SPR | Categorías públicas autorizadas, correspondencia de cohortes y soporte mínimo justificado. |
| Robustez de adquisición | Comparaciones emparejadas entre condición original y modificada | Perturbaciones o condiciones de adquisición justificadas y validadas; no se generan resultados de robustez sin esos pares. |

EGG, WSP, PRR, SPR, SRI y CCR se identifican como propuestas operativas del proyecto cuando corresponde; su implementación no los convierte en indicadores clínicos validados. Los estados `PASS`, `WARN` y `FAIL` requieren reglas preespecificadas. Cuando faltan reglas, intervalos exigidos o evidencia suficiente, la tarjeta conserva `INSUFFICIENT_EVIDENCE` y explica el motivo.

## 🖥️ Entorno remoto pendiente

| Información | Estado actual | Cómo se representa |
| --- | --- | --- |
| Credenciales y acceso | El usuario espera la provisión del centro | Se mantienen fuera de Git; no se solicitan tokens ni claves para preparar el software. |
| Scheduler | Sin confirmar | Ejemplos Bash, Slurm y PBS; se selecciona y completa el perfil real posteriormente. |
| GPU y VRAM | Sin confirmar | Dispositivo y recursos explícitos; sin selección ni fallback automático. |
| Driver, CUDA y bibliotecas | Sin confirmar | Entorno específico pendiente de fijar en destino, compatible con el adaptador y la GPU. |
| Rutas, cuenta, cola o partición | Sin confirmar | Placeholders `REQUIRED` y perfiles `template` bloquean la preparación como si fueran valores reales. |
| Datos, pesos y assets exactos | Deben verificarse para el entorno de destino | Contratos, SHA-256, procedencia, términos y archivos offline; no se descargan ni convierten en esta entrega. |

Generar un bundle HPC no ejecuta sus scripts. La compatibilidad binaria, memoria necesaria, paridad numérica y determinismo en GPU solo podrán comprobarse en el sistema de destino. El usuario mantiene el control del lanzamiento de experimentos.

## 📋 Recorrido después de recibir acceso

1. Completar el perfil real del centro y fijar un entorno compatible con cada familia de modelos. Esto conecta las plantillas con recursos y rutas verificables.
2. Resolver licencias, assets, checkpoints y contratos de salida exactos. Esto evita tratar variantes distintas como el mismo modelo.
3. Congelar cohortes, etiquetas, agrupamiento, métricas, intervenciones y reglas de decisión bajo una versión de protocolo. Esto permite interpretar los resultados sin ajustar criterios después de verlos.
4. Preparar y revisar los bundles de trabajo y análisis. El resultado de esta fase es un plan revisable, todavía sin ejecución.
5. Ejecutar los experimentos cuando el usuario lo decida en el supercomputador y conservar su trazabilidad. Solo después se podrá evaluar la evidencia real y emitir sus tarjetas.

La entrega actual cubre preparación y comprobaciones de software. La aceptación científica, la validación de binarios y el funcionamiento en el supercomputador permanecen explícitamente pendientes.
