# Estado del proyecto — 9 de noviembre de 2026

## Hito entregado

- Revisión documental de tres familias de modelos y cuatro datasets, con 40 entradas de fuentes primarias.
- Registro con repositorios y commits de código, DOI de datos separados de publicaciones cuando existe evidencia, condiciones de acceso y limitaciones.
- Matriz completa de 12 combinaciones: cinco relaciones de desarrollo, tres de evaluación reportada y cuatro desconocidas. Ninguna sostiene todavía una nueva afirmación de independencia externa.
- CLI para validación estructural y comprobación de elegibilidad; pruebas con metadatos sintéticos; dependencia fijada en uv.lock.

## Decisiones científicas conservadas

CheXpert validation intervino en la selección de CheXzero, por lo que su fila conserva el papel de desarrollo aunque el test tenga otra partición. MedCLIP utilizó MIMIC-CXR y CheXpert durante el desarrollo. La propuesta de CXR-CLIP se limita al artefacto anunciado r50_m.tar; elegir mc/mcc cambiaría el linaje y requeriría otro registro.

El DOI de datos de VinDr-CXR es distinto del DOI de su artículo. Para CheXpert se conserva el DOI del catálogo AIMI y se deja pendiente el archivo original exacto: CheXpert Plus no se sustituye silenciosamente por el original. Para PadChest el DOI disponible aquí es el de la publicación; la release física sigue pendiente.

## Siguiente recorrido real

Primero se debe conocer qué dataset tiene acceso autorizado. La replicación oficial CheXzero–CheXpert original test es una opción documentada para comprobar un flujo pequeño, condicionada a identificar el checkpoint, revisar términos de pesos y obtener las imágenes correctas. Sería replicación reportada, no nueva evidencia de externalidad independiente.

CXR-CLIP r50_m.tar es otro artefacto concreto para desarrollar un adaptador, condicionado a resolver la discrepancia de licencias, obtener el archivo autorizado y calcular su hash. Esta selección de ingeniería no afirma superioridad de rendimiento.

## Pendientes que bloquean inferencia confirmatoria

- Acceso autorizado y versión física del dataset.
- Identidad y SHA-256 del checkpoint; licencias de pesos y código.
- Revisión de la discrepancia de licencias de CXR-CLIP y términos incompletos de MedCLIP.
- Encoders iniciales, prompts y preprocesamiento del checkpoint exacto.
- Ontología y mappings aceptados, política de incertidumbre, unidad imagen/estudio y cohortes.
- Protocolo y procedimientos estadísticos congelados.

La Fase I tiene revisión documental y un mecanismo ejecutable de control, pero no está cerrada. Las suites métricas y los adaptadores de inferencia siguen pendientes.
