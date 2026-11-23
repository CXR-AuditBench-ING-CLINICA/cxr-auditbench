# Pruebas del software

Esta carpeta se reserva para pruebas automatizadas de la implementación: validación de esquemas, adaptadores, métricas y reportes. Se mantendrá separada de **src/cxr_auditbench/evaluation/**, que contiene las pruebas científicas aplicadas a los modelos.

Las pruebas actuales verifican registros, elegibilidad, CSV, decodificación, métricas, ejecución de ingeniería con modelo sintético y comparación de artefactos. Ejecutar desde la raíz:

    uv run --no-sync python -m unittest discover -s tests -v

No descargan datos, cargan pesos ni producen resultados clínicos.

Las pruebas numéricas opcionales del preprocesador CheXzero requieren uv sync --frozen --extra inference. En la instalación base esas pruebas se omiten explícitamente; las pruebas del ejecutor usan imágenes y un modelo sintéticos.
