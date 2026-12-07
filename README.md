# Caracterización de fallas de infraestructura y ruteo adaptativo ante eventos críticos en la CDMX

Proyecto semestral de Minería de Datos · Licenciatura en Ciencia de Datos · ESCOM-IPN · Grupo 5AV1 · Equipo 3

**Equipo:** Juan De Dios Morales Martínez · Melanie Hernández López · Santiago Alexey Corona Cubeiro
**Profesor:** Roberto Eswart Zagal Flores
**Metodología:** CRISP-DM, organizada en sprints semanales

**Estado actual, cifras clave y qué sigue:** [ESTADO_DEL_PROYECTO.md](ESTADO_DEL_PROYECTO.md). Tablero de tareas:
[docs/plan_proyecto.md](docs/plan_proyecto.md).

## Objetivo

Construir un modelo de minería de datos que clasifique el riesgo de falla de infraestructura en cada
zona de la Ciudad de México en cuatro niveles (bajo, medio, alto y crítico) y usar esos niveles como
pesos en un ruteo adaptativo que cambia según el escenario (día seco, día de lluvia, encharcamientos
recientes). Se integran los reportes de SACMEX y las solicitudes del *0311 de 2023.

## Requisitos

- Python 3.11 o superior (el entorno se probó con Python 3.12)
- Git
- PostgreSQL 17 (PostGIS es opcional: los cruces espaciales se hacen en Python)
- Opcional, solo para `src/equivalencia_spark.py` (comprobación con Spark ML): `pip install pyspark==4.3.0` y Java 17
  o 21 con la variable `JAVA_HOME`. No está en `requirements.txt` porque el resto del proyecto no lo necesita

## Instalación

1. Clonar el repositorio y entrar a la carpeta:

   ```
   git clone https://github.com/MelSurikun/cdmx-infrastructure-risk-routing.git
   cd cdmx-infrastructure-risk-routing
   ```

2. Crear el entorno virtual (se llama `.venv` y git lo ignora):

   ```
   python -m venv .venv
   ```

3. Activar el entorno:

   - Windows (PowerShell): `.\.venv\Scripts\Activate.ps1`
   - Windows (cmd): `.venv\Scripts\activate.bat`
   - macOS o Linux: `source .venv/bin/activate`

   Si PowerShell bloquea el script de activación, correr una sola vez:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

4. Instalar las dependencias:

   ```
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

5. Verificar la instalación:

   ```
   python src/verificar_entorno.py
   ```

   Debe terminar con el mensaje `Entorno listo`. El aviso `missing ScriptRunContext` que imprime
   Streamlit al importarse es normal y se puede ignorar. Si alguna librería aparece como `FALLA`,
   revisar que el entorno esté activado y repetir el paso 4.

6. (Opcional) Registrar el entorno como kernel de Jupyter para los notebooks:

   ```
   python -m ipykernel install --user --name cdmx_riesgo --display-name "cdmx_riesgo"
   ```

## Estructura del repositorio

| Carpeta | Contenido |
| --- | --- |
| `data/raw/` | Archivos originales. No se suben a git; se documenta cómo descargarlos |
| `data/processed/` | Salidas intermedias (celdas_h3.parquet, grafo.graphml, modelado.parquet). No se suben; se regeneran con los scripts |
| `sql/` | Scripts SQL numerados por orden de ejecución (01_crear_tablas.sql, 02_cargar_datos.sql, ...) |
| `notebooks/` | Notebooks numerados por orden de ejecución: 01_eda, 02_malla_h3, 03_cubos_olap, 04_caracterizacion y 04_knox (los dos de caracterización), 05_baseline, 06_modelos, 07_clustering, 08_ruteo, 09_interpretacion_y_evaluacion (correlaciones, SHAP y evaluación final) |
| `src/` | Scripts y funciones reutilizables: capas, hechos, malla, grafo, variables, métricas, cubos, sesgo de reporte, Knox, modelos, calibración, niveles de riesgo, clustering, Apriori, excepciones en cubos, correlaciones, SHAP, evaluación final, ruteo, diagramas de arquitectura, ficha de infraestructura y ZIP del entregable 3 |
| `modelos/` | Modelos de datos explicados: relacional, estrella y multidimensional (con diagramas) |
| `app/` | App demo Tomber en Streamlit: `app.py` (entrada), `paginas/` (las cinco páginas), `comun/` (datos, estilo, mapas, ilustraciones y vehículos), `componentes/conduccion/` (vista de manejo) y el respaldo `app_clasica.py` |
| `docs/` | Tablero de tareas, fuentes, diccionario de variables, análisis de cubos, arquitectura (`arquitectura.md`, `diagramas/`, `infraestructura/`), bitácora, figuras (`docs/figuras/`) y evidencias de ejecución (`docs/evidencias/`) |
| `requirements.txt` | Dependencias con versión fija |

El avance de cada tarea, con la fecha en que se realizó, está en [docs/plan_proyecto.md](docs/plan_proyecto.md).

## Tareas de minería de datos

El proyecto recorre las etapas de KDD (limpieza, integración, selección, transformación, minería, evaluación y
representación) y aplica las seis tareas de minería a los mismos datos:

| Tarea de minería | Técnica en el proyecto | Archivo | Estado |
| --- | --- | --- | --- |
| Clasificación | Línea base y regresión logística | `notebooks/05_baseline.ipynb` | Hecho |
| Clasificación | Árbol (entropía), Random Forest y LightGBM | `notebooks/06_modelos.ipynb` | Hecho |
| Regresión | Binomial negativa de reportes (sesgo de reporte) | `notebooks/04_caracterizacion.ipynb` | Hecho |
| Clustering | K-Means y DBSCAN sobre el cubo C5 | `notebooks/07_clustering.ipynb` | Hecho |
| Reglas de asociación | Apriori sobre el cubo C2, con control por permutación | `notebooks/04_caracterizacion.ipynb` (`src/apriori_c2.py`) | Hecho |
| Patrones secuenciales | Prueba de Knox (encharcamiento → falla) | `notebooks/04_knox.ipynb` | Hecho |
| Detección de desviaciones | Reglas de calidad entre atributos | `sql/07_calidad.sql` | Hecho |
| Detección de desviaciones | Celdas con posible subregistro | `notebooks/04_caracterizacion.ipynb` | Hecho |
| Detección de desviaciones | Excepciones en el cubo C1 (log-lineal con IPF) | `notebooks/04_caracterizacion.ipynb` (`src/excepciones_c1.py`) | Hecho |

Además: modelo estrella y lattice de cubos OLAP (hechos), y ruteo adaptativo con los niveles de riesgo (hecho en
`notebooks/08_ruteo.ipynb`, con los niveles de riesgo por temporada de `src/niveles.py`, t19). La exploración de
correlaciones, la interpretación con SHAP y la evaluación final del modelo están en
`notebooks/09_interpretacion_y_evaluacion.ipynb`.

## Datos

Las fuentes principales provienen del [Portal de Datos Abiertos de la CDMX](https://datos.cdmx.gob.mx/):
Reportes de agua (SACMEX) y Solicitudes *0311 (ADIP / Locatel). Los archivos se guardan en `data/raw/`
y cada uno está documentado con su URL, fecha de descarga y huella SHA-256 en
[docs/fuentes_datos.md](docs/fuentes_datos.md).

**Si recibiste el ZIP del entregable 3** (`E3_datos_y_codigo.zip`), ya trae `data/raw/` con los datos
que usa el proyecto y `data/processed/` con las salidas, salvo el grafo vial. Primero comprueba las huellas con
`python src/empaquetar_entrega.py --verificar .` (debe terminar en TODO OK; `ENTREGA.md` explica el contenido).
Con eso ya se pueden abrir los notebooks; para la app y el ruteo hay que descargar antes el grafo con
`python src/grafo_vial.py` (OpenStreetMap cambia con el tiempo, así que las cifras del ruteo pueden variar un poco).
Para rehacer todo desde los CSV, sigue los pasos de "Base de datos". El ZIP se arma con
`python src/empaquetar_entrega.py`, que arma la carpeta de entrega `temp/entrega/Proyecto_Equipo3/` (git la ignora):
una subcarpeta por entregable, el ZIP en `Entregable3_Datos_y_Codigo/`, la copia de las evidencias y un `LEEME.md`.

## Base de datos

1. Crear la base una sola vez (en PowerShell; `psql` está en `C:\Program Files\PostgreSQL\17\bin\` si no está en el PATH):

   ```
   psql -U postgres -c "CREATE DATABASE cdmx_riesgo;"
   ```

2. Desde la raíz del repo, correr los scripts en orden:

   ```
   psql -U postgres -d cdmx_riesgo -f sql/01_crear_tablas.sql
   psql -U postgres -d cdmx_riesgo -f sql/02_cargar_datos.sql
   psql -U postgres -d cdmx_riesgo -f sql/03_verificacion.sql
   psql -U postgres -d cdmx_riesgo -f sql/04_staging.sql
   psql -U postgres -d cdmx_riesgo -f sql/05_conteos_p1.sql
   ```

   Todas las filas del 05 deben decir `coincide`. El esquema `raw` guarda los CSV tal cual y el esquema `stg`
   guarda los datos limpios de 2023. Para analizar SACMEX se usa la vista `stg.v_reportes_agua` (sin filas repetidas).

3. Los scripts de Python leen la contraseña de la variable de entorno `PGPASSWORD` (nunca se escribe en el
   código). En PowerShell, antes de correrlos: `$env:PGPASSWORD = '<contraseña>'`.

4. Capas, tabla integrada, modelo estrella, cubos y tabla de modelado (con el entorno activado):

   ```
   python src/descargar_capas.py      # baja las capas del portal a data/raw/capas/ (una vez)
   python src/actualizar_cubos.py     # corre todo lo de abajo en orden
   ```

   `actualizar_cubos.py` ejecuta, en este orden:

   | Paso | Script | Salida |
   | --- | --- | --- |
   | 1 | `src/capas.py` | esquema `geo` y `data/processed/capas/` |
   | 2 | `src/grafo_vial.py` (solo si falta el grafo; tarda unos minutos) | `grafo.graphml`, `vialidad_celda.parquet` |
   | 3 | `sql/06_hechos_evento.sql` + `src/hechos_evento.py` | `stg.hechos_evento`, `hechos_evento.parquet` |
   | 4 | `src/malla_h3.py` | `celdas_h3.parquet`, `geo.celdas_h3` |
   | 5 | `sql/07_calidad.sql` | vista `stg.v_anomalias` |
   | 6 | `sql/08_modelo_estrella.sql` | esquema `dw` (hechos y 7 dimensiones) |
   | 7 | `sql/09_cubos_olap.sql` | 8 cubos `dw.mv_c*` |
   | 8 | `src/lattice_olap.py` | `data/processed/olap/*.csv` |
   | 9 | `src/sesgo_reporte.py` | `subregistro_celda.parquet` (factor_subregistro, t11) |
   | 10 | `src/modelado.py` | `modelado.parquet` |
   | 11 | `src/validar_fuga.py` | prueba de que ninguna variable usa fechas futuras |

   Con `--solo-cubos` solo refresca los cubos y exporta los CSV. Después se corren los notebooks 01 a 05. Los 06 a
   09 van después del paso 5, porque usan sus salidas.

   La base no necesita PostGIS: los cruces espaciales se hacen en Python y la geometría se guarda como texto WKT.

5. Knox, modelos y ruteo (en este orden: el ruteo usa las salidas de Knox y de los modelos):

   ```
   python src/knox.py                 # knox.csv y knox_parametros.json: radio y ventana del ruteo (t10)
   python src/modelos.py              # árbol, Random Forest y LightGBM (t17, t34, t35; unos 27 minutos)
   python src/calibracion.py          # curva de calibración, Brier y class_weight contra submuestreo (t18)
   python src/niveles.py              # niveles de riesgo por temporada: predicciones.parquet (t19)
   python src/clustering.py           # tipologías de zona con K-Means y DBSCAN: tipologias_celda.parquet (t14)
   python src/correlaciones.py        # Pearson y Spearman de las variables del modelo: correlaciones.csv (t32)
   python src/shap_modelo.py          # SHAP del LightGBM en la prueba (t20; un par de minutos)
   python src/apriori_c2.py           # reglas de asociación sobre el cubo C2: apriori_reglas.csv (t15)
   python src/excepciones_c1.py       # excepciones del cubo C1: excepciones_c1.csv (t33)
   python src/ruteo.py                # ruta de prueba Zócalo a CU en los tres escenarios (t21)
   python src/evaluar_ruteo.py        # evaluación del ruteo con el CE5 (t22; tarda varios minutos)
   python src/evaluacion_final.py     # métricas, meses, falsos negativos, alcaldías y criterios CE1 a CE7 (t23)
   ```

   `evaluacion_final.py` va al final porque lee `evaluacion_ruteo.json`, que escribe `evaluar_ruteo.py`, y la fila
   de la línea base que escribe el notebook 05.

   Comprobaciones: `src/verificar_knox.py` y `src/verificar_ruteo.py` deben terminar en OK. Los diagramas de
   arquitectura se regeneran con `python src/diagramas_arquitectura.py` y la ficha de cada computadora con
   `python src/ficha_infraestructura.py --equipo <nombre>`.

6. App demo Tomber (t24), cuando ya existan las salidas del paso 5 y `data/processed/clima_2023.csv`
   (`python src/clima_2023.py`):

   ```
   streamlit run app/app.py           # se abre en http://localhost:8501; la primera carga tarda cerca de un minuto
   python src/verificar_app.py        # prueba las cinco páginas sin navegador; debe terminar en TODO OK
   ```

   La app necesita internet: la vista de manejo usa MapLibre y los mapas de OpenFreeMap, y los mapas chicos usan
   mosaicos de OpenStreetMap (detalle en `docs/fuentes_datos.md`). Tiene cinco páginas en una barra de arriba y un
   botón Día/Noche:

   - **Inicio:** de qué trata, cuatro cifras de 2023 y cómo funciona.
   - **El recorrido:** maneja una ruta en tercera persona. Se eligen origen y destino (en sus selectores o con un clic
     en el mini mapa), el día, el vehículo (coche, moto o camión), el clima (como fue ese día, seco, lluvia o
     inundado) y cuánto importa el riesgo (λ, 1 por omisión). El clic también marca encharcamientos, baches o
     cierres simulados. Si un cambio no tiene ruta (el mismo punto como origen y destino, o un clic fuera de la red
     vial), la app lo avisa y deja la ruta anterior. Abajo están el perfil de riesgo del viaje y la misma ruta en los
     tres vehículos. Los perfiles de moto y camión son supuestos de diseño; solo el del coche se evaluó en el CE5.
   - **Calendario 2023:** el año día por día (riesgo, fallas o lluvia); al elegir un día se ven su clima, sus
     reportes, el mapa de niveles y la tabla por alcaldía, y el botón «Manejar este día».
   - **El análisis:** la historia de los datos en siete capítulos, del qué se rompe a lo que no sabemos.
   - **Quiénes somos:** el equipo, cómo se juntaría Tomber con Waze y con otras ciudades, los sprints y las fuentes.

   La app anterior, con barra lateral y cuatro pestañas, se guardó como respaldo: `streamlit run app/app_clasica.py`.
   `.streamlit/config.toml` oculta el botón Deploy y las opciones de desarrollador del menú; para verlas, se corre
   `streamlit run app/app.py --client.toolbarMode developer`.

## Flujo de trabajo con Git

La rama principal es `main`. Si alguien trabaja en una rama aparte (como `santiago-p6`), Melanie la une a `main` al
terminar y la tarea cuenta como hecha hasta que está en `main`.

Pasos para una tarea:

```
git pull
# ... trabajo ...
git status
git add .
git commit -m "Descripción corta del cambio"
git push origin main
```

Hacer `git pull` antes de empezar y antes de subir evita conflictos con los cambios de los demás.
Una tarea se considera hecha cuando está en `main`, otra persona del equipo la revisó, está enlazada
en su tarjeta de Trello, descrita en 2 a 3 líneas en `docs/bitacora.md` y con su fecha de realización en
`docs/plan_proyecto.md`.

## Convenciones

- Nombres de archivos, carpetas y columnas en minúsculas con guion bajo (snake_case), en español, sin guiones medios.
- Coordenadas en EPSG:4326; para distancias en metros se reproyecta a EPSG:6372.
- Fechas en hora local de la CDMX con formato `AAAA-MM-DD hh:mm:ss`.
- Resultados siempre agregados por zona; nunca se publican datos que identifiquen a personas.
