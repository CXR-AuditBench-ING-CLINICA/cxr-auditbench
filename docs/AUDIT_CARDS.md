# Tarjetas de auditoría de modelos

*Referencia de software: entradas agregadas, estados derivados y exportación local. Todos los valores numéricos de los ejemplos son sintéticos.*

---

## 🎯 Propósito y límites

Una tarjeta conserva la evidencia por dimensión, hallazgo y métrica junto con su incertidumbre, soporte, criterio y artefactos de auditoría. El módulo no calcula inferencias, ajusta modelos ni inicia experimentos. Puede prepararse y probarse antes de disponer del supercomputador.

Un estado `PASS` significa que la evidencia satisface la regla suministrada para esa métrica. La tarjeta incluye un límite explícito: su contenido no establece seguridad clínica, autorización ni idoneidad para desplegar un modelo. No produce puntuación compuesta, clasificación global de modelos ni compensaciones entre dimensiones.

Las entradas deben contener exclusivamente agregados. No se deben incluir identificadores de pacientes, imágenes, predicciones individuales ni tablas por paciente en metadatos, etiquetas, justificaciones o archivos adjuntos. La validación del generador comprueba estructura y rutas; no certifica que el contenido adjunto esté desidentificado ni que el método científico sea válido.

## ⚙️ Flujo de generación

```mermaid
flowchart LR
    accTitle: Generación de tarjetas de auditoría
    accDescr: El generador valida agregados y reglas, deriva estados individuales, conserva el peor estado por dimensión y exporta una tarjeta con sus artefactos seleccionados y hashes.

    aggregate_input[📥 Agregados y reglas] --> validate_contract[🔍 Validar contrato]
    validate_contract --> derive_states[⚙️ Derivar estados]
    derive_states --> aggregate_dimensions[📊 Conservar estado por dimensión]
    aggregate_dimensions --> export_bundle[📦 Exportar tarjeta y artefactos]
```

La evaluación prepara los agregados; la tarjeta únicamente aplica reglas ya declaradas. Las reglas y su política de incertidumbre deben quedar fijadas en el protocolo antes de los experimentos. No hay umbrales clínicos predeterminados en este módulo.

## 📋 API pública

El módulo se encuentra en `cxr_auditbench.reporting.audit_card`; las funciones también se exportan desde `cxr_auditbench.reporting`.

| Función | Resultado y efectos |
| --- | --- |
| `build_audit_card(metadata: dict, evidence: list[dict]) -> dict` | Valida entradas agregadas, normaliza números y SHA-256, deriva los estados y devuelve una tarjeta determinista. No lee archivos. |
| `render_markdown(card: dict) -> str` | Revalida la tarjeta y devuelve Markdown con tablas de agregados y referencias relativas. No lee archivos. |
| `render_html(card: dict) -> str` | Revalida la tarjeta y devuelve HTML autónomo con texto escapado, encabezados accesibles y política de contenido restrictiva. No carga recursos externos. |
| `write_audit_card(card: dict, destination: Path, *, artifact_sources: Mapping[str, Path] \| None = None) -> dict` | Crea un directorio nuevo con los formatos, las copias seleccionadas y el manifiesto de hashes. Devuelve sus rutas absolutas. |

Los errores de contrato o escritura se expresan mediante `AuditCardError`, subclase de `ValueError`. Los renderizadores reconstruyen los estados antes de aceptar una tarjeta; no admiten que un consumidor cambie manualmente un `FAIL` a `PASS`.

### Metadatos obligatorios

Se requieren exactamente cinco claves, con valores de texto no vacíos y de una sola línea:

| Clave | Contenido |
| --- | --- |
| `model_id` | Identificador del modelo o configuración evaluada. |
| `dataset_id` | Identificador y versión de la cohorte definida en el protocolo. |
| `benchmark_version` | Versión declarada del benchmark. |
| `protocol_sha256` | SHA-256 completo: 64 caracteres hexadecimales, normalizados a minúsculas. |
| `claim_scope` | Alcance de las afirmaciones sustentadas por los agregados; debe limitarse a la evaluación declarada. |

### Evidencia obligatoria

Cada registro requiere exactamente estas claves. No admite un campo `status` de entrada. La tupla `(dimension, label, metric)` debe ser única en la tarjeta. Se requiere al menos un registro; los nombres de dimensiones no están restringidos a una lista cerrada.

| Clave | Tipo y validación |
| --- | --- |
| `dimension`, `metric`, `label` | Texto no vacío, de una línea; `label` puede ser `all`. |
| `estimate` | Número real finito o `None`. |
| `lower_95_ci`, `upper_95_ci` | Ambos números reales finitos con `lower <= upper`, o ambos `None`. |
| `n` | Entero no negativo; los booleanos no son enteros válidos para este contrato. El productor debe definir su unidad de soporte en el protocolo. |
| `artifacts` | Lista de referencias POSIX relativas, sin duplicados dentro del registro. |
| `rule` | `None` o regla completa con las cuatro claves descritas abajo. |
| `applicable` | Booleano explícito. |
| `rationale` | Justificación no vacía, de una sola línea. |

Un intervalo percentil puede excluir la estimación puntual. Esa situación se conserva y no se rechaza por sí sola. El generador no calcula el intervalo ni comprueba su cobertura: el productor de evidencia debe justificar el método y el agrupamiento estadístico.

La regla tiene exactamente `direction`, `pass`, `warn` y `use_confidence_bound`. `direction` admite `higher_is_better` o `lower_is_better`; los umbrales deben ser finitos y seguir el orden `pass >= warn` cuando mayor es mejor o `pass <= warn` cuando menor es mejor. Se permiten umbrales iguales. `use_confidence_bound` debe ser booleano.

## 📊 Estados y agregación

| Estado individual | Condición |
| --- | --- |
| `NOT_APPLICABLE` | `applicable=False`, con justificación conservada. La estructura sigue siendo obligatoria. |
| `INSUFFICIENT_EVIDENCE` | Registro aplicable sin soporte (`n=0`), sin estimación, sin referencias de artefactos, sin regla o sin el IC requerido por la regla. La tarjeta añade el motivo concreto. |
| `PASS` | El valor de decisión satisface el umbral `pass`, inclusive. |
| `WARN` | No satisface `pass`, pero satisface `warn`, inclusive. |
| `FAIL` | No satisface ninguno de los dos umbrales. |

El valor de decisión es la estimación puntual cuando `use_confidence_bound=False`. Con `True`, es el límite inferior del IC para `higher_is_better` y el límite superior para `lower_is_better`. Una regla que pide incertidumbre no cae silenciosamente en la estimación puntual si falta el intervalo.

La dimensión conserva la precedencia `FAIL > WARN > INSUFFICIENT_EVIDENCE > PASS`. Un resultado favorable no compensa un fallo. Los registros no aplicables se excluyen de esta comparación; la dimensión solo queda `NOT_APPLICABLE` cuando todos sus registros lo son. Los estados se conservan separados entre dimensiones.

## 📦 Bundle autocontenido

`destination` debe ser un directorio nuevo. Una ruta existente, un archivo existente o un enlace simbólico de destino se rechazan sin sobrescribirlos. Los archivos se crean de forma exclusiva. Un fallo de escritura puede dejar un bundle parcial para inspección; se debe usar un destino nuevo para reintentar.

| Salida | Contenido |
| --- | --- |
| `card.json` | Tarjeta estructurada, registros normalizados, estados y huellas de evidencia. |
| `card.md` | Lectura y revisión en Markdown. |
| `card.html` | Lectura local en navegador, sin dependencias externas. |
| Referencias seleccionadas | Copias exactas de los agregados identificados por `artifacts`. |
| `card-manifest.json` | SHA-256 y tamaño en bytes de cada formato y archivo adjunto. |

`artifact_sources` debe cubrir exactamente las referencias distintas seleccionadas en la evidencia. Sus claves son las rutas de destino relativas y sus valores, los archivos agregados fuente. Solo se copian esos archivos. `None` es válido cuando no hay referencias; los enlaces de evidencia no quedan apuntando a archivos ausentes. No se admiten fuentes que sean enlaces simbólicos, directorios, archivos ausentes ni el mismo archivo fuente bajo nombres duplicados.

Las referencias admiten subdirectorios, como `aggregates/metrics.json`. Se rechazan rutas absolutas, esquemas como `https:`, separadores de Windows, segmentos vacíos, `.` y `..`. También se bloquean colisiones entre nombres, diferencias que solo dependen de mayúsculas y minúsculas, conflictos archivo/directorio y los nombres reservados de la tarjeta. Las etiquetas se escapan y los destinos de enlaces se codifican para evitar interpretar texto suministrado como HTML activo.

El manifiesto permite verificar la integridad de las copias generadas; no autentica su origen ni demuestra que los agregados sigan el protocolo. El SHA-256 del propio manifiesto se devuelve en el resultado de escritura. Las rutas absolutas de salida se devuelven al llamador y no se insertan como referencias dentro de la tarjeta.

## 🧪 Ejemplo y comprobación sintéticos

Este ejemplo solo construye una tarjeta en memoria. Los umbrales inventados sirven para verificar el comportamiento del software.

```python
from cxr_auditbench.reporting import build_audit_card, render_markdown

card = build_audit_card(
    metadata={
        "model_id": "synthetic-model",
        "dataset_id": "synthetic-dataset",
        "benchmark_version": "test-0.1",
        "protocol_sha256": "a" * 64,
        "claim_scope": "Verificación sintética de estados del software",
    },
    evidence=[{
        "dimension": "classification",
        "metric": "invented_metric",
        "label": "all",
        "estimate": 0.9,
        "lower_95_ci": 0.7,
        "upper_95_ci": 0.95,
        "n": 40,
        "artifacts": ["metrics.json"],
        "rule": {
            "direction": "higher_is_better",
            "pass": 0.8,
            "warn": 0.6,
            "use_confidence_bound": True,
        },
        "applicable": True,
        "rationale": "Ejemplo inventado sin interpretación clínica",
    }],
)
assert card["dimensions"][0]["status"] == "WARN"  # Usa el límite 0.7.
markdown_text = render_markdown(card)
```

Para exportar posteriormente agregados ya autorizados, la integración llama a `write_audit_card(card, nuevo_destino, artifact_sources={"metrics.json": ruta_agregado})`. El módulo lee únicamente las fuentes seleccionadas y copia su contenido al bundle; no ejecuta el modelo.

La batería de comprobación usa agregados inventados y directorios temporales:

```bash
.venv/bin/python -m unittest tests.test_audit_card -v
```

Comprueba límites inclusivos, dirección de mejora, IC conservadores, evidencia ausente, no aplicabilidad, precedencia sin compensaciones, rechazo de estados manipulados, texto malicioso, rutas, hashes, copias y protección frente a sobrescrituras. No requiere CheXpert, credenciales, GPU ni resultados experimentales.
