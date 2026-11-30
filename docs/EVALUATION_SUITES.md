# Bibliotecas de evaluación en memoria

_MVP de software preparado para protocolos congelados; las comprobaciones de esta entrega usan únicamente entradas sintéticas._

---

## 🧩 Contratos y alcance

Estos módulos reciben observaciones o resúmenes ya preparados en memoria. No abren imágenes, datasets, modelos ni tablas de predicciones. La unidad de observación, la correspondencia de etiquetas, el emparejamiento, las categorías públicas y la validez de las intervenciones deben establecerse antes de llamarlos. Ninguna función asigna estados clínicos PASS/FAIL ni un puntaje compuesto de seguridad.

| Biblioteca | Función pública | Resultado principal |
| --- | --- | --- |
| `uncertainty.py` | `bootstrap_binary` | Intervalos por etiqueta mediante remuestreo de grupos completos |
| `selective_prediction.py` | `summarize_selective_binary` | Riesgo-cobertura y AURC con regla de decisión explícita |
| `comparisons.py` | `summarize_external_gap` | EGG por sitio, WSP y PRR opcional |
| `comparisons.py` | `summarize_subgroups` | Soporte y SPR de grupos declarados |
| `comparisons.py` | `summarize_paired_shift` | SRI, CCR y cambios descriptivos emparejados |

Las etiquetas deben ser enteros 0/1. Se rechazan tamaños incompatibles, valores ausentes o no finitos, booleanos usados como números y contenedores sin orden. Las puntuaciones de ranking pueden estar fuera de [0,1]. Brier/ECE requieren `probabilities=True` y puntuaciones en [0,1]; esa declaración no demuestra calibración. Los errores no incluyen los valores suministrados ni identificadores de paciente. Los nombres de sitios, grupos y transformaciones devueltos deben ser etiquetas públicas de configuración.

Las entradas vacías, de una sola clase o sin el soporte declarado producen `insufficient_evidence` para el análisis afectado. Una entrada mal formada produce `ValueError`. `descriptive` y `estimated` describen el cálculo realizado; no equivalen a una decisión clínica. Los mínimos son reglas operativas de ingeniería que deben prespecificarse y justificarse para el estudio, y no garantizan precisión estadística.

## 🎲 Incertidumbre agrupada

El bootstrap de grupos atiende la dependencia dentro de cada grupo, pero su adecuación depende del diseño y del modelo de muestreo.[^1] Esta implementación presupone grupos intercambiables entre sí y conserva todas las filas de cada grupo seleccionado. No mezcla filas de un paciente de forma independiente ni modela agrupaciones adicionales, muestreo complejo o cambios entre sitios.

```python
bootstrap_binary(
    y_true, scores, group_ids, *, probabilities=False, bins=10,
    iterations=1000, seed=0, confidence_level=0.95,
    min_groups=5, min_class_groups=2, min_usable_fraction=0.8,
)
```

En cada réplica se extraen con reemplazo tantos grupos como grupos originales, con igual probabilidad por grupo. Una selección repetida añade nuevamente todas sus observaciones. Las métricas resultantes ponderan observaciones, no asignan el mismo peso a cada paciente; con tamaños de grupo distintos, el número de filas por réplica puede variar. `group_ids` admite cadenas no vacías o enteros y nunca se devuelve. Su orden canónico es por tipo y valor; el RNG local es `random.Random(seed).randrange`, sin modificar el generador global. La versión de Python debe conservarse en el manifiesto para reproducir el entorno.

Se calcula un intervalo bilateral percentil, al 95% por defecto, con los cuantiles `(1-level)/2` y `1-(1-level)/2` de las réplicas utilizables.[^2] El cuantil usa interpolación lineal: para `m` valores ordenados, `h=(m-1)*p`; se interpola entre los índices adyacentes a `h`, según la convención documentada también como `linear`.[^3] El módulo usa únicamente la biblioteca estándar, sin depender de SciPy o NumPy. No implementa BCa, estratificación ni correcciones de sesgo.

El resultado declara método, semilla, nivel, iteraciones solicitadas e intentadas, grupos con cada clase, réplicas de una sola clase y réplicas utilizables/no utilizables por métrica. AUROC no existe si una réplica carece de una clase; AP no existe si carece de positivos. Brier/ECE siguen siendo calculables para esas réplicas si se declararon probabilidades. El intervalo se retiene solo con al menos `max(2,ceil(iterations*min_usable_fraction))` réplicas utilizables; el cálculo queda condicionado al subconjunto utilizable cuando se descartan réplicas. La proporción descartada debe revisarse y no establece por sí sola cobertura nominal correcta.

Los grupos insuficientes o sin al menos `min_class_groups` grupos que contengan cada clase impiden el remuestreo y devuelven límites `None`. Los grupos mixtos cuentan para ambas clases. Se admiten entre 2 y 100000 iteraciones como límites de software: el extremo inferior permite pruebas sintéticas, y no es una recomendación científica. `min_groups=5` tampoco representa una garantía de suficiencia. Un intervalo degenerado puede resultar de las entradas, como un AUROC perfecto en todas las réplicas; no prueba ausencia de incertidumbre fuera de esa cohorte.

## 📉 Predicción selectiva

El riesgo selectivo es la pérdida media en las observaciones aceptadas y la cobertura es su fracción sobre el total.[^4] La función exige un umbral de decisión y confianza proporcionada por el llamador:

```python
summarize_selective_binary(
    y_true, scores, confidence, *, decision_threshold,
    min_samples=2, min_class_count=1,
)
```

La decisión binaria es `score >= decision_threshold` y la pérdida es el error 0/1 frente a la referencia. Se aceptan primero las observaciones de mayor confianza, siempre incorporando todos los empates de confianza juntos. La función no transforma puntuaciones en confianza, no selecciona umbrales y no supone que la confianza sea una probabilidad. Riesgo-cobertura es una métrica establecida; el resultado etiqueta explícitamente la convención numérica usada.

La curva contiene solo coberturas alcanzables. AURC se calcula como `sum((coverage_k-coverage_previous)*risk_k)`, con rectángulos de extremo derecho. No usa trapecios ni resuelve empates según el orden de las filas. El riesgo a cobertura cero permanece `None`; no se inventa un punto de riesgo cero. Con soporte global insuficiente, AURC es `None` y la curva conservada es únicamente descriptiva. No se ajusta un modelo de abstención ni se demuestra un nivel de error garantizado.

## 📏 Comparaciones propuestas

Las siguientes abreviaturas se conservan como **PROJECT_PROPOSED**, con fórmulas operativas del proyecto. No se presentan como índices clínicamente validados. Las métricas base AUROC/AP/Brier/ECE y el bootstrap o riesgo-cobertura conservan sus definiciones propias. AUROC/AP de una cohorte aislada se guardan como desempeño descriptivo en `metrics.json`; no se colocan en la dimensión de generalización externa ni pueden aprobar una regla externa.

Se declara `metric` y `higher_is_better`. La calidad `q` es el valor de la métrica cuando mayor es mejor, y su negativo cuando menor es mejor. Para AUROC/AP se exige orientación positiva; Brier/ECE requieren orientación negativa. WSP con una pérdida se expresa, por tanto, en la escala negativa de esa pérdida y se conserva también el valor base original.

| Métrica propuesta | Fórmula | Condición |
| --- | --- | --- |
| EGG | `q_reference - q_external` | Misma etiqueta, tarea y escala; una mejora externa produce brecha negativa |
| WSP | `min(q_site)` | Todos los sitios declarados tienen soporte; no se sustituye un sitio insuficiente |
| PRR | `q_external / q_reference` | Solo escala de razón no negativa, justificación explícita y referencia positiva |
| SPR | `max(q_group) - min(q_group)` | Al menos dos grupos declarados y todos con soporte |
| SRI | `abs(q_clean-q_transformed)/max(abs(q_clean),epsilon)` | `epsilon` positivo explícito; intervención validada y preservación del objetivo |
| CCR | `N(decision_clean == decision_transformed)/N_pairs` | Misma regla de decisión, pares alineados e intervención que preserve el objetivo |

SRI no es una diferencia en puntos porcentuales y puede superar 1, especialmente cerca de calidad cero. CCR alto puede incluir decisiones equivocadas pero consistentes. El cambio de tasa de error y el desplazamiento absoluto de puntuaciones se informan aparte como descriptivos; no reemplazan estas fórmulas ni prueban dependencia causal de un atajo.

```python
summarize_external_gap(
    reference, external_sites, *, metric, higher_is_better,
    min_samples, min_class_count,
    ratio_meaningful=False, ratio_basis=None,
)

summarize_subgroups(
    y_true, scores, subgroups, *, metric, higher_is_better,
    min_group_size, min_class_count, probabilities=False, bins=10,
)

summarize_paired_shift(
    y_true, clean_scores, transformed_scores, *, decision_threshold,
    metric, higher_is_better, epsilon, min_samples, min_class_count,
    transformation_id, transformation_validated, preserves_target,
    probabilities=False, bins=10,
)
```

`reference` y los valores de `external_sites` son resúmenes por etiqueta con `n`, `positives`, `negatives` y el campo de la métrica, compatibles con `summarize_binary`. Los sitios usan un mapa de etiquetas públicas a resúmenes. La función no certifica que un sitio sea externo ni detecta contaminación. PRR está deshabilitado por defecto y se rechaza para AUROC/AP; una razón entre AUROC no se interpreta como retención estándar de rendimiento.

`subgroups` es un mapa de categorías públicas a máscaras booleanas con una entrada por observación. Puede contener grupos superpuestos o dejar observaciones sin asignar; ambos recuentos se reportan. SPR completo permanece `None` si falta soporte en cualquier grupo; `spr_among_eligible_groups` es un descriptivo parcial etiquetado por separado. WSP sigue la misma regla para sitios y distingue `wsp_among_eligible_sites`. Estas selecciones no deben usarse para ocultar grupos o sitios desfavorables.

Los pares limpios/transformados se alinean por posición y el llamador debe verificar su identidad previamente. Solo se acepta la misma referencia en ambos lados. La biblioteca no inspecciona imágenes ni valida intervenciones: exige declaraciones booleanas explícitas `transformation_validated` y `preserves_target`. Si cualquiera falta o es falsa, SRI/CCR quedan `None` con evidencia insuficiente, aunque se conserven cambios descriptivos de puntuaciones. Las comparaciones no calculan intervalos; `uncertainty.status` es `not_estimated`. El bootstrap de una cohorte no sustituye un intervalo específico para su diferencia emparejada o entre sitios.

## 🧪 Flujo y verificación

```mermaid
flowchart LR
    accTitle: Evaluación en memoria sin experimentos
    accDescr: Un protocolo previamente declarado define las entradas y reglas. Las bibliotecas validan soporte y producen métricas descriptivas o evidencia insuficiente, sin ejecutar modelos ni leer datasets.
    protocol["Protocolo y reglas explícitas"] --> inputs["Entradas en memoria"]
    inputs --> checks["Tipos, emparejamiento y soporte"]
    checks --> established["Métricas base e incertidumbre"]
    checks --> proposed["Comparaciones propuestas"]
    established --> evidence["Descriptivos y limitaciones"]
    proposed --> evidence
```

La entrega incluye únicamente pruebas sintéticas; no autoriza inferencia ni evaluación de datos reales. Para verificarlas:

```bash
.venv/bin/python -m unittest \
  tests.test_evaluation_uncertainty \
  tests.test_selective_prediction \
  tests.test_evaluation_comparisons -v
```

## 🗂️ Orquestación y preparación sin ejecución

`evaluation.pipeline` conecta las seis suites, la repetibilidad transversal y la tarjeta de auditoría. Expone dos operaciones distintas:

```python
prepare_analysis(protocol_path: Path, destination: Path) -> dict
analyze_run(run_dir: Path, protocol_path: Path, output_dir: Path) -> dict
```

`prepare_analysis` solo lee y valida el YAML del protocolo y escribe una carpeta nueva con `protocol.yaml` y `analysis-plan.json`. Devuelve `status: prepared_not_executed`. No inspecciona rutas de runs, metadatos de subgrupos, predicciones, imágenes ni modelos, aunque esas rutas figuren en el protocolo. La preparación no invoca después el análisis de forma automática.

`analyze_run` es una operación manual separada para el entorno autorizado de análisis. Lee únicamente manifiestos completos y artefactos de predicciones ya existentes; verifica tamaños y SHA-256 de los JSONL de imágenes y estudios antes de interpretar registros. Nunca ejecuta inferencia, carga checkpoints ni abre imágenes. Las pruebas de esta entrega invocan esta función exclusivamente sobre archivos sintéticos temporales.

El protocolo debe usar `schema_version: analysis-protocol-0.1.0`, `status: frozen`, `purpose: development_engineering` e `independent_external_claim: false`. Sus etiquetas deben coincidir exactamente y en orden con el manifiesto. `probabilities` debe coincidir con `manifest.model.probabilities`; para manifiestos antiguos de CheXzero que carecen del campo se conserva su contrato histórico `true`. Otros modelos deben declararlo explícitamente.

La plantilla [analysis.example.yaml](../configs/analysis.example.yaml) contiene todos los ajustes obligatorios. Sus números son ejemplos de ingeniería, incluidas las decisiones a 0.5: deben revisarse y prespecificarse para cada protocolo. La plantilla congelada ilustra el formato y no autoriza experimentos. Se utiliza el lector YAML seguro ya incluido en el proyecto; no se añaden dependencias.

| Contrato YAML | Contenido |
| --- | --- |
| `labels`, `probabilities` | Etiquetas nativas y semántica de las puntuaciones |
| `calibration.bins` | Número explícito de intervalos ECE |
| `bootstrap` | `iterations`, `seed`, `confidence_level: 0.95`, `min_groups`, `min_class_groups`, `min_usable_fraction` |
| `support` | `min_samples` y `min_class_count` para comparaciones y evidencia base |
| `selective` | Umbral por etiqueta, mínimos y `confidence: distance_from_decision_threshold` |
| `paired` | Métrica de calidad AUROC/AP y `epsilon` positivo |
| `decision_rules` | Reglas por clave `dimension.metric.label`, vacío por defecto |

La confianza selectiva de esta versión es exactamente `abs(score-decision_threshold)`, porque el protocolo la declara. Es una distancia en unidades de puntuación y no se interpreta como probabilidad de acierto. Los intervalos que alimentan el contrato `lower_95_ci`/`upper_95_ci` deben tener nivel 0.95; otros niveles se rechazan. La evidencia de generalización externa requiere EGG/WSP de comparaciones entre sitios declarados. AUROC/AP de la cohorte principal se conserva como línea base descriptiva en `metrics.json` y no se presenta como evidencia externa.

Los siguientes inputs son opcionales. Su omisión o la falta de revisión de mapeo se informan como evidencia insuficiente. Cuando una entrada se declara y habilita para análisis, una ruta inexistente, un manifiesto incompleto o artefactos mal formados, incoherentes o alterados se rechazan con `AnalysisError`; no se convierten silenciosamente en una suite omitida. Las rutas relativas se interpretan respecto al directorio del protocolo y solo se inspeccionan al invocar el análisis explícito. La preparación permite rutas futuras sin inspeccionarlas.

| Entrada opcional | Contrato |
| --- | --- |
| `subgroup_metadata` | `{path, allowed_values: {field: [public_value, ...]}}`; JSONL con `case_id` y `groups` por estudio |
| `reference_run`, `external_runs` | Referencia y mapa público `site: run_dir`, junto con `label_maps_reviewed: true` |
| `paired_runs` | Mapa público `transformation: {run_dir, kind, validated, preserves_target}` |
| `repeat_runs` | Lista ordenada opcional de al menos dos directorios de repeticiones controladas |

Los metadatos deben cubrir exactamente el conjunto de estudios, sin duplicados. Solo se reportan campos y categorías autorizados por `allowed_values`; valores extraños o faltantes en esos campos causan un error sin imprimir su contenido. Cada combinación campo/valor autorizado genera una máscara. SPR considera el conjunto completo de máscaras declaradas, que puede ser superpuesto; no se inventan categorías para valores desconocidos. Los campos no seleccionados no se exportan.

Las comparaciones externas requieren el mismo checkpoint y código fuente del modelo, preprocesamiento y etiquetas, además de la declaración de revisión del mapa. EGG se conserva por sitio en las métricas; su entrada resumida de evidencia es la mayor brecha entre sitios declarados. WSP es la menor calidad entre sitios con cobertura completa. El software no certifica independencia externa ni ausencia de contaminación.

Los pares requieren exactamente las mismas claves de estudio, agrupación por paciente y referencias; los identificadores de las imágenes pueden variar con la transformación. `kind` es `shortcuts` o `acquisition_robustness`. SRI/CCR solo se estiman si la intervención está validada y preserva el objetivo. Las entradas de evidencia se llaman `sri@transformation` y `ccr@transformation`, para que las reglas no se compartan implícitamente entre transformaciones diferentes.

La repetibilidad usa `compare_engineering_runs` sobre `repeat_runs`, verificando además que el primer modelo coincida con el modelo del run principal. La primera ruta de esa lista es la referencia de las repeticiones; no se añade implícitamente el run principal. Se conserva el comparador completo y sus hashes de manifiesto en la procedencia. Para la tarjeta, `reproducibility.rpd_median_absolute_drift.all` es la mediana de todas las diferencias absolutas estudio-etiqueta agrupadas sobre las repeticiones, y `reproducibility.max_absolute_drift.all` es el máximo del mismo conjunto. Los resúmenes por repetición quedan en `comparisons`; el agregado global está en `aggregate`. No se inventan intervalos. OTRI sigue ausente hasta fijar y validar su estimando con pares clínicamente válidos. Una lista vacía u omitida produce evidencia insuficiente.

```yaml
decision_rules:
  calibration.brier.Edema:
    direction: lower_is_better
    pass: 0.10
    warn: 0.20
    use_confidence_bound: true
```

Esta regla ilustra la sintaxis; sus límites no tienen validación clínica. `decision_rules` solo admite métricas y transformaciones reconocidas por el protocolo. Cada regla contiene `direction`, `pass`, `warn` y `use_confidence_bound`. Sin regla se obtiene `INSUFFICIENT_EVIDENCE`, aunque exista una estimación numérica. El soporte insuficiente suprime la estimación de auditoría incluso cuando una regla usaría únicamente el punto; los descriptivos y sus denominadores permanecen disponibles en `metrics.json`.

El análisis escribe un directorio nuevo, sin sobrescribir resultados, con `metrics.json`, `evidence.json`, `provenance.json`, `protocol.yaml` y `analysis-result.json`. La procedencia enlaza SHA-256 del protocolo y de cada manifiesto leído, más el hash de los metadatos seleccionados. No exporta claves de paciente, estudio o imagen. Los nombres de sitio/transformación y valores permitidos provienen del protocolo público, no de valores descubiertos durante el análisis.

La subcarpeta `card/` contiene la tarjeta JSON/Markdown/HTML, su manifiesto y copias hasheadas de `metrics.json`, `protocol.yaml` y `provenance.json`, que son las referencias de evidencia. La integración usa `build_audit_card` y `write_audit_card`; si esta implementación no está disponible, el análisis falla de forma explícita y no declara un paquete completo. No se calcula un estado global de seguridad.

Las pruebas de integración siguen siendo sintéticas:

```bash
.venv/bin/python -m unittest tests.test_evaluation_pipeline -v
```

[^1]: Field CA, Welsh AH. *Bootstrapping clustered data*. JRSS B, 2007. Fuente primaria: https://rss.onlinelibrary.wiley.com/doi/abs/10.1111/j.1467-9868.2007.00593.x
[^2]: SciPy, documentación oficial de `scipy.stats.bootstrap`, método percentil y RNG explícito: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html
[^3]: NumPy, documentación oficial de `numpy.quantile`, convención `linear`: https://numpy.org/doc/stable/reference/generated/numpy.quantile.html
[^4]: El-Yaniv R, Wiener Y. *On the Foundations of Noise-Free Selective Classification*. JMLR, 2010. Fuente primaria: https://jmlr.csail.mit.edu/papers/volume11/el-yaniv10a/el-yaniv10a.pdf
