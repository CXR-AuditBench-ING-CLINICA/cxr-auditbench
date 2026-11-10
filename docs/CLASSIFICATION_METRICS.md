# Métricas binarias por etiqueta

El módulo **evaluation/classification.py** implementa medidas descriptivas para una etiqueta binaria y devuelve soporte muestral, resultados y motivos explícitos cuando una medida no está definida. En una tarea multilabel se invoca una vez por etiqueta después de fijar la unidad de análisis.

## 🚀 Uso

    from cxr_auditbench.evaluation import summarize_binary

    result = summarize_binary(
        [0, 0, 1, 1],
        [0.1, 0.4, 0.35, 0.8],
        probabilities=True,
        bins=10,
    )

Este ejemplo es sintético. Devuelve AUROC 0.75 y average precision 5/6. El módulo requiere etiquetas enteras 0/1 y scores reales finitos en secuencias ordenadas de la misma longitud. Rechaza ausencias, etiquetas inciertas/no binarias, NaN, infinitos, valores booleanos y contenedores sin orden explícito; no elimina observaciones automáticamente.

El llamador debe fijar antes la política de incertidumbre, correspondencia de etiquetas y agregación de vistas. Para un análisis por estudio, una fila debe representar un estudio; esta función no puede detectar imágenes repetidas de un mismo paciente.

## 📐 Definiciones

| Resultado | Definición operativa | Requisitos e interpretación |
| --- | --- | --- |
| n / positives / negatives | Número de observaciones y soporte de cada clase | El denominador es la secuencia suministrada |
| prevalence | positives / n | Describe la cohorte evaluada |
| auroc | Fracción de pares positivo-negativo ordenados correctamente; un empate recibe medio crédito | Requiere ambas clases; mayor es mejor para discriminación[^1] |
| average_precision | Suma de incrementos de recall multiplicados por la precision de su umbral | Agrupa todos los empates en un único umbral; mayor es mejor[^2] |
| brier | Media de (probabilidad positiva − referencia binaria)² | Convención binaria en [0,1]; menor es mejor[^3] |
| ece | Suma por bins de (n_bin / n) × abs(fracción positiva − probabilidad media) | Definición por etiqueta; depende del número y soporte de bins[^4] |

AUROC y average precision aceptan scores de ranking sin necesidad de probabilidades. El score mayor debe corresponder al resultado positivo.[^1][^2] Average precision usa los saltos observados de recall; se conserva su definición por umbrales, con todos los scores empatados incluidos juntos.[^2]

La versión de las métricas queda registrada como **metric_version 0.1.0**. No se eligen umbrales de decisión ni se genera un estado de seguridad clínica.

## 🎯 Contrato de probabilidades y bins

Con probabilities=False, Brier, ECE y calibration_bins son null, aun si los scores están numéricamente entre 0 y 1. Activar probabilities=True declara que el contrato previo identifica cada score como probabilidad de la clase positiva; la función comprueba el rango [0,1]. La declaración del llamador no acredita que esas probabilidades estén calibradas.

ECE compara la frecuencia positiva observada y la probabilidad positiva media, los componentes de una curva de calibración binaria.[^4] Esta es una definición operativa documentada del benchmark; la página citada de scikit-learn describe curvas de calibración, no una función de ECE.

Se usan bins de ancho uniforme: [k/B, (k+1)/B), con el último bin incluyendo 1. Una probabilidad exactamente en un borde interno pertenece al bin que comienza en ese borde. El resultado devuelve solo bins ocupados, con límites, count, fraction_positive, mean_probability y absolute_gap. El soporte de todos los bins suma n.

Bins toma valores enteros entre 1 y 10,000; el límite superior controla memoria de software. El valor predeterminado 10 es una configuración de ingeniería, no un estándar clínico. Debe fijarse antes de inspeccionar resultados. Un ECE pequeño con pocos casos por bin puede ser inestable.

```mermaid
flowchart LR
    accTitle: Cálculo de métricas por etiqueta
    accDescr: Las entradas binarias y finitas permiten discriminación; un contrato explícito de probabilidades habilita además Brier y calibración por bins.
    inputs["Validar entradas y soporte"] --> ranking["AUROC y average precision"]
    inputs --> contract{"¿Probabilidades declaradas?"}
    contract -->|Sí| reliability["Brier, ECE y bins"]
    contract -->|No| absent["Métricas probabilísticas null"]
```

## 🧩 Clases ausentes e incertidumbre

| Cohorte suministrada | AUROC | Average precision | Brier/ECE con probabilidades |
| --- | --- | --- | --- |
| Contiene ambas clases | Estimación | Estimación | Estimación |
| Solo positivos | null con motivo | 1 | Estimación descriptiva |
| Solo negativos | null con motivo | null con motivo | Estimación descriptiva |
| Vacía o con entradas inválidas | ValueError | ValueError | ValueError |

La decisión de devolver average precision null cuando no hay positivos evita presentar una ausencia de soporte como una estimación de rendimiento. Esa convención queda explícita en metric_notes.

Todas las salidas llevan uncertainty.status = not_estimated. Este módulo todavía no estima intervalos de confianza, incertidumbre por paciente o variación entre ejecuciones. Los resultados deben interpretarse como descripciones de las observaciones entregadas, con sus denominadores; los intervalos se implementarán en un procedimiento posterior que respete agrupamiento por paciente.

## 🧪 Comprobación

    .venv/bin/python -m unittest tests.test_classification -v

Las pruebas usan casos sintéticos de ranking perfecto/invertido, clases desbalanceadas, empates, clases ausentes, límites de bins y entradas inválidas. Incluyen un oráculo independiente de comparación por pares para AUROC, enumeración independiente de umbrales para average precision y ejemplos numéricos de la documentación oficial de scikit-learn. El módulo de producción usa solo la biblioteca estándar de Python.

## 🔗 Fuentes primarias

Consulta de documentación oficial realizada el 9 de noviembre de 2026.

[^1]: scikit-learn. [roc_auc_score: métricas a partir de scores y probabilidades](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.roc_auc_score.html).
[^2]: scikit-learn. [average_precision_score: suma ponderada de precision por incremento de recall](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html).
[^3]: scikit-learn. [brier_score_loss: convención binaria y ejemplo numérico](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html).
[^4]: scikit-learn. [calibration_curve: frecuencia positiva y probabilidad media en bins uniformes](https://scikit-learn.org/stable/modules/generated/sklearn.calibration.calibration_curve.html).
