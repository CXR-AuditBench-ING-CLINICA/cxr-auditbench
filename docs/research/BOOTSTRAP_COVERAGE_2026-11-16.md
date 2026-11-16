# Validación sintética del bootstrap pareado de macro-AUROC

_Registro de validación de software — 16 de noviembre de 2026_

---

## 🧪 Resultado

Se evaluó `bootstrap_paired_macro_auroc` con 1.000 cohortes sintéticas independientes. Cada cohorte tuvo 50 pacientes, dos estudios por paciente y cuatro etiquetas; para cada cohorte se solicitaron 2.000 réplicas de bootstrap por paciente y un intervalo percentil bilateral del 95%.

| Comprobación | Resultado |
|---|---:|
| Cobertura empírica del intervalo | 94,1% (941/1.000) |
| IC Monte Carlo de Wilson del 95% para la cobertura | 92,46%–95,40% |
| Valor verdadero de Δ macro-AUROC en el generador | 0,03815 |
| Cohortes no estimables por soporte | 0/1.000 |
| Réplicas bootstrap por cohorte | 2.000 |
| Diferencia máxima frente a la referencia independiente | 1,11 × 10⁻¹⁶ |

La cobertura simulada es compatible con el objetivo nominal de 95% en este escenario. La referencia independiente calculó AUROC mediante la definición pareada positiva-negativa y expandió las muestras de pacientes con reemplazo; utilizó NumPy, sin reutilizar el cálculo de rangos agrupados del paquete. Scikit-learn no estaba instalado y no se añadió como dependencia.

## 🧬 Escenario simulado

Las etiquetas por estudio se generaron con prevalencia 0,50. Cada paciente tuvo dos estudios y un efecto aleatorio compartido por etiqueta con desviación estándar 0,45; cada score añadió ruido de estudio con desviación estándar 1,0. Las señales medias para modelos A/B fueron 0,90/0,70; 0,82/0,67; 0,75/0,58; y 0,68/0,54. La diferencia poblacional conocida se obtuvo de las distribuciones normales marginales de los scores.

La semilla fue `20261116`. El generador, la referencia independiente y los parámetros se conservan en [`scripts/validate_paired_bootstrap_coverage.py`](../../scripts/validate_paired_bootstrap_coverage.py).

## 🔍 Comparación independiente y pruebas focalizadas

La referencia NumPy usó las mismas secuencias de remuestreo de pacientes, pero una implementación AUROC distinta basada en comparar cada score positivo con cada score negativo. El punto estimado, los dos límites del intervalo y el número de réplicas utilizables coincidieron; la máxima diferencia absoluta fue 1,11 × 10⁻¹⁶.

La suite focalizada `tests.test_evaluation_uncertainty` ejecutó 13 pruebas y terminó correctamente. Incluye tres pruebas nuevas para el contraste pareado: resultado determinista y sin IDs exportados, alineación entre modelos y límites de configuración/soporte.

Comando reproducible:

```bash
PYTHONPATH=src UV_CACHE_DIR=/private/tmp/cxr-auditbench-uv-cache \
  uv run --no-sync python scripts/validate_paired_bootstrap_coverage.py \
  --simulations 1000 --iterations 2000 --seed 20261116

PYTHONPATH=src UV_CACHE_DIR=/private/tmp/cxr-auditbench-uv-cache \
  uv run --no-sync python -m unittest tests.test_evaluation_uncertainty -q
```

## ⚠️ Alcance de la evidencia

Esta prueba valida consistencia interna y cobertura bajo un solo generador balanceado y con tamaños de clúster uniformes. No demuestra cobertura para prevalencias bajas, tamaños de clúster variables, score ties, soportes escasos, otra población de estudios ni datos PadChest. No estima precisión suficiente para el estudio ni justifica un margen de equivalencia δ. Esos análisis requieren primero metadata autorizada y después supuestos explícitos de prevalencia, clústeres y correlación esperada entre modelos.

**Estado:** validación sintética inicial completada; conservación del método condicionada a ampliar escenarios de precisión cuando exista metadata. No se leyeron imágenes o checkpoints y no se ejecutaron experimentos de modelos.
