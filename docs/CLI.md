# CLI de Fase I

La primera implementación valida registros y comprueba los requisitos declarados para una comparación externa independiente de clasificación multilabel. Lee metadatos locales; no descarga imágenes, pesos ni ejecuta inferencia.

## Instalación reproducible

Requiere Python 3.11 o superior y uv. Desde la raíz del proyecto:

    uv sync --frozen
    uv run --no-sync cxr-auditbench registry validate
    uv run --no-sync cxr-auditbench registry eligibility --all

La instalación alternativa es crear un entorno virtual y ejecutar pip install -e .; esa ruta resuelve el rango de dependencias de pyproject.toml. uv.lock fija la dependencia de ejecución para la ruta recomendada. El entorno de inferencia de cada modelo se fijará por separado.

## Comandos

Validar estructura, claves YAML duplicadas, estados, referencias de modelos y datasets, filas CSV duplicadas y cobertura de la matriz:

    cxr-auditbench registry validate --root . --format json

Consultar las barreras para una comparación:

    cxr-auditbench registry eligibility --model chexzero --dataset chexpert --root . --format json

Consultar todas las combinaciones registradas:

    cxr-auditbench registry eligibility --all --root . --format json

La raíz predeterminada es la carpeta actual. Desde otra carpeta se debe proporcionar la ruta del proyecto mediante --root.

## Significado de los resultados

- Código 0 en validate: los registros son estructuralmente consistentes. Puede quedar metadata pendiente.
- Código 0 en eligibility: todos los pares consultados cumplen los requisitos declarados de esta puerta de elegibilidad.
- Código 2: archivos o argumentos inválidos.
- Código 3 en eligibility: al menos un par está bloqueado; el resultado enumera sus razones.

La puerta verifica declaraciones registradas y coherencia; no descubre automáticamente contaminación ni demuestra independencia científica. Una persona debe resolver las fuentes y sus limitaciones antes de declarar EXTERNAL_ELIGIBLE.

## Requisitos de elegibilidad externa

El checkpoint y la versión del dataset deben coincidir exactamente con la fila de linaje. Solo EXTERNAL_ELIGIBLE puede superar esta puerta. Un uso de desarrollo documentado en el modelo bloquea el par aunque el CSV declare lo contrario. REPORTED_TEST permanece diferenciado: una replicación reportada necesita su propio protocolo y no se convierte automáticamente en una nueva evaluación externa.

Modelo y dataset requieren estado ready, DOI verificado y licencia revisada. El dataset requiere acceso registrado, referencia estándar, partición y etiquetas nativas documentadas. El modelo requiere SHA-256, commit completo de código y un contrato de entrada revisado que especifique resolución, canales, normalización, vistas y fuente.

El protocolo y el mapa de etiquetas deben estar congelados, sus políticas de incertidumbre deben concordar y todas las etiquetas canónicas deben tener un mapping aceptado y con fuente a una etiqueta nativa existente. Las salidas deben coincidir con el orden canónico.

El contrato puede declarar multilabel-scores o multilabel-probabilities. En el segundo caso se exige una conversión a probabilidades documentada; una similitud no se acepta automáticamente. La calibración clínica requiere además su propia evidencia.

Los registros actuales no están ready y el protocolo sigue en borrador; el resultado esperado de eligibility es 3. Las barreras son parte del resultado del proyecto, no un error de ejecución.

## Verificación del software

    uv run --no-sync python -m unittest discover -s tests -v

Las pruebas usan registros temporales y sintéticos. Cubren contaminación conocida, linaje desconocido, discrepancias de checkpoint/release, estados pendientes, metadatos malformados, labels ambiguas y contratos de salida.

## Inspección de CheXpert

El subcomando data inspect-chexpert usa --csv, --image-root y --split. Las opciones --path-prefix, --check-images, --expected-studies y --expected-csv-sha256 controlan la selección y las comprobaciones explícitas. El contrato y ejemplos están en docs/CHEXPERT_ADAPTER.md. Esta inspección es independiente de una ejecución de inferencia y no autoriza por sí sola claims de rendimiento.
