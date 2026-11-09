# Estado del proyecto — 9 de noviembre de 2026

## Hito entregado

- Revisión documental de tres familias de modelos y cuatro datasets, con 40 entradas de fuentes primarias.
- Registro con repositorios y commits de código, DOI de datos separados de publicaciones cuando existe evidencia, condiciones de acceso y limitaciones.
- Matriz completa de 12 combinaciones: cinco relaciones de desarrollo, tres de evaluación reportada y cuatro desconocidas. Ninguna sostiene todavía una nueva afirmación de independencia externa.
- CLI para validación estructural y comprobación de elegibilidad; pruebas con metadatos sintéticos; dependencia fijada en uv.lock.
- Adaptador local para los CSV originales train/valid/test de CheXpert, con vinculación por Study y resúmenes agregados sin identificadores.
- Acceso a CheXpert original confirmado por el usuario. Copia small localizada en ZIP dentro de MIT y en caché Kaggle: valid tiene 234 imágenes presentes para 200 estudios/200 pacientes, sin decodificación todavía.
- Los CSV del ZIP y caché coinciden por SHA-256. El CSV de train tiene 223,414 filas; 17 proyecciones LL/RL requieren revisión del contrato estricto. Detalle en docs/CHEXPERT_DATA_DISCOVERY.md.
- Referencia pública del test comprobada por hash: 500 estudios/500 pacientes; no se verificaron sus imágenes.

## Decisiones científicas conservadas

CheXpert validation intervino en la selección de CheXzero, por lo que su fila conserva el papel de desarrollo aunque el test tenga otra partición. MedCLIP utilizó MIMIC-CXR y CheXpert durante el desarrollo. La propuesta de CXR-CLIP se limita al artefacto anunciado r50_m.tar; elegir mc/mcc cambiaría el linaje y requeriría otro registro.

El DOI de datos de VinDr-CXR es distinto del DOI de su artículo. Para CheXpert se conserva el DOI del catálogo AIMI y se deja pendiente el archivo original exacto: CheXpert Plus no se sustituye silenciosamente por el original. Para PadChest el DOI disponible aquí es el de la publicación; la release física sigue pendiente.

## Siguiente recorrido real

Se localizaron train y valid de CheXpert-v1.0-small; las rutas están guardadas localmente en data/local-chexpert.json. Valid permite preparar una prueba de integración de entradas sobre datos de desarrollo. El test original sigue pendiente de imágenes: la configuración de replicación CheXzero–CheXpert test no se ejecuta con valid como sustituto. El adaptador y la configuración de replicación están documentados en docs/CHEXPERT_ADAPTER.md.

CXR-CLIP r50_m.tar es otro artefacto concreto para desarrollar un adaptador, condicionado a resolver la discrepancia de licencias, obtener el archivo autorizado y calcular su hash. Esta selección de ingeniería no afirma superioridad de rendimiento.

## Pendientes que bloquean inferencia confirmatoria

- Fijar la procedencia de la copia small encontrada; decodificación e integridad de imágenes. Para replicación del test original faltan sus imágenes.
- Identidad y SHA-256 del checkpoint; licencias de pesos y código.
- Revisión de la discrepancia de licencias de CXR-CLIP y términos incompletos de MedCLIP.
- Encoders iniciales, prompts y preprocesamiento del checkpoint exacto.
- Ontología y mappings aceptados, política de incertidumbre, unidad imagen/estudio y cohortes.
- Protocolo y procedimientos estadísticos congelados.

La Fase I tiene revisión documental y un mecanismo ejecutable de control, pero no está cerrada. Ya existe el primer adaptador de inspección de datos. Las suites métricas y los adaptadores de inferencia siguen pendientes.
