# Preparación para un supercomputador separado

El objetivo actual es entregar software, perfiles y scripts revisables. HPC es una opción de cómputo, no un requisito del diseño. Se puede usar una GPU local autorizada o un clúster si lo requieren la organización, el volumen de datos, el almacenamiento o el rendimiento. No se necesita compartir contraseñas, tokens, claves SSH ni otros secretos para preparar perfiles.

El entorno concreto todavía no está confirmado: faltan scheduler, GPU/VRAM, CUDA y rutas remotas. Ninguno de los ejemplos se presenta como configuración real de la institución.

## Perfiles disponibles

| Perfil | Uso previsto | Archivo |
| --- | --- | --- |
| Bash | Terminal de una máquina o instancia GPU ya asignada | configs/hpc/bash.example.yaml |
| Slurm | Sistema que recibe trabajos mediante sbatch | configs/hpc/slurm.example.yaml |
| PBS/OpenPBS | Plantilla reutilizable para futuros sistemas qsub; fuera del MVP operativo actual | configs/hpc/pbs.example.yaml |

Los ejemplos tienen status template, rutas REQUIRED y recursos sin asignar. El preparador los rechaza hasta que se editen y se marquen ready. No inventa partición, cola, cuenta, modelo de GPU ni cantidades de recursos. Ningún perfil autoriza por sí solo la ejecución: para inferencia del benchmark se requiere protocolo congelado y una segunda aprobación explícita del usuario.

La configuración del scheduler es distinta del protocolo científico. Preparar un trabajo no congela cohortes, métricas o reglas de elegibilidad; el protocolo remoto debe estar revisado y congelado de forma independiente.

## Qué debe completar el perfil

- Scheduler real y nombre del trabajo.
- Dispositivo explícito cpu, cuda o cuda:N, coherente con el protocolo.
- Número de repeticiones de la serie.
- Rutas POSIX absolutas del repositorio, Python, protocolo, archivo de conexión de datos, checkpoint, fuente fijada y directorio nuevo de resultados.
- Ruta privada de la clave de pseudónimos y rutas del dataset/CSV.
- CPUs, memoria GiB, tiempo HH:MM:SS y GPUs. Para CPU, gpus debe ser cero.
- Partición/cuenta de Slurm o cola/cuenta de PBS si la institución las exige. El gpu_type de Slurm es opcional y debe coincidir con el nombre GRES del centro.

El programa valida estructura y coherencia de estas declaraciones; no contacta el equipo remoto para verificarlas. La compatibilidad entre driver, CUDA, PyTorch, GPU y entorno se comprobará en el sistema de destino.

## Generar archivos, sin ejecutar

Crear una copia editable del ejemplo apropiado y completar los campos. La interfaz Python es:

    from pathlib import Path
    from cxr_auditbench.hpc import prepare_hpc_bundle

    result = prepare_hpc_bundle(
        Path("configs/hpc/site.yaml"),
        Path("outputs/hpc/site-prepared"),
    )

La CLI equivalente es:

    cxr-auditbench hpc prepare \
      --profile configs/hpc/site.yaml \
      --output outputs/hpc/site-prepared

La carpeta de destino debe ser nueva. La preparación lee únicamente el perfil y escribe los archivos siguientes:

- run.sh: script Bash autocontenido para lanzamiento manual.
- submit.slurm o submit.pbs: script autocontenido cuando se elige ese scheduler.
- profile.normalized.json: perfil validado.
- paths.example.json: mapa de rutas declarado.
- location.example.json: plantilla de conexión al dataset; no se instala automáticamente.
- README.md: instrucciones del paquete y límites de preparación.
- run-plan.json: estado prepared_not_executed y hashes/tamaños de los artefactos.

Los scripts se guardan sin permiso ejecutable. Generarlos no inicia Python de inferencia, carga pesos, lee radiografías, instala dependencias, crea una instancia GPU ni envía trabajos.

## Antes del lanzamiento manual en el equipo remoto

Tras la segunda aprobación, el usuario instala el entorno apropiado y coloca el código, protocolo congelado, datos autorizados, pesos exactos y fuentes fijadas en las rutas del perfil. La plantilla de conexión debe revisarse; la declaración de acceso queda deliberadamente pendiente en el ejemplo. El preparador no transfiere datos ni crea esa conexión real. La autorización institucional debe cubrir el lugar de procesamiento seleccionado, sea local o remoto.

Cuando una persona lance el script, este comprobará primero que el protocolo esté congelado, que use el dispositivo declarado y que sus threads no excedan las CPUs del perfil. El directorio raíz de resultados debe ser nuevo. Cada repetición invoca el comando de ejecución explícito con --execute y conserva sus propios artefactos; la comparación ocurre después de las repeticiones exitosas.

Los comandos de lanzamiento se muestran en el README generado para que el usuario los ejecute en destino. No son acciones realizadas por el preparador:

- Bash: bash run.sh.
- Slurm: sbatch submit.slurm.
- PBS: qsub submit.pbs.

Las directivas Slurm usan una tarea en un nodo, cpus-per-task, memoria y GRES gpu. PBS usa select y el recurso ngpus; los nombres de recursos y etiquetas del centro deben confirmarse. No se generan comandos module load, activaciones de entorno, solicitudes a cuentas ni instalaciones por red sin información del sistema.

El trabajo deja las bibliotecas de Hugging Face en modo offline y configura CUBLAS_WORKSPACE_CONFIG antes de Python. Esto no sustituye la preparación de assets ni garantiza por sí solo determinismo en una GPU concreta.

## Verificación de software realizada

Las pruebas de tests/test_hpc.py usan perfiles sintéticos y carpetas temporales. Comprueban hashes, ausencia de sobrescrituras, rechazo de templates/inyecciones y renderizado de los tres schedulers. La revisión bash -n analiza sintaxis; no ejecuta los comandos generados. No se ha probado un scheduler ni una GPU real como parte de este módulo.

## Fuentes técnicas

Consulta de documentación oficial el 10 de noviembre de 2026:

- [SchedMD: sbatch](https://slurm.schedmd.com/sbatch.html), directivas, asignación y comportamiento de scripts de Slurm.
- [OpenPBS: manual de qsub](https://github.com/openpbs/openpbs/blob/master/doc/man1/qsub.1B), scripts y opciones de envío PBS.
