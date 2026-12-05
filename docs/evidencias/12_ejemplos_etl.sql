-- S5 tarea 36 · Ejemplos del flujo ETL (sección 12 de la P6) con registros reales de 2023. Solo consulta.
-- Uso: psql -X -e -d cdmx_riesgo -f docs/evidencias/12_ejemplos_etl.sql > docs/evidencias/12_ejemplos_etl.txt

-- 1. Extracción: las dos tablas crudas son copia fiel de los CSV
SELECT 'raw.reportes_agua' AS tabla, COUNT(*) AS filas FROM raw.reportes_agua
UNION ALL
SELECT 'raw.solicitudes_0311', COUNT(*) FROM raw.solicitudes_0311
ORDER BY 1;

-- 2. Limpieza: una fila idéntica a otra anterior se marca, no se borra
SELECT id_stg, id_reporte, fecha_reporte, hora_reporte, reporte, fila_repetida
FROM stg.reportes_agua
WHERE id_stg IN (927, 928)
ORDER BY id_stg;

-- 2b. Filas repetidas por año con la regla de sql/04_staging.sql (stg solo guarda 2023)
WITH numeradas AS (
    SELECT r.fecha_reporte,
           ROW_NUMBER() OVER (
               PARTITION BY folio_incidente, fecha_registro_incidente, id_reporte, fecha_reporte,
                            hora_reporte, clasificacion, reporte, medio_recepcion,
                            alcaldia_catalogo, colonia_catalogo, longitud, latitud
               ORDER BY id_reporte) AS n_copia
    FROM raw.reportes_agua r
)
SELECT EXTRACT(YEAR FROM fecha_reporte)::INT AS anio,
       COUNT(*) FILTER (WHERE n_copia > 1) AS repetidas,
       COUNT(*) AS filas
FROM numeradas
GROUP BY 1
ORDER BY 1;

-- 2c. Hueco de captura de abril en SACMEX: mismas fechas de marzo y de abril
SELECT 'del 12 al 30 de marzo' AS periodo, COUNT(*) AS reportes
FROM stg.reportes_agua WHERE fecha_reporte BETWEEN DATE '2023-03-12' AND DATE '2023-03-30'
UNION ALL
SELECT 'del 12 al 30 de abril', COUNT(*)
FROM stg.reportes_agua WHERE fecha_reporte BETWEEN DATE '2023-04-12' AND DATE '2023-04-30'
ORDER BY 1 DESC;

-- 3. Transformación: el reporte SACMEX 65623 ya integrado, con familia, nivel de ubicación, alcaldía y celda H3
\x on
SELECT id_evento, fuente, id_origen, tipo_original, familia, fecha_hora,
       ROUND(lat::NUMERIC, 4) AS lat, ROUND(lon::NUMERIC, 4) AS lon, nivel_ubicacion, alcaldia, celda_h3
FROM stg.hechos_evento
WHERE id_evento = 118196;
\x off

-- 3b. Eventos integrados y porcentaje con celda H3
SELECT COUNT(*) AS eventos,
       ROUND(100.0 * AVG((celda_h3 IS NOT NULL)::INT), 2) AS pct_con_celda
FROM stg.hechos_evento;

-- 4. Carga: el mismo evento en la tabla de hechos, con sus llaves sustitutas
SELECT h.id_evento, h.id_tiempo, h.id_hora, h.id_celda, c.celda_h3, h.id_familia, f.familia
FROM dw.hechos_evento h
JOIN dw.dim_familia f USING (id_familia)
JOIN dw.dim_celda c USING (id_celda)
WHERE h.id_evento = 118196;

-- 5. Validación de la carga: staging, hechos y vista desnormalizada tienen los mismos eventos
SELECT (SELECT COUNT(*) FROM stg.hechos_evento) AS stg_hechos_evento,
       (SELECT COUNT(*) FROM dw.hechos_evento)  AS dw_hechos_evento,
       (SELECT COUNT(*) FROM dw.v_hechos)       AS dw_v_hechos;
