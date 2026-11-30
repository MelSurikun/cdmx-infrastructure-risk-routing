# Análisis de cubos OLAP: preguntas de negocio y de minería de datos

Cubos: `sql/09_cubos_olap.sql` (vistas materializadas `dw.mv_c1` a `dw.mv_c8`).
Gráficas y código: `notebooks/03_cubos_olap.ipynb`. Modelo detrás: `modelos/modelo_multidimensional.md`.
Todas las cifras son de 2023 y se reconstruyen con `python src/actualizar_cubos.py`.

## Resumen

| # | Pregunta de negocio | Hallazgo principal | Cómo ayuda a automatizar | Pregunta de minería que abre |
| --- | --- | --- | --- | --- |
| C1 | ¿Qué alcaldías concentran más fallas por km de vía y cómo cambia en lluvias? | Coyoacán (21.4 por km), Cuauhtémoc (15.3) y GAM (13.7) encabezan; Iztapalapa queda en el lugar 15 por su sesgo de reporte. En lluvias, por mes, los encharcamientos se multiplican por 10.9 y los socavones por 2.6 | Ranking mensual para priorizar cuadrillas | Tipologías de zona por clustering (t14) |
| C2 | ¿Qué fallas aparecen juntas en la misma celda y semana? | Encharcamiento con otras fallas de drenaje (lift 2.12), coladera con desazolve (1.30), bache con coladera (1.20). La fuga está en el 68% de las canastas | Sugerir revisar las fallas que suelen acompañar a la reportada | Reglas de asociación Apriori (t15); el cubo ya es la tabla de transacciones |
| C3 | ¿Tras un día con muchos encharcamientos suben las fallas en los 3 días siguientes? | Después de días con más de 20 encharcamientos hay 1.48 veces más fallas; el desazolve 1.95 y otras de drenaje 2.29. En la celda o sus vecinas, la probabilidad de falla en 72 h sube de 22% a 50% (secas) y de 25% a 58% (lluvias) | Alerta al día siguiente de una tormenta | Prueba de Knox, H1 a H3 (t10); ventanas de las variables |
| C4 | ¿Qué canal reporta qué y con qué calidad de ubicación? | En el *0311 solo el canal digital trae coordenada (57.6%); telefónico e institucional nunca, la interoperabilidad casi nunca (3.3%) | Monitor de calidad por canal | Sesgo de reporte y faltantes MAR (t11) |
| C5 | ¿Qué celdas tienen fallas crónicas y cuáles esporádicas? | 765 celdas (42%) con falla en 10 o más meses concentran el 97.5% de las fallas | Lista de puntos crónicos para mantenimiento preventivo | Peso del historial; por qué la línea base es fuerte |
| C6 | ¿A qué hora y día se reporta cada familia? | El 42% de los encharcamientos se reporta de noche; el fin de semana tiene menos de la mitad de reportes que un día hábil | Turnos de atención | Variables de tiempo; evidencia de sesgo de reporte |
| C7 | ¿Coinciden las fallas con el peligro del Atlas de Inundaciones? | Desazolve 8.9 a 48.6 por km² y coladeras 6.5 a 27.3 del nivel 1 al 5; las fugas no siguen el patrón | Validación externa de los niveles de riesgo | ¿El modelo agrega algo al Atlas? |
| C8 | ¿Cuánto tarda en concluirse una solicitud *0311? | Mediana de 16 días y 63.6% concluidas; Magdalena Contreras 4 días, Tláhuac 46, Iztacalco solo 37.1% concluidas | Indicador de tiempo de respuesta | ¿Zonas desatendidas coinciden con riesgo alto? |

## Cómo se automatiza

1. Cuando el portal publica un nuevo corte, se reemplazan los CSV de `data/raw/` y se corren `sql/01` a `sql/05`.
2. `python src/actualizar_cubos.py` reconstruye en orden capas, `hechos_evento`, malla, calidad, estrella, cubos,
   lattice, tabla de modelado y prueba de fuga.
3. Si solo cambian los hechos, `python src/actualizar_cubos.py --solo-cubos` refresca las 8 vistas materializadas
   y vuelve a exportar los CSV de `data/processed/olap/`, que alimentan el tablero de Tableau.
4. Los cuboides que conviene tener materializados para el tablero los elige el greedy HRU
   (ver `modelos/modelo_multidimensional.md`): con 4 cuboides extra el costo de consulta baja 78%.

## Preguntas de minería de datos que salen de los cubos

1. **Clasificación (núcleo del proyecto).** ¿Qué celdas tendrán una falla en las próximas 72 horas? Los cubos C3
   y C5 muestran las dos fuerzas: la cronicidad de la celda y el efecto de un encharcamiento reciente.
2. **Clustering.** ¿Qué tipos de zona hay según su perfil de fallas (C1, C5, C7)? Por ejemplo "zona de baches
   crónicos", "zona inundable" o "zona de fugas".
3. **Reglas de asociación.** ¿Qué fallas se presentan juntas en la misma celda y semana (C2)?
4. **Análisis espacio temporal.** ¿El exceso de fallas tras un encharcamiento es mayor que lo esperado por azar
   y mayor después que antes (C3, prueba de Knox)? Si fuera igual antes y después, la explicación sería la lluvia
   como causa común y no un encadenamiento de fallas.
5. **Sesgo de reporte.** ¿Qué parte del patrón es propensión a reportar (C4, C6) y no falla real?

## Advertencias para el reporte

- Todo son reportes, no fallas medidas: un cubo con más eventos puede reflejar más gente que reporta.
- C3 es asociación, no causa.
- Coyoacán aparece arriba en casi todo; parte se debe a que el 59% de las fallas de sus celdas top viene del
  nivel 2 (código postal), que concentra reportes en un punto.
- Hay un atípico colectivo: 134 reportes de coladera en una celda el 13 de mayo, todos del Portal SUAC (ver
  `notebooks/01_eda.ipynb`). No se borra; la variable objetivo es binaria, así que no infla el modelo.
