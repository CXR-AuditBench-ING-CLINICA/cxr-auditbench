# Adaptadores

Esta capa normalizará interfaces de inferencia y lectura de cohortes. Cada adaptador declarará versiones, entradas esperadas, salidas y dependencias. No resolverá linaje ni elegibilidad: esas decisiones provienen de los registros y de la configuración validada.

chexpert.py implementa la inspección de CSV de CheXpert original y la vinculación de archivos por claves explícitas. Su contrato y uso están en docs/CHEXPERT_ADAPTER.md. Conserva la referencia por estudio, estados inciertos/no mencionados y resúmenes sin rutas ni identificadores.

El primer recorrido de inferencia debe completarse con un checkpoint identificado y un dataset elegible para la pregunta declarada antes de añadir los demás modelos.
