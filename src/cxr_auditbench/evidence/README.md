# Evidencia

Esta capa implementará la validación y almacenamiento de manifiestos, predicciones normalizadas y objetos de evidencia. Los contratos iniciales están en **schemas/**.

Las ejecuciones nuevas usan el contrato engineering-run-0.4.0 definido por inference.py, con política de recuperación explícita, inventario de imagen original y memoria máxima de proceso/GPU cuando el runtime la informa. El analizador conserva compatibilidad con manifiestos 0.1.0–0.3.0. Sus snapshots, artefactos y hashes se describen en docs/ENGINEERING_RUN.md. Los esquemas generales de schemas/ siguen siendo borradores y no se presentan como validadores ya aplicados a ese contrato de ingeniería.

Cada resultado debe enlazar con la configuración, versiones, hashes disponibles, métrica, intervalo de incertidumbre, soporte muestral, interpretación y artefactos. Las rutas de almacenamiento serán configurables y los datos locales no se incorporarán a Git.
