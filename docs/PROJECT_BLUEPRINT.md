# CXR-AuditBench: blueprint del proyecto

_Resumen para planificación y presentación. Actualizado el 30 de noviembre de 2026 a partir del informe técnico integral y de la inspección documental del repositorio; no se ejecutaron pruebas ni inferencia para esta actualización._

---

## 🧭 Blueprint del proyecto

**CXR-AuditBench** es un benchmark modular y trazable para evaluar modelos de radiografías de tórax entre datasets y condiciones. Busca mantener conectados los artefactos exactos del modelo, las versiones de los datasets, el mapeo de etiquetas, la inferencia, la evaluación estadística y los informes mediante una procedencia explícita.

### Alcance global y primer hito

La propuesta científica aprobada conserva tres fases: (I) registro, linaje y elegibilidad; (II) motor de evaluación multidimensional; y (III) benchmark congelado con Model Audit Cards. El alcance global incluye generalización externa, calibración, incertidumbre y abstención, OOD, shortcuts y contrafactuales, subgrupos, robustez de adquisición, localización/XAI cuando la tarea lo permita, reproducibilidad y comportamiento computacional. El MVP de dos modelos es el primer hito ejecutable de esta plataforma, no una sustitución de su alcance.

El MVP propuesto compara el **ensemble publicado de diez checkpoints de CheXzero** con **TorchXRayVision DenseNet121 `mimic_ch`**, sobre los mismos estudios elegibles de PadChest con referencia manual. `mimic_nb` se propone como análisis de sensibilidad. Como pregunta complementaria, el **Benchmark Integrity Challenge (BIC)** evaluaría si los controles detectan comparaciones inválidas sin una tasa inaceptable de falsos bloqueos, usando únicamente fixtures sintéticos o permitidos y un oráculo definido antes de ejecutarlo. Las decisiones científicas siguen pendientes de aprobación; el benchmark PadChest aún no se ha ejecutado.

El proyecto no resume la evidencia en un puntaje único de seguridad. Presenta estimaciones, incertidumbre, soporte, procedencia y el estado explícito `INSUFFICIENT_EVIDENCE` cuando falta evidencia o una regla preespecificada.

## 🏗️ Arquitectura del proyecto

```mermaid
flowchart LR
    accTitle: Arquitectura de CXR-AuditBench
    accDescr: Los datos autorizados y los artefactos exactos pasan por preparación de cohorte, auditoría de imágenes, adaptadores, inferencia, evaluación estadística pareada y reporte de evidencia. Los componentes aún pendientes para el MVP están marcados.

    cfg["Protocolo, registro y mapa de etiquetas versionados"] --> elig["Elegibilidad y linaje"]
    data["Dataset autorizado y etiquetas manuales"] --> cohort["Lector de cohorte y selección de estudios\nIntegración PadChest pendiente"]
    cohort --> audit["Decodificación y auditoría de imagen\nSoporte PNG gris 16-bit preparado"]
    model["Pesos y fuente exactos del modelo"] --> adapt["Adaptadores\nEnsemble CheXzero pendiente\nIntegración XRV al runner pendiente"]
    audit --> adapt
    elig --> adapt
    adapt --> infer["Predicciones normalizadas por estudio"]
    infer --> eval["Evaluación primaria\nΔ macro-AUROC + IC agrupado por paciente"]
    cohort --> eval
    eval --> evidence["Evidencias e informe de auditoría"]
    cfg --> evidence
```

| Módulo | Responsabilidad | Estado para el MVP |
|---|---|---|
| `registry/` | Registrar modelos, datasets, etiquetas, acceso y linaje conocido | Existe; el registro de linaje y elegibilidad está documentado. |
| `adapters/` | Traducir entradas y salidas específicas a contratos compartidos | Existe el adaptador de un checkpoint CheXzero para ingeniería previa; faltan el ensemble y la integración XRV al runner. |
| `harmonization/` | Aplicar mapeos versionados y revisados entre etiquetas | Existe la estructura; faltan el mapeo PadChest y su aprobación clínica. |
| `inference/` | Producir predicciones normalizadas desde una configuración elegible y congelada | Existe un runner general; falta la cohorte PadChest y el despacho de los adaptadores objetivo. |
| `evaluation/` | Calcular la estimación primaria, incertidumbre y análisis secundarios por separado | Existen módulos generales; el bootstrap pareado por paciente está implementado y evaluado sintéticamente. |
| `evidence/` y `reporting/` | Conservar procedencia y exportar estimaciones, límites y estados | Existen tarjetas e informes; todavía no hay evidencia PadChest. |
| `configs/`, `schemas/`, `scripts/` | Definir contratos, configuraciones y operaciones reproducibles | Existen; los perfiles de cómputo son plantillas, no validaciones de hardware real. |

**Flujo de radiografía a resultado:** una vez autorizados los datos, el lector selecciona estudios elegibles y sus etiquetas manuales; la auditoría verifica la representación de la imagen; cada adaptador exacto del modelo produce scores; se alinean las predicciones con las etiquetas por estudio; el análisis primario calcula el contraste pareado y su incertidumbre por paciente; finalmente, la capa de evidencia registra entradas y limitaciones. El adaptador de inferencia no decide si la comparación es científicamente válida: eso depende del protocolo y las verificaciones de linaje.

## ❓ Preguntas de investigación

### Pregunta global del proyecto

¿Puede una infraestructura auditable identificar fallos de generalización, calibración, abstención, OOD, shortcuts, subgrupos, robustez y reproducibilidad que las métricas publicadas originalmente no muestran?

### Pregunta primaria propuesta

En los mismos estudios elegibles de PadChest con etiquetas de referencia manual, ¿cuál es la diferencia pareada de macro-AUROC entre el ensemble publicado de CheXzero de diez checkpoints y TorchXRayVision DenseNet121 `mimic_ch`?

\[
\Delta = \operatorname{macroAUROC}(\text{CheXzero}) - \operatorname{macroAUROC}(\text{XRV mimic\_ch})
\]

Se propone un intervalo del 95% mediante bootstrap pareado agrupado por paciente, usando los mismos pacientes remuestreados para ambos modelos. Este contraste compara dos artefactos publicados; por sí solo no identifica un efecto causal de entrenamiento “zero-shot” frente a “supervisado”. El par de modelos, la cohorte, el mapeo de etiquetas, la regla de vistas/imágenes y otras decisiones deben aprobarse y congelarse.

### Preguntas secundarias (solo si se especifican y hay soporte)

1. ¿Cambia el contraste primario bajo opciones de sensibilidad predefinidas, como `mimic_nb`, el tratamiento de la jerarquía de etiquetas o una cohorte solo PA?
2. ¿Cómo varían las estimaciones por etiqueta y por estratos de vista elegibles, mostrando soporte e incertidumbre para cada estrato?
3. ¿Reproducen las implementaciones exactas las salidas de sus fuentes oficiales con entradas idénticas y dentro de una tolerancia declarada antes de evaluar?

### Pregunta complementaria sobre integridad del benchmark

¿Los controles de linaje, alineación por claves, identidad de artefactos y protocolo congelado reducen la aceptación de comparaciones inválidas frente a un flujo de referencia, manteniendo una tasa de falsos bloqueos predeclarada? Esta pregunta evalúa la plataforma, no el rendimiento clínico de los modelos.

La calibración transferida, la sensibilidad a prompts, la predicción selectiva, la robustez de adquisición, las disparidades entre subgrupos y el marco general de seis dimensiones quedan como análisis separados o futuros. No entran automáticamente en el resultado del MVP: cada uno necesita un estimando válido, autorización de datos, soporte y reglas preespecificadas. La calibración transferida desde MIMIC está registrada actualmente como `INSUFFICIENT`, porque no se ha establecido un linaje fuente limpio y disjunto para los dos modelos propuestos.

## 🎯 Qué se quiere evaluar

El MVP busca evaluar la **discriminación comparativa en una cohorte común externa al entrenamiento**, con incertidumbre y procedencia explícitas. También busca comprobar que los adaptadores de software corresponden a las implementaciones oficiales antes de analizar sus predicciones.

El resultado por sí solo no demostrará seguridad clínica, beneficio para pacientes, superioridad causal, equivalencia ni generalización a todos los hospitales. No se afirmará que los modelos son “comparables” o “equivalentes” sin un margen científicamente justificado y aprobado antes de ver los resultados. PadChest ya aparece en evaluaciones publicadas: debe describirse como externa a los corpus de entrenamiento relevantes, pero previamente reportada; no como un conjunto nuevo o ciego.

## 📍 Estado actual

### Estado al 30 de noviembre de 2026

La revisión técnica reporta 397/397 comprobaciones en el entorno Linux con dependencias CPU ampliadas, pero las comprobaciones son de ingeniería y no evidencian rendimiento clínico. En la misma instantánea, **0 de 24 pares modelo-dataset** cumplían elegibilidad externa; **12 hashes** identificaban archivos candidatos, sin demostrar paridad numérica; y el registro conservaba **18 hallazgos abiertos** (1 P0, 12 P1, 4 P2 y 1 P3). No hay una estimación primaria de PadChest. Estos valores son la línea base transcrita del informe del 30 de noviembre y no se reejecutaron.

Después de esa instantánea se incorporaron cambios locales: alineación del bootstrap por IDs de estudio; hash calculado sobre el mapa XRV canónico one-to-one; puerta CLI/HPC para comparar los bytes del protocolo con el SHA-256 aprobado antes de leer la ubicación del dataset o cargar pesos; RPD agregado sobre diferencias estudio-etiqueta de todas las repeticiones; linaje con alcance de evidencia explícito; y controles de dependencias opcionales y de ejecución Linux. La evidencia de publicación ahora queda separada de evidencia que identifica el checkpoint exacto. Estos cambios no se han probado después de editarse; no se cuentan como hallazgos cerrados hasta revisarlos y validarlos.

### Preparado en el repositorio

- Registro modular, documentación de linaje, contratos de datos/modelos, módulos de evaluación, registros de evidencia y generación de tarjetas e informes.
- Bootstrap pareado por paciente para la diferencia propuesta de macro-AUROC.
- Se registraron **56 pruebas focalizadas aprobadas** para bootstrap, auditoría de imágenes, manifiestos, mapeo de etiquetas y contratos XRV sintéticos. No cargaron pesos oficiales ni establecieron paridad numérica.
- Una simulación de bootstrap en 1.000 cohortes balanceadas informó cobertura empírica de 94,1% (IC Monte Carlo de Wilson al 95%: 92,46%–95,40%). Es una comprobación de software en un solo escenario balanceado, no evidencia de rendimiento o precisión en PadChest.
- Plan de acceso y revisión metadata-first de PadChest. Según el último registro de estado, la solicitud era un borrador no enviado; no se habían descargado ni procesado metadata o imágenes PadChest.

### Ejecución histórica de ingeniería (no es el benchmark MVP)

Se ejecutó un solo checkpoint de CheXzero —no el ensemble de diez modelos— en CheXpert-v1.0-small validation: **202 imágenes frontales de 200 estudios y 200 pacientes**. Los scores de varias imágenes se promediaron por estudio. Es una ejecución de ingeniería sobre datos de desarrollo, no una evaluación externa independiente ni una réplica del ensemble publicado.

| Hallazgo | AUROC | Precisión promedio (AP) | Brier | ECE |
|---|---:|---:|---:|---:|
| Atelectasia | 0.7829 | 0.6168 | 0.2483 | 0.2124 |
| Cardiomegalia | 0.8444 | 0.7131 | 0.2447 | 0.2532 |
| Consolidación | 0.8845 | 0.5443 | 0.2486 | 0.3401 |
| Edema | 0.8746 | 0.7291 | 0.2461 | 0.2949 |
| Derrame pleural | 0.8824 | 0.8063 | 0.2460 | 0.3150 |

Tres repeticiones en CPU produjeron cero diferencias en los 1.000 scores comparados por estudio. No se estimaron intervalos de confianza; Brier y ECE de esta cohorte no demuestran calibración clínica.

### Puertas que faltan antes de ejecutar el benchmark

1. Cerrar autorización y gobernanza: release, usos permitidos, usuarios, host, derivados, retención, publicación y determinación ética.
2. Completar identidad y elegibilidad: hashes de pesos descargables, código/licencias, linaje a nivel de artefacto y pares sin `UNKNOWN` para afirmaciones externas.
3. Aprobar cohorte y mapa clínico: reglas de referencia, semántica, vistas, exclusiones, deduplicación y soporte.
4. Integrar el lector y los modelos; demostrar alineación por claves, paridad y ejecución con fixtures sin acceder a imágenes de evaluación.
5. Congelar estimando, soporte, réplicas, incertidumbre y análisis secundarios; todo digest modificado requiere otra aprobación.
6. Completar el preflight G1–G7 y obtener la segunda autorización explícita antes de inferir en la cohorte confirmatoria.

OTRI permanece fuera del software: aún no tiene una definición operativa aprobada y faltan pares contrafactuales clínicamente válidos.

El detalle está en [estado del proyecto](STATUS.md), [alcance de entrega](DELIVERY_SCOPE.md), [protocolo de investigación](RESEARCH_PROTOCOL.md), [decisiones pendientes de firma](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md) y [plan de acceso a PadChest](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md). Las plantillas HPC/scheduler son opcionales; ningún supercomputador específico es un requisito metodológico.

## ✨ Novedad potencial del proyecto

La contribución potencial es **metodológica y de reproducibilidad**: un flujo modular que conecte el linaje exacto de modelos y datos con verificaciones de elegibilidad, una comparación pareada en cohorte común, incertidumbre a nivel de paciente e informes que conserven el estado de evidencia insuficiente en lugar de completar vacíos con un puntaje. El diseño también separa inferencia de análisis offline, para revisar y reportar predicciones sin cambiar silenciosamente el modelo o el protocolo.

Debe presentarse como una **contribución potencial**, no como “el primer benchmark” ni como un hallazgo científico demostrado. La comparación principal no se ha ejecutado, varias decisiones siguen sin firma y falta una revisión bibliográfica enfocada para establecer qué aspectos son novedosos frente a benchmarks existentes de radiografía de tórax. PadChest también cuenta con evaluaciones publicadas. La afirmación de novedad debe concretarse después de esa revisión y de obtener resultados auditables.

## 📚 Documentos del proyecto

- [Arquitectura](ARCHITECTURE.md)
- [Protocolo de investigación](RESEARCH_PROTOCOL.md)
- [Hoja de ruta](PROJECT_ROADMAP_2026-11-16.md)
- [Resumen de la ejecución histórica de CheXzero](../outputs/chexzero-first-run-summary.md)
- [Cobertura sintética del bootstrap](research/BOOTSTRAP_COVERAGE_2026-11-16.md)
- [Comparación primaria y revisión del linaje](research/PRIMARY_COMPARISON_2026-11-10.md)
- [Acceso PadChest y revisión metadata-first](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md)
