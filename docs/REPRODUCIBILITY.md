# Repetibilidad numérica de ejecuciones de ingeniería

La CLI permite comparar directorios completos sin exponer identificadores:

    uv run --no-sync cxr-auditbench run compare --runs \
      runs/chexzero-valid-engineering-01 \
      runs/chexzero-valid-engineering-02 \
      runs/chexzero-valid-engineering-03

_Contrato descriptivo para repeticiones del mismo protocolo de desarrollo._

---

## 🔎 Alcance

`compare_engineering_runs(run_dirs)` acepta una secuencia ordenada de al menos dos directorios de ejecuciones completas. El primer directorio es la referencia y cada directorio posterior constituye una repetición. Los directorios y sus identificadores de ejecución deben ser distintos. La comparación describe las puntuaciones por estudio guardadas por el runner; no produce una conclusión clínica ni intervalos de confianza.

La API está en [reproducibility.py](../src/cxr_auditbench/evaluation/reproducibility.py). El runner actual emite `engineering-run-0.4.0`; el analizador mantiene compatibilidad con manifiestos históricos `0.1.0`–`0.3.0`.

## 🔒 Identidad e integridad

Antes de calcular diferencias, todos los manifiestos deben declarar estado `complete`, propósito `development_engineering` e `independent_external_claim: false`. Las siguientes condiciones deben coincidir:

| Grupo | Condiciones comparadas |
| --- | --- |
| Configuración | `canonical_configuration_sha256` |
| Modelo | Diccionario completo: checkpoint, commit de fuente, hashes de archivos y demás campos |
| Datos | Diccionario completo de identidad del dataset, `cohort_sha256` y recuentos |
| Tarea | Etiquetas nativas, selección, agregación y política de referencia |
| Entradas | Diccionario completo de preprocesamiento |
| Ejecución | Dispositivo, versiones de software, semilla, hilos, tamaño de lote y otros campos declarados |
| Seudónimos | `pseudonym_key_sha256` |
| Implementación | Diccionario completo `implementation.file_sha256` |

El commit Git y el indicador de árbol modificado pueden variar: un cambio de documentación puede modificar esos metadatos sin modificar los archivos ejecutados. También pueden variar la representación textual de la configuración, el identificador de ejecución, los tiempos y las fechas; la configuración canónica y los hashes de los archivos de implementación permanecen iguales.

Cada archivo `image-predictions.jsonl` y `study-predictions.jsonl` se lee como una instantánea de bytes y se verifica frente a su propio SHA-256 y tamaño registrados. Ambos se verifican antes de interpretar las predicciones por estudio. Solo se abren esos nombres fijos; las rutas de artefactos suministradas por el manifiesto no se ejecutan ni se recorren. Se rechazan enlaces simbólicos de los archivos leídos.

Las claves `case_id` alinean los estudios en memoria, con independencia del orden de las filas o de las etiquetas. Se rechazan claves duplicadas, etiquetas ausentes o diferentes, puntuaciones ausentes o no finitas y diferencias de metadatos o referencias. La cobertura por estudio, imagen y paciente debe coincidir con los recuentos del manifiesto. Las claves individuales y las rutas no se devuelven ni se incluyen en errores.

La verificación establece consistencia con el manifiesto suministrado. No autentica un manifiesto de procedencia desconocida, no demuestra que dos directorios se hayan ejecutado de forma independiente y no recalcula las medias de imagen a estudio. La interpretación del JSONL de imágenes queda a cargo del runner. Los límites de lectura son 1 MiB por manifiesto y 256 MiB por artefacto de predicciones.

## 📐 Diferencias calculadas

Para cada repetición se forma el vector de diferencias absolutas entre puntuaciones del mismo estudio y etiqueta respecto a la primera ejecución. **RPD** es la mediana de las diferencias estudio-etiqueta agrupadas sobre todas las repeticiones declaradas; se expresa en unidades de puntuación y no es un porcentaje relativo. El máximo se calcula sobre ese mismo conjunto. Se conserva además el resumen independiente de cada repetición.

| Campo por repetición | Definición |
| --- | --- |
| `rpd_median_absolute_drift` | Mediana de todas las diferencias absolutas; para longitud par, media de los dos valores centrales |
| `max_absolute_drift` | Mayor diferencia absoluta |
| `mean_absolute_drift` | Media de las diferencias absolutas |
| `n_differences` | Número de puntuaciones numéricamente diferentes, sin tolerancia ni redondeo previo |
| `n_compared_scores` | Número de estudios por número de etiquetas |

La salida `aggregate` representa conjuntamente todas las diferencias de todos los repeats respecto a la primera ejecución; `comparisons` conserva los resúmenes por repetición. Una diferencia cero describe igualdad numérica en esos artefactos bajo las condiciones comprobadas. Los tiempos de `runtime_manifest` proceden de los manifiestos; el comparador no mide nuevamente la inferencia. El resultado incluye sus hashes y ordinales de ejecución, sin copiar identificadores de observaciones. `uncertainty.status` es `not_estimated`. OTRI no está implementado; requiere una definición y validación separadas para intervenciones contrafactuales.

```mermaid
flowchart LR
    accTitle: Comparación de repeticiones de ingeniería
    accDescr: Las ejecuciones completas con identidad coincidente y artefactos verificados se alinean por estudio y etiqueta para generar diferencias agregadas contra la primera ejecución.
    manifests["Manifiestos completos"] --> identity["Identidad coincidente"]
    identity --> hashes["SHA-256 y tamaños"]
    hashes --> aligned["Estudios y etiquetas alineados"]
    aligned --> aggregate["Diferencias contra la referencia"]
```

## 🧪 Uso y comprobación

```python
from pathlib import Path
from cxr_auditbench.evaluation.reproducibility import compare_engineering_runs

result = compare_engineering_runs([
    Path("runs/reference"),
    Path("runs/repeat-1"),
    Path("runs/repeat-2"),
])
```

`ReproducibilityError`, subclase de `ValueError`, señala evidencia incompleta o incompatible con un mensaje sin identificadores de observaciones. Las pruebas usan únicamente artefactos sintéticos con hashes exactos:

```bash
.venv/bin/python -m unittest tests.test_reproducibility -v
```
