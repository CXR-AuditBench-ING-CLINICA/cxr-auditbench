# Diseño de la comparación primaria — nota histórica del 10 de noviembre de 2026

> **Estado:** este borrador fue superado por la revisión del 16 de noviembre. Para el alcance vigente, consultar [RESEARCH_PROTOCOL.md](../RESEARCH_PROTOCOL.md), [decisiones para firma](DECISIONS_FOR_SIGNATURE_2026-11-16.md) y el [mapa actualizado](../PROJECT_ROADMAP_2026-11-16.md). La propuesta vigente usa el ensemble CheXzero publicado de diez checkpoints, XRV `mimic_ch` como primario y `mimic_nb` como sensibilidad. La ejecución requiere una segunda aprobación explícita del protocolo congelado. El contenido inferior se conserva como historial de diseño y evidencia.

## Propósito

Convertir el planteamiento aprobado para continuar en un diseño revisable del primer estudio entre dos modelos. El documento no congela el protocolo: todavía faltan decisiones sobre checkpoint DenseNet, etiquetas, muestra exacta, tolerancias y precisión. No se descargaron datos o pesos ni se ejecutó inferencia.

## Pregunta y estimando

Comparar CheXzero y un DenseNet121 de TorchXRayVision entrenado con MIMIC-CXR en los mismos estudios de la cohorte con referencia manual de PadChest.

\[
\Delta = \frac{1}{K}\sum_{k=1}^{K}\left(AUROC_{CheXzero,k} - AUROC_{DenseNet,k}\right)
\]

El contraste compara artefactos completos. Cambian arquitectura, tamaño de entrada y forma de supervisión; por ello no se interpretará como efecto causal del método de supervisión. Una sola comparación macro es el resultado primario. Resultados por etiqueta son exploratorios mientras no se acuerde una jerarquía y su control de multiplicidad.

## Por qué PadChest y qué significa “externo” aquí

PadChest es una cohorte común fuera del corpus MIMIC usado en el entrenamiento de estos candidatos. Eso permite un contraste pareado entre modelos en datos de otro centro. Sin embargo, PadChest ya fue evaluado por CheXzero y aparece en la matriz de transferencia de Cohen et al. para modelos MIMIC. La descripción correcta es **cohorte externa al entrenamiento con resultados previos publicados**, no evaluación nueva o ciega.

El artículo de PadChest reporta 109.931 estudios, 27.593 informes con anotación médica manual y 39.039 imágenes asociadas a esos informes. CheXzero reporta 39.053 imágenes en su subconjunto manual: hay 14 imágenes de diferencia que no se deben ignorar. Se debe resolver con la edición exacta, los CSV y sus hashes, reglas de filtro y claves de estudio. Fuente: [artículo original de PadChest](https://arxiv.org/abs/1901.07441), [evaluación de CheXzero](https://pmc.ncbi.nlm.nih.gov/articles/PMC9792370/).

El mapeo candidato propone cuatro etiquetas primarias —atelectasia, cardiomegalia, consolidación y derrame pleural— y deja edema como sensibilidad. La tabla de mapeo explica por qué el conjunto no está congelado: PadChest organiza términos en jerarquías y edema pulmonar aparece como diagnóstico diferencial, de modo que el archivo autorizado, sus códigos y la agregación de términos hijos deben revisarse antes de fijar los targets. Véase [la tabla de mapeo y replicación](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

## Linaje de los artefactos y límites de la calibración

La documentación de CheXzero describe entrenamiento con MIMIC y selección de modelo con CheXpert; PadChest se usó como cohorte de prueba publicada. En el código fijado de CheXzero, la enumeración de archivos recorre recursivamente todos los `.jpg` de un directorio. El workflow invoca esa enumeración para el directorio MIMIC sin un filtro de split visible: [`data_process.py` al commit del proyecto](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/data_process.py), [workflow fijado](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/run_preprocess.py).

TorchXRayVision publica `mimic_ch` y `mimic_nb` entre sus modelos DenseNet121. El código de entrenamiento documenta división por paciente, pero el hash y manifiesto de pacientes del checkpoint descargable no se han ligado a esa ejecución. Cohen et al. informan subconjuntos y tres semillas, pero el artículo no proporciona IDs o una regla suficiente para certificar el no solapamiento de una partición concreta con cada artefacto. La cifra media de tres semillas no es una referencia directa para un único checkpoint publicado. Fuentes: [repositorio de TorchXRayVision, archivo de modelos fijado](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py), [Cohen et al., MIDL 2020](https://proceedings.mlr.press/v121/cohen20a/cohen20a.pdf).

Consecuencia: una partición oficial de MIMIC no se considera fuente de recalibración limpia para CheXzero con la evidencia actual. Por ahora la recalibración fuente→PadChest es `INSUFFICIENT`. Entrenar solo una nueva DenseNet en el train oficial no corrige el linaje CheXzero. Para reabrir el análisis se necesitaría documentar una fuente separada de ambos modelos, con etiquetas comparables y acceso autorizado, o cambiar el diseño de modelos.

## Replicación y preprocesamiento

Las referencias AUROC de CheXzero para CheXpert test y PadChest ya se extrajeron y están ligadas a las fuentes primarias en [la tabla de mapeo y replicación](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md). Corresponden al ensemble publicado de diez checkpoints, no necesariamente al archivo local que se use. Para mimic_ch y mimic_nb no se encontró una cifra publicada alineada al checkpoint seed0 registrado: la evidencia de Cohen et al. es de ensembles de tres modelos por dataset y el benchmark oficial no resuelve la identidad del artefacto. La replicación de TorchXRayVision queda INSUFFICIENT hasta ligar una referencia directa. Para ambos modelos siguen pendientes la identidad exacta del artefacto, la cohorte, el mapeo, el preprocesamiento y las tolerancias; no comparar un checkpoint individual con una media de ensemble.

El [`preprocess_padchest.py` actual de CheXzero](https://github.com/rajpurkarlab/CheXzero/blob/main/preprocess_padchest.py) es una rama mutable, no fijada al commit del checkpoint. En la versión revisada tiene una forma HDF5 fija de 2.978 imágenes, llama a `DataFrame.append` (eliminado en pandas 2) y referencia `df_lab` desde una función donde no está definido. Por eso no se tomará como especificación ejecutable. El protocolo deberá fijar decodificación común de PNG de 16 bits y, después, preprocesamiento nativo de cada arquitectura. También se deben congelar el checkpoint exacto, los prompts, la selección AP/PA, la resolución y toda conversión de píxeles. Todo ello permanece pendiente.

## Incertidumbre pareada

Se añadió `bootstrap_paired_macro_auroc` en `src/cxr_auditbench/evaluation/uncertainty.py`. El procedimiento remuestrea pacientes con reemplazo, incluye todas sus filas de estudio, usa las mismas réplicas para ambos modelos y calcula la diferencia macro dentro de cada réplica. Requiere al menos 2.000 réplicas; mínimos de pacientes/clúster, soporte por clase y fracción de réplicas utilizables deben declararse al llamarlo.

El intervalo propuesto es percentil bilateral de 95%. No se estimó todavía su precisión esperada. Antes de congelar hay que hacer planificación de precisión con prevalencias y tamaños de clúster plausibles, establecer soporte mínimo y declarar el margen \(\delta\) si se pretende evaluar equivalencia. Un intervalo que cruza cero no prueba equivalencia.

El punto estimado da el mismo peso a cada estudio dentro de una etiqueta y a cada etiqueta en la macro-media. El bootstrap respeta dependencia entre estudios de un paciente. La inclusión de pacientes con más estudios pesa más en la métrica puntual; cualquier cambio a ponderación igual por paciente sería otro estimando.

## Decisiones que siguen abiertas

1. `mimic_ch` frente a `mimic_nb` como DenseNet primario; dejar la otra variante como sensibilidad solo si se obtiene y verifica.
2. Confirmar o ajustar las cuatro etiquetas candidatas, el mapeo y la política de incertidumbre/no mención; edema queda en sensibilidad salvo justificación clínica.
3. Reconciliar las 14 imágenes de diferencia y fijar PadChest por versión, hashes e IDs de estudio.
4. Regla AP/PA, selección de imagen por estudio, pediátricos y vistas costales.
5. Fijar las tolerancias: CheXzero tiene referencias candidatas documentadas; para los checkpoints MIMIC de TorchXRayVision falta una cifra alineada al artefacto.
6. Margen de equivalencia, mínimos de soporte y ancho esperado de intervalo.
7. Acceso de datos, términos de uso, licencia de pesos y entorno HPC.
8. Mantener calibración como `INSUFFICIENT` o conseguir evidencia de una fuente de ajuste realmente separada.

## Fases de trabajo

1. **Cerrar diseño:** resolver decisiones anteriores y registrar versión/fecha del protocolo.
2. **Cerrar contratos:** dataset, etiquetas, adaptadores, píxeles, prompts, targets de replicación y manifiestos sin identificadores personales en salidas compartidas.
3. **Preparar HPC:** entorno reproducible, comandos, archivos de configuración, recursos y rutas configurables. No ejecutar modelos en esta fase local.
4. **Replicar:** ejecutar una verificación independiente por modelo en el supercomputador, cuando existan credenciales, datos, artefactos y entorno aprobados.
5. **Comparar:** si ambos pasan la puerta de replicación y la cohorte/etiquetas quedan congeladas, calcular \(\Delta\) y su bootstrap pareado.
6. **Analizar secundarios:** solo activar calibración si se verifica una fuente limpia; ejecutar por separado sensibilidad, subgrupos y robustez con protocolo propio.
