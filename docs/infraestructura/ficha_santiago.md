# Ficha de infraestructura · santiago

Generada con `python src/ficha_infraestructura.py --equipo santiago` el 2026-12-04 20:12. Solo lee: no cambia nada del proyecto.

## Hardware y sistema operativo

| Componente | Valor |
| --- | --- |
| Equipo | MacBook Air |
| CPU | Apple M4 |
| Núcleos | 10 físicos (4 de rendimiento y 6 de eficiencia), 10 lógicos |
| Memoria | 16.0 GB |
| Almacenamiento | 228.3 GB en el disco del repositorio (20.6 GB libres) |
| Sistema operativo | macOS 27.2.1 (arm64) |

## Software

| Pieza | Versión o estado | Para qué se usa |
| --- | --- | --- |
| Python | 3.12.13 en entorno virtual | ETL en Python, variables, modelos, Knox, ruteo y notebooks |
| PostgreSQL (servidor) | 18.1 | base cdmx_riesgo, puerto 5434 |
| psql (cliente) | 18.1 | corre sql/01 a sql/09 |
| Java | 21.0.13.1 | solo para Spark |
| Spark (pyspark, modo local) | 4.3.0 | equivalencia del pipeline con Spark ML (t35) |
| JupyterLab · ipykernel | 4.6.7 · 7.4.0 | notebooks 01 a 08 |
| Streamlit | 1.67.0 | app demo (t24) |
| Git | 2.54.0 | control de versiones (GitHub) |
| pgAdmin 4 | instalado (pgAdmin 4) | revisar tablas y planes de consulta a mano (opcional) |
| DBeaver | no instalado | cliente SQL (opcional; las consultas del proyecto corren con psql) |
| Metabase | no instalado | no se usa: el tablero del proyecto es la app de Streamlit |
| Tableau Desktop | instalado (Tableau Desktop (Apple silicon) 2026.2) | exploración de los cubos (CSV de data/processed/olap/) |

## Base cdmx_riesgo

Tamaño total: 0.41 GB.

| Esquema | Tablas | Vistas | Vistas materializadas | Tamaño |
| --- | --- | --- | --- | --- |
| dw | 8 | 1 | 8 | 36 MB |
| geo | 5 | 0 | 0 | 8 MB |
| raw | 2 | 0 | 0 | 142 MB |
| stg | 4 | 2 | 0 | 223 MB |

| Tabla | Filas |
| --- | --- |
| raw.reportes_agua | 313,756 |
| raw.solicitudes_0311 | 569,362 |
| stg.hechos_evento | 223,353 |
| geo.celdas_h3 | 1,809 |
| dw.hechos_evento | 223,353 |

## Datos en disco

| Carpeta | Tamaño | Archivos |
| --- | --- | --- |
| data/raw | 176 MB | 16 |
| data/processed | 265 MB | 42 |

## Librerías de requirements.txt

26 de 26 con la versión exacta de requirements.txt.

| Librería | Versión |
| --- | --- |
| pandas | 3.1.1 |
| numpy | 2.5.4 |
| pyarrow | 26.0.1 |
| requests | 2.34.2 |
| geopandas | 1.2.0 |
| shapely | 2.2.0 |
| pyproj | 3.8.0 |
| pyogrio | 0.13.0 |
| h3 | 4.5.0 |
| scipy | 1.18.1 |
| statsmodels | 0.15.0 |
| scikit-learn | 1.9.1 |
| lightgbm | 4.7.0 |
| imbalanced-learn | 0.14.2 |
| shap | 0.54.1 |
| mlxtend | 0.25.0 |
| networkx | 3.7 |
| osmnx | 2.1.1 |
| folium | 0.20.0 |
| matplotlib | 3.11.2 |
| streamlit | 1.67.0 |
| streamlit-folium | 0.27.4 |
| psycopg | 3.3.8 |
| SQLAlchemy | 2.1.8 |
| jupyter | 1.1.1 |
| ipykernel | 7.4.0 |
