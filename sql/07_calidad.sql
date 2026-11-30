-- Calidad de datos de la tabla integrada (metodo de la Practica 02 aplicado al proyecto).
--   psql -U postgres -d cdmx_riesgo -f sql/07_calidad.sql
-- Requiere sql/06 y src/hechos_evento.py. Nada se borra: las reglas quedan en la vista stg.v_anomalias,
-- que tambien alimenta una dimension de calidad si se quiere filtrar en los cubos.

\encoding UTF8

\echo '=== 1. Nulos y porcentaje por columna y fuente ==='
SELECT fuente,
       COUNT(*)                                                    AS filas,
       ROUND(100.0 * COUNT(*) FILTER (WHERE lat IS NULL OR lon IS NULL) / COUNT(*), 2)  AS pct_sin_coordenada,
       ROUND(100.0 * COUNT(*) FILTER (WHERE canal IS NULL) / COUNT(*), 2)               AS pct_sin_canal,
       ROUND(100.0 * COUNT(*) FILTER (WHERE cve_mun IS NULL) / COUNT(*), 2)             AS pct_sin_alcaldia,
       ROUND(100.0 * COUNT(*) FILTER (WHERE colonia IS NULL) / COUNT(*), 2)             AS pct_sin_colonia,
       ROUND(100.0 * COUNT(*) FILTER (WHERE ageb IS NULL) / COUNT(*), 2)                AS pct_sin_ageb,
       ROUND(100.0 * COUNT(*) FILTER (WHERE cp IS NULL) / COUNT(*), 2)                  AS pct_sin_cp,
       ROUND(100.0 * COUNT(*) FILTER (WHERE celda_h3 IS NULL) / COUNT(*), 2)            AS pct_sin_celda
FROM stg.hechos_evento
GROUP BY fuente;

\echo '=== 2. Nivel de ubicacion por fuente (1 coordenada, 2 CP, 3 alcaldia, 4 sin ubicacion) ==='
SELECT fuente, nivel_ubicacion, COUNT(*) AS eventos,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY fuente), 2) AS pct
FROM stg.hechos_evento GROUP BY 1, 2 ORDER BY 1, 2;

\echo '=== 3. Minimos, maximos y valores distintos ==='
SELECT fuente, MIN(fecha_hora) AS fecha_min, MAX(fecha_hora) AS fecha_max,
       MIN(lat) AS lat_min, MAX(lat) AS lat_max, MIN(lon) AS lon_min, MAX(lon) AS lon_max,
       COUNT(DISTINCT familia) AS familias, COUNT(DISTINCT canal) AS canales,
       COUNT(DISTINCT celda_h3) AS celdas, COUNT(DISTINCT colonia) AS colonias
FROM stg.hechos_evento GROUP BY fuente;

\echo '=== 4. Reglas entre atributos (vista stg.v_anomalias) ==='
CREATE OR REPLACE VIEW stg.v_anomalias AS
WITH s AS (SELECT * FROM stg.solicitudes_0311 WHERE familia <> 'otro'),
     h0311 AS (SELECT h.*, s.alcaldia_solicitud, s.codigo_postal_solicitud
               FROM stg.hechos_evento h JOIN s ON s.id_folio = h.id_origen WHERE h.fuente = '0311'),
     hsac AS (SELECT h.*, r.alcaldia_catalogo
              FROM stg.hechos_evento h JOIN stg.reportes_agua r ON r.id_stg::TEXT = h.id_origen WHERE h.fuente = 'sacmex'),
     cps AS (SELECT cp FROM geo.codigos_postales),
     reglas AS (
    SELECT '0311' AS fuente, 'fecha_concluido anterior a la fecha de solicitud' AS regla,
           COUNT(*) FILTER (WHERE fecha_concluido < fecha) AS registros, COUNT(*) AS universo FROM h0311
    UNION ALL
    SELECT '0311', 'estatus CERRADO o ATENDIDO sin fecha_concluido',
           COUNT(*) FILTER (WHERE estatus IN ('CERRADO', 'ATENDIDO') AND fecha_concluido IS NULL),
           COUNT(*) FILTER (WHERE estatus IN ('CERRADO', 'ATENDIDO')) FROM h0311
    UNION ALL
    SELECT '0311', 'estatus TURNADO o RECIBIDO con fecha_concluido',
           COUNT(*) FILTER (WHERE estatus IN ('TURNADO', 'RECIBIDO') AND fecha_concluido IS NOT NULL),
           COUNT(*) FILTER (WHERE estatus IN ('TURNADO', 'RECIBIDO')) FROM h0311
    UNION ALL
    SELECT '0311', 'mas de 365 dias entre solicitud y conclusion',
           COUNT(*) FILTER (WHERE fecha_concluido - fecha > 365), COUNT(*) FILTER (WHERE fecha_concluido IS NOT NULL) FROM h0311
    UNION ALL
    SELECT '0311', 'codigo postal de 5 digitos que no existe en la capa de CP',
           COUNT(*) FILTER (WHERE codigo_postal_solicitud ~ '^[0-9]{5}$' AND codigo_postal_solicitud NOT IN (SELECT cp FROM cps)),
           COUNT(*) FILTER (WHERE codigo_postal_solicitud ~ '^[0-9]{5}$') FROM h0311
    UNION ALL
    SELECT '0311', 'codigo postal declarado distinto al CP de la coordenada',
           COUNT(*) FILTER (WHERE nivel_ubicacion = 1 AND codigo_postal_solicitud ~ '^[0-9]{5}$' AND cp IS NOT NULL
                              AND codigo_postal_solicitud <> cp),
           COUNT(*) FILTER (WHERE nivel_ubicacion = 1 AND codigo_postal_solicitud ~ '^[0-9]{5}$' AND cp IS NOT NULL) FROM h0311
    UNION ALL
    SELECT '0311', 'codigo postal con menos de 5 digitos (cero inicial perdido u otro error)',
           COUNT(*) FILTER (WHERE codigo_postal_solicitud ~ '^[0-9]{1,4}$'), COUNT(*) FROM h0311
    UNION ALL
    SELECT 'sacmex', 'alcaldia del catalogo distinta a la alcaldia de la coordenada',
           COUNT(*) FILTER (WHERE nivel_ubicacion = 1 AND alcaldia_catalogo IS NOT NULL AND alcaldia_catalogo <> ''
                              AND alcaldia_catalogo <> alcaldia),
           COUNT(*) FILTER (WHERE nivel_ubicacion = 1 AND alcaldia_catalogo IS NOT NULL AND alcaldia_catalogo <> '') FROM hsac
    UNION ALL
    SELECT 'sacmex', 'coordenada dentro del rectangulo pero fuera del poligono de la CDMX',
           COUNT(*) FILTER (WHERE NOT coord_en_cdmx AND lat BETWEEN 19.0 AND 19.6 AND lon BETWEEN -99.4 AND -98.9),
           COUNT(*) FROM hsac
    UNION ALL
    SELECT 'sacmex', 'hora exacta 00:00:00 (posible hora centinela)',
           COUNT(*) FILTER (WHERE fecha_hora::TIME = TIME '00:00:00'), COUNT(*) FROM hsac
    UNION ALL
    SELECT fuente, 'evento dentro del hueco de captura de abril',
           COUNT(*) FILTER (WHERE hueco_abril), COUNT(*) FROM stg.hechos_evento GROUP BY fuente
)
SELECT fuente, regla, registros, universo, ROUND(100.0 * registros / NULLIF(universo, 0), 2) AS pct
FROM reglas;

SELECT * FROM stg.v_anomalias ORDER BY fuente, registros DESC;

\echo '=== 5. Atipicos: tiempo de atencion del *0311 (dias) por familia ==='
SELECT familia, COUNT(*) AS concluidas,
       PERCENTILE_CONT(0.5)  WITHIN GROUP (ORDER BY fecha_concluido - fecha) AS mediana,
       PERCENTILE_CONT(0.9)  WITHIN GROUP (ORDER BY fecha_concluido - fecha) AS p90,
       PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY fecha_concluido - fecha) AS p99,
       MAX(fecha_concluido - fecha) AS maximo
FROM stg.hechos_evento WHERE fuente = '0311' AND fecha_concluido >= fecha
GROUP BY familia ORDER BY familia;

\echo '=== 6. Atipico colectivo: celdas-dia con mas reportes (posibles reportes masivos de un mismo evento) ==='
SELECT celda_h3, fecha, familia, COUNT(*) AS reportes
FROM stg.hechos_evento WHERE celda_h3 IS NOT NULL
GROUP BY 1, 2, 3 ORDER BY reportes DESC LIMIT 10;
