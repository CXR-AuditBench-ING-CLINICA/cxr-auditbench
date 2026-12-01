# Adaptadores

Esta capa normaliza interfaces de inferencia y lectura de cohortes. Cada adaptador declara versiones, entradas esperadas, salidas y dependencias. No resuelve linaje ni elegibilidad: esas decisiones provienen de los registros y de la configuración validada.

chexpert.py implementa la inspección de CSV de CheXpert original y la vinculación de archivos por claves explícitas. Su contrato y uso están en docs/CHEXPERT_ADAPTER.md. Conserva la referencia por estudio, estados inciertos/no mencionados y resúmenes sin rutas ni identificadores.

`image_audit.py` y `cohort_manifest.py` conservan el contrato JPEG existente y también admiten PNG gris de 16 bits mediante declaración explícita. Las pruebas usan imágenes sintéticas. Este soporte de formato no crea una cohorte PadChest ni autoriza procesar sus datos.

`torchxrayvision.py` construye los modelos `mimic_ch`/`mimic_nb` desde la fuente fijada, exige el mapa nativo-canonical revisado y carga un checkpoint local `safetensors` con `strict=True`. Produce `sigmoid(logit)` sin normalización por umbral operativo. El loader de pesos oficiales y la conversión a safetensors no están implementados; se deben resolver en un entorno aislado y solo tras revisión de origen/licencia.

El runner dispone de rutas locales para XRV y el ensemble CheXzero de diez miembros, además del checkpoint individual histórico de CheXzero. Estas rutas y transformaciones aún no están validadas con pesos oficiales ni paridad numérica. El lector PadChest y el contrato aprobado para convertir su fuente PNG16 a JPEG para CheXzero siguen pendientes.
