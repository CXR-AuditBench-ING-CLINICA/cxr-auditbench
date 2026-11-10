# Estado del proyecto — 9 de noviembre de 2026

## Hito entregado

- Revisión documental de tres familias de modelos y cuatro datasets, con 40 entradas de fuentes primarias.
- Registro con repositorios y commits de código, DOI de datos separados de publicaciones cuando existe evidencia, condiciones de acceso y limitaciones.
- Matriz completa de 12 combinaciones: cinco relaciones de desarrollo, tres de evaluación reportada y cuatro desconocidas. Ninguna sostiene todavía una nueva afirmación de independencia externa.
- CLI para validación estructural y comprobación de elegibilidad; pruebas con metadatos sintéticos; dependencia fijada en uv.lock.
- Adaptador local para los CSV originales train/valid/test de CheXpert, con vinculación por Study y resúmenes agregados sin identificadores.
- Acceso a CheXpert original confirmado por el usuario. Copia small localizada en ZIP dentro de MIT y en caché Kaggle: valid tiene 234 JPEG decodificados para 200 estudios/200 pacientes, sin duplicados exactos por bytes o píxeles.
- Los CSV del ZIP y caché coinciden por SHA-256. El CSV de train tiene 223,414 filas; 17 proyecciones LL/RL requieren revisión del contrato estricto. Detalle en docs/CHEXPERT_DATA_DISCOVERY.md.
- Referencia pública del test comprobada por hash: 500 estudios/500 pacientes; no se verificaron sus imágenes.
- Checkpoint oficial de CheXzero recuperado y fijado por SHA-256; código/tokenizer/BPE oficial fijado a commit y fingerprints. Protocolo de ingeniería definido para 202 frontales y media por 200 estudios.
- Primera inferencia real completada tres veces sobre 202 frontales y 200 estudios. El comparador confirmó 1,000 scores por estudio idénticos en cada repetición frente a la primera; deriva mediana y máxima cero.
- Siete artefactos por ejecución verificados por hashes y tamaños. Informes y predicciones pseudonimizadas guardados localmente; resumen en outputs/chexzero-first-run-summary.md.
- 211 pruebas del software aprobadas con las dependencias de inferencia, sin omisiones. La instalación base de CI omite explícitamente las pruebas numéricas opcionales que requieren PyTorch.

## Decisiones científicas conservadas

CheXpert validation intervino en la selección de CheXzero, por lo que su fila conserva el papel de desarrollo aunque el test tenga otra partición. MedCLIP utilizó MIMIC-CXR y CheXpert durante el desarrollo. La propuesta de CXR-CLIP se limita al artefacto anunciado r50_m.tar; elegir mc/mcc cambiaría el linaje y requeriría otro registro.

El DOI de datos de VinDr-CXR es distinto del DOI de su artículo. Para CheXpert se conserva el DOI del catálogo AIMI y se deja pendiente el archivo original exacto: CheXpert Plus no se sustituye silenciosamente por el original. Para PadChest el DOI disponible aquí es el de la publicación; la release física sigue pendiente.

## Siguiente recorrido real

Se localizaron train y valid de CheXpert-v1.0-small; las rutas están guardadas localmente en data/local-chexpert.json. Valid permite preparar una prueba de integración de entradas sobre datos de desarrollo. El test original sigue pendiente de imágenes: la configuración de replicación CheXzero–CheXpert test no se ejecuta con valid como sustituto. El adaptador y la configuración de replicación están documentados en docs/CHEXPERT_ADAPTER.md.

El primer checkpoint elegido es best_64_0.0001_original_16000_0.861.pt, de la carpeta pública enlazada por CheXzero. Se fija su identidad en configs/chexzero-chexpert-valid-engineering.yaml; el adaptador reproduce la ruta específica de píxeles y prompts, sin CLIP estándar ni ensemble. El procedimiento y sus límites se describen en docs/ENGINEERING_RUN.md.

Las primeras ejecuciones usan el código fijado en commit 07795a0 y el protocolo congelado antes de generar predicciones. Se completaron en CPU con seed 42 y cuatro threads. Los resultados locales son observaciones de ingeniería sobre valid, con intervalos de confianza no estimados y sin asignación de estados clínicos.

## Pendientes que bloquean inferencia confirmatoria

- Fijar la equivalencia de la copia small con la fuente Stanford. Valid está decodificado y fingerprinted; para replicación del test original faltan sus imágenes.
- Revisar alcance de licencia de pesos además de código antes de redistribución o ampliación del benchmark.
- Revisión de la discrepancia de licencias de CXR-CLIP y términos incompletos de MedCLIP.
- Encoders iniciales, prompts y preprocesamiento del checkpoint exacto.
- Ontología y mappings aceptados, política de incertidumbre, unidad imagen/estudio y cohortes.
- Protocolo y procedimientos estadísticos congelados.

La Fase I conserva pendientes para el benchmark confirmatorio. El primer recorrido de desarrollo dispone de auditoría de JPEG, adaptador de CheXzero y métricas descriptivas; no se interpreta como evaluación externa independiente.

## Próximos módulos

- Añadir intervalos por paciente y curvas de abstención bajo una nueva versión de protocolo.
- Completar y congelar el contrato de etiquetas para el benchmark entre datasets/modelos.
- Incorporar otro checkpoint compatible y resolver cohortes externas elegibles.
- Ampliar a robustez de adquisición, subgrupos y tarjetas de auditoría cuando exista evidencia suficiente.
