# Guía de implementación por fases

Esta guía convierte la especificación de CXR-AuditBench en trabajo ejecutable. Cada fase produce un artefacto que debe estar listo antes de depender de él en la siguiente. La secuencia prioriza la validez científica antes de ampliar el número de modelos.

## Fase 0 — Preparar el repositorio y congelar el protocolo inicial

### Qué hacemos

- Acordamos el contrato de la tarea: clasificación multilabel de radiografías de tórax.
- Definimos qué entradas acepta un modelo, qué significan sus salidas y qué política se usará para etiquetas inciertas.
- Fijamos una versión inicial del protocolo, los nombres de dimensiones y el formato de los artefactos.
- Acordamos límites para datos, credenciales y pesos: se conservan fuera de Git.
- Registramos decisiones y cambios de protocolo en **docs/**.

### Cómo lo hacemos

Se trabaja primero con documentación y configuración, sin ejecutar modelos. **configs/benchmark-mvp.yaml** es una propuesta inicial. Antes de producir resultados confirmatorios, el equipo revisa y congela su versión; todo cambio posterior al análisis crea una versión nueva.

### Por qué

Si se cambian cohortes, etiquetas o umbrales después de conocer los resultados, el benchmark puede adaptarse inadvertidamente a los modelos comparados. Congelar las reglas reduce ese riesgo y permite interpretar resultados reproducibles.

### Entregable y salida de fase

Contrato de tarea y protocolo versionado, con objetivos primarios, criterios de elegibilidad, análisis exploratorios separados y límites explícitos de las conclusiones.

## Fase I — Registro de modelos, datasets y linaje

### Qué hacemos

- Completamos **registry/models.yaml** para cada checkpoint exacto: DOI, repositorio, versión, hash, código, licencia, preprocesamiento y fuentes de entrenamiento/desarrollo.
- Completamos **registry/datasets.yaml**: versión, acceso, institución y periodo cuando existan, particiones por paciente, etiquetas, referencia y limitaciones conocidas.
- Revisamos la ontología nativa de cada dataset y completamos **registry/labels.yaml** solo con equivalencias justificadas.
- Sustituimos UNKNOWN en **registry/lineage.csv** únicamente cuando exista evidencia documental suficiente.
- Marcamos cada par modelo-dataset como elegible o no elegible para la pregunta concreta.

### Cómo lo hacemos

La unidad de linaje es el checkpoint, no solo el nombre del modelo. **registry/lineage.csv** separa el estado de linaje del alcance de la evidencia: `checkpoint_specific` solo se usa cuando la evidencia identifica ese checkpoint; `publication_family` identifica evidencia que habla del modelo o publicación sin probar el binario exacto; `unknown` mantiene explícita la falta de evidencia. La elegibilidad externa exige `checkpoint_specific`. Se comparan las fuentes de entrenamiento, preentrenamiento, validación, selección y pruebas reportadas con la versión exacta del dataset candidato. Se conserva la fuente de cada dato y se registra cualquier incertidumbre.

### Por qué

Un conjunto usado para entrenar, ajustar o seleccionar un checkpoint no puede presentarse como validación externa independiente de ese checkpoint. La semejanza de los nombres de etiquetas tampoco garantiza que midan el mismo concepto clínico.

### Entregable y salida de fase

Registros con fuentes verificables, un mapa canónico revisado y una matriz que permite explicar por qué cada comparación entra o queda excluida. Ningún par UNKNOWN respalda una afirmación de validación externa.

## Fase II — Adaptadores y motor de evaluación

### Qué hacemos

1. Implementamos el adaptador de dataset para obtener cohortes elegibles y metadatos permitidos.
2. Implementamos el adaptador de modelo para convertir entradas compatibles en salidas normalizadas.
3. Guardamos una tabla de predicciones reutilizable, separada del cálculo de métricas.
4. Registramos manifiestos con versiones, hashes, configuración, semillas, entorno y artefactos.
5. Añadimos cada suite de evaluación como un módulo versionado, empezando por:
   - generalización entre dominios elegibles;
   - calibración;
   - abstención y curvas riesgo-cobertura;
   - subgrupos prespecificados;
   - robustez a cambios de adquisición;
   - atajos y contrafactuales validados.
6. Calculamos incertidumbre y soporte muestral cuando correspondan; los criterios de interpretación se fijan antes de la ejecución.

### Cómo lo hacemos

Cada adaptador implementa un contrato común. La inferencia produce predicciones una vez; las métricas y los análisis por subgrupo se recalculan desde ese resultado cacheado. Cada suite declara cohorte elegible, comparación o transformación, métrica, incertidumbre, validación de la intervención y límites de interpretación.

El runner de inferencia solo admite hosts Linux. Crea un manifiesto `running` antes de producir predicciones y publica el manifiesto `complete` al final; un directorio interrumpido no se reanuda y no es válido para el analizador, que exige una ejecución completa. La recuperación actual consiste en conservar el directorio para auditoría y lanzar una nueva ejecución en un destino nuevo; la recuperación automática sigue pendiente.

Primero se completa un recorrido vertical pequeño: un checkpoint, un dataset elegible y una suite. Después se amplían modelos, datasets y suites de forma incremental. No se asume que todas las combinaciones sean ejecutables ni válidas.

### Por qué

Separar inferencia de análisis ahorra cómputo y evita que cada métrica vuelva a producir predicciones. Los contratos comunes hacen posible comparar implementaciones sin ocultar diferencias de preprocesamiento o semántica.

### Entregable y salida de fase

Un flujo reproducible que parte de una configuración y produce predicciones, métricas, intervalos de incertidumbre, registros de ejecución y artefactos enlazados.

## Fase III — Benchmark congelado y tarjetas de auditoría

### Qué hacemos

- Congelamos el conjunto de modelos, cohortes, mapa de etiquetas, suites, implementaciones, parámetros y reglas de interpretación para la versión principal.
- Ejecutamos solo comparaciones elegibles y compatibles con la tarea.
- Generamos una tarjeta por modelo con evidencia por dimensión.
- Exportamos los mismos resultados en formatos legibles por máquinas, junto con los artefactos de soporte.
- Revisamos una muestra de ejecuciones para confirmar que el manifiesto permite reconstruirlas.

### Cómo lo hacemos

El generador de informes consume objetos de evidencia validados. Cada estado —PASS, WARN, FAIL, INSUFFICIENT EVIDENCE o NOT APPLICABLE— muestra la estimación, intervalo, tamaño de muestra, criterio aplicado y enlace al artefacto correspondiente. Si un umbral no se definió antes del análisis, no se inventa después para convertir el resultado en PASS o FAIL.

### Por qué

Una media única puede ocultar una falla grave en un hospital, una población o una condición de adquisición. La tarjeta conserva el perfil de fallas y distingue el comportamiento observado de la calidad de la evidencia disponible.

### Entregable y salida de fase

Un benchmark versionado, tarjetas de auditoría comparables y paquetes de evidencia que permitan revisar cada conclusión. No se produce una puntuación agregada de seguridad.

## Fase IV — Ampliación y liberación

### Qué hacemos

- Añadimos otros checkpoints solo tras completar su registro y linaje.
- Añadimos OOD, localización, segmentación, explicabilidad y seguridad cuando haya cohortes, salidas y referencias adecuadas.
- Publicamos documentación, código y ejemplos sintéticos compatibles con las licencias aplicables.
- Versionamos protocolo, esquemas y resultados para distinguir cambios metodológicos.

### Cómo lo hacemos

Las extensiones implementan las mismas interfaces de configuración, evidencia y reporte. Se documentan las dependencias de acceso y el alcance de cada resultado. Antes de hacer público cualquier artefacto se verifica que no contenga imágenes, identificadores, credenciales ni materiales restringidos.

### Por qué

La arquitectura debe permitir crecer sin convertir el primer MVP en una colección inmanejable de experimentos. Las extensiones solo tienen valor cuando la pregunta, los datos y las salidas son compatibles.

### Entregable y salida de fase

Una versión pública reproducible del código y de los resultados que puedan compartirse, con sus limitaciones y procedencia documentadas.

## Orden sugerido de ejecución

1. Revisar y aprobar el protocolo inicial.
2. Verificar DOI, acceso, licencia, versión y linaje del primer checkpoint y primer dataset.
3. Completar un recorrido vertical pequeño y reproducible.
4. Validar el contrato de predicciones y evidencia.
5. Implementar las suites del MVP una por una.
6. Ampliar a los candidatos restantes y congelar el benchmark principal.
7. Generar tarjetas y preparar una liberación revisada.

Las semanas de calendario dependen de los permisos de acceso a datos, disponibilidad de checkpoints y capacidad de cómputo; por eso el plan usa hitos verificables y no fechas asumidas.

## Estado de implementación al 10 de noviembre de 2026

El repositorio ya contiene registros de candidatos, contratos para CheXzero, MedCLIP ResNet50 y CXR-CLIP ResNet50, salida de predicciones trazable, seis dimensiones analíticas, preparación de intervenciones emparejadas, tarjetas de evidencia y perfiles de HPC. La infraestructura se ha ejercitado con pruebas sintéticas y stubs. No se ha demostrado todavía que los checkpoints oficiales de MedCLIP/CXR-CLIP carguen en el servidor ni que las GPU produzcan paridad numérica; esos ensayos pertenecen a la ejecución futura del usuario.

La entrada CheXpert nativa conserva sus estados de etiqueta. También existe un contrato de cohortes preparadas en JSONL con referencias binarias revisadas, huellas e identidades seudónimas. El contrato acepta JPEG y, si se declara explícitamente, PNG gris de 16 bits. El adaptador XRV incluye preprocesamiento sintético para ese formato, pero aún falta generar un manifiesto PadChest con metadata autorizada y conectar el adaptador al runner. La conversión, selección de píxeles y referencias deben quedar bajo protocolo aprobado.

Las seis dimensiones implementadas en código son generalización externa, calibración, predicción selectiva, subgrupos, atajos/contrafactuales y robustez a adquisición. Se acompañan de intervalos por bootstrap agrupado, soporte y repetibilidad. No falta agregar un séptimo indicador por el momento: hay que decidir antes qué pregunta científica debe contestar, qué entrada requiere y qué criterio de interpretación se fijará.

### Qué información cierra la preparación remota

- Sistema de colas disponible (o confirmación de ejecución interactiva), tipo/número de GPU y memoria, versiones de driver/CUDA/PyTorch compatibles y límites de CPU/memoria/tiempo. Estos datos completan un perfil sin adivinar recursos.
- Rutas del repositorio, intérprete, entorno instalado, protocolo congelado, datos autorizados, checkpoint, fuentes/assets offline y directorio de salida. No incorporar credenciales al repositorio.
- Por cada fuente de datos: variante y licencia, partición agrupada por paciente, lista de etiquetas nativas, manejo de etiquetas indeterminadas y huella del mapa hacia las cinco etiquetas del modelo. MIMIC/PadChest requieren adaptadores nativos antes de afirmar cobertura de ingesta.
- Para el análisis confirmatorio: cohortes y linaje elegibles, análisis de subgrupos, intervenciones y pares válidos, umbrales de decisión y mínimos de soporte, todos prespecificados en una versión de protocolo.
- Para los modelos adicionales: archivos exactos, hashes, configuración efectiva dentro del checkpoint, licencia resuelta y exportación de tensores compatible con carga restringida. Los ejemplos permanecen `draft` mientras falte cualquiera de esos elementos.

Sin esta información el software puede prepararse y sus interfaces probarse, pero no puede declarar una comparación clínica o externa como lista. Consulta [el alcance de la entrega](DELIVERY_SCOPE.md) y [la preparación de HPC](HPC.md) para separar las tareas ya comprobadas de estos bloqueos científicos y operativos.
