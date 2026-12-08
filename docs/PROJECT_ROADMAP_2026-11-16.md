# Mapa del proyecto y ruta hasta el benchmark

_CXR-AuditBench — estado revisado el 16 de noviembre de 2026_

## Estado en una página

La base del benchmark y su historial de ingeniería están en el repositorio. El siguiente MVP propuesto compara el ensemble publicado de CheXzero con TorchXRayVision `mimic_ch` en los mismos estudios manuales de PadChest; `mimic_nb` queda como sensibilidad. Aún faltan firmas científicas, acceso a metadata/datos, assets exactos, integración XRV–PadChest y cierre del bundle. La preparación de las fases 1–4 está autorizada. La ejecución real requiere un segundo gate sobre el protocolo congelado.

```mermaid
flowchart TB
    accTitle: Ruta de preparación y ejecución
    accDescr: Distingue lo ya existente, la preparación autorizada, las firmas y accesos pendientes, y la segunda aprobación necesaria antes de cualquier ejecución con imágenes o modelos.

    history["Historial: CheXzero en CheXpert validation\nIngeniería previa"]
    base["Base modular: registros, métricas, evidencia y reportes"]
    prep["Fases 1–4 autorizadas\nprotocolo, acceso, integración, validación"]
    metadata["Metadata PadChest agregada\nantes de abrir imágenes"]
    decisions["Firmar decisiones clínicas/estadísticas\nvariante, etiquetas, vistas, reglas"]
    integration["Integrar ensemble CheXzero + XRV\nlector PadChest y paridad"]
    bundle["Validación de software y bundle\ncommit coherente, sin inferencia"]
    freeze["Preflight tras fases 1–4\ncongelar protocolo y registrar commit/hash"]
    gate{¿Segunda aprobación explícita\nde fase 5?}
    access{¿Datos, pesos y cómputo autorizados?}
    run["Fase 5: replicaciones e inferencia\nsolo con aprobación y accesos"]
    report["Fase 6: análisis de Δ + IC\ny reporte con límites"]
    hpc["HPC opcional\nGPU local autorizada o clúster"]

    history --> base
    base --> prep
    prep --> metadata
    prep --> decisions
    prep --> integration
    prep --> bundle
    metadata --> decisions
    decisions --> freeze
    integration --> bundle
    bundle --> freeze
    freeze --> gate
    gate -->|No| wait["Preparación cerrada; no ejecutar"]
    gate -->|Sí| access
    access -->|No| wait_access["Resolver acceso y volver al preflight"]
    access -->|Sí| run
    hpc -. alternativa de cómputo .-> run
    run --> report
```

**Control actual:** no se han corrido las nuevas replicaciones ni el benchmark PadChest. La autorización de preparación no implica aprobación de cada decisión clínica ni autoriza por sí sola la fase 5.

## Qué existe

| Área | Estado | Evidencia y límite |
|---|---|---|
| Estructura del repositorio | Implementada | Módulos para registro, adaptadores, evaluación, evidencia, reportes, configuraciones y documentación. |
| Revisión y linaje | Avanzada | Fuentes documentadas y relaciones conocidas/desconocidas por dataset y modelo. Elegibilidad se decide por artefacto; registro no certifica el checkpoint local. |
| CheXpert | Adaptador e ingeniería histórica | CSV original y selección por estudio; el historial incluye inferencia de ingeniería en validación. Las imágenes del test oficial no están verificadas localmente. |
| Modelos | Parcial | Adaptadores CheXzero individual, MedCLIP y CXR-CLIP existen; MedCLIP/CXR-CLIP se pausan del MVP. XRV local ya aplica carga estricta de `safetensors` y expone scores de logits crudos, pero no está integrado al runner ni tiene pesos/paridad. CheXzero aún requiere el ensemble de diez miembros. |
| Evaluación | Módulos disponibles | Se mantienen bibliotecas de seis dimensiones. `bootstrap_paired_macro_auroc` ya tiene pruebas focalizadas y validación sintética de cobertura en un escenario balanceado; no se ha validado en PadChest ni en escenarios de prevalencia baja. |
| Evidencia y reportes | Implementados | Manifiestos y tarjetas por dimensión; no hay puntaje compuesto de seguridad. Las tarjetas secundarias no reemplazan el resultado primario Δ + IC. |
| Acceso PadChest | No confirmado | Se preparó un plan metadata-first y un borrador de solicitud que no se ha enviado. El acuerdo restringe redistribución y derivados; BIMCV e institución deben aclarar por escrito el procesamiento propuesto antes de leer metadata. |
| Cómputo | Configurable; HPC opcional | Bash, Slurm y PBS son plantillas. Scheduler, GPU, CUDA, rutas y credenciales aún no están confirmados. Un equipo local solo se usa si la institución y los términos lo autorizan. |

Detalle en [alcance de entrega](DELIVERY_SCOPE.md), [estado e historial](STATUS.md), [protocolo](RESEARCH_PROTOCOL.md), [decisiones para firma](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md), [contrato XRV–PadChest](research/XRV_PADChest_INTEGRATION_CONTRACT_2026-11-14.md) y [plan de acceso](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md).

## Pregunta primaria propuesta

En el subconjunto de PadChest con referencia manual, estimar la diferencia pareada de macro-AUROC entre el ensemble CheXzero publicado y la DenseNet121 XRV `mimic_ch`, sobre la misma cohorte y etiquetas armonizadas. `mimic_nb` queda para sensibilidad. La unidad es el estudio; el intervalo del 95% se calcula con bootstrap agrupado por paciente. Este contraste compara artefactos completos y no identifica un efecto causal de entrenamiento zero-shot frente a supervisado.

Las propuestas clínicas y estadísticas siguen pendientes de firma: cuatro etiquetas primarias candidatas, edema como sensibilidad, agregación de descendientes, selección de vistas PA/AP, exclusiones y reglas para incertidumbre/no mención. La metadata agregada se revisará antes de abrir imágenes; sus prevalencias y tamaños de clúster informarán la precisión, pero no fijarán por sí solos el margen de equivalencia δ.

El informe mostrará primero Δ y su IC pareado. Sin δ justificado y firmado antes de conocer resultados no se afirmará equivalencia. Calibración transferida desde MIMIC permanece `INSUFFICIENT` por el linaje disponible; MedCLIP, CXR-CLIP, PBS y dimensiones no estimables bajo este diseño están fuera del MVP activo.

## Fases y puertas

| Fase | Trabajo | Resultado revisable | Estado |
|---:|---|---|---|
| 1 | Cerrar el protocolo científico: ensemble, variante XRV, etiquetas, vistas, denominador, incertidumbre y tolerancias. | Protocolo firmado por decisión, versionado y sin criterios adaptados a resultados. | En preparación; las recomendaciones están pendientes de firma. |
| 2 | Confirmar release/términos PadChest, disponibilidad de metadata, etiquetas manuales y assets exactos de modelos. | Informe agregado de metadata, contratos completos y fingerprints; sin imágenes para planificación. | En preparación; acceso y archivos aún no disponibles. |
| 3 | Completar lector de cohorte autorizado, manifiesto de estudios, integración del adaptador XRV, ensemble CheXzero y despacho del runner. | Integración offline con pruebas sintéticas, carga segura y paridad contra referencias de software/tensores. | Parcial: auditoría PNG16, manifiesto mixto y adaptador XRV están implementados; falta el lector de metadata, ensemble y runner. |
| 4 | Validar contratos y escenarios sintéticos, revisar dependencias, preparar perfil de cómputo y hacer commits coherentes. | Bundle preflight revisable y estado de software documentado. | En curso; 56 pruebas focalizadas pasaron. Ninguna carga el checkpoint XRV ni verifica paridad oficial. |
| Preflight tras 1–4 | Completar las firmas y bloqueos de datos/assets, congelar el protocolo y presentar su commit/hash con el plan exacto. | Protocolo revisable e identificador inmutable para decidir si empieza la fase 5. | Pendiente; no es una fase de ejecución y no implica aprobación automática. |
| 5 | Ejecutar paridad de ambos adaptadores; replicar CheXzero en el test oficial de CheXpert cuando los archivos exactos estén disponibles; luego ejecutar la comparación primaria autorizada. | Predicciones trazables, logs, hashes, incidencias y desviaciones del plan aprobado. | No autorizada todavía; requiere un segundo sí explícito sobre el commit/hash y acceso independiente a datos, assets y cómputo. |
| 6 | Calcular Δ e IC, evaluar solo análisis secundarios estimables y preparar el informe. | Reporte reproducible encabezado por Δ + IC, con límites y tarjetas complementarias. | Futuro; depende de resultados de fase 5. |

## Aprobaciones y límites vigentes

- **Autorizado ahora:** preparación de fases 1–4, revisión documental, borrador de solicitud de acceso, implementación, comprobaciones de software/sintéticas y commits locales coherentes.
- **Requiere firma antes de congelar:** variante y artefactos, taxonomía, jerarquía de etiquetas, vistas y exclusiones, tolerancias, soporte, criterio de replicación y δ si se formula equivalencia.
- **Requiere segunda aprobación:** inferencia, replicación en imágenes de evaluación, bootstrap sobre scores reales o envío de trabajos a un scheduler. La aprobación debe referirse al commit/hash congelado y al plan de ejecución concreto.
- **Acceso aparte:** la aprobación científica no sustituye los permisos del proveedor ni la política institucional. La solicitud BIMCV no se ha enviado; GPU local o HPC deben pertenecer al entorno autorizado.

## Bloqueos concretos antes de la fase 5

| Bloqueo | Falta resolver | Qué habilita |
|---|---|---|
| Firmas del protocolo | Confirmar modelo/variante, cuatro etiquetas primarias y mapeo, descendientes, incertidumbre/no mención, vistas/desempate, exclusiones, soporte mínimo y tolerancia numérica. Decidir si se propone equivalencia y firmar δ con una justificación científica; si no, reportar Δ + IC sin llamarla equivalencia. | Congelar denominador, score, regla de salida y criterio interpretativo antes de mirar predicciones. |
| Acceso y términos | BIMCV e institución deben interpretar por escrito la cláusula 7 para metadata, cohortes/manifiestos, predicciones, agregados y publicación; confirmar si se puede acceder primero al CSV. También falta verificar las imágenes y etiquetas del test oficial de CheXpert. | Permiso para leer metadata de PadChest y, más tarde, procesar solo los datos autorizados; cohortes de replicación verificables. |
| Assets | Identificar y hashear los diez pesos CheXzero y el XRV `mimic_ch` primario; mantener `mimic_nb` como sensibilidad. | Reproducibilidad por artefacto exacto y carga local segura. |
| Integración y paridad | Implementar lector de metadata autorizado, despacho en runner y ensemble CheXzero; convertir/verificar XRV a formato de carga segura. Comparar ambos adaptadores contra las fuentes oficiales con los mismos tensores y tolerancia predeclarada. | Puerta de paridad nivel 1 para ambos; no sustituible por pruebas sintéticas. |
| Replicación publicada | Solo CheXzero tiene aquí un objetivo exacto propuesto: su ensemble en CheXpert test. XRV no tiene una cifra publicada alineada con estos checkpoints concretos. | Puerta nivel 2 para CheXzero; XRV queda sin replicación numérica publicada (`INSUFFICIENT`) y se valida por paridad. |
| Viabilidad de la cohorte | Tras autorización escrita, contar metadata manual, prevalencias con/sin descendientes y tamaños de clúster; evaluar precisión bajo escenarios definidos. La prevalencia no elige δ por sí sola. | Confirmar soporte y precisión esperados antes de abrir imágenes o scores. |

El borrador de acceso está preparado, no enviado. La solicitud de acceso necesita presentarse por el investigador responsable y no se enviará desde este trabajo sin autorización explícita para contactar al proveedor.

No se copiarán secretos, identificadores de pacientes, datos clínicos ni pesos restringidos al repositorio. Los antecedentes de CheXzero en CheXpert validation se conservan como ingeniería previa y no son resultado de esta comparación externa.
