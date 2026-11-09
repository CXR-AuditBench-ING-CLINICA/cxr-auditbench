# Registros

Los archivos YAML son registros versionables de metadatos; no contienen datos clínicos. El estado metadata_reviewed significa revisión documental, con barreras explícitas aún pendientes. Solo ready puede superar la puerta de elegibilidad y requiere además el resto de los contratos descritos en docs/CLI.md.

Completar la información usando fuentes primarias y conservar la referencia o DOI para cada campo relevante. Un modelo se identifica por checkpoint exacto. Un dataset se identifica por release exacto. La matriz de linaje expresa la relación entre ambos y debe incluir una nota de evidencia.

Antes de permitir una ejecución principal, resolver la licencia, el acceso, el contrato de etiquetas y toda relación UNKNOWN para el par que se pretende evaluar. No inferir externalidad a partir de falta de información.

Las columnas checkpoint_id y dataset_version del CSV deben identificar los artefactos exactos. Una relación a nivel de corpus basta para bloquear contaminación conocida; no basta para autorizar externalidad. Cuando hay varios papeles se conserva el de desarrollo como bloqueo dominante y los demás se documentan en evidence_note y registry/sources/models.json.
