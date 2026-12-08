# Contrato de integración: TorchXRayVision y PadChest manual

_Nota técnica de preparación para CXR-AuditBench — 14 de noviembre de 2026. Estado: borrador de ingeniería; no habilita inferencia._

---

## 🎯 Propósito y estado

Este documento convierte el diseño CheXzero–TorchXRayVision en requisitos verificables para integrar un DenseNet121 de TorchXRayVision (XRV) y una cohorte de PadChest con anotación manual. Se apoya en la revisión de código de XRV fijada en el commit `be1cefcc4967c1143520070fb7d760dc3d485e07` y en las interfaces actuales del repositorio.

La configuración `benchmark-mvp.yaml` sigue en borrador. No se ha obtenido la release autorizada de PadChest ni los pesos XRV; tampoco se ha inspeccionado ninguna radiografía. Ya existe una auditoría de PNG gris 16-bit, soporte de ese formato en el manifiesto y un adaptador XRV local que exige fuente fijada, mapa de etiquetas revisado y checkpoint `safetensors` con carga estricta. Aún no está conectado al runner, no tiene validación de paridad y no puede ejecutarse con assets actuales. La selección de variante y reglas clínicas siguen pendientes de firma. Además, la cláusula 7 del acuerdo de BIMCV requiere aclaración escrita antes de procesar metadata o crear artefactos derivados; véase [el plan de acceso](PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md).

| Componente | Estado observado | Requisito de integración |
|---|---|---|
| Configuración | `mimic_ch` y `mimic_nb` figuran como candidatos draft. | Elegir una variante primaria; registrar la otra, si se conserva, como sensibilidad. |
| Runner | El runner de ingeniería sigue limitado a CheXzero individual, MedCLIP y CXR-CLIP. | Integrar despacho XRV y ensemble CheXzero en un runner del benchmark congelado. |
| Cohorte | El manifiesto acepta JPEG o PNG gris 16-bit con referencia binaria; prueba solo con datos sintéticos. | Crear el manifiesto PadChest desde metadata únicamente después de autorización escrita y firma del protocolo. |
| Pesos | El adaptador XRV exige un `safetensors` local, fuente XRV instalada desde el commit fijado y carga estricta. | Identificar, autorizar, convertir y hashear el checkpoint oficial en un entorno aislado. La conversión no se ha implementado ni ejecutado. |
| Contrato de salida | El adaptador acepta orden configurable y exige mapa versionado/revisado con SHA-256. | Firmar el mapeo clínico (incluido `Effusion` → derrame pleural) y validarlo contra la referencia autorizada. |

## 🔄 Flujo de datos previsto

El flujo termina en un bundle reproducible. La última etapa es una ejecución futura en el supercomputador, iniciada por el usuario; no forma parte de esta preparación.

```mermaid
flowchart LR
    accTitle: Integración de XRV y PadChest
    accDescr: Flujo desde la release autorizada y las reglas de etiquetas hasta el manifiesto auditado, la carga local de pesos y la futura inferencia controlada.

    source[Release PadChest autorizada] --> labels{Fuente manual y ontología verificadas}
    labels --> manifest[Manifiesto de estudios y PNG con huellas]
    manifest --> audit[Auditoría local de imágenes y cobertura]
    checkpoint[Checkpoint XRV local y tensorial] --> strict[Construcción local y carga estricta]
    audit --> inference[Inferencia futura en el supercomputador]
    strict --> inference
    inference --> results[Predicciones y agregados trazables]
```

## 📥 Contrato de cohorte PadChest

La selección debe basarse en la release a la que el equipo tenga acceso y en su documentación efectiva. El artículo describe anotaciones de informes manuales y generadas por RNN; el repositorio también registra que `MethodLabel` distingue valores como `Physician` y `RNN_model`. El nombre exacto del campo y sus valores deben comprobarse contra la release autorizada antes de construir el manifiesto; no se debe inferir el origen de una etiqueta por su presencia en una fila. [PadChest, artículo original](https://arxiv.org/html/1901.07441) · [registro local de fuentes](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md)

### Selección y unidad de análisis

- **Unidad:** estudio. Cada estudio aporta como máximo una imagen frontal elegida mediante una regla determinista, documentada y fijada antes de ver las predicciones.
- **Vistas candidatas:** AP o PA. La prioridad cuando un estudio tenga ambas, el desempate y las exclusiones deben aprobarse antes de congelar la cohorte.
- **Dependencia:** conservar un pseudónimo estable de paciente para bootstrap y análisis agrupados. Los identificadores originales permanecen en el entorno autorizado y no se escriben en logs ni resultados compartibles.
- **Fuente de referencia:** incluir solo anotaciones que la release identifique explícitamente como manuales. No combinar etiquetas `Physician` con `RNN_model`.
- **Valores de etiqueta:** positivo, negativo, incierto y no mencionado deben conservarse hasta que se apruebe una regla para convertirlos a referencia binaria. Ausencia de mención no equivale automáticamente a negativo.
- **Ontología:** la agregación de conceptos hijo a padre y la equivalencia de términos se fijan en un mapa versionado con hash. Edema queda como sensibilidad candidata; su inclusión en los análisis primarios sigue pendiente.

### Preparación y manifiesto

El manifiesto genérico actual puede auditar JPEG o PNG monocromático de 16 bits cuando `image_format` se declara explícitamente como `jpeg` o `png16_grayscale`; sus pruebas son sintéticas. Esto no equivale a un lector PadChest: todavía falta interpretar el esquema autorizado, seleccionar cohortes y vistas, aplicar la ontología firmada y producir las referencias binarias bajo las reglas aprobadas.

| Campo agregado por estudio/imagen | Regla |
|---|---|
| `case_id`, `study_id`, `patient_group_id` | Pseudónimos HMAC hexadecimales; consistentes dentro de la cohorte. |
| `relative_path` | Ruta POSIX relativa, sin componentes `..`, absoluta ni enlaces que escapen la raíz. |
| `image_format` | `png16_grayscale`; conservar el archivo original, no recodificar a JPEG. |
| `image_sha256` | SHA-256 de bytes codificados del archivo seleccionado. |
| Huella de píxeles | SHA-256 sobre dimensiones, modo y bytes de píxeles decodificados, junto con metadatos de dtype y profundidad observada. |
| `view` | Categoría canónica `frontal`; fuente y valor nativo quedan registrados en metadata local del manifiesto. |
| Referencias | Valores binarios por etiqueta solo después de aplicar el mapa y la política de incertidumbre aprobados. |
| `cohort_metadata` | ID y versión de release, split si aplica, SHA-256 del mapa de etiquetas, regla de vista, origen manual verificado, conteos y versión del lector. |

La auditoría debe fallar ante imágenes truncadas, formato no esperado, discrepancias de hashes, duplicados de píxeles, campos o valores de anotación desconocidos, múltiples selecciones por estudio, huecos de cobertura o un cambio de release. Los logs públicos solo deben mostrar conteos agregados, distribución de vistas/modos/resoluciones, rangos de intensidad y prevalencia por etiqueta; nunca rutas o IDs de fuente.

PadChest se describe con PNG de 16 bits, pero el tipo y el rango reales deben confirmarse en la release autorizada. El loader oficial de XRV revisado normaliza con `maxval=65535`; esto es una especificación candidata que debe contrastarse con los bytes reales, no una justificación para escalar automáticamente cualquier archivo a ese rango. No se aplican windowing, conversión a 8 bits, inversión, auto-contraste ni compresión con pérdida sin una regla documentada y congelada. [XRV `datasets.py`, commit fijado](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/datasets.py)

## 🧠 Contrato del adaptador XRV

### Checkpoint y arquitectura

- Registrar variante (`mimic_ch` o `mimic_nb`), nombre oficial del artefacto, URL de origen, SHA-256, commit del código, licencia/términos y arquitectura.
- El constructor de XRV con `weights=...` no debe ejecutarse en el runner: su ruta descarga pesos y deserializa con `weights_only=False`.
- El adaptador debe construir la arquitectura localmente sin inicializar pesos preentrenados, cargar el artefacto tensorial staged sin red, y exigir coincidencia estricta de todas las claves y formas. Nada de pesos parciales o inicialización aleatoria silenciosa.
- `safetensors` o un `state_dict` aceptado por la carga restringida son formatos candidatos. El formato físico del archivo oficial no se da por conocido hasta inspeccionarlo bajo una conversión controlada y dejar huellas de entrada/salida y procedencia.
- La licencia del checkpoint debe revisarse aparte de la del código fuente.

### Salidas y semántica de scores

El código fijado lista 18 salidas para ambas variantes. Los cinco outputs que corresponden a la tarea candidata son:

| Índice XRV | Nombre nativo | Etiqueta canónica candidata | Estado |
|---:|---|---|---|
| 0 | `Atelectasis` | Atelectasis | Candidato directo, sujeto a congelar el mapa. |
| 1 | `Consolidation` | Consolidation | Candidato directo, sujeto a congelar el mapa. |
| 4 | `Edema` | Edema | Sensibilidad candidata, fuera del conjunto primario propuesto. |
| 7 | `Effusion` | Pleural Effusion | Equivalencia candidata; requiere aprobación explícita del mapa. |
| 10 | `Cardiomegaly` | Cardiomegaly | Candidato directo, sujeto a congelar el mapa. |

Los valores vacíos de `targets` en otros índices significan que no se debe asignarles un nombre clínico por posición ni usarlos para la tarea. Las referencias de código enumeran `mimic_ch` y `mimic_nb`, los índices de etiquetas, resolución 224 y los umbrales de operación asociados. [XRV `models.py`, commit fijado](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py)

Hay una distinción crítica para calibración: el `forward` oficial aplica sigmoid y, si encuentra `op_threshs`, reescala el resultado para llevar ese umbral operativo a 0.5. Esa salida no debe reportarse como probabilidad cruda ni usarse como score de calibración del modelo.

El adaptador debe extraer los logits de la cabeza clasificadora antes de esa reescala y guardar `sigmoid(logit)` como score en [0, 1] con semántica `uncalibrated_sigmoid_raw_logit`. Son scores del modelo sin recalibrar; no se debe afirmar que son probabilidades calibradas. El orden exportado será el del contrato canónico del runner y cada columna debe quedar ligada al `label_map_sha256`. El hash del mapa XRV se calcula sobre JSON UTF-8 canónico con `schema_version: xrv-output-map-0.1.0`, el orden `labels` explícito y `native_label_by_output`, serializado con claves ordenadas y separadores `,` y `:`; no basta con declarar una cadena hexadecimal. El mapeo debe ser one-to-one.

### Preprocesamiento de imagen

La auditoría y el preprocesador actual aceptan únicamente PNG monocromático de 16 bits, registran su huella y aplican la normalización XRV `maxval=65535`. El adaptador rechaza entradas no cuadradas porque el recorte no está definido; la resolución interna de XRV se lleva a 224 × 224 por la ruta fijada del modelo. La lectura Pillow aún debe compararse con la ruta nativa del commit fijado y con una referencia oficial de tensores antes de dar paridad por aprobada. No se ha aplicado windowing, inversión ni recodificación. [XRV `datasets.py` y `utils.py`, commit fijado](https://github.com/mlmed/torchxrayvision/tree/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision)

## 🔒 Condiciones de bloqueo

La integración debe permanecer no ejecutable y devolver un error explícito o `INSUFFICIENT_EVIDENCE` cuando ocurra cualquiera de estos casos:

- No se puede identificar la release autorizada, el origen de las etiquetas manuales o la versión física de PadChest.
- La política de AP/PA, incertidumbre, no mención o jerarquía no está aprobada y registrada con hash.
- Se intenta pasar PNG al lector JPEG existente o se altera la imagen sin declarar el preprocesamiento.
- La variante, el hash, la licencia o el estado tensorial del checkpoint no están verificados.
- El estado tensorial no carga estrictamente, el orden de outputs no coincide o el mapa `Effusion` → `Pleural Effusion` sigue sin aprobación.
- Se invoca una descarga automática, una deserialización irrestricta en el runner, o se usa la salida reescalada por `op_threshs` para métricas probabilísticas.

## 🧭 Secuencia para dejarlo ejecutable

1. Confirmar versión y términos de acceso de PadChest, y revisar localmente su esquema de imágenes y anotaciones.
2. Aprobar las decisiones clínicas y de cohorte; congelar el mapa y la regla determinista de una vista por estudio.
3. Completar el contrato de cohorte desde metadata autorizada y determinar el efecto permitido de la cláusula 7 antes de generar manifiestos.
4. Conectar el adaptador XRV y el ensemble CheXzero al runner y a la configuración congelada.
5. Identificar/verificar assets, reproducir salidas oficiales en tensores de prueba y validar el preprocesamiento de PNG contra la implementación fuente.
6. Validar software sintético y preparar bundle opcional de cómputo. La ejecución real requiere una segunda aprobación explícita del protocolo congelado y autorizaciones de datos/modelos.

La auditoría PNG, el manifiesto mixto y el contrato/preprocesador unitario del adaptador se añadieron en la preparación actual. La suite focalizada reportó 56 pruebas aprobadas, incluidas las nuevas comprobaciones sintéticas. No se ha instalado la fuente XRV fijada en este entorno, cargado el checkpoint XRV, verificado paridad oficial, generado un manifiesto PadChest ni abierto imágenes clínicas. La cláusula 7 aún bloquea cualquier procesamiento real hasta aclaración escrita.

## 📚 Fuentes y archivos relacionados

- TorchXRayVision, [`models.py` fijado al commit `be1cefcc4967c1143520070fb7d760dc3d485e07`](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py).
- TorchXRayVision, [`datasets.py` fijado al mismo commit](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/datasets.py) y [`utils.py`](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/utils.py).
- Bustos et al., [PadChest: A large chest X-ray image dataset with multi-label annotated reports](https://arxiv.org/html/1901.07441).
- Estado de predicciones y cuestiones científicas: [`LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md`](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).
- Interfaces actuales a extender: [`inference.py`](../../src/cxr_auditbench/inference.py), [`cohort_manifest.py`](../../src/cxr_auditbench/adapters/cohort_manifest.py) y [`image_audit.py`](../../src/cxr_auditbench/adapters/image_audit.py).
