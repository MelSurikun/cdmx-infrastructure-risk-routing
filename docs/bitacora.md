# Bitácora del proyecto

Registro breve de lo que se hizo en cada tarea (requisito de la Definición de Hecho).
Formato: fecha, sprint y tarea, responsable, 2 a 3 líneas.

## 2026-11-06 · S1 tarea 2 · Repositorio y entorno · Melanie

Se creó la estructura de carpetas del repositorio (data, sql, notebooks, src, app, docs) y se
ajustó el .gitignore para no subir datos originales ni intermedios. Se fijaron las versiones de las
librerías en requirements.txt (entorno con venv) y se agregó src/verificar_entorno.py para comprobar
la instalación. El README explica la instalación paso a paso y el flujo de trabajo, todo en la rama main.

## 2026-11-08 · S1 tarea 3 · Staging y limpieza · Melanie

Se agregaron los scripts sql/01 a sql/05: carga cruda de SACMEX 2022 a 2024 y *0311 2023 en el esquema raw, y
staging en el esquema stg con familia de falla (tabla stg.mapa_familia) y banderas fila_repetida (fila idéntica
completa, 12,729), hueco_abril y coord_valida. sql/05_conteos_p1.sql compara cada conteo con la P1; las fuentes y
sus huellas SHA-256 quedan en docs/fuentes_datos.md.
Los dos CSV de esta tarea (ReportesAgua20222024.csv y locatel0311-2023.csv) están en un ZIP en la carpeta
PROYECTO del Drive del equipo. Los dos archivos van directo en data/raw/ con sus mismos nombres, es decir,
data/raw/ReportesAgua20222024.csv y data/raw/locatel0311-2023.csv, y NO en data/raw/datos_tarea3/ (Windows
crea esa subcarpeta al descomprimir: si aparece, hay que sacar los archivos de ahí). Si no, los scripts no los encuentran.

## 2026-11-30 · S1 tarea 1 · Objetivo v2 · Melanie (en lugar de Juan)

docs/objetivo_v2.md: objetivo general, 3 específicos (integrar y caracterizar, predecir, decidir), unidad de
análisis, variable objetivo, niveles, métricas y alcance, con las decisiones ya tomadas (res 8, nivel de ubicación
por CP). Falta que los tres lo aprueben. modelos/img/modelos_propuestos.png resume todos los modelos y su estado.

## 2026-11-29 · S1 tarea 4 · Capas geográficas · Melanie

src/descargar_capas.py baja del portal alcaldías, colonias, códigos postales, Atlas de inundaciones, Censo 2020 por
AGEB e IDS 2020, con huella SHA-256 en docs/fuentes_datos.md. src/capas.py las limpia y las carga al esquema geo.
La base no tiene PostGIS: los cruces espaciales se hacen con geopandas y la geometría se guarda como WKT.

## 2026-11-29 · S1 tareas 5 y 6 · Malla H3 y grafo vial · Melanie (adelanto de Santiago)

src/malla_h3.py arma 1,809 celdas res 8 con población, IDS, % sin internet, peligro del Atlas y vialidad; el
notebook 02 justifica res 8 contra res 9. src/grafo_vial.py baja la red de OSM (125,039 nodos en la componente
fuertemente conexa, 99.59%) y la ruta de prueba Zócalo a CU da 14.6 km.

## 2026-11-29 · S2 tareas 8 y 9 · hechos_evento y EDA · Melanie

stg.hechos_evento une SACMEX y los 4 temas del *0311 (223,353 eventos) con nivel de ubicación (1 coordenada,
2 código postal, 3 alcaldía, 4 sin ubicación) y celda H3; el 98.2% tiene celda. sql/07_calidad.sql deja las reglas
entre atributos en stg.v_anomalias. notebooks/01_eda.ipynb tiene las 6 vistas y los CSV para Tableau.

## 2026-11-29 · Modelo estrella, lattice y cubos (P03 y P04 aplicadas) · Melanie

sql/08 crea el esquema dw (hechos_evento y 7 dimensiones, conteos validados). sql/09 materializa 8 cubos de
negocio y src/lattice_olap.py genera la lattice (16 y 81 cuboides) y elige qué materializar con greedy HRU. La
explicación está en modelos/ y docs/analisis_cubos.md; src/actualizar_cubos.py reconstruye todo en un comando.

## 2026-11-29 · S3 tareas 12 y 13 · Tabla de modelado · Melanie (adelanto de Santiago y Juan)

src/modelado.py genera modelado.parquet: 654,858 filas celda × día, 39 variables, 23.7% de positivos.
src/validar_fuga.py comprueba en 8 fechas de corte que ninguna variable usa datos posteriores a t. El diccionario
está en docs/diccionario_variables.md; falta factor_subregistro (t11).

## 2026-11-29 · S4 tarea 16 · Línea base y regresión logística · Melanie (adelanto de Santiago)

notebooks/05_baseline.ipynb: la tasa histórica de la celda da PR-AUC 0.698 en prueba y la regresión logística
0.695 (0.707 sin el hueco de abril), así que hace falta un modelo no lineal en t17. Los niveles son monótonos, pero
los cortes fijados en julio se desplazan en ago a dic. Las métricas quedan en data/processed/metricas_modelos.csv.

## 2026-12-04 · Planeación · Tareas de minería de datos (Práctica 6) · Melanie

Con la Práctica 6 y los apuntes (KDD y tareas de minería) se agregaron las tareas 29 a 39 a los sprints y se
ajustaron la 10, 11, 14, 17 y 24 a 27, de modo que el proyecto cubra las seis tareas de minería. El tablero quedó en
docs/plan_proyecto.md con la fecha en que se realizó cada tarea; también se actualizaron el README, LUNES.md (hoy ESTADO_DEL_PROYECTO.md) y el
documento de contexto.

## 2026-12-04 · S2 tarea 11 y S3 tarea 13 · Sesgo de reporte y factor_subregistro · Melanie (en lugar de Juan)

src/sesgo_reporte.py ajusta una binomial negativa por celda con los reportes del *0311 de enero a julio: una desviación
estándar más de IDS da 57% más reportes con la misma población y contexto físico (en SACMEX, 62%). De ahí sale
factor_subregistro, que ya entra a modelado.parquet (la prueba de fuga sigue en OK), y 26 celdas con posible
subregistro, 14 de ellas en Iztapalapa. Análisis en notebooks/04_caracterizacion.ipynb, sección 1.

## 2026-12-04 · S2 tarea 10 · Prueba de Knox · Santiago

src/knox.py compara encharcamientos y fallas secundarias con coordenada por distancia y desfase, con 999 permutaciones
de fechas dentro del mes, antes contra después y robustez sin abril y por mitades del año (src/verificar_knox.py lo
comprueba a mano). Hay un exceso a menos de 500 m en las 72 h siguientes (O/E 1.15, IC 1.10 a 1.22) y la regla más
fuerte es encharcamiento → desazolve en 24 h (lift 2.0). De ahí salen el radio de 500 m y la ventana de 24 h del
ruteo. Análisis en notebooks/04_knox.ipynb.

## 2026-12-04 · S4 tareas 17, 34 y 35 · Árbol, Random Forest y LightGBM · Santiago

src/modelos.py entrena el árbol (entropía), Random Forest y LightGBM con validación temporal, sin el hueco de abril y
con 3 días de embargo; agrega tres variables de historia de la celda con su prueba de fuga. LightGBM llega a PR-AUC
0.745 contra 0.698 de la línea base, y las métricas en alto + crítico quedan en metricas_umbral.csv. Una sola
ColumnTransformer sin el mes (agosto a diciembre no están en el entrenamiento) y src/equivalencia_spark.py la reproduce
en Spark ML. Análisis en notebooks/06_modelos.ipynb.

## 2026-12-04 · S5 tareas 21 y 22 · Ruteo adaptativo y su evaluación · Santiago

src/ruteo.py arma rutas con costo largo × (1 + λ × riesgo) en los escenarios seco, lluvia y encharcamiento, con el
Atlas, el radio y la ventana de Knox y eventos externos con formato de Waze. src/evaluar_ruteo.py prueba el CE5 contra
rutas placebo: con λ = 1, fijada de antemano, no se cumple; con λ = 2 sí, con 2.0% de desvío mediano, y se propone
como valor por omisión de la app. Los niveles son provisionales (p_mejor de t17) hasta que t19 entregue
predicciones.parquet. Análisis en notebooks/08_ruteo.ipynb.

## 2026-12-04 · S5 tarea 36 · Diagramas de arquitectura · Santiago

src/diagramas_arquitectura.py genera seis diagramas (general, despliegue, flujo ETL, CRISP-DM, KDD y machine learning)
en docs/figuras/ y docs/diagramas/, explicados en docs/arquitectura.md. src/ficha_infraestructura.py deja la ficha de
macOS y de Linux (Docker), donde el proyecto también corrió; las evidencias están en docs/evidencias/. Falta la ficha
de Windows.

## 2026-12-05 · Unión de la rama santiago-p6, revisión de Waze y plan de cierre · Melanie

Se unió a main la rama santiago-p6 (t10, t17, t21, t22, t34, t35 y t36) y se alinearon el tablero, el README, el
resumen del proyecto y el diccionario de variables; el resumen cambió de nombre, de LUNES.md a ESTADO_DEL_PROYECTO.md.
Se confirmó que no hay un conjunto abierto de alertas de Waze para la CDMX en 2023, así que queda como trabajo futuro.
Se revisó el avance contra la Práctica 6 y se ordenaron las tareas que faltan por prioridad: t19, t24, t14 y luego el
resto de minería.

## 2026-12-05 · S5 tarea 36 y S6 tarea 37 · Ejecución en Windows · Melanie

Se reprodujeron en la laptop con Windows (i3 de 2 núcleos) las salidas de Knox, modelos y ruteo, que no se suben al
repo: Knox da la misma razón O/E de 1.15 y LightGBM la misma PR-AUC de 0.745 (diferencias en el cuarto decimal), en 22
minutos; verificar_knox.py y verificar_ruteo.py terminan en OK. Se agregó la ficha de Windows (ficha_melanie) y la
evidencia quedó en docs/evidencias/11_ejecucion_windows.txt.

## 2026-12-05 · S4 tareas 18 y 19 y S5 tarea 22 · Calibración, niveles por temporada y ruteo · Melanie (en lugar de Juan)

src/niveles.py fija los cortes de los niveles por temporada en la validación (seca: febrero, marzo y mayo; lluvias:
junio y julio) y deja predicciones.parquet: la tasa real sube de bajo a crítico en las dos temporadas y alto + crítico
se mantiene entre 15% y 18% cada mes (con los cortes de julio caía a 9%). src/calibracion.py muestra que LightGBM
sobreestima de octubre a diciembre y que class_weight o submuestreo no mejoran la PR-AUC y empeoran el Brier. Con los
niveles nuevos se volvió a correr la evaluación del ruteo: el CE5 ya se cumple con λ = 1, fijada de antemano, y el
notebook 08 quedó actualizado.

## 2026-12-05 · S5 tarea 24 · App demo · Melanie

app/app.py (Streamlit) muestra los niveles de riesgo del día en el mapa y la ruta segura contra la más corta en los
tres escenarios, con λ = 1 por omisión; con un clic en el mapa se marcan el origen, el destino o un encharcamiento,
bache o cierre simulado, y la ruta se recalcula. Tiene pestañas de niveles, de modelos y evaluación y de tipologías
(se llena con t14). src/verificar_app.py la recorre sin navegador en 8 casos y termina en TODO OK.

## 2026-12-05 · S3 tarea 14 · Tipologías de zonas con clustering · Melanie

src/clustering.py y notebooks/07_clustering.ipynb agrupan las 1,053 celdas con fallas a partir del cubo C5 (más la
mezcla de fallas y la parte inundable del C7). K-Means con k = 3 (la mayor silueta entre 3 y 5, 0.25) da tres tipos:
crónica de fugas, crónica inundable (drenaje y baches) y esporádica de baja intensidad; las 756 celdas sin fallas son
un cuarto tipo. DBSCAN no encuentra grupos separados, solo 18 celdas atípicas, así que los tipos son un continuo. Los
tipos separan la tasa real de falla en la prueba (52%, 43% y 4%), aunque eso es descriptivo porque se calcularon con
todo 2023; la app ya los muestra.

## 2026-12-05 · S3 tarea 32, S4 tarea 20 y S5 tarea 23 · Correlaciones, SHAP y evaluación final · Melanie (t32 y t23 en lugar de Juan)

notebooks/09_interpretacion_y_evaluacion.ipynb junta tres análisis del mejor modelo. Las correlaciones (Spearman, en
el entrenamiento) y SHAP (en toda la prueba) dicen lo mismo: lo que más pesa es la historia de la celda y el tamaño
de la zona; los encharcamientos recientes casi no mueven la predicción porque ocurren donde ya hay fallas crónicas,
y por eso el ruteo los agrega aparte con Knox. La evaluación final confirma que LightGBM supera a la línea base en
todos los meses (+0.047 de PR-AUC, IC95 por días +0.040 a +0.053) y que rinde menos donde se reporta menos
(Iztapalapa, Cuajimalpa, Milpa Alta). Se cumplen el éxito del objetivo v2, la validez de los niveles, el CE3 y el CE5.

## 2026-12-05 · S3 tareas 15 y 33 · Apriori y excepciones en cubos · Melanie (t15 en lugar de Juan)

src/apriori_c2.py y src/excepciones_c1.py, con sus secciones en notebooks/04_caracterizacion.ipynb. Apriori sobre el
cubo C2 da 80 reglas, pero casi todo su lift viene de que las celdas activas reportan de todo: con un control por
permutación de semanas dentro de cada celda baja a cerca de 1.2. Se sostiene encharcamiento → desazolve (lift
controlado 1.6, confianza 48%), lo mismo que Knox. Las excepciones del cubo C1 (log-lineal por IPF, residuo ajustado
por sobredispersión) son 7: el hueco de abril no afectó igual a todas las alcaldías y Coyoacán reporta por campañas.

## 2026-12-05 · S5 tarea 23 · Criterios del acta de la Práctica 01 · Melanie

Con el reporte de la P01 se agregaron a src/evaluacion_final.py los criterios CE1 a CE7 de su tabla 8. Se cumplen
CE1 a CE6: datos trazables, 96.1% del *0311 con unidad espacial (92.1% del control a ≤ 250 m de su CP), Knox,
49.4% de las fallas en el 10% con mayor índice contra 44.9% de la línea base, ruteo y equidad (Spearman con el IDS
de +0.58 a +0.39, en parte mecánico). CE7 queda parcial: falta la validación del profesor.

## 2026-12-05 · S6 tareas 26 y 37 y S5 tarea 36 · ZIP del entregable 3, evidencias y diagramas · Melanie

src/empaquetar_entrega.py arma el ZIP del entregable 3 (código, notebooks ejecutados, documentación, datos crudos de
2023 y salidas, sin el grafo vial) con la huella SHA-256 de cada archivo; antes comprueba que los datos crudos tengan
las huellas de docs/fuentes_datos.md (10 de 10). docs/evidencias/README.md indica qué evidencia corresponde a cada
sección de la P6. Se volvieron a generar los diagramas de arquitectura: solo Tableau sigue punteado.

## 2026-12-06 · S5 tarea 24 · Mejoras de la app demo · Santiago

Con el visto bueno de Melanie: si un cambio no tiene ruta (origen y destino en el mismo punto, o un clic fuera de la
red vial), la app avisa y deja la ruta anterior; el clic en el mapa mueve el punto aunque el selector tenga un lugar;
mapa base en gris, sin el botón Deploy y con tablas y figuras legibles. src/ruteo.py da un ValueError claro con
origen = destino, src/verificar_app.py pasa a 10 casos y el README corrige el orden de los pasos 4 y 5.

## 2026-12-06 · S5 tarea 24 · Rediseño de la app: Tomber · Melanie

La app pasa de una barra lateral con cuatro pestañas a cinco páginas con barra de arriba y modo día/noche: Inicio,
El recorrido (vista de manejo en tercera persona con coche, moto o camión y el clima real de 2023 de Open-Meteo),
Calendario 2023, El análisis (siete capítulos) y Quiénes somos. src/ruteo.py suma perfiles de vehículo (el coche da
las mismas rutas que antes) y src/clima_2023.py el clima diario. La app anterior queda como app/app_clasica.py.
src/verificar_app.py se reescribió para las páginas nuevas: 28 comprobaciones, TODO OK.

## 2026-12-06 · S2 tarea 9 · Libro de Tableau · Santiago

src/tableau_libro.py arma docs/tableau/eda_fallas_cdmx.twbx desde hechos_evento, la malla H3 y los cubos OLAP: 10
hojas y 3 tableros (Tendencias, Mapa y Cubos OLAP). Comprueba que sus cifras sean las del notebook 01 y de
docs/analisis_cubos.md (TODO OK); el libro se revisó en Tableau Desktop 2026.2.2 y las capturas de los tres tableros
quedaron en docs/evidencias/19_tableau_*.png. Con esto la t9 queda completa.

## 2026-12-06 · S6 tareas 26 y 37 y S5 tarea 36 · Carpeta de entrega, capturas y diagramas · Melanie

Se tomaron las capturas que faltaban: siete de la app Tomber (§10) y dos de la base en DBeaver (esquemas y validación
de la carga; hechos con sus llaves). Con el libro de Tableau, los diagramas de arquitectura se volvieron a generar y
ya no queda ninguna pieza punteada. src/empaquetar_entrega.py ahora arma la carpeta Proyecto_Equipo3 con una
subcarpeta por entregable, el ZIP del entregable 3, la copia de las evidencias y un LEEME.md.
