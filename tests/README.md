# Pruebas del software

Esta carpeta se reserva para pruebas automatizadas de la implementación: validación de esquemas, adaptadores, métricas y reportes. Se mantendrá separada de **src/cxr_auditbench/evaluation/**, que contiene las pruebas científicas aplicadas a los modelos.

Las pruebas actuales verifican la carga de registros y la puerta de elegibilidad con datos sintéticos. Ejecutar desde la raíz:

    uv run --no-sync python -m unittest discover -s tests -v

No descargan datos, cargan pesos ni producen resultados clínicos.
