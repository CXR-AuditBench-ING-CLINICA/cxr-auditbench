# Suites de evaluación

Aquí vivirán las evaluaciones científicas del benchmark. Cada suite debe documentar:

- cohorte y reglas de elegibilidad;
- transformación o comparación, con chequeo de validez;
- métrica primaria y denominador;
- método de incertidumbre y soporte mínimo;
- interpretación, regla preespecificada y límites;
- versión del módulo y artefactos generados.

## Comparación pareada de dos modelos

`bootstrap_paired_macro_auroc` estima la diferencia `modelo_a − modelo_b` sobre el mismo conjunto de estudios. Recibe IDs únicos de estudio en un orden común, un vector binario y dos vectores de puntuaciones por etiqueta, además de un identificador de paciente por fila. El llamador debe alinear ambas matrices de puntuaciones con ese orden. Remuestrea pacientes con reemplazo; cada réplica se aplica a ambos modelos y calcula de nuevo la macro-AUROC. Las etiquetas tienen el mismo peso en la macro-media y las filas de estudio conservan peso igual dentro de cada etiqueta.

El cálculo exige al menos 2.000 réplicas. Quien lo invoque debe pasar explícitamente el soporte mínimo de pacientes y de grupos por clase y la fracción mínima de réplicas utilizables. No devuelve IDs de paciente. Si falta una clase, el soporte no alcanza el mínimo o hay demasiadas réplicas de una sola clase, la salida señala `insufficient_evidence`.

La función estima incertidumbre condicional a la cohorte, etiquetas y agrupación entregadas. No establece comparabilidad de las etiquetas, externalidad, significancia clínica ni equivalencia. No se han corrido modelos ni datos clínicos con esta implementación; los umbrales del protocolo siguen pendientes.

La evaluación externa, OOD, robustez de adquisición, ataques adversariales y contrafactuales son preguntas distintas y no deben reportarse como una sola categoría de robustez.
