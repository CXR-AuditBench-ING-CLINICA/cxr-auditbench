# Adaptadores

Esta capa normalizará interfaces de inferencia y lectura de cohortes. Cada adaptador declarará versiones, entradas esperadas, salidas y dependencias. No resolverá linaje ni elegibilidad: esas decisiones provienen de los registros y de la configuración validada.

chexpert.py implementa la inspección de CSV de CheXpert original y la vinculación de archivos por claves explícitas. Su contrato y uso están en docs/CHEXPERT_ADAPTER.md. Conserva la referencia por estudio, estados inciertos/no mencionados y resúmenes sin rutas ni identificadores.

`image_audit.py` y `cohort_manifest.py` conservan el contrato JPEG existente y también admiten PNG gris de 16 bits mediante declaración explícita. Las pruebas usan imágenes sintéticas. Este soporte de formato no crea una cohorte PadChest ni autoriza procesar sus datos.

`torchxrayvision.py` construye los modelos `mimic_ch`/`mimic_nb` desde la fuente fijada, exige el mapa nativo-canonical revisado y carga un checkpoint local `safetensors` con `strict=True`. Produce `sigmoid(logit)` sin normalización por umbral operativo. El loader de pesos oficiales y la conversión a safetensors no están implementados; se deben resolver en un entorno aislado y solo tras revisión de origen/licencia.

El runner actual aún no despacha XRV ni el ensemble CheXzero de diez miembros. La integración de ambos modelos y sus comprobaciones de paridad siguen pendientes; los adaptadores por sí solos no habilitan ejecución.
