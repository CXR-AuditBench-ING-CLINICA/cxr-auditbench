# Arquitectura inicial

## Flujo de datos

Configuración congelada → validación de elegibilidad y linaje → adaptadores de dataset y modelo → predicciones normalizadas → suites de evaluación → objetos de evidencia → tarjeta de auditoría y exportaciones.

Cada etapa conserva identificadores de versión y referencias a sus entradas. Las predicciones se generan una vez y se reutilizan en métricas, curvas y estratos.

## Módulos

- **registry/** define qué modelos, datasets, etiquetas y relaciones son conocidos.
- **adapters/** traduce contratos específicos de cada modelo o dataset a interfaces compartidas.
- **harmonization/** implementa el mapeo versionado de etiquetas, sin resolver equivalencias por coincidencia de nombres.
- **inference/** genera una tabla normalizada de resultados a partir de una configuración elegible.
- **evaluation/** contiene suites; cada suite define cohorte, método, métrica, incertidumbre, evidencia requerida y límites.
- **evidence/** valida y persiste manifiestos, predicciones, estimaciones y referencias a artefactos.
- **reporting/** presenta los estados por dimensión y exporta evidencia estructurada.
- **schemas/** contiene contratos iniciales para que los módulos intercambien datos de forma explícita.

## Límites de responsabilidad

- El registro decide elegibilidad; la suite no debe inferir independencia por su cuenta.
- El adaptador conoce el formato de entrada/salida, pero no decide si una comparación es científicamente válida.
- La suite calcula evidencia; la tarjeta no vuelve a calcular métricas ni cambia umbrales.
- Una etiqueta de estado siempre se acompaña de estimación, incertidumbre, soporte, regla y procedencia.

## Versionado

Se versionan separadamente el benchmark, el protocolo, el mapa de etiquetas, los adaptadores, las métricas y los esquemas. Los resultados guardan hashes de configuración y de entradas disponibles. Un cambio posterior a resultados crea una nueva versión del protocolo.

## Estado

Esta arquitectura describe contratos previstos. Aún no hay adaptadores de producción, cálculo de métricas ni generador de tarjetas implementados.
