# Gates de aceptación del MVP

Fuente: especificación técnica, Apéndice C, página 22. Los umbrales, los inventarios y los SHA256 del contrato proceden de una revisión independiente. Los inventarios y valores de evidencia se revisan en cada paquete según su ámbito y aplicabilidad.

| Gate | Criterio de ingeniería | Evidencia requerida |
| --- | --- | --- |
| C01 | 100 % de DOI primarios verificados | Inventario esperado y registro de DOI por modelo/dataset, con atestación verificable. |
| C02 | 100 % de checkpoints descargables con SHA256 | Inventario y hash calculado sobre cada archivo esperado. |
| C03 | 100 % del linaje externo completo | Cada afirmación externa enlaza evidencia a nivel de checkpoint y release, excluyendo UNKNOWN. N/A explícito cuando el paquete carece de afirmaciones externas. |
| C04 | 100 % de reproducción en muestra aleatoria congelada | IDs aprobados, digest de la fuente esperada y replay coincidente. |
| C05 | Todas las pruebas unitarias de métricas primarias pasan | Inventario exacto y reporte de ejecución. |
| C06 | 100 % de artefactos críticos completos | Inventario contractual y SHA256 de cada archivo. |
| C07 | Investigación obligatoria si RPD excede la tolerancia | Medición, tolerancia prospectiva y evidencia de investigación cuando aplica. |
| C08 | Evidencia para todos los PASS/WARN/FAIL | Inventario de decisiones y enlaces verificables. |
| C09 | Nueva versión ante cambios posteriores al resultado | Identidad del protocolo anterior fijada en el contrato aprobado, comparación de hashes y versión actualizada si cambió. La primera versión declara ambos campos del predecesor como nulos. |

```bash
python scripts/verify_mvp_acceptance.py --help
```

`tests/test_mvp_acceptance.py` incluye contrato limpio y mutaciones independientes. El verificador chequea integridad y consistencia del paquete suministrado. Atestaciones externas, aleatorización de la muestra, autenticidad histórica y aprobación científica requieren revisión de sus fuentes. El estado actual es verificación sintética de la ingeniería de gates. La ejecución confirmatoria sigue cerrada.
