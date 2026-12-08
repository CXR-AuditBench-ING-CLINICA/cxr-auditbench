# Decisiones propuestas para firma del protocolo

_Preparado a partir de la revisión del usuario — 16 de noviembre de 2026. Ninguna opción de esta tabla se considera firmada por aparecer aquí._

---

## 🖊️ Decisiones que requieren tu firma

La revisión autoriza continuar las fases de preparación 1–4. La fase de ejecución necesita una aprobación posterior del protocolo congelado, identificada por commit o SHA-256. Las opciones siguientes son las recomendaciones que deben quedar firmadas antes de fijar el protocolo.

| Decisión | Propuesta para firma | Estado |
|---|---|---|
| CheXzero primario | Usar el ensemble publicado de diez checkpoints. Mantener el checkpoint individual ya ejecutado solo como evidencia de ingeniería. Registrar los diez archivos y sus hashes antes de correr. | Pendiente de firma y de identificar los diez archivos exactos. |
| XRV | `mimic_ch` como modelo primario; `mimic_nb` como sensibilidad. | Pendiente de firma. |
| Resultado primario | Δ = macro-AUROC del ensemble CheXzero menos macro-AUROC de `mimic_ch`, en los mismos estudios. Reportar estimación e IC pareado por bootstrap de pacientes al 95%. | Propuesto; pendiente de firma. |
| Equivalencia | Si se pretende usar “comparable”, fijar un margen δ con justificación científica/externa antes de ver predicciones. Sin margen defendible, informar Δ e IC y no declarar equivalencia. | δ pendiente de firma. |
| Etiquetas | Cuatro primarias candidatas: atelectasia, cardiomegalia, consolidación y derrame pleural; edema como sensibilidad. Aprobación del vínculo `Effusion`–derrame pleural y de términos PadChest pendiente. | Pendiente de firma y revisión de ontología. |
| Jerarquía | Un estudio será positivo si el término aparece directamente o por cualquiera de sus descendientes; reportar conteos/prevalencia con y sin descendientes. | Pendiente de firma clínica. |
| Vistas | Incluir PA, AP erecta y AP en decúbito; excluir pediátricas, laterales y costales; una imagen por estudio por regla determinista. PA sola queda como sensibilidad. | Pendiente de firma; la regla de desempate también debe fijarse. |
| Cohorte de replicación | Replicar cifras publicadas de CheXzero en el test oficial de CheXpert usando su ensemble y etiquetas; requiere obtener/verificar las imágenes del test. | Pendiente de acceso y firma del protocolo. |
| Puertas de replicación | Nivel 1 obligatorio para ambos: paridad del adaptador contra código oficial sobre los mismos tensores y checkpoint, con tolerancia numérica fijada. Nivel 2: replicar cifra publicada solo cuando corresponda al artefacto exacto; actualmente aplica a CheXzero/CheXpert test, no hay cifra alineada para el checkpoint XRV propuesto. | Incorporar al protocolo; tolerancia y artefactos pendientes. |
| Alcance del MVP | Pausar MedCLIP, CXR-CLIP, PBS y dimensiones que no se estimen con la cohorte/protocolo primarios. Encabezar el informe con Δ e IC; dejar tarjetas PASS/WARN/FAIL como material secundario y conservar `INSUFFICIENT_EVIDENCE` cuando falten umbrales. | Propuesto para el alcance activo. |
| Cómputo | Tratar HPC como opcional. Procesar en una GPU local solo si el acceso está autorizado por los términos y la política institucional; recurrir al clúster si almacenamiento, acceso o rendimiento lo requieren. | Propuesto; máquina autorizada y rendimiento pendientes. |

## 📊 Metadata y precisión

Después de recibir acceso a la metadata de PadChest y antes de abrir imágenes, se calcularán conteos por la selección manual propuesta, las cuatro etiquetas, la regla de vista, los estudios y los clústeres de paciente. Esto permite planificar el ancho esperado del IC bajo escenarios de prevalencia y tamaño de clúster explícitos.

Los conteos **no determinan por sí solos δ**. δ es un margen de equivalencia que necesita una justificación científica o decisión del equipo y firma previa. La prevalencia y los tamaños de clúster sirven para evaluar precisión y viabilidad; una vez disponibles, la planificación añadirá escenarios de score/correlación plausibles sin mirar predicciones del conjunto de evaluación.

## 🔐 Aprobación por fases

- **Autorizado ahora:** preparación de protocolo, revisión de fuentes/términos, preparación de solicitud de acceso, implementación y validación de software, perfil de cómputo opcional y commits coherentes.
- **No autorizado todavía:** inferencia del benchmark, replicación sobre imágenes de evaluación, ejecución del bootstrap sobre scores reales o lanzamiento de trabajos del scheduler.
- **Gate de ejecución:** una vez terminada la preparación, se congelará el protocolo en un commit/hash y se presentará para una segunda aprobación explícita. La aprobación de esa fase no reemplaza el acceso autorizado a PadChest, CheXpert test, checkpoints y cómputo.
