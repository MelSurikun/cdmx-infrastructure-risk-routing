# Diccionario de variables de la tabla de modelado

Archivo: `data/processed/modelado.parquet` (lo genera `python src/modelado.py`).
Una fila por celda H3 de resolución 8 y día t, del 1 de enero al 28 de diciembre de 2023:
1,809 celdas × 362 días = 654,858 filas.

Reglas comunes:

- Solo cuentan los eventos con nivel de ubicación 1 (coordenada) o 2 (código postal); se cambia en
  `NIVELES_UBICACION_OBJETIVO` de `src/config.py`.
- Las ventanas "de N días" incluyen el día t: van de t−N+1 a t. **Ninguna variable usa fechas posteriores a t**;
  lo comprueba `python src/validar_fuga.py` recalculando todo con los datos cortados en t.
- "Vecinas" son las 6 celdas del anillo k = 1 de H3, sin contar la celda misma.
- Las fórmulas están en `src/variables.py`.

## Identificadores y control

| Variable | Tipo | Fórmula o significado | Fuente |
| --- | --- | --- | --- |
| `celda_h3` | texto | Celda H3 resolución 8 | `celdas_h3.parquet` |
| `fecha` | fecha | Día t | calendario 2023 |
| `y` | 0/1 | 1 si `n_fallas_72h` > 0 (variable objetivo, sección 5.2) | hechos_evento |
| `n_fallas_72h` | conteo | Fallas de familia bache, coladera, desazolve, fuga o socavón en la celda en los días t+1 a t+3 | hechos_evento (ambas fuentes) |
| `particion` | texto | `entrenamiento` si t ≤ 31 jul, `prueba` si no (sección 5.4) | config |
| `en_hueco_abril` | 0/1 | La ventana [t, t+3] toca el hueco de captura del 12 al 30 de abril | config |
| `historia_completa` | 0/1 | t tiene al menos 90 días de historia (desde el 31 de marzo) | config |

## Evento reciente (encharcamientos)

| Variable | Fórmula | Fuente |
| --- | --- | --- |
| `ench_celda_1d`, `_3d`, `_7d` | Encharcamientos en la celda en los últimos 1, 3 y 7 días | SACMEX |
| `ench_vecinas_1d`, `_3d`, `_7d` | Encharcamientos en las 6 celdas vecinas en los últimos 1, 3 y 7 días | SACMEX |

Las ventanas 1, 3 y 7 son el punto de partida. La prueba de Knox (t10) encontró el exceso de fallas a menos de 500 m
y sobre todo en las 24 horas siguientes al encharcamiento, que ya quedan dentro de `ench_celda_1d` y
`ench_vecinas_1d`, así que las ventanas se dejan igual.

## Historial

| Variable | Fórmula | Fuente |
| --- | --- | --- |
| `hist_<familia>_30d`, `hist_<familia>_90d` | Eventos de la familia en la celda en los últimos 30 y 90 días; familia = bache, coladera, desazolve, fuga, socavon, otra_drenaje, encharcamiento | ambas |
| `fallas_7d` | Fallas de las 5 familias objetivo en la celda en los últimos 7 días | ambas |
| `fallas_vecinas_7d`, `fallas_vecinas_30d` | Lo mismo en las 6 celdas vecinas, 7 y 30 días | ambas |
| `dias_desde_ultima_falla` | Días desde la última falla objetivo en la celda (0 si hubo el día t; 365 si nunca) | ambas |

En enero a marzo las ventanas de 90 días están incompletas (no se cargó 2022); por eso existe `historia_completa`.

## Lluvia (aproximación)

| Variable | Fórmula | Fuente |
| --- | --- | --- |
| `ench_ciudad_1d`, `ench_ciudad_3d` | Encharcamientos en toda la ciudad el día t y en los últimos 3 días (mismo valor para todas las celdas) | SACMEX |

Se reemplaza por precipitación de REDMET o del SMN si se aprueba esa fuente.

## Tiempo

| Variable | Fórmula |
| --- | --- |
| `mes` | 1 a 12 |
| `dia_semana` | 0 lunes a 6 domingo |
| `temporada_lluvias` | 1 si el mes está entre junio y septiembre |

## Contexto físico y social de la celda (no cambian con el día)

| Variable | Fórmula | Fuente |
| --- | --- | --- |
| `peligro_inundacion` | Promedio del nivel de peligro (1 muy bajo a 5 muy alto) de las AGEB, ponderado por el área de cada AGEB dentro de la celda | Atlas de Riesgo, Inundaciones |
| `peligro_inundacion_max` | Nivel máximo de las AGEB que tocan la celda | Atlas de Riesgo |
| `km_via` | Km de vía para autos con centro en la celda (cada calle de doble sentido se cuenta una vez) | OpenStreetMap |
| `densidad_vial` | `km_via` / área de la celda (km por km²) | OpenStreetMap |
| `pct_vias_primarias` | % de `km_via` en vías motorway, trunk o primary | OpenStreetMap |
| `pob` | Población 2020: suma de la población de cada AGEB por la fracción de su área dentro de la celda | Censo 2020 |
| `densidad_pob` | `pob` / área de la celda | Censo 2020 |
| `pct_sin_internet` | 100 − % de viviendas con internet, promedio ponderado por población | Censo 2020 |
| `ids` | Índice de Desarrollo Social, promedio ponderado por población | IDS 2020 (EVALÚA) |
| `pct_area_urbana` | % del área de la celda cubierta por AGEB urbanas | Censo 2020 |
| `factor_subregistro` | Propensión relativa a reportar por el perfil social de la celda: exp(b_ids · z_ids + b_internet · z_internet) de la binomial negativa de reportes del *0311 (ene a jul), normalizada a media 1. Menor a 1 = la celda reporta menos que el promedio por su perfil social | `src/sesgo_reporte.py` (t11) |

Las celdas sin AGEB urbana (suelo de conservación) quedan con `peligro_inundacion`, `ids` y `pct_sin_internet`
vacíos; el modelo los imputa con la mediana del entrenamiento. `factor_subregistro` también queda vacío en esas celdas
y en las de menos de 100 habitantes.

## Variables que agrega `src/modelos.py` (t17)

No están en `modelado.parquet`: `src/modelos.py` las calcula al cargar la tabla y `python src/modelos.py
--validar-fuga` comprueba en 8 fechas de corte que solo usan información hasta t.

| Variable | Fórmula | Fuente |
| --- | --- | --- |
| `tasa_hist_celda` | Proporción de días s ≤ t−3 con y = 1 en la celda (la ventana de y_s termina en s+3 ≤ t), suavizada hacia la tasa de toda la ciudad con un peso de 30 días: (k + 30 p0) / (n + 30) | hechos_evento |
| `tasa_hist_vecinas` | Lo mismo con las 6 celdas vecinas juntas | hechos_evento |
| `dias_con_falla_30d` | Días de los últimos 30 (t−29 a t) con al menos una falla objetivo en la celda | hechos_evento |

Los modelos de t17 no usan `mes`: agosto a diciembre nunca aparecen en el entrenamiento, así que la estacionalidad
entra con `temporada_lluvias` y con los encharcamientos recientes.

## Pendiente

| Variable | Tarea | Descripción |
| --- | --- | --- |
| Waze | t13 | Alertas de inundación y baches, si llega a tiempo |
