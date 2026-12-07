# Tablero de tareas del proyecto

Versión del 6 de diciembre de 2026 (incluye lo que entregó Santiago en la rama `santiago-p6` y el libro de Tableau). Es la misma tabla del §8 del documento de contexto (Word), ahora en el repo.
El proyecto debe quedar terminado el **domingo 6 de diciembre de 2026** y se entrega como la **Práctica 6**
(reporte Word y PDF, acta constitutiva final, datos + código, presentación de 10 a 15 diapositivas y video Pecha
Kucha de máximo 7 minutos, todo con evidencia de ejecución).

Reglas del tablero:

- **Realizado** lleva la fecha en que la tarea quedó hecha (la misma de `docs/bitacora.md`). Las pendientes no
  llevan fecha.
- Se avanza por bloques pequeños: cada tarea deja código, salida, una figura o tabla para el reporte, su captura
  en `docs/evidencias/` y sus 2 a 3 líneas en la bitácora.
- Los números 1 a 28 son los del plan original; del 29 en adelante son las tareas agregadas para cubrir las tareas
  de minería de datos y los requisitos de la Práctica 6.
- Columna **Minería / P6**: qué tarea de minería (apuntes, Unidad IV) o qué sección de la Práctica 6 cubre.

## S1 · Bases y datos limpios

| # | Tarea | Responsable | Entregable y criterio de hecho | Minería / P6 | Realizado |
| --- | --- | --- | --- | --- | --- |
| 1 | Objetivo v2 y definición del problema de minería | Melanie (en lugar de Juan) | `docs/objetivo_v2.md`; falta que los 3 lo aprueben | Comprensión del negocio · §2 a §4 | 2026-11-30 |
| 2 | Repositorio y entorno | Melanie | Estructura, `requirements.txt`, README, `src/verificar_entorno.py` | Infraestructura · §11 | 2026-11-06 |
| 3 | Staging y limpieza | Melanie | `sql/01` a `sql/05`; conteos coinciden con la P1 | Limpieza e integración KDD · §8, §12 | 2026-11-08 |
| 4 | Capas geográficas | Melanie | `src/descargar_capas.py`, `src/capas.py`, esquema `geo` | Integración KDD · §6 | 2026-11-29 |
| 5 | Malla H3 | Melanie (adelanto de Santiago) | `src/malla_h3.py`, `notebooks/02_malla_h3.ipynb` (res 8 contra res 9) | Transformación KDD | 2026-11-29 |
| 6 | Grafo vial | Melanie (adelanto de Santiago) | `src/grafo_vial.py`, `grafo.graphml`; ruta de prueba Zócalo a CU | Base del ruteo | 2026-11-29 |

## S2 · Integración y exploración

| # | Tarea | Responsable | Entregable y criterio de hecho | Minería / P6 | Realizado |
| --- | --- | --- | --- | --- | --- |
| 7 | Hito: avance para el 2º registro | Juan | Captura del tablero, staging y mapa de la malla | Hito | No realizado (el hito ya pasó) |
| 8 | Tabla `hechos_evento` | Melanie | `sql/06`, `src/hechos_evento.py`; 98.2% de eventos con celda | Integración KDD · §12 | 2026-11-29 |
| 9 | EDA espacio-temporal | Melanie (libro de Tableau: Santiago) | `notebooks/01_eda.ipynb` y CSV para Tableau. Resultado: `src/tableau_libro.py` arma `docs/tableau/eda_fallas_cdmx.twbx` (10 hojas y 3 tableros: Tendencias, Mapa y Cubos OLAP) desde `hechos_evento`, la malla H3 y los cubos; sus cifras coinciden con el notebook 01 y `docs/analisis_cubos.md` (TODO OK), el libro se revisó en Tableau Desktop 2026.2.2 y las capturas están en `docs/evidencias/19_tableau_*.png` | Exploración · §7, §19 | 2026-12-06 |
| 10 | Prueba de Knox | Santiago | `src/knox.py`, `notebooks/04_knox.ipynb`, `src/verificar_knox.py`: observado/esperado por distancia (100 m a 2 km) y desfase (1 h a 7 días) con 999 permutaciones dentro del mes; antes contra después; robustez sin abril y por mitades del año. Hecho: exceso a menos de 500 m en las 72 h siguientes (O/E 1.15, IC 1.10 a 1.22); regla encharcamiento → desazolve (lift 2.0 en 24 h); radio de 500 m y ventana de 24 h para el ruteo | **Patrones secuenciales** (encharcamiento → falla) · §18 | 2026-12-04 |
| 11 | Modelo de sesgo de reporte | Melanie (en lugar de Juan) | `src/sesgo_reporte.py`, `notebooks/04_caracterizacion.ipynb` §1: binomial negativa (IDS, % sin internet, peligro, densidad vial; offset población; ene a jul) → `factor_subregistro`; 26 celdas con posible subregistro (P(Y ≤ obs) < 0.10) | **Regresión** y **detección de desviaciones** · §20 | 2026-12-04 |
| 29 | Calidad de datos | Melanie | `sql/07_calidad.sql`: reglas entre atributos en `stg.v_anomalias` | Limpieza KDD · §8 (P02) | 2026-11-29 |
| 30 | Modelo estrella | Melanie | `sql/08_modelo_estrella.sql`: esquema `dw`, hechos y 7 dimensiones, conteos validados | Data warehouse · §13 (P03) | 2026-11-29 |

## S3 · Dataset de modelado y caracterización

| # | Tarea | Responsable | Entregable y criterio de hecho | Minería / P6 | Realizado |
| --- | --- | --- | --- | --- | --- |
| 12 | Tabla de modelado celda × día | Melanie (adelanto de Santiago) | `src/modelado.py`, `modelado.parquet`; `src/validar_fuga.py` | Selección y transformación KDD | 2026-11-29 |
| 13 | Ingeniería de variables | Melanie (adelanto de Juan y Santiago) | `src/variables.py`, `docs/diccionario_variables.md`; `factor_subregistro` agregado el 2026-12-04 | Transformación KDD · §16 | 2026-11-29 |
| 14 | Tipologías de zonas (clustering) | Melanie | `notebooks/07_clustering.ipynb`: se elige y justifica el cubo C5 (cronicidad por celda); K-Means (codo y silueta) y DBSCAN; 3 a 5 tipos de zona con nombre, centroides interpretados y mapa. Resultado: `src/clustering.py` y el notebook 07 agrupan las 1,053 celdas con fallas (7 variables: intensidad por km, meses con falla, variación mensual, mezcla de fugas y baches, encharcamientos y peligro del Atlas); K-Means elige k = 3 (silueta 0.25): crónica de fugas (439), crónica inundable de drenaje y baches (424) y esporádica de baja intensidad (190), más 756 sin fallas reportadas. DBSCAN encuentra una sola región densa y 18 celdas atípicas: los tipos son un continuo, no islas. En la prueba la tasa real va de 52% (inundable) a 4% (esporádica); es descriptivo, porque los tipos se calcularon con todo 2023. Salida `tipologias_celda.parquet`, que llena la pestaña de la app; evidencia `docs/evidencias/17_clustering.txt` | **Clustering** · §17, §21 | 2026-12-05 |
| 15 | Reglas de asociación | Melanie (en lugar de Juan) | Apriori sobre el cubo C2 (celda × semana); top 15 reglas con soporte, confianza y lift. Resultado: `src/apriori_c2.py` y el notebook 04 (sección 2). 32,560 celdas-semana sin el hueco de abril, 80 reglas. Las 15 de mayor lift (1.8 a 2.4) mezclan baches, coladeras y desazolve, pero con un control por permutación de semanas dentro de cada celda bajan a cerca de 1.2: casi todo es actividad de la celda. Se sostiene encharcamiento → desazolve (lift controlado 1.6, confianza 48%), igual que en Knox | **Reglas de asociación** · §18 | 2026-12-05 |
| 31 | Lattice y cubos OLAP | Melanie | `sql/09_cubos_olap.sql`, `src/lattice_olap.py`: 16 y 81 cuboides, greedy HRU, 8 cubos | Cómputo de cubos · §14, §15 (P04) | 2026-11-29 |
| 32 | Análisis de correlación | Melanie (en lugar de Juan) | Pearson y Spearman de las variables de `modelado.parquet` contra `y` y entre sí; heatmap y top 10 interpretado (correlación no es causa). Resultado: `src/correlaciones.py` (sale `correlaciones.csv`) y el notebook 09 (parte 1), con el entrenamiento sin el hueco de abril. Lo que más se mueve con la falla es la historia de la celda (días con falla en 30 días, Spearman 0.65) y después el tamaño de la zona (población, 0.58); los encharcamientos casi no correlacionan (0.04 a 0.18) porque son raros. 60 pares con |Spearman| ≥ 0.8 (por ejemplo, pob y densidad_pob): la importancia se lee por grupo; evidencia `docs/evidencias/07_correlaciones.txt` | Exploración · §7 | 2026-12-05 |
| 33 | Excepciones en cubos | Melanie | En el cubo C1 (alcaldía × mes × familia), celdas que se alejan de lo esperado por sus totales (residuo estandarizado); top de sorpresas interpretadas. Resultado: `src/excepciones_c1.py` y el notebook 04 (sección 3). Esperado del modelo log-lineal sin interacción triple (IPF); residuo ajustado por sobredispersión (φ = 5.1). 7 excepciones de 1,152 celdas: 3 muestran que el hueco de abril no fue parejo entre alcaldías (las fugas cayeron a 12% de lo normal en Iztapalapa y solo a 51% en Gustavo A. Madero) y 4 son campañas de reporte en Coyoacán (baches de enero y febrero por el Portal Ciudadano SUAC) | **Detección de desviaciones** (exploración guiada por descubrimiento) · §18 | 2026-12-05 |

## S4 · Modelos de riesgo y niveles

| # | Tarea | Responsable | Entregable y criterio de hecho | Minería / P6 | Realizado |
| --- | --- | --- | --- | --- | --- |
| 16 | Línea base y regresión logística | Melanie (adelanto de Santiago) | `notebooks/05_baseline.ipynb`, `metricas_modelos.csv` | **Clasificación** · §16 | 2026-11-29 |
| 17 | Árbol, Random Forest y LightGBM | Santiago | `notebooks/06_modelos.ipynb`; el árbol usa criterio de entropía (ganancia de información, como ID3); hiperparámetros con validación temporal. Hecho: el mejor supera la línea base (PR-AUC 0.698). Resultado: LightGBM con PR-AUC 0.745 en la prueba (IC de la diferencia 0.040 a 0.054); se agregan 3 variables de historia (ver `docs/diccionario_variables.md`) | **Clasificación** · §16 | 2026-12-04 |
| 18 | Desbalance y calibración | Melanie (en lugar de Juan) | Curva de calibración y Brier; class_weight contra submuestreo. Resultado: `src/calibracion.py`; LightGBM está calibrado en la validación (Brier 0.096) pero sobreestima de octubre a diciembre (p media 24% contra 19% real en diciembre): es un cambio en el tiempo, no de calibración, y Platt o isotónica ajustadas en la validación no lo corrigen. class_weight y submuestreo 1:1 dan la misma PR-AUC (0.744) y empeoran el Brier (0.099 a 0.132): se queda el modelo sin ajuste | Evaluación · §16 | 2026-12-05 |
| 19 | Niveles de riesgo por escenario | Melanie (en lugar de Juan) | Cortes por escenario (seco y lluvia), `predicciones.parquet` (celda_h3, fecha, nivel y, si se puede, escenario); tasa real monótona de bajo a crítico. Parte de `p_mejor` de `probabilidades_modelos.parquet` (t17). Resultado: `src/niveles.py`, cortes por temporada fijados en la validación (seca: feb, mar y may; lluvias: jun y jul). Tasa real monótona en la prueba, en total (2%, 39%, 67% y 85%) y en cada temporada; alto + crítico se mantiene entre 15% y 18% cada mes (con los cortes de julio caía a 9% en diciembre); recall en alto + crítico 0.53. Un solo nivel por celda y día (columna `temporada`): al modelo casi no le importa la temporada como variable, así que el escenario del ruteo cambia con el Atlas y Knox, no con el nivel | Evaluación de patrones KDD · §20 | 2026-12-05 |
| 20 | Interpretabilidad (SHAP) | Melanie | Resumen SHAP, 2 celdas de ejemplo; qué hace crítica una zona en 3 frases. Resultado: `src/shap_modelo.py` y el notebook 09 (parte 2) calculan SHAP de las 271,350 celdas-día de la prueba (la suma reproduce el logit del modelo). La historia de la celda explica 45% de la importancia y el contexto de la zona 41% (población, % urbano, km de vía); los encharcamientos recientes 0.2%, porque su efecto ya viene en la historia de las zonas que se inundan (en lluvias solo multiplican los momios ×1.13, aunque la tasa real pasa de 24% a 56%). Por eso el ruteo los suma aparte con Knox. Ejemplos del 21 de agosto: un crítico en Venustiano Carranza y un falso negativo en Milpa Alta; evidencia `docs/evidencias/20_shap_y_evaluacion_final.txt` | Representación del conocimiento · §20 | 2026-12-05 |
| 34 | Matriz de confusión y métricas completas | Santiago | Accuracy, precision, recall y F1 en el umbral de alto + crítico, junto a PR-AUC, para todos los modelos (`metricas_umbral.csv`, notebook 06) | Evaluación · §16 | 2026-12-04 |
| 35 | Pipeline de transformación documentado | Santiago | ColumnTransformer (OneHotEncoder de día y temporada; imputación con mediana, log(1 + x) en conteos y StandardScaler) y tabla de equivalencia con Spark (StringIndexer, OneHotEncoder, Imputer, StandardScaler, VectorAssembler). El mes se dejó fuera: agosto a diciembre no aparecen en el entrenamiento y la estacionalidad entra con la temporada. `src/equivalencia_spark.py` comprueba con Spark que las dos matrices coinciden | Transformación KDD · §16 | 2026-12-04 |

## S5 · Ruteo adaptativo, evaluación y app

| # | Tarea | Responsable | Entregable y criterio de hecho | Minería / P6 | Realizado |
| --- | --- | --- | --- | --- | --- |
| 21 | Ruteo adaptativo | Santiago | `src/ruteo.py`: `ruta(origen, destino, fecha, escenario, λ)`, 3 escenarios, λ = 0, 0.5, 1, 2. Además: (a) penalización o bloqueo de las calles cercanas a encharcamientos reportados ese día o el anterior, con radio y ventana tomados de la prueba de Knox (t10); (b) peligro del Atlas de cada calle como costo fijo en el escenario de lluvia; (c) la función acepta una lista de eventos externos (puntos con tipo y hora), con el mismo formato que las alertas de Waze (FLOOD, POT_HOLE), para que esa fuente se pueda conectar sin cambiar el código. Hecho: la ruta cambia con el escenario. Resultado: escenarios seco, lluvia y encharcamiento; radio de 500 m y ventana de 24 h de Knox; salida en GeoJSON; verificado con `src/verificar_ruteo.py` | Despliegue CRISP-DM · §23 | 2026-12-04 |
| 22 | Evaluación del ruteo | Santiago | `src/evaluar_ruteo.py`, `notebooks/08_ruteo.ipynb`: pares en días con encharcamiento; distancia extra contra riesgo evitado; % de rutas seguras que esquivan los encharcamientos reales de los días siguientes. Resultado (CE5 de la P01), con los niveles provisionales del 4 de diciembre: con λ = 1, fijada de antemano, no se cumplía; con λ = 2 sí. Actualizado el 2026-12-05 con los niveles de t19: **con λ = 1 se cumple** (−0.23 fallas por ruta contra el placebo, IC de −0.38 a −0.10, desvío mediano de 0.6%) y con λ = 2 la ventaja crece (−0.38, desvío mediano de 2.1%); ya no hace falta elegir λ después de ver la evaluación. Las rutas no esquivan mejor los encharcamientos de los días siguientes (89.1% contra 89.7% de la ruta corta) porque no hay pronóstico de lluvia | Evaluación · §20 | 2026-12-04 |
| 23 | Evaluación final del modelo | Melanie (en lugar de Juan) | Métricas en prueba, sin abril, falsos negativos, desempeño por alcaldía; criterios cumplidos o no. Resultado: `src/evaluacion_final.py` y el notebook 09 (parte 3). LightGBM supera a la línea base por +0.047 de PR-AUC (IC95 por días +0.040 a +0.053) y en todos los meses; abril cae a 0.63 por el hueco de captura. 52.7% de las celdas-día con falla quedan en alto o crítico; los falsos negativos en bajo (5.3%) son fallas aisladas sin historia reciente en zonas que reportan poco. Por alcaldía, la PR-AUC va de 0.87 (Cuauhtémoc) a 0.23 (Milpa Alta) y el recall sigue a la tasa de reporte (Spearman 0.87): sesgo de reporte (Iztapalapa, 11%). Criterios: del acta de la P01 (tabla 8) se cumplen CE1 a CE6 (CE4: 49.4% de las fallas en el 10% con mayor índice contra 44.9% de la línea base; CE6: Spearman con el IDS de +0.58 a +0.39) y CE7 queda parcial hasta que lo valide el profesor; del objetivo v2 se cumplen el éxito y la validez de los niveles | Evaluación · §20 | 2026-12-05 |
| 24 | App demo (front) | Melanie | `app/app.py`: mapa de niveles por fecha, escenario, ruta segura contra corta, pestaña de tipologías y de métricas; escenario simulado en el que el usuario marca encharcamientos en el mapa y la ruta se recalcula. Usa `cargar_red()` (con `st.cache_resource`), `ruta()` y `comparar()` de `src/ruteo.py`, con λ = 1 por omisión (la menor que cumple el CE5, t22) y 0, 2 y 4 en el selector. Hecho: corre con `streamlit run app/app.py` Resultado: `app/app.py` con cuatro pestañas (ruta segura, niveles del día, modelos y evaluación, tipologías); el clic en el mapa marca origen, destino o un encharcamiento, bache o cierre simulado. `src/verificar_app.py` la recorre sin navegador en 8 casos (TODO OK). La pestaña de tipologías ya muestra el mapa y los perfiles de t14 (2026-12-05). Rediseño (2026-12-06): la app se llama Tomber y tiene cinco páginas (Inicio, El recorrido con vista de manejo y perfiles de coche, moto y camión, Calendario 2023, El análisis y Quiénes somos); la anterior queda en `app/app_clasica.py`; `src/verificar_app.py` recorre las páginas nuevas en 28 comprobaciones (TODO OK) | Dashboard · §10 | 2026-12-06 |
| 36 | Diagramas de arquitectura | Santiago | Arquitectura general (fuentes → ETL → PostgreSQL → estrella → lattice → ML → app), flujo ETL, CRISP-DM y KDD aplicados; ficha de infraestructura. Resultado: `src/diagramas_arquitectura.py`, `docs/arquitectura.md`, `docs/diagramas/` (6 diagramas, también en drawio) y `src/ficha_infraestructura.py` con fichas de macOS y Linux (Docker). La ficha de Windows de Melanie (`ficha_melanie`) se agregó el 2026-12-05; al final hay que volver a correr el script para que las piezas punteadas salgan continuas | §9 a §12, §16 | 2026-12-04 |

## S6 · Cierre y entrega (Práctica 6)

| # | Tarea | Responsable | Entregable y criterio de hecho | Minería / P6 | Realizado |
| --- | --- | --- | --- | --- | --- |
| 25 | Reporte final | Juan (cada quien su sección) | Estructura de la P6: 5 capítulos, secciones 1 a 23, Word y PDF, con evidencias | Entregable 1 | |
| 26 | Datos históricos + código fuente | Melanie | ZIP con scripts, SQL, notebooks ejecutados, README paso a paso y fuentes con SHA-256. Resultado: `src/empaquetar_entrega.py` comprueba las huellas de `data/raw` contra `docs/fuentes_datos.md` (10 de 10 coinciden) y arma `temp/entrega/E3_entregable3_datos_y_codigo.zip` (241 archivos, 112 MB) con `SHA256SUMS.txt` y `ENTREGA.md`; `--verificar` lo comprueba después de descomprimir (TODO OK). Desde el 2026-12-06 arma la carpeta de entrega `temp/entrega/Proyecto_Equipo3/` (una subcarpeta por entregable, el ZIP `E3_datos_y_codigo.zip`, la copia de las evidencias y un `LEEME.md`); el ZIP ya lleva el tema de la app y deja fuera la caché de la red vial. Volver a correrlo si cambia algún documento | Entregable 3 | 2026-12-05 |
| 27 | Presentación | Todos | 10 a 15 diapositivas con demo de la app | Entregable 4 | |
| 28 | Hito: entrega final | Todos | Todo entregado | Hito | |
| 37 | Carpeta de evidencias | Todos | `docs/evidencias/`: capturas de SQL, salidas, notebooks y app, nombradas por sección de la P6. Avance: §10, §11, §12 y §16 (Santiago); §11 en Windows con Knox, modelos y ruteo reproducidos (Melanie, 2026-12-05); §16 niveles y calibración y §20 evaluación del ruteo y §10 prueba de la app, §17 clustering, §7 correlaciones, §20 SHAP y evaluación final con los criterios del acta y §18 Apriori y excepciones (Melanie, 2026-12-05); §6 huellas SHA-256, §10 diagramas vueltos a generar, índice por sección en `docs/evidencias/README.md` (Melanie, 2026-12-05). §19 libro y capturas de Tableau (Santiago, 2026-12-06). Capturas de la app Tomber (§10) y de la base en DBeaver (§11 a §13) y diagramas vueltos a generar sin piezas punteadas (Melanie, 2026-12-06): carpeta completa | Requisito de evidencia de la P6 | 2026-12-06 |
| 38 | Acta constitutiva final | Juan | Sección 4 de la P01 actualizada: objetivo v2, roles finales, plan real y riesgos | Entregable 2 | |
| 39 | Video Pecha Kucha | Todos | MP4 de máximo 7 minutos con demo de la app | Entregable 5 | |

## Cobertura de las tareas de minería de datos

| Tarea de minería (apuntes) | Tipo | Tareas del proyecto |
| --- | --- | --- |
| Clasificación | Predictiva | 16, 17 (línea base, logística, árbol con entropía, Random Forest, LightGBM) |
| Regresión | Predictiva | 11 (binomial negativa de conteos de reportes) |
| Clustering | Descriptiva | 14 (K-Means y DBSCAN sobre el cubo C5) |
| Reglas de asociación | Descriptiva | 15 (Apriori sobre el cubo C2) |
| Patrones secuenciales | Descriptiva | 10 (Knox: encharcamiento → falla en espacio y tiempo; regla encharcamiento → desazolve) |
| Detección de desviaciones | Predictiva | 29 (anomalías), 11 (subregistro), 33 (excepciones en cubos) |

| Etapa de KDD | Dónde está |
| --- | --- |
| 1 Limpieza | `sql/04_staging.sql`, `sql/07_calidad.sql` |
| 2 Integración | `sql/06_hechos_evento.sql`, `src/hechos_evento.py`, `src/capas.py` |
| 3 Selección | `sql/08_modelo_estrella.sql`, `sql/09_cubos_olap.sql` |
| 4 Transformación | `src/malla_h3.py`, `src/variables.py`, `src/modelado.py`, ColumnTransformer de `src/modelos.py` (t35) |
| 5 Minería | Tareas 10, 11, 14, 15, 16, 17, 33 |
| 6 Evaluación de patrones | `src/metricas.py`, `src/evaluar_ruteo.py`, tareas 18, 19, 22, 23, 34 |
| 7 Representación | Tareas 20, 24, figuras de `docs/figuras/` |

## Prioridades si no alcanza el tiempo

Núcleo que no se recorta: 17 → 19 → 21 → 24, más el clustering (14), que la Práctica 6 pide en §17. La 17, la 19 y la 21
ya están (con `predicciones.parquet` se volvió a correr `src/evaluar_ruteo.py`), y también la 24 y la 14; falta, al
final, `src/diagramas_arquitectura.py`.
Ya no hay tareas de minería pendientes: la 15, la 18, la 20, la 23, la 32 y la 33 se hicieron el 5 de diciembre.

## Waze

Se revisó el 5 de diciembre de 2026 si existe un conjunto de datos de Waze ya publicado para la Ciudad de México en
2023. No hay uno abierto: el portal de datos de la CDMX no publica alertas de Waze (el conjunto INFOVIAL de velocidades no
viene de Waze y cubre de 2016 a 2019), y los datos de Waze solo se obtienen por convenio en el programa Waze for Cities, del
que la SEMOVI es socia. El BID y el Banco Mundial los usan con esos convenios, pero no los publican. Por eso el historial
que ofreció el profesor es la única vía. Mientras tanto, el ruteo (t21) acepta eventos externos con el formato de las
alertas de Waze, así que el historial se puede conectar si llega, y en el reporte queda como trabajo futuro.
