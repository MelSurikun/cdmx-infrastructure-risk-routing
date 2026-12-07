# Arquitectura del sistema e infraestructura (t36)

Diagramas para las secciones 9, 10, 11, 12 y 16 de la P6 y ficha de las computadoras donde corrió el proyecto.
Salen de dos scripts:

```
python src/diagramas_arquitectura.py                    # 6 diagramas: PNG en docs/figuras/, .drawio en docs/diagramas/
python src/ficha_infraestructura.py --equipo <nombre>   # ficha en docs/infraestructura/
```

Las cifras de los diagramas no están escritas a mano. El script las lee de `modelado.parquet`, `mejor_modelo.json`,
`probabilidades_modelos.parquet`, `knox_parametros.json` y `equivalencia_spark.json`; si cambia algo del flujo, basta
con volver a correrlo. También revisa el acomodo: si un texto se sale de su caja o se encima con otro, termina con
código 1 y dice dónde. Los `.drawio` se abren en diagrams.net por si hay que mover algo a mano; al reporte va el PNG.

| Diagrama | Archivo | Sección de la P6 |
| --- | --- | --- |
| Arquitectura general (7 capas) | `figuras/arquitectura_1_general.png` | §10 |
| Despliegue (UML) | `figuras/arquitectura_2_despliegue.png` | §11 |
| Flujo ETL con ejemplos | `figuras/arquitectura_3_flujo_etl.png` | §12 |
| CRISP-DM aplicado | `figuras/arquitectura_4_crisp_dm.png` | §9 |
| Etapas de KDD | `figuras/arquitectura_5_kdd.png` | §9 y §16 |
| Arquitectura de machine learning | `figuras/arquitectura_6_ml.png` | §16 |

## Piezas con borde punteado

Un borde punteado quiere decir que esa tarea todavía no deja su archivo en el repositorio. El script lo revisa cada
vez que corre, así que cuando la tarea esté lista basta con correrlo otra vez para que el borde salga continuo.
Al volver a correrlo el 6 de diciembre de 2026 (Windows), ya con el libro de Tableau, ninguna pieza queda punteada.

| Pieza | Tarea | Responsable | Sale continua cuando existe |
| --- | --- | --- | --- |
| App demo | t24 | Melanie | `app/app.py` |
| Niveles de riesgo | t19 | Melanie (en lugar de Juan) | `data/processed/predicciones.parquet` |
| Clustering | t14 | Melanie | `notebooks/07_clustering.ipynb` o `data/processed/tipologias_celda.parquet` |
| Reglas de asociación | t15 | Melanie (en lugar de Juan) | un notebook o script de `src/` que use `apriori(` de mlxtend (`src/apriori_c2.py`) |
| Libro de Tableau | t9 | Melanie (libro: Santiago) | un `.twb` o `.twbx` en el repositorio (`docs/tableau/eda_fallas_cdmx.twbx`) |

Al final de su salida el script también lista SHAP (t20) y la curva de calibración (t18), que no tienen caja propia.

## 1. Arquitectura general (§10)

![Arquitectura general](figuras/arquitectura_1_general.png)

Son las siete capas que pide el enunciado, en el orden en que viajan los datos. Cada caja es un archivo, una tabla o
un script que existe en el repositorio, y la columna de la derecha dice con qué se comprueba esa capa.

1. **Fuentes.** CSV de reportes de agua de SACMEX (2022 a 2024, 313,756 filas) y de solicitudes *0311 (2023,
   569,362 filas), capas geográficas del portal y la red vial de OpenStreetMap.
2. **ETL.** Extracción, limpieza, transformación y carga; `src/actualizar_cubos.py` corre los 10 pasos en orden.
3. **Base de datos histórica.** PostgreSQL, base `cdmx_riesgo` con los esquemas `raw`, `stg`, `geo` y `dw`.
4. **Modelo multidimensional.** Estrella `dw.hechos_evento` (223,353 eventos) con 7 dimensiones.
5. **Lattice.** 16 cuboides (81 contando jerarquías), 4 materializados con el greedy HRU (costo −78%) y 8 cubos de
   negocio `dw.mv_c1` a `dw.mv_c8`.
6. **Machine learning.** Tabla celda × día, clasificación (LightGBM, PR-AUC 0.745 contra 0.698 de la línea base),
   niveles de riesgo y ruteo, con las tareas de regresión (t11), secuencias (t10), clustering (t14) y asociación
   (t15) alrededor.
7. **Dashboard.** App de Streamlit, libro de Tableau sobre los CSV de los cubos, notebooks y rutas en GeoJSON.

La flecha azul marca el único atajo: los modelos no leen de la base sino de `data/processed/` (parquet y GraphML que
dejan los scripts de Python). La base sigue siendo la fuente de la estrella, los cubos y el tablero.

## 2. Despliegue (§11)

![Despliegue](figuras/arquitectura_2_despliegue.png)

Todo el procesamiento corre en una sola computadora del equipo. En la nube solo están las fuentes (portal de datos
abiertos y Overpass API de OpenStreetMap), el repositorio en GitHub y los reportes en Google Drive. Las conexiones:

| De | A | Cómo |
| --- | --- | --- |
| Scripts de Python | PostgreSQL | TCP 5432 (5434 en la Mac) con psycopg 3 y SQLAlchemy (`src/bd.py`) |
| psql | PostgreSQL | `psql -f sql/0X_*.sql` y `\copy` para los CSV |
| Python | Spark | py4j (pyspark en modo local, sin clúster) |
| App | `src/ruteo.py` y `data/processed/` | importa el módulo y lee los parquet |
| Navegador | App | HTTP en el puerto 8501 |
| Computadora | Portal, OpenStreetMap, GitHub | HTTPS |

## 3. Infraestructura tecnológica (§11)

El proyecto corre en Windows (la computadora de Melanie, donde se armó), en macOS (la de Santiago) y en Linux
(Debian 13 en un contenedor de Docker sobre la Mac). La ficha de cada computadora la genera
`src/ficha_infraestructura.py`, que solo lee y no cambia nada (`docs/infraestructura/`); Juan puede agregar la suya
con `--equipo juan`.

### Hardware y sistema operativo

| | Windows (`ficha_melanie.md`) | macOS (`ficha_santiago.md`) | Linux (`ficha_linux_docker.md`) |
| --- | --- | --- | --- |
| Equipo | HP Pavilion x360 14-cd0xxx | MacBook Air | contenedor Docker en la misma Mac |
| CPU | Intel Core i3-8130U a 2.2 GHz | Apple M4 | la misma, vista como aarch64 |
| Núcleos | 2 físicos, 4 lógicos | 10 (4 de rendimiento y 6 de eficiencia) | 10 lógicos |
| Memoria | 11.8 GB | 16 GB | 7.8 GB (lo que Docker le da a su máquina virtual) |
| Almacenamiento | disco de 476 GB | SSD de 228 GB | disco de la máquina virtual de Docker |
| Sistema operativo | Windows 11 (10.0.26200) | macOS 27.2.1 (arm64) | Debian GNU/Linux 13, kernel 6.12 |

Para el proyecto alcanza con una computadora personal, incluso una laptop con un i3 de 2 núcleos. Lo más pesado es
`src/modelos.py`: la tabla de 654,858 filas por 49 columnas transformadas ocupa unos 250 MB en memoria y la corrida
completa tardó 27 minutos en la Mac y 22 en la laptop con Windows, con las mismas métricas (diferencias en el cuarto
decimal; ver `docs/evidencias/11_ejecucion_windows.txt`). La base pesa
0.41 GB (`raw` 142 MB, `stg` 223 MB, `dw` 36 MB y `geo` 8 MB) y en disco hay 176 MB de CSV crudos y 265 MB en
`data/processed/`.

### Software

| Pieza | Versión | Para qué |
| --- | --- | --- |
| PostgreSQL | 17.11 en Windows, 18.1 en la Mac | base `cdmx_riesgo`: `raw`, `stg`, `geo` y `dw` |
| Python | 3.12 en un entorno virtual (`.venv`) | ETL en Python, variables, modelos, Knox, ruteo, notebooks y app |
| Spark | 4.3 (pyspark en modo local) con Java 21 | equivalencia del pipeline de transformación con Spark ML (t35) |
| JupyterLab e ipykernel | 4.6 y 7.4 | notebooks 01 a 09 |
| Streamlit | 1.67 | app demo (t24) |
| Tableau Desktop | 2026.2 en la Mac; instalado en Windows | exploración de los cubos (CSV de `data/processed/olap/`) |
| pgAdmin 4 | el que trae el instalador de PostgreSQL | revisar tablas a mano (opcional) |

El enunciado menciona DBeaver y Metabase. No se usaron: las consultas del proyecto viven en `sql/` y se corren con
psql, que deja el mismo resultado en las tres computadoras, y el tablero es la app de Streamlit más el libro de
Tableau. Spark tampoco se usa en el flujo principal, porque los datos caben en memoria y pandas y scikit-learn bastan.
Se usó para comprobar que la misma transformación se puede escribir en Spark ML: con las mismas medianas, las dos
matrices difieren a lo más 2.7e-14 (`src/equivalencia_spark.py`, `data/processed/equivalencia_spark.json`). Si el
proyecto creciera a varios años o a toda la zona metropolitana, ese es el camino para escalar.

### Librerías

Las versiones están fijas en `requirements.txt` (26 paquetes). En Windows, en la Mac y en el contenedor de Linux
están instaladas exactamente esas: la ficha lo revisa paquete por paquete (26 de 26 en las tres).

| Librería | Versión | Uso principal |
| --- | --- | --- |
| pandas | 3.1.1 | tablas en memoria, ventanas por celda y día, lectura de parquet |
| NumPy | 2.5.4 | cálculos vectorizados (Knox, variables, bootstrap) |
| scikit-learn | 1.9.1 | ColumnTransformer, árbol, Random Forest, logística, validación temporal y métricas |
| LightGBM | 4.7.0 | el mejor modelo de clasificación |
| Spark MLlib (pyspark.ml) | 4.3.0 | StringIndexer, OneHotEncoder, Imputer, SQLTransformer, StandardScaler y VectorAssembler (t35) |
| Matplotlib | 3.11.2 | figuras de los notebooks y estos diagramas |
| geopandas, shapely, pyproj, h3 | 1.2, 2.2, 3.8, 4.5 | capas geográficas, malla H3 y cruces espaciales |
| networkx y osmnx | 3.7 y 2.1.1 | red vial y ruteo |
| scipy y statsmodels | 1.18 y 0.15 | binomial negativa (t11), Benjamini-Hochberg (t10) |
| psycopg y SQLAlchemy | 3.3.8 y 2.1.8 | conexión de Python a PostgreSQL |

### Prueba en Linux

El 4 de diciembre se corrió el proyecto en un contenedor `python:3.12-slim` (Debian 13, aarch64) con el repositorio
montado en solo lectura. Los scripts están en `docs/infraestructura/linux/` y la salida completa en
`docs/evidencias/11_prueba_linux.txt`.

| Paso | Resultado |
| --- | --- |
| `pip install -r requirements.txt` | 40 s, sin errores |
| `src/verificar_entorno.py` | 24 de 24 librerías; LightGBM pide antes `apt-get install libgomp1` |
| `src/ficha_infraestructura.py` | se conecta a la base de la Mac (PostgreSQL 18.1) y lee sus conteos |
| Modelos ajustados en la Mac, cargados en Linux | mismas probabilidades en las 271,350 filas de prueba: diferencia máxima 0 (árbol), 4.4e-16 (Random Forest) y 2.2e-16 (LightGBM) |
| `src/verificar_ruteo.py` | 37 de 37 comprobaciones: networkx, GeoJSON, bloqueos y alerta de Waze (23 s) |
| `src/verificar_knox.py` | todas las comprobaciones OK (3 s) |

En Debian o Ubuntu hay que instalar `libgomp1` (OpenMP) antes que LightGBM; en Windows y macOS no hace falta.

### Tiempos medidos

En la Mac (Apple M4, 16 GB), con los registros de cada corrida:

| Paso | Tiempo |
| --- | --- |
| `src/actualizar_cubos.py` (cadena completa, sin volver a bajar el grafo) | 108 s |
| `src/knox.py` (999 permutaciones) | 101 s |
| `src/modelos.py` (validación temporal de 3 modelos, ajuste, prueba y validación mensual) | 1,639 s (27 min) |
| `src/evaluar_ruteo.py` (400 pares en 40 días) | 525 s |
| `src/equivalencia_spark.py` | 34 s |
| `src/verificar_ruteo.py` y `src/verificar_knox.py` | 18 s y 3 s |

## 4. Flujo ETL (§12)

![Flujo ETL](figuras/arquitectura_3_flujo_etl.png)

Cuatro etapas en orden y una validación al cierre de cada una. Los ejemplos del diagrama son registros reales:

- **Extracción.** `\copy raw.reportes_agua FROM 'ReportesAgua20222024.csv' WITH (FORMAT csv, HEADER true, NULL 'NA')`
  deja `COPY 313756`. Se valida con `sql/03_verificacion.sql` (conteos, fechas, nulos y 153 puntos fuera del
  rectángulo de la CDMX).
- **Limpieza.** Nada se borra, se marca. La fila `id_stg` 928 es idéntica a la 927 (`R-20230103-0102`, Fuga) y queda
  con `fila_repetida = true`: hay 39 en 2023 y 12,729 contando 2022 y 2024. El reporte `id_stg` 41368 del 13 de
  abril queda con `hueco_abril = true`: del 12 al 30 de abril hay 13 reportes, contra 6,174 en las mismas fechas de
  marzo. Se valida con `sql/05_conteos_p1.sql`: las 18 cifras de la P1 dicen «coincide».
- **Transformación.** El reporte SACMEX 65623 (Hundimiento, 2023-07-10 13:43:40, en 19.3601, −99.1308) pasa a la
  familia `socavon` con nivel de ubicación 1, alcaldía Iztapalapa y celda H3 `8849958587fffff`. Se valida con el
  98.16% de eventos con celda y con `validar_fuga.py` (en 8 cortes ninguna variable usa fechas futuras).
- **Carga.** Ese evento entra a `dw.hechos_evento` con `id_tiempo` 20230710, `id_hora` 13, `id_celda` 634 e
  `id_familia` 8. Se valida con stg = dw = v_hechos (223,353 filas) y con que cada cuboide sume los mismos eventos.

## 5. CRISP-DM aplicado (§9)

![CRISP-DM](figuras/arquitectura_4_crisp_dm.png)

Las seis fases con lo que se hizo en cada una y el sprint en que se trabajó. Las flechas punteadas son las vueltas
que hubo de verdad:

- De datos a negocio: los datos se publican con meses de rezago, así que el ruteo se planteó por escenario (seco,
  lluvia, encharcamiento) y no en tiempo real.
- De modelado a preparación: en t17 se agregaron tres variables (`tasa_hist_celda`, `tasa_hist_vecinas` y
  `dias_con_falla_30d`), con su propia prueba de fuga.
- De evaluación a negocio: el CE5 de la P1 llevó a fijar los niveles por temporada. Con los niveles provisionales
  se cumplía solo desde λ = 2; con los niveles por temporada de t19 se cumple con λ = 1, fijada de antemano, con 0.6%
  de desvío mediano (λ = 2 evita más con 2.1%).

## 6. Etapas de KDD

![KDD](figuras/arquitectura_5_kdd.png)

Limpieza, integración, selección, transformación, minería, evaluación y representación, con los archivos de cada
etapa y lo que queda al salir: de 883,118 filas crudas a 223,353 eventos, a la estrella con sus cubos, a 654,858
celdas-día con 40 variables, y de ahí a las seis tareas de minería y su evaluación.

## 7. Arquitectura de machine learning (§16)

![Machine learning](figuras/arquitectura_6_ml.png)

- **Dataset.** `modelado.parquet`: 1,809 celdas × 362 días = 654,858 filas y 40 variables (encharcamientos recientes,
  historial por familia, contexto físico y social, `factor_subregistro`). El objetivo es 1 si la celda tiene una
  falla entre t+1 y t+3 (23.7% de positivos).
- **Variables.** Al modelo entran 42: las 40 menos `mes` (agosto a diciembre no existen en el ajuste y la estacionalidad
  ya entra con `temporada_lluvias`) y las 3 nuevas de t17.
- **Partición.** Entrenamiento de enero a julio (383,508 filas) y prueba de agosto a diciembre (271,350). El hueco de
  abril queda fuera del ajuste y hay 3 días de embargo antes de la prueba. Los hiperparámetros se eligen con
  `TimeSeriesSplit` por días (4 pliegues y hueco de 3 días); nunca hay partición aleatoria.
- **Transformaciones.** Un `ColumnTransformer`: `OneHotEncoder` para `dia_semana` y `temporada_lluvias` (9 columnas),
  mediana, log1p y estandarización para los 31 conteos, y mediana y estandarización para las otras 9 variables:
  49 columnas. En Spark ML el mismo paso es `StringIndexer` + `OneHotEncoder`, `Imputer`, `SQLTransformer` con LOG1P,
  `StandardScaler` y `VectorAssembler`.
- **Modelos.** PR-AUC de prueba: línea base 0.698, logística 0.695, árbol con entropía 0.723, Random Forest 0.740 y
  LightGBM 0.745.
- **Salidas.** `probabilidades_modelos.parquet` alimenta los niveles de riesgo (t18 y t19) y el ruteo (t21 y t22,
  λ = 1 por omisión); los modelos ajustados quedan en `data/processed/modelos/*.joblib` para SHAP (t20) y la app.
