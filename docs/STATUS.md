# Actualización de auditoría — 30 de noviembre de 2026

Esta sección incorpora la revisión técnica integral del 30 de noviembre de 2026, referida a `main` en `18107d5` y a `feat/padchest-benchmark-preparation` en `1be5557`. Resume evidencia transcrita de esa revisión; no representa una nueva ejecución del repositorio.

### Correcciones preparadas después de la revisión

En la continuación actual se añadieron el despacho local del ensemble CheXzero y XRV, sus plantillas incompletas, una comparación primaria pareada por paciente y un contrato más estricto para emparejar imágenes de origen, estudios, pacientes y referencias. También se separó la guía de la comparación y se corrigieron descripciones que afirmaban que aún no existían rutas de modelo. El manifiesto actual es `engineering-run-0.4.0`.

Estos cambios siguen sin validación independiente. No se corrieron pruebas, CI, BIC, modelos o análisis de scores, y no se leyeron radiografías ni metadata de PadChest. Permanecen pendientes el acceso/autorización, reader, conversión aprobada de PNG16 a JPEG para CheXzero, assets/hashes/licencias, firma de etiquetas y reglas estadísticas, paridad numérica y aprobación específica antes de la fase de ejecución. Por ello, la revisión de 18 hallazgos y el reto BIC sigue siendo una línea base abierta; no se declara cerrado ningún hallazgo.

- **Alcance:** se conserva la propuesta científica de tres fases y sus dimensiones multidimensionales. La comparación CheXzero–XRV en PadChest es el primer MVP, no el alcance total del proyecto.
- **Estado del benchmark:** no hay una estimación primaria de PadChest y la revisión registra 0/24 pares modelo-dataset elegibles para una afirmación externa.
- **Ingeniería:** la revisión registra 397/397 comprobaciones en Linux con dependencias CPU ampliadas. Son comprobaciones sintéticas/de software; no demuestran rendimiento clínico ni paridad de adaptadores.
- **Identidad:** 12 hashes de pesos verifican identidad de archivos candidatos, no la equivalencia numérica de las rutas oficiales.
- **Hallazgos en esa instantánea:** la revisión registró 18: 1 P0, 12 P1, 4 P2 y 1 P3. Es la línea base anterior a las correcciones locales de abajo, no un conteo actualizado ni una afirmación de que todos continúen intactos.
- **Acceso:** según la evidencia revisada, el acceso PadChest seguía sin autorización documentada y la solicitud metadata-first no tenía constancia de envío. No se deben leer metadata ni imágenes hasta resolver los permisos.
- **Resultados históricos:** las cifras de CheXpert provienen de la documentación del proyecto; los JSONL/manifests no estaban disponibles para recalcularlas independientemente.
- **Remediación local posterior:** el bootstrap pareado alinea cada modelo por ID de estudio; el adaptador XRV verifica que el hash corresponda al mapa canónico one-to-one; la ejecución exige el SHA-256 aprobado de los bytes exactos del protocolo antes de leer la ubicación del dataset o cargar pesos; y la tarjeta agrega RPD sobre las diferencias estudio-etiqueta de todas las repeticiones. La matriz de linaje distingue evidencia específica del checkpoint de evidencia de publicación y la puerta externa exige el nivel específico. El preprocesamiento XRV omite sus comprobaciones si faltan extras; el runner rechaza hosts no Linux, registra estados de interrupción y mide memoria máxima cuando está disponible. La configuración de análisis usa 2.000 réplicas y CI contiene jobs base y CPU-inference.
- **Validación pendiente:** no se han ejecutado pruebas/CI después de estos cambios ni se ha revisado el resultado de la nueva matriz. Las ejecuciones parciales quedan `running` si no pueden manejarse las señales, no son reanudables y el analizador requiere manifiesto completo; la recuperación sigue abierta. La revisión técnica continúa como línea base y la inferencia PadChest sigue cerrada.
- **Documentación:** se actualizaron el blueprint, la hoja de remediación y una copia nueva de la presentación para reflejar alcance, evidencia y puertas G1–G7. No se ejecutó inferencia ni se abrió la fase confirmatoria.

El plan de remediación actualizado está en [REMEDIATION_ROADMAP_2026-11-30.md](REMEDIATION_ROADMAP_2026-11-30.md).

## Registro de preparación — 16 de noviembre de 2026 (histórico)

## Alcance actual: preparación autorizada, benchmark sin ejecutar

El usuario autorizó continuar las fases de preparación 1–4. La fase 5 (replicaciones e inferencia con imágenes de evaluación) requiere una segunda aprobación explícita del protocolo congelado, identificado por commit o SHA-256. El cómputo no está fijado a un supercomputador: puede ser local o remoto solo si los términos de acceso y la política institucional lo permiten. No se han ejecutado nuevas inferencias del benchmark PadChest, no se volvieron a analizar predicciones reales y no se abrieron radiografías ni checkpoints oficiales.

El código conserva adaptadores y módulos del benchmark general. El MVP activo se ha delimitado a la comparación del ensemble publicado de diez checkpoints de CheXzero con XRV `mimic_ch`, dejando `mimic_nb` como sensibilidad; MedCLIP, CXR-CLIP, PBS y dimensiones no estimables quedan pausados. Se añadieron auditoría PNG gris 16-bit, soporte de PNG en manifiestos y un adaptador XRV que exige un mapa revisado, fuente fijada y pesos `safetensors` con carga estricta. Falta conectar ese adaptador y un lector de metadata PadChest al runner, implementar el ensemble CheXzero y comprobar paridad. La validación sintética nueva del bootstrap pareado y sus límites están en [el registro de cobertura](research/BOOTSTRAP_COVERAGE_2026-11-16.md); no valida datos reales ni prevalencias bajas.

El detalle de lo implementado, lo probado y lo pendiente está en [DELIVERY_SCOPE.md](DELIVERY_SCOPE.md). Los contratos adicionales permanecen `draft` hasta fijar assets, procedencia y entorno; los perfiles de cómputo permanecen `template`. Los resultados ausentes se conservan como evidencia insuficiente, sin cifras clínicas ni estados de seguridad inventados.

Panorama visual, fases, decisiones y el segundo gate: [mapa del proyecto](PROJECT_ROADMAP_2026-11-16.md). Las propuestas que requieren firma están en [decisiones para firma](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md); los términos actuales y el plan de acceso metadata-first están en [acceso a PadChest](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md). La solicitud al proveedor sigue como borrador no enviado.

## Preparación y validación — 16 de noviembre

- Se implementó `bootstrap_paired_macro_auroc`, con remuestreo agrupado por paciente, y se añadieron pruebas focalizadas. Las 13 pruebas de `tests.test_evaluation_uncertainty` pasaron.
- Se añadieron `audit_png16`, soporte explícito de PNG gris 16-bit en el manifiesto y un adaptador XRV que exige commit de fuente, mapa de salida revisado, SHA-256 y estado `safetensors` con carga estricta. Las pruebas nuevas y existentes de auditoría de imagen, manifiesto, contrato/preproceso XRV y bootstrap sumaron 56 aprobadas. No probaron carga del checkpoint oficial ni paridad numérica.
- Una simulación sintética de 1.000 cohortes balanceadas obtuvo 94,1% de cobertura (IC Monte Carlo de Wilson del 95%: 92,46%–95,40%); el cálculo se comparó con una referencia NumPy independiente. La cobertura sigue sin evaluarse en prevalencias bajas o tamaños de clúster variables.
- Se actualizaron el mapa, registro y configuración para diferenciar el ensemble de CheXzero del checkpoint individual histórico, priorizar `mimic_ch`, y dejar `mimic_nb` como sensibilidad.
- La página y acuerdo oficiales actuales de PadChest se revisaron; no se solicitó acceso ni se descargó metadata/imágenes. El proveedor pide solicitud formal para la base completa y el acuerdo exige proteger redistribución y revisar el tratamiento de derivados. Véase [nota de acceso](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md).
- Siguen pendientes las firmas clínicas/estadísticas, la revisión escrita de BIMCV y de la institución sobre derivados, el acceso metadata-first, los hashes de los diez checkpoints CheXzero y XRV, ensemble y despacho al runner, paridad de adaptadores y bundle final.
- No se corrieron experimentos del benchmark: no se leyeron imágenes o checkpoints ni se analizaron scores reales. Las pruebas y la simulación fueron solo de software y datos sintéticos.

## Avance técnico — 14 de noviembre

- Se documentó el contrato de integración XRV–PadChest: loader PNG que preserve anotación manual y estudio, adaptador con checkpoint local cargado estrictamente, y uso de sigmoid sobre logits crudos para no confundir scores con la salida reescalada por umbrales operativos. [Contrato técnico](research/XRV_PADChest_INTEGRATION_CONTRACT_2026-11-14.md).
- Quedan como bloqueos: acceso/release de PadChest, aprobación del mapeo y selección AP/PA, artefacto XRV seguro con hash y licencia revisados, y la implementación del loader/adaptador/conexión al runner.
- Esta continuación no descargó datos o pesos, no inspeccionó imágenes, no añadió ni ejecutó pruebas y no ejecutó experimentos.

## Avance del diseño científico — 13 de noviembre

- El borrador v0.2 propone como estimando primario la diferencia pareada de macro-AUROC CheXzero − TorchXRayVision DenseNet121 en la cohorte de PadChest con etiquetas manuales.
- Se añadió `bootstrap_paired_macro_auroc` para intervalos pareados por paciente, con las mismas réplicas para ambos modelos y un mínimo de 2.000 intentos. No se ejecutó ni se probó esta implementación.
- PadChest tiene resultados publicados previos; es una cohorte externa a entrenamiento, pero no una evaluación nueva o ciega. La diferencia de conteo entre 39.039 imágenes anotadas manualmente en el paper de PadChest y 39.053 informadas por CheXzero debe resolverse antes de fijar el denominador.
- La calibración fuente→PadChest en MIMIC queda `INSUFFICIENT` con la evidencia actual: el flujo público de CheXzero enumera el directorio completo de imágenes sin partición visible por paciente. Entrenar solo la DenseNet con un split oficial no elimina ese problema.
- Siguen sin congelar la variante DenseNet, las etiquetas candidatas y su mapeo, selección AP/PA, tolerancias, margen de equivalencia y soporte mínimo. Las referencias de CheXzero ya están documentadas; la cifra alineada al checkpoint MIMIC de TorchXRayVision sigue INSUFFICIENT.
- Registré torchxrayvision_mimic_ch y torchxrayvision_mimic_nb como candidatos draft en benchmark-mvp.yaml. El runner aún no tiene adaptador XRV: el loader oficial de PadChest cambia unidad, vistas, filtros y construcción de labels; hace falta un cohort loader propio que preserve la referencia manual por estudio. La carga oficial del checkpoint usa weights_only=False, así que falta una ruta tensorial local segura. [Revisión y fuente fijada](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

Detalle: [borrador de protocolo](RESEARCH_PROTOCOL.md), [diseño de comparación primaria](research/PRIMARY_COMPARISON_2026-11-10.md) y [mapeo candidato y referencias de replicación](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

## Historial preservado — registro del 9 de noviembre

Los puntos siguientes pertenecen al registro previo del proyecto. Se preservan sin volver a inspeccionar datos, checkpoints o artefactos reales durante la preparación actual. El número de pruebas y las ejecuciones mencionadas en este bloque corresponden a aquel hito, no al estado de validación del nuevo software.

- Revisión documental de tres familias de modelos y cuatro datasets, con 40 entradas de fuentes primarias.
- Registro con repositorios y commits de código, DOI de datos separados de publicaciones cuando existe evidencia, condiciones de acceso y limitaciones.
- Matriz completa de 12 combinaciones: cinco relaciones de desarrollo, tres de evaluación reportada y cuatro desconocidas. Ninguna sostiene todavía una nueva afirmación de independencia externa.
- CLI para validación estructural y comprobación de elegibilidad; pruebas con metadatos sintéticos; dependencia fijada en uv.lock.
- Adaptador local para los CSV originales train/valid/test de CheXpert, con vinculación por Study y resúmenes agregados sin identificadores.
- Acceso a CheXpert original confirmado por el usuario. Copia small localizada en ZIP dentro de MIT y en caché Kaggle: valid tiene 234 JPEG decodificados para 200 estudios/200 pacientes, sin duplicados exactos por bytes o píxeles.
- Los CSV del ZIP y caché coinciden por SHA-256. El CSV de train tiene 223,414 filas; 17 proyecciones LL/RL requieren revisión del contrato estricto. Detalle en docs/CHEXPERT_DATA_DISCOVERY.md.
- Referencia pública del test comprobada por hash: 500 estudios/500 pacientes; no se verificaron sus imágenes.
- Checkpoint oficial de CheXzero recuperado y fijado por SHA-256; código/tokenizer/BPE oficial fijado a commit y fingerprints. Protocolo de ingeniería definido para 202 frontales y media por 200 estudios.
- Primera inferencia real completada tres veces sobre 202 frontales y 200 estudios. El comparador confirmó 1,000 scores por estudio idénticos en cada repetición frente a la primera; deriva mediana y máxima cero.
- Siete artefactos por ejecución verificados por hashes y tamaños. Informes y predicciones pseudonimizadas guardados localmente; resumen en outputs/chexzero-first-run-summary.md.
- 211 pruebas del software aprobadas con las dependencias de inferencia, sin omisiones. La instalación base de CI omite explícitamente las pruebas numéricas opcionales que requieren PyTorch.

## Decisiones científicas conservadas

CheXpert validation intervino en la selección de CheXzero, por lo que su fila conserva el papel de desarrollo aunque el test tenga otra partición. MedCLIP utilizó MIMIC-CXR y CheXpert durante el desarrollo. La propuesta de CXR-CLIP se limita al artefacto anunciado r50_m.tar; elegir mc/mcc cambiaría el linaje y requeriría otro registro.

El DOI de datos de VinDr-CXR es distinto del DOI de su artículo. Para CheXpert se conserva el DOI del catálogo AIMI y se deja pendiente el archivo original exacto: CheXpert Plus no se sustituye silenciosamente por el original. Para PadChest el DOI disponible aquí es el de la publicación; la release física sigue pendiente.

## Contexto del recorrido de ingeniería previo

Se localizaron train y valid de CheXpert-v1.0-small; las rutas están guardadas localmente en data/local-chexpert.json. Valid permite preparar una prueba de integración de entradas sobre datos de desarrollo. El test original sigue pendiente de imágenes: la configuración de replicación CheXzero–CheXpert test no se ejecuta con valid como sustituto. El adaptador y la configuración de replicación están documentados en docs/CHEXPERT_ADAPTER.md.

El primer checkpoint elegido es best_64_0.0001_original_16000_0.861.pt, de la carpeta pública enlazada por CheXzero. Se fija su identidad en configs/chexzero-chexpert-valid-engineering.yaml; el adaptador reproduce la ruta específica de píxeles y prompts, sin CLIP estándar ni ensemble. El procedimiento y sus límites se describen en docs/ENGINEERING_RUN.md.

Las primeras ejecuciones usan el código fijado en commit 07795a0 y el protocolo congelado antes de generar predicciones. Se completaron en CPU con seed 42 y cuatro threads. Los resultados locales son observaciones de ingeniería sobre valid, con intervalos de confianza no estimados y sin asignación de estados clínicos.

## Pendientes que bloquean inferencia confirmatoria

- Fijar la equivalencia de la copia small con la fuente Stanford. Valid está decodificado y fingerprinted; para replicación del test original faltan sus imágenes.
- Revisar alcance de licencia de pesos además de código antes de redistribución o ampliación del benchmark.
- Revisión de la discrepancia de licencias de CXR-CLIP y términos incompletos de MedCLIP.
- Encoders iniciales, prompts y preprocesamiento del checkpoint exacto.
- Ontología y mappings aceptados, política de incertidumbre, unidad imagen/estudio y cohortes.
- Protocolo y procedimientos estadísticos congelados.

La Fase I conserva pendientes para el benchmark confirmatorio. El primer recorrido de desarrollo dispone de auditoría de JPEG, adaptador de CheXzero y métricas descriptivas; no se interpreta como evaluación externa independiente.

## Pendientes científicos del historial y preparación actual

- Las bibliotecas de intervalos agrupados, abstención, subgrupos, comparaciones y tarjetas ya cuentan con implementación y pruebas sintéticas; falta su validación sobre evidencia real bajo un nuevo protocolo congelado.
- Completar y congelar el contrato de etiquetas para el benchmark entre datasets/modelos, sin sustituir CheXpert original por otra edición o partición.
- Verificar binarios y assets exactos de los adaptadores adicionales, sus licencias y su paridad numérica en una ejecución futura.
- Resolver cohortes externas elegibles e intervenciones de robustez que preserven el objetivo antes de interpretar sus resultados.
- Confirmar credenciales, scheduler, GPU/VRAM, CUDA y rutas; congelar un entorno compatible en destino. Esa fase no se ha ejecutado.
