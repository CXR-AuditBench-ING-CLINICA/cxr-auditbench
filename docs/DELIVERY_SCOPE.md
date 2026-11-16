# Alcance de la entrega de software

*Estado al 16 de noviembre de 2026. La preparación de fases 1–4 está autorizada; la inferencia requiere una segunda aprobación del protocolo congelado.*

---

## 🎯 Qué significa preparado

La entrega reúne módulos, contratos, configuraciones y documentación para organizar una ejecución futura. Se ejecutaron 56 pruebas focalizadas de bootstrap, auditoría de imágenes, manifiestos, mapeo y preprocesamiento sintético XRV; 13 corresponden al bootstrap. También se simuló cobertura con 1.000 cohortes balanceadas; sus límites están en [el informe de cobertura](research/BOOTSTRAP_COVERAGE_2026-11-16.md). Las pruebas de XRV no cargan checkpoint oficial ni verifican paridad numérica. No se presentan métricas clínicas nuevas ni se afirma soporte confirmado de binarios oficiales o hardware remoto.

No se han iniciado inferencias nuevas del benchmark, entrenamientos, conversiones de checkpoints, análisis de predicciones reales ni trabajos del scheduler durante esta preparación. El acceso de datos y de cómputo todavía no está confirmado. No es necesario compartir secretos para completar perfiles de hardware, scheduler y rutas.

El [historial del proyecto](STATUS.md) conserva los recorridos de CheXzero documentados antes de esta restricción. Esos antecedentes no se borran ni se cuentan como validación de los módulos recién incorporados; tampoco constituyen una evaluación externa independiente.

## 📦 Componentes y comprobación disponible

| Componente | Implementación preparada | Evidencia actual y límite |
| --- | --- | --- |
| Registros y elegibilidad | Seis registros de modelo, cuatro datasets, linaje, acceso, etiquetas y barreras de comparación | Validación estructural correcta para 24 pares; las barreras científicas y de licencia siguen activas. |
| Entrada y formatos de cohorte | CSV CheXpert; manifiesto mixto JPEG/PNG gris 16-bit | Pruebas sintéticas; no se abrió PadChest. El lector autorizado desde metadata todavía falta. |
| Adaptadores del benchmark | CheXzero individual para ingeniería previa; MedCLIP/CXR-CLIP `draft`; adaptador XRV local con mapa revisado y carga estricta | Aún falta ensemble CheXzero de diez miembros y despacho XRV en el runner. No se cargó checkpoint. MedCLIP/CXR-CLIP están pausados del MVP activo. |
| Métricas y seis dimensiones | Módulos generales; bootstrap pareado de diferencia de macro-AUROC por paciente | 56 pruebas focalizadas, incluida la simulación de cobertura y casos sintéticos de PNG/XRV. Un escenario balanceado no valida prevalencias bajas, PadChest ni suficiencia estadística real; los casos XRV no verifican el checkpoint oficial o paridad. |
| Análisis offline | Preparación de protocolo y conexión explícita de agregados, evidencia y tarjeta | Integración mediante ejecuciones ficticias en directorios temporales; no se analizan resultados reales ahora. |
| Tarjetas de auditoría | Estados derivados, agregación por dimensión y JSON/Markdown/HTML | Pruebas sintéticas de umbrales, CI, texto malicioso, referencias, copias, hashes y no sobrescritura. Sin puntuación global de seguridad. |
| Preparación de cómputo | Perfiles Bash, Slurm y PBS como plantillas reutilizables | HPC es opcional; no se ha probado scheduler o GPU real. La selección de cómputo depende de autorización institucional y términos de datos. PBS se pausa del MVP operativo. |

Los módulos de análisis no adquieren por sí mismos datos externos, anotaciones de subgrupos ni pares transformados. Para PadChest, la cláusula 7 del acuerdo prohíbe ampliamente derivados; BIMCV y la institución deben interpretar por escrito si permiten metadata agregada, manifiestos y salidas antes de procesar el dataset. Las fuentes y los límites de cada implementación están en [CLASSIFICATION_METRICS.md](CLASSIFICATION_METRICS.md), [EVALUATION_SUITES.md](EVALUATION_SUITES.md), [MODEL_ADAPTERS.md](MODEL_ADAPTERS.md), [AUDIT_CARDS.md](AUDIT_CARDS.md) y [HPC.md](HPC.md).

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

## 🖥️ Entorno de cómputo pendiente

| Información | Estado actual | Cómo se representa |
| --- | --- | --- |
| Acceso de datos y compute | Aún no confirmado | La solicitud de PadChest sigue como borrador; secretos fuera de Git. GPU local o clúster deben estar autorizados por la organización responsable. |
| Scheduler | Sin confirmar | Ejemplos Bash, Slurm y PBS; se selecciona y completa el perfil real posteriormente. |
| GPU y VRAM | Sin confirmar | Dispositivo y recursos explícitos; sin selección ni fallback automático. |
| Driver, CUDA y bibliotecas | Sin confirmar | Entorno específico pendiente de fijar en destino, compatible con el adaptador y la GPU. |
| Rutas, cuenta, cola o partición | Sin confirmar | Placeholders `REQUIRED` y perfiles `template` bloquean la preparación como si fueran valores reales. |
| Datos, pesos y assets exactos | Deben verificarse para el entorno de destino | Contratos, SHA-256, procedencia, términos y archivos offline; no se descargan ni convierten en esta entrega. |

Generar un bundle no ejecuta sus scripts. La compatibilidad binaria, memoria necesaria, paridad numérica y determinismo solo podrán comprobarse en el sistema autorizado elegido. El usuario mantiene el control del lanzamiento y dará una segunda aprobación explícita una vez revisado el commit/hash congelado.

## 📋 Recorrido después de recibir acceso

1. Firmar las decisiones científicas propuestas y pedir acceso a metadata de PadChest antes de imágenes; verificar términos y el esquema autorizado.
2. Integrar el loader PNG, las reglas de cohorte y los adaptadores del ensemble CheXzero y XRV, con cargas locales estrictas y pruebas de paridad.
3. Completar la validación sintética, revisar perfiles de cómputo opcionales y preparar un bundle reproducible.
4. Congelar el protocolo por commit/hash y solicitar una segunda aprobación explícita de ejecución.
5. Solo tras esa aprobación y los accesos autorizados, ejecutar replicaciones y comparación primaria; luego calcular Δ + IC y documentar evidencia.

La entrega actual cubre preparación y comprobaciones de software. La aceptación científica, la validación de binarios y el funcionamiento en el entorno de cómputo autorizado permanecen explícitamente pendientes.

El diseño científico en curso está en [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md) y [PRIMARY_COMPARISON_2026-11-10.md](research/PRIMARY_COMPARISON_2026-11-10.md). La calibración transferida queda `INSUFFICIENT` hasta documentar una fuente de ajuste independiente de CheXzero y de la DenseNet seleccionada.
