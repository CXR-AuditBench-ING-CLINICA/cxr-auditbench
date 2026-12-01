# Protocolo de investigación — borrador v0.2

**Estado:** borrador en preparación, no congelado. La preparación de las fases 1–4 está autorizada; este borrador no habilita inferencia confirmatoria. La fase 5 requiere una segunda aprobación explícita del protocolo congelado, identificada por commit o hash. No se han ejecutado modelos ni experimentos del benchmark propuesto.

## Pregunta primaria propuesta

En la cohorte de PadChest con referencia manual de médicos, ¿cuál es la diferencia pareada de macro-AUROC entre el ensemble publicado de diez checkpoints de CheXzero y TorchXRayVision DenseNet121 `mimic_ch`, sobre los mismos estudios y un conjunto predeclarado de K etiquetas armonizadas? `mimic_nb` queda como análisis de sensibilidad.

\[
\Delta = \frac{1}{K}\sum_{k=1}^{K}\left(\operatorname{AUROC}_{CheXzero,k} - \operatorname{AUROC}_{DenseNet,k}\right)
\]

La unidad de observación es el **estudio**: una imagen PA, AP erecta o AP en decúbito elegida por una regla determinista que se fijará antes de observar puntuaciones. Se propone excluir pediátricos, laterales y costales; PA sola queda como sensibilidad. La incertidumbre se estima remuestreando **pacientes** y aplicando cada mismo remuestreo a los dos modelos. Las etiquetas pesan por igual en la macro-media; dentro de cada etiqueta, los estudios pesan por igual.

El contraste compara **dos artefactos publicados** con diferencias de arquitectura, resolución y supervisión. No estima un efecto causal de “zero-shot frente a supervisado”. PadChest es externo a los corpus MIMIC usados para entrenamiento según la evidencia revisada, pero ya aparece en evaluaciones publicadas de CheXzero y de modelos MIMIC; por tanto, la cohorte no es una validación nueva ni ciega. La pregunta es una comparación común y reproducible, no una afirmación de novedad de la cohorte.

## Modelos y artefactos candidatos

- **CheXzero:** la recomendación es usar como modelo primario el ensemble publicado de diez checkpoints; el checkpoint individual de la ejecución histórica queda como evidencia de ingeniería, no como sustituto del ensemble. Deben identificarse y hashearse los diez archivos, junto con arquitectura, prompts y preprocesamiento. La plantilla de prompt se congela antes de evaluar PadChest.
- **TorchXRayVision DenseNet121:** se propone `mimic_ch` como comparador primario y `mimic_nb` como sensibilidad. Ambos nombres y sus hashes exactos deben verificarse contra los assets autorizados. Esta selección sigue pendiente de firma.
- Los pesos TorchXRayVision no se han descargado ni fingerprinted. El registro de candidatos no acredita que el artefacto publicado corresponda exactamente a una receta o partición de entrenamiento concreta.

La ruta local del runner ya contempla el ensemble de diez miembros de CheXzero y los candidatos XRV `mimic_ch`/`mimic_nb`. El adaptador XRV implementa la transformación fijada a la versión de código registrada, y exige un mapa de salida revisado y fingerprinted. Estas rutas son código no validado: no se han comparado numéricamente con los autores ni se han ejecutado con los pesos oficiales. El lector de PadChest desde metadata autorizada sigue ausente, al igual que una conversión aprobada de PNG16 al JPEG requerido por CheXzero. La lista fija de cinco etiquetas del software es una candidata técnica; la ontología, número de etiquetas y tratamiento de edema requieren firma clínica antes de congelar el protocolo. Los detalles están en [la revisión de mapeo y replicación](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md) y el [contrato XRV–PadChest](research/XRV_PADChest_INTEGRATION_CONTRACT_2026-11-14.md).

## Población y referencia

El artículo de PadChest describe 109.931 estudios y 27.593 informes etiquetados manualmente, correspondientes a 39.039 imágenes; las otras etiquetas se generaron con un RNN. El artículo de CheXzero informa 39.053 imágenes en su evaluación manual de PadChest. La diferencia de 14 imágenes obliga a identificar release, archivos de etiquetas, filtros y claves exactas antes de fijar el denominador. Véanse el [artículo de PadChest](https://arxiv.org/abs/1901.07441) y el [artículo de CheXzero](https://pmc.ncbi.nlm.nih.gov/articles/PMC9792370/).

La recomendación para firma es incluir PA, AP erecta y AP en decúbito; excluir estudios pediátricos, laterales y costales; y seleccionar una imagen por estudio mediante desempate determinista. PA sola sería una sensibilidad. La regla todavía no está firmada. También se propone declarar positivo el término cuando aparece directamente o por un descendiente aprobado y reportar conteos/prevalencias con y sin descendientes. La política de inciertos y no mencionados requiere firma junto con el mapa de conceptos.

Pendiente de congelar:

- versión exacta de PadChest, hash del archivo de etiquetas y acceso autorizado;
- intersección manual de estudios e imágenes entre los dos checkpoints;
- regla final de vista, orden de prioridad/desempate y exclusiones pediátricas/costales;
- lista y ontología de las K etiquetas primarias, política de incertidumbre, etiquetas no mencionadas y filas excluidas;
- criterios de inclusión y exclusión y denominador final, fijados sin inspeccionar puntuaciones.

El artículo original diferencia hallazgos radiográficos y diagnósticos diferenciales. En particular, el edema de PadChest no se asumirá equivalente al edema de CheXpert. Se puede dejar edema como sensibilidad, o incluirlo entre las K etiquetas solo con un mapeo clínico justificado antes del análisis.

## Estimación e incertidumbre

El nuevo módulo `bootstrap_paired_macro_auroc` implementa el estimando propuesto. Usa el mismo remuestreo de pacientes para ambos modelos, mantiene todas las filas de estudio de cada paciente, calcula cada AUROC dentro de cada réplica y luego la diferencia entre las macro-medias. Los IDs se usan solo internamente para agrupar y no se incluyen en la salida.

- Intervalo percentil bilateral del 95% como borrador.
- Al menos 2.000 réplicas intentadas; las réplicas sin positivos y negativos para todas las etiquetas primarias no son utilizables.
- Umbral mínimo de pacientes, soporte por clase y fracción mínima de réplicas utilizables deben definirse antes de congelar el protocolo. La planificación de precisión se hará primero con metadata agregada y escenarios explícitos de prevalencia, correlación y tamaño de clúster, antes de abrir imágenes o inspeccionar scores.
- El margen de equivalencia \(\delta\) sigue pendiente. No rechazar una diferencia nula no demuestra equivalencia; solo se podrá afirmar equivalencia si el intervalo completo queda dentro de \([-\delta, +\delta]\), con margen justificado y predeclarado.
- \(\Delta\) macro es el único estimando primario propuesto. Contrastes por etiqueta, vista, edad, sexo y otros subgrupos son exploratorios hasta que se defina una jerarquía y control de multiplicidad.

La ponderación de la estimación puntual es por estudio, con remuestreo agrupado por paciente; pacientes con más estudios pueden contribuir más a la métrica puntual. Si la pregunta científica exige peso igual por paciente, habrá que cambiar y justificar el estimando antes de congelarlo. La prevalencia y los tamaños de clúster ayudan a evaluar precisión, pero no fijan por sí solos el margen de equivalencia \(\delta\), que requiere justificación científica y firma previa.

## Replicación como criterio de salida

La puerta tiene dos niveles. **Nivel 1, obligatorio para ambos modelos:** paridad del adaptador contra la implementación oficial usando el mismo checkpoint y tensores de entrada, con tolerancia numérica fijada y registrada antes de ejecutar. **Nivel 2, replicación publicada:** solo cuando exista una referencia numérica que corresponda al artefacto exacto. Para CheXzero, el objetivo es el ensemble publicado en el test oficial de CheXpert; requiere identificar el ensemble y verificar disponibilidad/autorización de las imágenes y etiquetas de test. Para los checkpoints XRV propuestos no hay un objetivo numérico alineado; ese estado queda `INSUFFICIENT`, sin sustituirlo por un ensemble o artefacto distinto. Las tablas y sus límites están en [la revisión de mapeo y replicación](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

Para TorchXRayVision, la publicación de Cohen et al. presenta ensembles de tres modelos por dataset y el benchmark oficial disponible no aporta una cifra que se pueda atribuir sin ambigüedad a los checkpoints seed0 mimic_ch o mimic_nb registrados. La puerta de replicación específica de esos artefactos queda INSUFFICIENT. No comparar un checkpoint individual con una media de varios modelos ni con el DenseNet all que incluye PadChest en su entrenamiento.

La comparación primaria solo se habilita tras paridad de implementación para ambos adaptadores. La ausencia de una referencia publicada exacta para XRV bloquea la replicación numérica de XRV, no la prueba de paridad del adaptador. Si no se puede identificar una referencia alineada, se conserva `INSUFFICIENT_EVIDENCE` sin relajar criterios después de ver resultados.

El [`preprocess_padchest.py` actual de CheXzero](https://github.com/rajpurkarlab/CheXzero/blob/main/preprocess_padchest.py) no está fijado al commit del checkpoint y no se usará como especificación ejecutable: tiene una forma HDF5 fija de 2.978 filas, usa `DataFrame.append` y referencia `df_lab` fuera de la función donde se crea. Se documentará una decodificación determinista de imágenes PNG de 16 bits y luego el preprocesamiento nativo de cada modelo. El contrato debe fijar profundidad de bits, conversión a escala de grises, rango dinámico, orientación, redimensionado, normalización, tamaño de entrada y selección de imagen.

## Calibración: secundaria y no estimable con la fuente actualmente documentada

La propuesta secundaria era ajustar por etiqueta y modelo una recalibración logística en una partición MIMIC disjunta por paciente del entrenamiento y aplicarla sin reajuste a PadChest. La evidencia actual no permite certificar esa partición para CheXzero: el [preprocesamiento fijado de CheXzero](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/data_process.py) recorre recursivamente el directorio de imágenes y el [workflow fijado](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/run_preprocess.py) llama esa enumeración para MIMIC sin un filtro visible de partición. Cohen et al. reportan subconjuntos y semillas, pero la publicación no da una lista o regla de IDs de paciente que vincule el checkpoint específico con un subconjunto fuente limpio.

Por ello, **la calibración transferida en MIMIC queda `INSUFFICIENT` para el par publicado con la evidencia actual**. Entrenar una nueva DenseNet en el train oficial de MIMIC no arreglaría la posible exposición del checkpoint CheXzero. Para reabrir esta pregunta se necesita una fuente de calibración con etiquetas y linaje demostrablemente no compartidos con ninguno de los dos modelos, o una nueva estrategia de modelos que permita certificar esa separación.

Si se habilita más adelante, se congelarán el conjunto de ajuste, IDs de paciente, procedimiento logístico, logits de entrada y política de etiquetas. Se reportarán intercepto y pendiente de calibración por etiqueta y modelo, Brier y diferencia pareada en PadChest. El intercepto puede reflejar tanto cambio de prevalencia como diferencias de definición de etiquetas; no se interpretará solo como fallo del modelo. Para obtener logits crudos en TorchXRayVision hay que desactivar la normalización por umbrales operativos y la sigmoide, verificando el contrato exacto del artefacto. En CheXzero se usará la diferencia de logits positivo-negativo, no la probabilidad softmax como si fuera calibración validada.

## Dimensiones secundarias y estado

Calibración, abstención, subgrupos, prompt sensitivity, robustez de adquisición y reproducibilidad se mantienen separadas. No se resumirán en una puntuación compuesta. Las perturbaciones sintéticas y contrafactuales no entran en el resultado primario. Los análisis por proyección AP/PA pueden describir estratificación observada, pero no aislarán causalmente adquisición de gravedad clínica.

Este borrador no determina estados PASS/WARN clínicos. Tampoco demuestra seguridad, utilidad clínica, beneficio en resultados de pacientes ni ausencia de fallas no evaluadas.

## Alcance activo y decisiones para firma

MedCLIP, CXR-CLIP, PBS y dimensiones que no sean estimables bajo la cohorte y el protocolo primarios se pausan en este MVP. Sus módulos y plantillas pueden permanecer en el repositorio como componentes reutilizables, pero no forman parte de la ejecución primaria. La calibración transferida permanece `INSUFFICIENT` por linaje. El informe primario comenzará por \(\Delta\) y su IC del 95%; las tarjetas por dimensión serán complementarias. Además, el acuerdo de PadChest tiene una prohibición amplia de crear obras derivadas; no se leerá ni transformará metadata hasta obtener interpretación escrita de BIMCV y revisión institucional.

Las recomendaciones de variante, ensemble, etiquetas, jerarquía, vistas, márgenes, tolerancias y acceso están recopiladas en [decisiones para firma](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md). Los términos actuales de PadChest y el plan de metadata primero están en [acceso y metadata](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md). La preparación de cómputo no presupone un supercomputador: cualquier equipo local o remoto debe estar dentro de la organización autorizada y cumplir los términos del proveedor y la política institucional.

No se ejecutan inferencia, replicación sobre imágenes de evaluación ni análisis de scores reales hasta que se completen las fases de preparación, se congele este protocolo en un commit/hash revisable y el usuario dé una segunda aprobación explícita. Después de esa aprobación aún se requieren acceso autorizado, datos y artefactos exactos.
