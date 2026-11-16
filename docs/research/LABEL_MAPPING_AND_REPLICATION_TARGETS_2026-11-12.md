# Mapeo candidato de etiquetas y referencias de replicación
**Fecha de revisión documental:** 12 de noviembre de 2026  
**Estado:** borrador para revisión científica; no congela el protocolo.

Este documento propone un mapeo inicial para la comparación CheXzero–TorchXRayVision en PadChest y registra qué resultados publicados podrían servir para comprobar la implementación. No se descargaron datasets ni pesos, no se generaron predicciones y no se ejecutaron experimentos.

## 1. Mapeo candidato para la comparación primaria

Se proponen cuatro etiquetas candidatas: atelectasia, cardiomegalia, consolidación y derrame pleural. El edema queda fuera de la comparación primaria y puede evaluarse como sensibilidad. Las etiquetas aparecen en los modelos candidatos; PadChest publica una ontología jerárquica que obliga a decidir cómo agregar términos hijos antes de construir el target binario. Por tanto, esta tabla no equivale a un mapeo congelado. [E1–E3]

| Concepto canónico candidato | CheXzero: condición/prompt | TorchXRayVision: salida | PadChest: hallazgo nativo descrito | Estado y decisión pendiente |
|---|---|---|---|---|
| Atelectasia | Atelectasis; positivo “atelectasis” frente a “no atelectasis” | Atelectasis | atelectasis, CUI C0004144 | Candidata. Definir si los subtipos se agregan al padre y cómo se codifica una etiqueta no mencionada. [E1–E3] |
| Cardiomegalia | Cardiomegaly | Cardiomegaly | cardiomegaly, CUI C0018800 | Candidata cercana. Confirmar la columna/código de la versión autorizada y la regla para no mención. [E1–E3] |
| Consolidación | Consolidation | Consolidation | consolidation, CUI C0521530, en la jerarquía bajo alveolar pattern | Candidata. Definir si se incluyen hallazgos descendientes, como air bronchogram, y verificar el código de la versión autorizada. [E1–E3] |
| Derrame pleural | Pleural effusion | Effusion | pleural effusion, CUI C2073625 | Candidata con posible diferencia de alcance. Definir tratamiento de términos hijos, como loculated pleural effusion, y verificar que la salida genérica Effusion se interprete como el mismo concepto. [E1–E3] |
| Edema (sensibilidad) | Oedema | Edema | pulmonary edema aparece en la jerarquía de diagnósticos diferenciales de PadChest | Excluida provisionalmente del primario: no se equipara un diagnóstico diferencial a un hallazgo radiográfico sin justificarlo. [E1–E2] |

### Reglas de construcción del target que faltan

- Usar solo la referencia manual de PadChest; distinguirla de las etiquetas automáticas generadas para el resto del dataset. [E2]
- Resolver los códigos y la jerarquía desde el archivo de etiquetas de la versión realmente autorizada; el artículo describe la ontología, pero no determina cómo está codificado el archivo que se obtendrá.
- Definir para cada etiqueta qué significan positivo, negativo, incierto y no mencionado. No convertir automáticamente la ausencia de una mención en negativo.
- Para una etiqueta padre, fijar antes de inferencia si se agregan sus hijos; aplicar la misma regla a todos los modelos.
- Mantener el estudio como unidad de análisis y congelar una regla para escoger una imagen frontal AP/PA por estudio. La regla y el conjunto de IDs se fijarán antes de leer predicciones.
- No cambiar todavía registry/labels.yaml: continúa vacío y con pending_ontology_review, como corresponde hasta resolver estas decisiones.

### Implicaciones del cargador oficial de TorchXRayVision

El PC_Dataset oficial de TorchXRayVision no debe usarse como selector de la cohorte de este protocolo. En el commit revisado, su configuración predeterminada selecciona vistas PA, agrupa por PatientID y conserva la primera fila por paciente, aplica un filtro de edad basado en 2019 - PatientBirth, excluye una lista fija de archivos y deriva etiquetas con búsquedas de texto en Labels y reglas de descendientes. Esa ruta no fija por sí misma la referencia manual por estudio ni la selección AP/PA requerida aquí. [E6]

La clase carga las imágenes con imread y las normaliza mediante maxval=65535 antes de las transformaciones. Esa cifra y la secuencia de transformaciones son una referencia de implementación, pero la entrada debe verificarse frente a la release autorizada y su profundidad/rango reales. La cohorte primaria necesita un loader propio que conserve estudios, filtre la anotación manual con una variable documentada y aplique las reglas de vista y ontología aprobadas. [E6]

El cargador de DenseNet oficial solicita torch.load con weights_only=False y su ruta de pesos puede descargar el archivo automáticamente. El runner fail-closed no debe invocar esa ruta por defecto. Antes de integrar el adaptador hay que elegir un estado tensorial seguro verificable y una construcción local sin descargas, o documentar una conversión controlada y trazable. [E3]

El artículo original de PadChest informa 39.039 imágenes vinculadas a 27.593 informes manuales; CheXzero informa una evaluación manual de PadChest con 39.053 imágenes. La diferencia de 14 imágenes debe reconciliarse con la edición, archivos, hashes, filtros e identificadores antes de congelar la cohorte. [E1–E2]

## 2. Referencias numéricas de CheXzero

Las cifras siguientes son referencias publicadas, no tolerancias de aprobación. CheXzero describe un ensemble de los diez checkpoints mejor clasificados por AUROC medio de CheXpert validation, promediando probabilidades después del softmax. Un checkpoint individual no debe compararse como si fuera ese ensemble. [E1]

| Cohorte publicada | Etiqueta | AUROC (IC 95%) | Lectura para la replicación |
|---|---|---:|---|
| CheXpert test, n=500 | Atelectasis | 0.816 (0.777–0.852) | Referencia candidata; igualar checkpoint/ensemble, split, prompt y tratamiento de etiquetas. [E1] |
| CheXpert test, n=500 | Cardiomegaly | 0.906 (0.876–0.930) | Referencia candidata; las cifras de la tabla del artículo corresponden al método CheXzero publicado. [E1] |
| CheXpert test, n=500 | Consolidation | 0.892 (0.823–0.947) | Referencia candidata. [E1] |
| CheXpert test, n=500 | Pleural effusion | 0.932 (0.906–0.955) | Referencia candidata. [E1] |
| CheXpert test, n=500 | Oedema, sensibilidad | 0.897 (0.864–0.928) | Sensibilidad; fuera del K primario propuesto. [E1] |
| PadChest manual, n=39.053 según CheXzero | Atelectasis | 0.798 (0.780–0.817) | Referencia externa publicada del ensemble CheXzero; el n difiere del conteo de PadChest. [E1–E2] |
| PadChest manual, n=39.053 según CheXzero | Cardiomegaly | 0.898 (0.894–0.903) | Referencia externa publicada del ensemble; revisar igualdad de etiqueta/códigos. [E1–E2] |
| PadChest manual, n=39.053 según CheXzero | Consolidation | 0.871 (0.851–0.888) | Referencia externa publicada del ensemble; revisar regla padre/hijo. [E1–E2] |
| PadChest manual, n=39.053 según CheXzero | Pleural effusion | 0.958 (0.953–0.963) | Referencia externa publicada del ensemble; revisar regla de términos descendientes. [E1–E2] |
| PadChest manual, n=39.053 según CheXzero | Oedema, sensibilidad | 0.961 (0.946–0.974) | Sensibilidad; el artículo original de PadChest ubica pulmonary edema en diagnósticos diferenciales. [E1–E2] |

No se fija un AUROC macro publicado de cuatro etiquetas como puerta de replicación: depende de que se confirmen la misma cohorte y las mismas reglas de mapeo. Cualquier promedio calculado de la tabla sería descriptivo, no un nuevo resultado publicado ni un criterio de aceptación.

## 3. Estado de las referencias para TorchXRayVision

| Artefacto | Evidencia disponible | ¿Referencia de replicación directa? | Decisión |
|---|---|---|---|
| DenseNet121 mimic_ch | El código oficial fijado identifica el archivo del checkpoint, sus salidas y resolución de entrada 224. El artículo de Cohen et al. presenta comparaciones entre dominios para modelos entrenados con MIMIC_CH y comunica un ensemble de tres modelos por dataset. [E3, E5] | No establecida para el archivo seed0 publicado: falta demostrar que coincidan pesos, semillas, ensemble, versión de código, cohorte, mapeo y preprocesamiento. | INSUFFICIENT como puerta numérica de replicación hasta ligar una tabla/salida publicada a ese archivo concreto. |
| DenseNet121 mimic_nb | El código oficial fijado identifica el archivo del checkpoint, sus salidas y resolución de entrada 224. Cohen et al. presentan resultados de la familia MIMIC_NB, con ensemble por dataset. [E3, E5] | No establecida para el archivo seed0 publicado por la misma razón. | INSUFFICIENT como puerta numérica de replicación. |
| densenet121-res224-all en PadChest | La tabla oficial de benchmarks publica valores para el modelo “all” en 20% de PadChest. La documentación identifica “all” como entrenado con varios datasets que incluyen PadChest. [E3–E4] | No. No es el artefacto MIMIC-only propuesto y PadChest forma parte de su entrenamiento. | No usarlo como referencia de generalización externa ni como puerta de replicación de mimic_ch/mimic_nb. |
| Cohen et al., resultados cruzados | El artículo compara familias MIMIC_CH/MIMIC_NB con otros dominios y promedia tres modelos por dataset. [E5] | Referencia contextual de la familia, no necesariamente del checkpoint publicado actualmente por TorchXRayVision. | Puede contextualizar, pero no determina PASS/FAIL para un archivo individual. |

Por ahora, la puerta de replicación para TorchXRayVision queda **INSUFFICIENT**: en las fuentes primarias revisadas no se encontró una cifra de PadChest que pueda atribuirse sin ambigüedad al checkpoint seed0 mimic_ch o mimic_nb actualmente registrado. No se sustituirá esa falta por la cifra de un modelo “all” ni por el promedio de tres modelos.

## 4. Criterio para convertir una referencia candidata en puerta de replicación

Antes de habilitar la comparación primaria, registrar para cada adaptador:

1. Identificador, procedencia, SHA-256, arquitectura, semilla y número de modelos del artefacto evaluado.
2. Versión y hash del dataset de referencia; split exacto, unidad de análisis, IDs elegibles y denominador.
3. Etiquetas, origen de anotación, ontología, regla padre/hijo y política para incertidumbre/no mención.
4. Preprocesamiento de imágenes y entrada del modelo; para CheXzero, prompts exactos y regla de agregación de logits/probabilidades.
5. Definición de AUROC y manejo de scores, empates, ausencias y etiquetas sin positivos/negativos.
6. Diferencia máxima aceptable frente a la cifra publicada, definida antes de la ejecución y con justificación.

Los puntos 1–6 siguen sin estar cerrados. No se asigna una tolerancia numérica a partir de los intervalos publicados: esos intervalos describen incertidumbre del estudio original y no indican por sí solos qué discrepancia de implementación es aceptable. Si no se puede identificar una referencia alineada, el estado es INSUFFICIENT y no se abre la puerta de comparación.

## 5. Fuentes primarias revisadas

La apertura y lectura de estas fuentes por el agente no sustituye la verificación final por una persona del equipo. Los IDs permiten ligar afirmaciones de este documento a la fuente y su localizador.

| ID | Fuente y localizador utilizado | Uso en este documento |
|---|---|---|
| E1 | Tiu et al., artículo CheXzero, Nature Biomedical Engineering (2022), [texto completo en PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC9792370/), Table 1, Figure 3 y texto asociado, Table 5, métodos “Ensembling” y “Statistical analysis”. | n y AUROC de CheXpert y PadChest; selección y promedio del ensemble de diez checkpoints. |
| E2 | Bustos et al., artículo original PadChest (2019), [HTML del artículo](https://arxiv.org/html/1901.07441), abstract, Table 7, Appendix A.1.1 y A.1.2. | Etiquetas jerárquicas, conceptos/CUI, hallazgos y diagnósticos diferenciales; recuentos manuales originales. |
| E3 | TorchXRayVision, [models.py en commit be1cefcc4967c1143520070fb7d760dc3d485e07](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py), definiciones mimic_ch/mimic_nb, DenseNet targets y carga del checkpoint. | Nombres de checkpoint, salidas, resolución y uso de torch.load con weights_only=False en la ruta oficial. |
| E4 | TorchXRayVision, [BENCHMARKS.md oficial](https://raw.githubusercontent.com/mlmed/torchxrayvision/master/BENCHMARKS.md), encabezado y tabla PadChest; rama mutable, resultados actualizados por el repositorio el 23-07-2023. | Alcance de la tabla de benchmarks y distinción frente a los candidatos MIMIC-only. |
| E5 | Cohen et al., “On the limits of cross-domain generalization in automated X-ray prediction,” MIDL 2020, [artículo](https://proceedings.mlr.press/v121/cohen20a/cohen20a.pdf), sección 3 y Figure 1–2. | Contexto de resultados cruzados y nota del ensemble de tres modelos por dataset. |
| E6 | TorchXRayVision, [datasets.py en commit be1cefcc4967c1143520070fb7d760dc3d485e07](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/datasets.py), clase PC_Dataset: vistas, agrupación, edad, exclusiones, regla de etiquetas, lectura y normalización. | Comportamiento por defecto del loader y requisitos del cohort loader propio. |

**Límite de verificación:** fuentes primarias abiertas por Codex el 12-11-2026; la verificación humana de conceptos clínicos, mapeos y correspondencia exacta de artefactos queda pendiente.
