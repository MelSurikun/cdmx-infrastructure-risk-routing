-- Cubos OLAP que responden las preguntas de negocio (metodo de la Practica 04 aplicado al proyecto).
--   psql -U postgres -d cdmx_riesgo -f sql/09_cubos_olap.sql
-- Requiere sql/08_modelo_estrella.sql. Cada cubo es una vista materializada en dw (se refresca con
-- src/actualizar_cubos.py cuando llega un nuevo corte del portal). La lectura de cada cubo esta en
-- docs/analisis_cubos.md y notebooks/03_cubos_olap.ipynb. La lattice completa la genera src/lattice_olap.py.

\encoding UTF8

DROP MATERIALIZED VIEW IF EXISTS dw.mv_c1_fallas_alcaldia_mes, dw.mv_c2_coocurrencia_celda_semana,
    dw.mv_c3_desfase_encharcamiento, dw.mv_c4_canal_calidad, dw.mv_c5_cronicidad_celda, dw.mv_c6_hora_dia,
    dw.mv_c7_peligro_familia, dw.mv_c8_atencion CASCADE;

-- C1. Que alcaldias concentran mas fallas por km de via y como cambia en temporada de lluvias.
--     Dimensiones: alcaldia x temporada x mes x familia (ROLLUP por la jerarquia mes -> temporada -> total).
CREATE MATERIALIZED VIEW dw.mv_c1_fallas_alcaldia_mes AS
WITH km AS (SELECT alcaldia, SUM(km_via) AS km_via FROM dw.dim_celda WHERE id_celda > 0 GROUP BY alcaldia)
SELECT COALESCE(v.alcaldia, 'TOTAL') AS alcaldia,
       COALESCE(v.temporada, 'TOTAL') AS temporada,
       v.mes, COALESCE(v.familia, 'TOTAL') AS familia,
       SUM(v.n_eventos) AS eventos,
       ROUND((SUM(v.n_eventos) / NULLIF(MAX(km.km_via), 0))::NUMERIC, 3) AS eventos_por_km,
       GROUPING(v.alcaldia, v.temporada, v.mes, v.familia) AS nivel_agregacion
FROM dw.v_hechos v LEFT JOIN km ON km.alcaldia = v.alcaldia
WHERE v.rol IN ('primario', 'secundario')
GROUP BY GROUPING SETS ((v.alcaldia, v.temporada, v.mes, v.familia), (v.alcaldia, v.temporada, v.familia),
                        (v.alcaldia, v.familia), (v.alcaldia), (v.familia), ());

-- C2. Que fallas aparecen juntas en la misma celda y semana (transacciones para reglas de asociacion).
CREATE MATERIALIZED VIEW dw.mv_c2_coocurrencia_celda_semana AS
SELECT celda_h3, semana_iso, ARRAY_AGG(DISTINCT familia ORDER BY familia) AS familias,
       COUNT(DISTINCT familia) AS n_familias, SUM(n_eventos) AS eventos
FROM dw.v_hechos
WHERE celda_h3 IS NOT NULL AND nivel_ubicacion IN (1, 2) AND familia <> 'otro'
GROUP BY celda_h3, semana_iso;

-- C3. Despues de un dia con muchos encharcamientos, suben las fallas secundarias en los 3 dias siguientes?
--     Cubo dia x familia con desfase: fallas de cada familia en t+1 a t+3 segun el tercil de encharcamientos en t.
CREATE MATERIALIZED VIEW dw.mv_c3_desfase_encharcamiento AS
WITH diario AS (
    SELECT t.fecha, f.familia, COALESCE(SUM(h.n_eventos), 0) AS eventos
    FROM dw.dim_tiempo t CROSS JOIN (SELECT DISTINCT familia FROM dw.dim_familia WHERE rol <> 'otro') f
    LEFT JOIN dw.v_hechos h ON h.fecha = t.fecha AND h.familia = f.familia
    WHERE NOT t.hueco_abril_sacmex
    GROUP BY t.fecha, f.familia),
ench AS (SELECT fecha, eventos AS ench_t FROM diario WHERE familia = 'encharcamiento'),
grupo AS (SELECT fecha, ench_t,
                 CASE WHEN ench_t = 0 THEN '0 sin encharcamientos'
                      WHEN ench_t <= 5 THEN '1 de 1 a 5'
                      WHEN ench_t <= 20 THEN '2 de 6 a 20'
                      ELSE '3 mas de 20' END AS dias_tipo
          FROM ench),
siguiente AS (
    SELECT g.fecha, g.dias_tipo, d.familia, SUM(d.eventos) AS fallas_3d
    FROM grupo g JOIN diario d ON d.fecha > g.fecha AND d.fecha <= g.fecha + 3
    WHERE d.familia <> 'encharcamiento' AND g.fecha <= DATE '2023-12-28'
    GROUP BY g.fecha, g.dias_tipo, d.familia)
SELECT dias_tipo, familia, COUNT(*) AS dias, ROUND(AVG(fallas_3d), 1) AS fallas_promedio_3d_siguientes
FROM siguiente GROUP BY CUBE (dias_tipo, familia);

-- C4. Que canal reporta que, donde y con que calidad de ubicacion (monitor de calidad y sesgo de reporte).
CREATE MATERIALIZED VIEW dw.mv_c4_canal_calidad AS
SELECT fuente, tipo_canal, canal, alcaldia, familia,
       SUM(n_eventos) AS eventos,
       ROUND(100.0 * COALESCE(SUM(n_eventos) FILTER (WHERE nivel_ubicacion = 1), 0) / SUM(n_eventos), 1) AS pct_con_coordenada,
       ROUND(100.0 * COALESCE(SUM(n_eventos) FILTER (WHERE nivel_ubicacion = 2), 0) / SUM(n_eventos), 1) AS pct_solo_cp,
       ROUND(100.0 * COALESCE(SUM(n_eventos) FILTER (WHERE nivel_ubicacion >= 3), 0) / SUM(n_eventos), 1) AS pct_sin_celda,
       GROUPING(fuente, tipo_canal, canal, alcaldia, familia) AS nivel_agregacion
FROM dw.v_hechos
GROUP BY GROUPING SETS ((fuente, tipo_canal, canal), (fuente, tipo_canal, canal, familia),
                        (fuente, tipo_canal, alcaldia), (fuente, tipo_canal), (fuente));

-- C5. Que celdas tienen fallas cronicas (casi todos los meses) y cuales esporadicas.
CREATE MATERIALIZED VIEW dw.mv_c5_cronicidad_celda AS
WITH m AS (
    SELECT c.celda_h3, c.alcaldia, t.mes, COALESCE(SUM(h.n_eventos), 0) AS fallas
    FROM dw.dim_celda c CROSS JOIN (SELECT DISTINCT mes FROM dw.dim_tiempo) t
    LEFT JOIN dw.v_hechos h ON h.celda_h3 = c.celda_h3 AND h.mes = t.mes AND h.en_variable_objetivo
                            AND h.nivel_ubicacion IN (1, 2)
    WHERE c.id_celda > 0
    GROUP BY c.celda_h3, c.alcaldia, t.mes)
SELECT celda_h3, alcaldia, SUM(fallas) AS fallas_anio,
       COUNT(*) FILTER (WHERE fallas > 0) AS meses_con_falla,
       ROUND((STDDEV_POP(fallas) / NULLIF(AVG(fallas), 0))::NUMERIC, 2) AS coef_variacion,
       CASE WHEN COUNT(*) FILTER (WHERE fallas > 0) >= 10 THEN 'cronica'
            WHEN COUNT(*) FILTER (WHERE fallas > 0) >= 6  THEN 'recurrente'
            WHEN COUNT(*) FILTER (WHERE fallas > 0) >= 1  THEN 'esporadica'
            ELSE 'sin fallas' END AS tipo
FROM m GROUP BY celda_h3, alcaldia;

-- C6. A que hora y dia de la semana se reporta cada familia (planeacion de turnos).
CREATE MATERIALIZED VIEW dw.mv_c6_hora_dia AS
SELECT fuente, familia, dia_semana, nombre_dia, hora, franja, SUM(n_eventos) AS eventos
FROM dw.v_hechos WHERE rol <> 'otro'
GROUP BY fuente, familia, dia_semana, nombre_dia, hora, franja;

-- C7. Coinciden las fallas con el nivel de peligro del Atlas de Inundaciones?
CREATE MATERIALIZED VIEW dw.mv_c7_peligro_familia AS
WITH area AS (SELECT nivel_peligro_inundacion, COUNT(*) AS celdas, SUM(area_km2) AS km2, SUM(km_via) AS km_via
              FROM dw.dim_celda WHERE id_celda > 0 AND nivel_peligro_inundacion IS NOT NULL
              GROUP BY nivel_peligro_inundacion)
SELECT a.nivel_peligro_inundacion, f.familia, a.celdas, ROUND(a.km2::NUMERIC, 1) AS km2,
       COUNT(h.id_evento) AS eventos,
       ROUND((COUNT(h.id_evento) / a.km2)::NUMERIC, 1) AS eventos_por_km2,
       ROUND((COUNT(h.id_evento) / NULLIF(a.km_via, 0))::NUMERIC, 2) AS eventos_por_km_via
FROM area a CROSS JOIN (SELECT familia FROM dw.dim_familia WHERE rol IN ('primario', 'secundario')) f
LEFT JOIN dw.v_hechos h ON h.nivel_peligro_inundacion = a.nivel_peligro_inundacion AND h.familia = f.familia
GROUP BY a.nivel_peligro_inundacion, f.familia, a.celdas, a.km2, a.km_via;

-- C8. Cuanto tarda en concluirse una solicitud *0311 por alcaldia y familia.
CREATE MATERIALIZED VIEW dw.mv_c8_atencion AS
SELECT COALESCE(alcaldia, 'TOTAL') AS alcaldia, COALESCE(familia, 'TOTAL') AS familia,
       COUNT(*) AS solicitudes,
       ROUND(100.0 * COUNT(*) FILTER (WHERE concluido) / COUNT(*), 1) AS pct_concluidas,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY dias_atencion) AS mediana_dias,
       PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY dias_atencion) AS p90_dias
FROM dw.v_hechos WHERE fuente = '0311'
GROUP BY CUBE (alcaldia, familia);

\echo '=== Filas por cubo ==='
SELECT 'C1' AS cubo, COUNT(*) FROM dw.mv_c1_fallas_alcaldia_mes UNION ALL
SELECT 'C2', COUNT(*) FROM dw.mv_c2_coocurrencia_celda_semana UNION ALL
SELECT 'C3', COUNT(*) FROM dw.mv_c3_desfase_encharcamiento UNION ALL
SELECT 'C4', COUNT(*) FROM dw.mv_c4_canal_calidad UNION ALL
SELECT 'C5', COUNT(*) FROM dw.mv_c5_cronicidad_celda UNION ALL
SELECT 'C6', COUNT(*) FROM dw.mv_c6_hora_dia UNION ALL
SELECT 'C7', COUNT(*) FROM dw.mv_c7_peligro_familia UNION ALL
SELECT 'C8', COUNT(*) FROM dw.mv_c8_atencion;

\echo '=== Cuadre: el total de nivel 0 de C1 es igual al conteo de la tabla de hechos (familias primaria y secundarias) ==='
SELECT (SELECT eventos FROM dw.mv_c1_fallas_alcaldia_mes WHERE nivel_agregacion = 15) AS total_cubo,
       (SELECT COUNT(*) FROM dw.v_hechos WHERE rol IN ('primario', 'secundario')) AS total_hechos;
