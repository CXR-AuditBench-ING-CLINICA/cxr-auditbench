# Manejo de datos, pesos y resultados

## Regla del repositorio

Git contiene código, documentación, esquemas y metadatos publicables. No contiene radiografías, archivos de pacientes, credenciales, respuestas de servicios privados, pesos de modelos de gran tamaño ni predicciones que puedan estar sujetas a restricciones.

## Ubicación local

Las rutas locales se configuran fuera del repositorio o mediante un archivo .env ignorado por Git. .env.example puede documentar nombres de variables, nunca valores reales. Las carpetas locales data/, checkpoints/, runs/, outputs/, predictions/ y artifacts/ están ignoradas por Git.

## Identificadores y artefactos

- No registrar nombres, números de historia, fechas de nacimiento ni identificadores directos.
- Usar un identificador pseudónimo estable solo cuando esté autorizado y sea necesario para emparejar observaciones.
- Antes de publicar, revisar predicciones, logs, saliency maps y ejemplos para descartar información identificable.
- Un hash ayuda a comprobar identidad e integridad; no convierte por sí mismo un archivo sensible en publicable.

## Acceso y licencias

La disponibilidad pública de un artículo o checkpoint no implica permiso para redistribuir pesos o imágenes. Cada registro debe documentar licencia y condiciones de acceso por separado. No descargar ni redistribuir material restringido como parte de la creación del repositorio.

## Liberación

Antes de publicar una versión o artefacto, verificar licencias, acuerdos de uso, condiciones institucionales y ausencia de información sensible. Compartir solo el código y los resultados cuya publicación esté autorizada.
