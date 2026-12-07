# Evidencias de ejecución por sección de la Práctica 6 (t37)

La P6 pide que el reporte y el video traigan evidencia verificable de que el proyecto se implementó y se ejecutó:
capturas, código, salidas de programas, consultas SQL y dashboards. Esta tabla dice dónde está la evidencia de cada
sección. Los archivos de esta carpeta empiezan con el número de la sección. Las figuras están en `docs/figuras/` y
`modelos/img/`, y los notebooks, en `notebooks/`, ejecutados y con sus salidas.

Actualizado el 6 de diciembre de 2026.

| Sección de la P6 | Evidencia en esta carpeta | Figuras y notebooks |
| --- | --- | --- |
| 1 a 5 · Definición del proyecto | (texto del reporte) | `docs/objetivo_v2.md`, tablero `docs/plan_proyecto.md`, `modelos/img/modelos_propuestos.png` |
| 6 · Fuentes de datos | `06_fuentes_sha256.txt` (las 10 huellas coinciden con `docs/fuentes_datos.md`) | `docs/fuentes_datos.md` |
| 7 · Exploración inicial | `07_correlaciones.txt` | `notebooks/01_eda.ipynb`, `eda_1` a `eda_6`, `correlaciones_1_y.png`, `correlaciones_2_matriz.png` |
| 8 · Problemas detectados | `12_ejemplos_etl.txt` (filas repetidas, hueco de abril) | `sql/07_calidad.sql`, `notebooks/01_eda.ipynb` |
| 9 · CRISP-DM | `10_diagramas_arquitectura.txt` | `arquitectura_4_crisp_dm.png`, `arquitectura_5_kdd.png` |
| 10 · Arquitectura general | `10_diagramas_arquitectura.txt`, `10_app_prueba.txt`, `10_app_*.png` (capturas de la app Tomber) | `arquitectura_1_general.png` |
| 11 · Infraestructura | `11_ejecucion_windows.txt`, `11_prueba_linux.txt`, `12_dbeaver_esquemas.png` (PostgreSQL en DBeaver) | `docs/infraestructura/ficha_*.md`, `arquitectura_2_despliegue.png` |
| 12 · Flujo ETL | `12_ejemplos_etl.sql` y `12_ejemplos_etl.txt` (consultas reales en PostgreSQL), `12_dbeaver_esquemas.png` | `arquitectura_3_flujo_etl.png`, `modelos/img/flujo_datos.png` |
| 13 · Modelo multidimensional | (consultas en `12_ejemplos_etl.txt`, pasos 4 y 5), `12_dbeaver_hechos.png` | `modelos/img/modelo_estrella.png`, `sql/08_modelo_estrella.sql` |
| 14 · Lattice de cubos | (salidas en el notebook) | `modelos/img/lattice.png`, `cubos_hru.png`, `notebooks/03_cubos_olap.ipynb` |
| 15 · Diseño de cubos | (salidas en el notebook) | `cubo_c1_alcaldias.png`, `cubo_c3_desfase.png`, `cubo_c4_canal.png`, `cubo_c8_atencion.png`, `docs/analisis_cubos.md` |
| 16 · Arquitectura de ML | `16_modelos.txt`, `16_equivalencia_spark.txt`, `16_niveles_y_calibracion.txt` | `arquitectura_6_ml.png`, `modelos_1` a `modelos_5`, `niveles_*`, `calibracion_*`, `notebooks/06_modelos.ipynb` |
| 17 · Clustering | `17_clustering.txt` | `clustering_1` a `clustering_4`, `notebooks/07_clustering.ipynb` |
| 18 · Hallazgos exploratorios | `18_apriori_y_excepciones.txt` | `knox_1` a `knox_5`, `sesgo_irr.png`, `sesgo_mapas.png`, `apriori_1_reglas.png`, `excepciones_1_residuos.png`, notebooks `04_*` |
| 19 · Tendencias | `19_tableau.txt` (comprobación del libro: TODO OK), `19_tableau_1_tendencias.png`, `19_tableau_2_mapa.png`, `19_tableau_3_cubos.png` | `docs/tableau/eda_fallas_cdmx.twbx` (`src/tableau_libro.py`), `eda_*`, `mapa_fallas_celda.html`, `mapa_malla_h3.html` |
| 20 · Interpretación de hallazgos | `20_shap_y_evaluacion_final.txt` (con los criterios CE1 a CE7 del acta), `20_evaluacion_ruteo.txt` | `shap_*`, `evaluacion_*`, `ruteo_*`, notebooks `08_ruteo` y `09_interpretacion_y_evaluacion` |
| 21 · Interpretación del clustering | `17_clustering.txt` | `clustering_2_perfiles.png`, `clustering_3_mapa.png` |
| 22 y 23 · Conclusiones y aplicaciones | (texto del reporte) | `ESTADO_DEL_PROYECTO.md` (hallazgos y cifras clave) |
| Entregable 3 · Datos + código | `26_zip_entregable3.txt` (la verificación de huellas termina en TODO OK) | `src/empaquetar_entrega.py` |

## Capturas de pantalla (tomadas a mano el 6 de diciembre de 2026)

- **§10 App Tomber** (`streamlit run app/app.py`, http://localhost:8501):
  - `10_app_1_inicio.png`: Inicio en modo día, con el skyline y las cuatro cifras.
  - `10_app_2_recorrido.png`: El recorrido, Polanco → San Ángel el 21 de agosto de 2023 con lluvia, en coche, con la
    vista de manejo, el estado del viaje y el mini mapa.
  - `10_app_3_trafico.png`: el mismo viaje más abajo, con el perfil de riesgo y la distribución del tráfico (coche,
    moto y camión).
  - `10_app_4_evento.png`: un encharcamiento marcado en el mini mapa y la ruta recalculada.
  - `10_app_5_calendario.png`: Calendario 2023 con el 21 de agosto elegido (ficha del día y mapa de niveles).
  - `10_app_6_analisis.png`: un capítulo de El análisis.
  - `10_app_7_noche.png`: la app en modo noche.
- **§11, §12 y §13 base de datos** (DBeaver, base `cdmx_riesgo`):
  - `12_dbeaver_esquemas.png`: los esquemas `raw`, `stg`, `geo` y `dw` y la validación de la carga (paso 5 de
    `12_ejemplos_etl.sql`: 223,353 eventos en staging, hechos y la vista desnormalizada).
  - `12_dbeaver_hechos.png`: un evento de `dw.hechos_evento` con sus llaves sustitutas unido a `dim_familia` y
    `dim_celda` (paso 4 de `12_ejemplos_etl.sql`).
- **§19 Tableau:** `19_tableau_1_tendencias.png`, `19_tableau_2_mapa.png` y `19_tableau_3_cubos.png` (ver
  `19_tableau.txt`).
