# Comparación primaria del benchmark

## Pregunta y alcance

La propuesta para firma compara el ensemble publicado de diez checkpoints de CheXzero con TorchXRayVision DenseNet121 `mimic_ch` en una cohorte común de estudios PadChest con referencia manual. El estimando candidato es la diferencia de macro-AUROC por estudio, CheXzero menos XRV. La selección de etiquetas, la versión de PadChest, la regla de vista y los mínimos de soporte siguen pendientes de aprobación clínica/estadística; los nombres en las plantillas no equivalen a un protocolo congelado.

PadChest ya fue evaluado en publicaciones previas. El benchmark puede estimar una comparación emparejada y reproducible en una cohorte compartida; no la presenta como validación nueva o ciega. La pregunta tampoco estima un efecto causal de una familia de modelos frente a otra.

## Recorrido de cada radiografía

```mermaid
flowchart TD
    access["Permiso del proveedor e institución"] --> release["Fijar release, referencia manual y reglas de selección"]
    release --> source["Radiografía original + hash de origen"]
    source --> xrv["Rama XRV: PNG16, normalización y transform fijado"]
    source --> cxz["Rama CheXzero: JPEG bajo contrato aprobado"]
    xrv --> inferx["Inferencia XRV: score sigmoid de logits crudos"]
    cxz --> inferc["10 checkpoints: softmax prompt por miembro y media"]
    inferx --> save["Predicciones, referencias y manifiestos hashados"]
    inferc --> save
    save --> pair["Comparador offline: misma imagen, estudio, paciente y etiqueta"]
    pair --> estimate["Δ macro-AUROC + bootstrap pareado por paciente"]
    estimate --> card["Tarjeta por dimensión; sin puntaje compuesto"]
```

1. **Autorización y congelamiento de cohorte.** Antes de leer metadata o imágenes deben quedar documentados el acceso, la versión exacta, el uso permitido, el tratamiento de derivados, la referencia manual y la custodia. Se fija una imagen frontal por estudio con una regla determinista, además de exclusiones y resolución de duplicados. El runner exige el hash de una política de selección y exactamente una entrada frontal por estudio; las prioridades de PA/AP, exclusiones de edad, desempate y política de etiquetas siguen sin firmarse. No se filtra la cohorte por predicciones.
2. **Una fuente, dos transformaciones.** El manifiesto preparado declara el SHA-256 de cada radiografía fuente y liga ambos derivados a ese valor; el loader actual verifica los bytes del archivo derivado que recibe, pero no vuelve a leer una copia separada del original para autenticar esa declaración. La preparación autorizada debe producir y conservar esa relación. XRV recibe PNG monocromático de 16 bits y aplica su normalización, recorte central y resize según el contrato fijado. CheXzero hoy acepta JPEG y usa su ruta propia de decodificación, padding, normalización y resize. Falta aprobar e implementar la conversión de la fuente de PadChest a esa entrada; no se debe reemplazar silenciosamente el original ni declarar equivalentes las ramas sin paridad.
3. **Inferencia separada por modelo.** Cada ejecución guarda scores a nivel imagen y estudio, referencias, selección, hash del checkpoint, fuente, transform, mapa de etiquetas, software, semilla y artefactos. CheXzero calcula la salida prompt positivo/negativo en cada miembro y promedia las diez salidas. XRV aplica sigmoid a logits crudos para conservar el orden de AUROC; esa salida no se trata como probabilidad calibrada.
4. **Emparejamiento antes de estimar.** El análisis abre solo los manifiestos y predicciones guardadas. Verifica su hash y tamaño, que ambas ejecuciones declaran el mismo conjunto de hashes de imagen fuente, detalle de vista, estudios/pacientes/referencias, mapa, política de selección y lista primaria de etiquetas. Alinea por claves, nunca por el orden de las filas. La autenticidad de los hashes fuente depende del paso autorizado de preparación; si algo falta o difiere, detiene el cálculo.
5. **Estimación e incertidumbre.** Calcula AUROC por etiqueta y su macro-media con el mismo peso para cada etiqueta; calcula la diferencia CheXzero−XRV sobre la misma cohorte. El bootstrap remuestrea pacientes completos y aplica los mismos remuestreos a ambos modelos, con al menos 2.000 réplicas intentadas. El mínimo de pacientes, soporte por clase y fracción de réplicas utilizables se deben fijar antes de congelar el protocolo. Sin soporte suficiente, el resultado es `INSUFFICIENT_EVIDENCE`.
6. **Interpretación y tarjeta.** La diferencia y su intervalo se reportan junto con denominadores, soporte y linaje. No se produce un puntaje compuesto. Un intervalo que cruza cero no prueba equivalencia. El comparador puede indicar si un IC del 95% cae dentro de un margen previamente justificado, pero no ejecuta un test formal de equivalencia.

## Estados de auditoría

Las tarjetas implementadas usan `PASS`, `WARN`, `FAIL`, `INSUFFICIENT_EVIDENCE` y `NOT_APPLICABLE`; `STOP` es una puerta de flujo de trabajo, no un puntaje de modelo. Un `PASS` solo indica que la métrica satisface la regla declarada para esa dimensión. `WARN` satisface la regla de advertencia, pero no la regla de pase; `FAIL` queda fuera de ambas. Si faltan soporte, intervalo, artefacto o regla, se conserva `INSUFFICIENT_EVIDENCE`. Ningún estado acredita por sí mismo seguridad clínica, permiso de uso o aptitud de despliegue.

Los umbrales no están definidos para esta comparación. No se deben asignar estados de resultado hasta que los responsables científicos justifiquen y firmen las reglas. Si falla una puerta de autorización, identidad, referencia o paridad, el proceso se detiene antes de presentar resultados.

## Estado de preparación

- Implementados localmente: rutas del runner para el ensemble CheXzero y XRV, contrato de transform XRV, hashes de mapas/manifiestos, manifiesto `engineering-run-0.4.0`, comparación pareada por claves y bootstrap por paciente.
- Pendientes: reader PadChest autorizado, conversión de origen para CheXzero, binarios/hashes/licencias, firma del mapa/etiquetas/vistas/soporte y la política de selección, prueba de paridad, accesos y custodia, validación del código y aprobación separada para la fase de ejecución.
- No se han ejecutado aquí modelos, experimentos, análisis de scores ni lectura de radiografías. Los archivos de `configs/` terminados en `.template.yaml` son plantillas incompletas y no habilitan ejecución.

La interfaz del análisis es `cxr-auditbench benchmark compare`; el esquema de uso y las condiciones están en [ENGINEERING_RUN.md](ENGINEERING_RUN.md). Las decisiones científicas para firma están en [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md).
