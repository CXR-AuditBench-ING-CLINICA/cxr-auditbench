# CLI del proyecto

La CLI separa preparación de metadatos y ejecución explícita. Los comandos registry, protocol, hpc prepare y evaluate prepare no cargan pesos ni procesan radiografías. La ejecución futura queda a cargo del usuario en un entorno autorizado, local o remoto; HPC es opcional.

## Instalación reproducible

Requiere Python 3.11 o superior y uv. Desde la raíz del proyecto:

    uv sync --frozen
    uv run --no-sync cxr-auditbench registry validate
    uv run --no-sync cxr-auditbench registry eligibility --all

La instalación alternativa es crear un entorno virtual y ejecutar pip install -e .; esa ruta resuelve el rango de dependencias de pyproject.toml. uv.lock fija la dependencia de ejecución para la ruta recomendada. El entorno de inferencia de cada modelo se fijará por separado. Prepararlo no autoriza inferencia; se requiere protocolo congelado y una segunda aprobación explícita.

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

## Preparación sin experimentos

Congelar declaraciones completas y validar su copia:

    cxr-auditbench protocol freeze \
      --template configs/chexzero-chexpert-hpc.template.yaml \
      --output outputs/protocols/chexzero-prepared
    cxr-auditbench protocol validate \
      --config outputs/protocols/chexzero-prepared/protocol.yaml

Esto comprueba el contrato, no la existencia de los datos, pesos, rutas remotas o GPU. Las huellas del ejemplo corresponden a la copia small del historial documentado; no se transfieren automáticamente a otra variante original. Las plantillas MedCLIP/CXR-CLIP exigen completar hashes y assets antes de congelarlas.

Preparar un plan de análisis solo desde su YAML:

    cxr-auditbench evaluate prepare \
      --protocol configs/analysis.example.yaml \
      --output outputs/analysis/prepared

Cuando existan dos ejecuciones completas, el comparador primario podrá leerlas sin volver a inferir:

Primero se valida únicamente el protocolo congelado y se obtiene su SHA-256 exacto:

    cxr-auditbench benchmark validate \
      --protocol /AUTHORIZED/protocols/benchmark-comparison.yaml

Luego se copia `protocol_sha256` a `--approved-protocol-sha256` en el comparador:

    cxr-auditbench benchmark compare \
      --model-a-run /AUTHORIZED/runs/chexzero-complete \
      --model-b-run /AUTHORIZED/runs/xrv-complete \
      --protocol /AUTHORIZED/protocols/benchmark-comparison.yaml \
      --approved-protocol-sha256 <protocol_sha256> \
      --output /AUTHORIZED/analysis/primary-comparison \
      --execute

Este comando sí lee y analiza predicciones guardadas y calcula incertidumbre; `--execute` permanece requerido. La plantilla actual no está aprobada, y el comando no debe utilizarse hasta cerrar el acceso y la firma del protocolo.

Preparar un bundle Bash, Slurm o PBS después de completar el perfil y cambiar status a ready:

    cxr-auditbench hpc prepare \
      --profile configs/hpc/site.yaml \
      --output outputs/hpc/site-prepared

El perfil `hpc-profile-0.2.0` requiere `approved_protocol_sha256`, calculado sobre los bytes exactos de `protocol.yaml`. Obténlo con `cxr-auditbench protocol validate --config /REMOTE/protocol.yaml` y copia el campo `protocol_sha256`. El script remoto compara ese hash antes de crear resultados o abrir datos; el comando de ejecución vuelve a comprobarlo antes de leer la ubicación o cargar pesos. Los perfiles de ejemplo siguen en template y se rechazan mientras tengan placeholders. Ninguno de estos preparadores se conecta al centro ni envía trabajos. Todas las salidas requieren directorios nuevos.

## Ejecución futura y manual en el supercomputador

Estos comandos se documentan para el usuario; no se ejecutan durante la entrega actual:

    cxr-auditbench run engineering --execute \
      --config /REMOTE/protocol.yaml --location /REMOTE/location.json \
      --checkpoint /REMOTE/checkpoint.pt --source-dir /REMOTE/pinned-source \
      --approved-protocol-sha256 <protocol_sha256> \
      --key-file /PRIVATE/pseudonym.key --output /REMOTE/runs/new-run

    cxr-auditbench evaluate run --execute \
      --run /REMOTE/runs/completed-run --protocol /REMOTE/analysis.yaml \
      --output /REMOTE/analysis/new-analysis

    cxr-auditbench challenge generate --execute \
      --protocol /REMOTE/challenge.yaml --manifest /PRIVATE/cohort.jsonl \
      --image-root /PRIVATE/images --output /REMOTE/challenges/new-pair

Sin --execute los tres comandos se detienen antes de abrir entradas del experimento. La API Python es de bajo nivel: invocar directamente run_engineering, analyze_run o generate_challenge sí realiza el trabajo correspondiente, y se reserva para el lanzamiento futuro o para fixtures sintéticos.

run compare --runs compara artefactos completos sin volver a inferir, pero sí lee y analiza predicciones. data inspect-chexpert lee CSV y, si se solicita, imágenes. Tampoco se invocan ahora sobre datos reales. Las instrucciones científicas están en EVALUATION_SUITES.md y CHALLENGES.md.
