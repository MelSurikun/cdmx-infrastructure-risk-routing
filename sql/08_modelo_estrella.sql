-- Modelo multidimensional en estrella (metodo de la Practica 03 aplicado al proyecto).
--   psql -U postgres -d cdmx_riesgo -f sql/08_modelo_estrella.sql
-- Requiere: sql/06, src/hechos_evento.py, src/capas.py y src/malla_h3.py (tablas geo.*).
-- La explicacion y el diagrama estan en modelos/modelo_estrella.md.
--
-- ETL: stg.hechos_evento (extraer) -> dimensiones con llave sustituta (transformar) -> dw.hechos_evento (cargar).
-- Grano de la tabla de hechos: un evento (un reporte SACMEX o una solicitud *0311).
-- Miembros especiales: id = -1 significa "sin dato" en cualquier dimension, asi ningun hecho queda sin llave.

\encoding UTF8

CREATE SCHEMA IF NOT EXISTS dw;
DROP TABLE IF EXISTS dw.hechos_evento, dw.dim_tiempo, dw.dim_hora, dw.dim_celda, dw.dim_colonia,
                     dw.dim_familia, dw.dim_canal, dw.dim_ubicacion CASCADE;

-- 1. Dimension tiempo (jerarquia: dia -> semana -> mes -> trimestre -> anio; y temporada) ----------------
CREATE TABLE dw.dim_tiempo AS
SELECT TO_CHAR(d, 'YYYYMMDD')::INT                             AS id_tiempo,
       d::DATE                                                AS fecha,
       EXTRACT(YEAR FROM d)::INT                              AS anio,
       EXTRACT(QUARTER FROM d)::INT                           AS trimestre,
       EXTRACT(MONTH FROM d)::INT                             AS mes,
       (ARRAY['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre',
              'octubre','noviembre','diciembre'])[EXTRACT(MONTH FROM d)::INT] AS nombre_mes,
       EXTRACT(WEEK FROM d)::INT                              AS semana_iso,
       EXTRACT(DAY FROM d)::INT                               AS dia_mes,
       EXTRACT(ISODOW FROM d)::INT                            AS dia_semana,     -- 1 lunes ... 7 domingo
       (ARRAY['lunes','martes','miercoles','jueves','viernes','sabado','domingo'])[EXTRACT(ISODOW FROM d)::INT] AS nombre_dia,
       EXTRACT(ISODOW FROM d) IN (6, 7)                       AS fin_de_semana,
       CASE WHEN EXTRACT(MONTH FROM d) BETWEEN 6 AND 9 THEN 'lluvias' ELSE 'secas' END AS temporada,
       d::DATE BETWEEN DATE '2023-04-12' AND DATE '2023-04-30' AS hueco_abril_sacmex,
       d::DATE BETWEEN DATE '2023-04-26' AND DATE '2023-04-30' AS hueco_abril_0311
FROM GENERATE_SERIES(DATE '2023-01-01', DATE '2023-12-31', INTERVAL '1 day') AS d;
ALTER TABLE dw.dim_tiempo ADD PRIMARY KEY (id_tiempo);

-- 2. Dimension hora (jerarquia: hora -> franja) ----------------------------------------------------------
CREATE TABLE dw.dim_hora AS
SELECT h AS id_hora, h AS hora,
       CASE WHEN h < 6 THEN 'madrugada' WHEN h < 12 THEN 'manana' WHEN h < 19 THEN 'tarde' ELSE 'noche' END AS franja
FROM GENERATE_SERIES(0, 23) AS h;
ALTER TABLE dw.dim_hora ADD PRIMARY KEY (id_hora);

-- 3. Dimension celda H3 (jerarquia: celda -> alcaldia -> ciudad; atributos de contexto) -------------------
CREATE TABLE dw.dim_celda AS
SELECT ROW_NUMBER() OVER (ORDER BY celda_h3)::INT AS id_celda,
       celda_h3, cve_mun, alcaldia, 'Ciudad de Mexico'::TEXT AS ciudad,
       lat, lon, area_km2, pob, densidad_pob, km_via, densidad_vial, pct_vias_primarias,
       pct_sin_internet, ids, estrato_ids,
       ROUND(peligro_inundacion::NUMERIC)::INT AS nivel_peligro_inundacion,
       (pct_area_urbana >= 50) AS celda_urbana
FROM geo.celdas_h3
UNION ALL
SELECT -1, NULL, NULL, 'sin dato', 'Ciudad de Mexico', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
       NULL, NULL, NULL, NULL, NULL;
ALTER TABLE dw.dim_celda ADD PRIMARY KEY (id_celda);
CREATE UNIQUE INDEX ON dw.dim_celda (celda_h3);

-- 4. Dimension colonia (jerarquia: colonia -> alcaldia -> ciudad) -----------------------------------------
-- Es una jerarquia geografica distinta de la celda: una celda cruza varias colonias.
CREATE TABLE dw.dim_colonia AS
SELECT ROW_NUMBER() OVER (ORDER BY cve_colonia)::INT AS id_colonia, cve_colonia, colonia,
       cve_mun, alcaldia_colonia AS alcaldia
FROM geo.colonias
UNION ALL
SELECT -1, NULL, 'sin dato', NULL, 'sin dato';
ALTER TABLE dw.dim_colonia ADD PRIMARY KEY (id_colonia);

-- 5. Dimension familia de falla (jerarquia: tipo original -> familia -> rol) -----------------------------
CREATE TABLE dw.dim_familia AS
SELECT ROW_NUMBER() OVER (ORDER BY familia)::INT AS id_familia, familia,
       CASE WHEN familia = 'encharcamiento' THEN 'primario'
            WHEN familia IN ('bache', 'coladera', 'desazolve', 'fuga', 'socavon') THEN 'secundario'
            WHEN familia = 'otra_drenaje' THEN 'secundario_fuera_objetivo'
            ELSE 'otro' END AS rol,
       CASE WHEN familia IN ('encharcamiento', 'fuga', 'socavon', 'otra_drenaje', 'desazolve', 'coladera')
            THEN 'agua_y_drenaje' WHEN familia = 'bache' THEN 'pavimento' ELSE 'otro' END AS sistema,
       familia IN ('bache', 'coladera', 'desazolve', 'fuga', 'socavon') AS en_variable_objetivo
FROM (SELECT DISTINCT familia FROM stg.hechos_evento) f;
ALTER TABLE dw.dim_familia ADD PRIMARY KEY (id_familia);

-- 6. Dimension canal (jerarquia: canal -> tipo de canal -> fuente) ----------------------------------------
CREATE TABLE dw.dim_canal AS
SELECT ROW_NUMBER() OVER (ORDER BY fuente, canal)::INT AS id_canal, fuente, canal,
       CASE
           WHEN canal ILIKE 'Redes Sociales%'                       THEN 'redes_sociales'
           WHEN canal IN ('PORTAL CIUDADANO SUAC', 'APP CDMX', 'SUAC') THEN 'digital'
           WHEN canal ILIKE 'INTEROPERABILIDAD%'                    THEN 'interoperabilidad'
           WHEN canal ILIKE 'OPERADOR TELEF%' OR canal ILIKE '%Call Center%' OR canal = 'Locatel folio'
                OR canal = 'Servicio de Atención Ciudadana'          THEN 'telefonico'
           WHEN canal = 'Medios de Comunicación'                    THEN 'medios'
           ELSE 'institucional'
       END AS tipo_canal
FROM (SELECT DISTINCT fuente, canal FROM stg.hechos_evento WHERE canal IS NOT NULL) c
UNION ALL
SELECT -1, 'sin dato', 'sin dato', 'sin dato';
ALTER TABLE dw.dim_canal ADD PRIMARY KEY (id_canal);

-- 7. Dimension de calidad de ubicacion --------------------------------------------------------------------
CREATE TABLE dw.dim_ubicacion (
    nivel_ubicacion SMALLINT PRIMARY KEY,
    descripcion     TEXT NOT NULL,
    tiene_celda     BOOLEAN NOT NULL,
    usada_en_modelo BOOLEAN NOT NULL
);
INSERT INTO dw.dim_ubicacion VALUES
    (1, 'coordenada dentro de la CDMX', TRUE,  TRUE),
    (2, 'punto representativo del codigo postal', TRUE, TRUE),
    (3, 'solo alcaldia declarada', FALSE, FALSE),
    (4, 'sin ubicacion', FALSE, FALSE);

-- 8. Tabla de hechos --------------------------------------------------------------------------------------
CREATE TABLE dw.hechos_evento AS
SELECT h.id_evento,
       TO_CHAR(h.fecha, 'YYYYMMDD')::INT                  AS id_tiempo,
       EXTRACT(HOUR FROM h.fecha_hora)::INT               AS id_hora,
       COALESCE(dc.id_celda, -1)                          AS id_celda,
       COALESCE(dl.id_colonia, -1)                        AS id_colonia,
       df.id_familia,
       COALESCE(dn.id_canal, -1)                          AS id_canal,
       h.nivel_ubicacion,
       h.fuente,                                          -- dimension degenerada
       h.id_origen,                                       -- dimension degenerada (linaje)
       h.cve_mun,                                         -- alcaldia del evento (tambien para niveles 3 sin celda)
       1                                                  AS n_eventos,
       CASE WHEN h.fecha_concluido >= h.fecha THEN h.fecha_concluido - h.fecha END AS dias_atencion,
       (h.fecha_concluido IS NOT NULL)                    AS concluido
FROM stg.hechos_evento h
JOIN dw.dim_familia df      ON df.familia = h.familia
LEFT JOIN dw.dim_celda dc   ON dc.celda_h3 = h.celda_h3
LEFT JOIN dw.dim_colonia dl ON dl.cve_colonia = h.cve_colonia
LEFT JOIN dw.dim_canal dn   ON dn.fuente = h.fuente AND dn.canal = h.canal;

ALTER TABLE dw.hechos_evento ADD PRIMARY KEY (id_evento);
ALTER TABLE dw.hechos_evento
    ADD FOREIGN KEY (id_tiempo)       REFERENCES dw.dim_tiempo,
    ADD FOREIGN KEY (id_hora)         REFERENCES dw.dim_hora,
    ADD FOREIGN KEY (id_celda)        REFERENCES dw.dim_celda,
    ADD FOREIGN KEY (id_colonia)      REFERENCES dw.dim_colonia,
    ADD FOREIGN KEY (id_familia)      REFERENCES dw.dim_familia,
    ADD FOREIGN KEY (id_canal)        REFERENCES dw.dim_canal,
    ADD FOREIGN KEY (nivel_ubicacion) REFERENCES dw.dim_ubicacion;
CREATE INDEX ON dw.hechos_evento (id_tiempo);
CREATE INDEX ON dw.hechos_evento (id_celda);
CREATE INDEX ON dw.hechos_evento (id_familia);
ANALYZE dw.hechos_evento;

-- 9. Vista desnormalizada para OLAP y tableros (equivale a olap.v_hechos de la P4) -----------------------
CREATE OR REPLACE VIEW dw.v_hechos AS
SELECT h.id_evento, h.fuente, h.nivel_ubicacion, h.n_eventos, h.dias_atencion, h.concluido,
       t.fecha, t.anio, t.trimestre, t.mes, t.nombre_mes, t.semana_iso, t.dia_semana, t.nombre_dia,
       t.fin_de_semana, t.temporada, t.hueco_abril_sacmex,
       hr.hora, hr.franja,
       c.celda_h3, COALESCE(c.alcaldia, a.alcaldia, 'sin dato') AS alcaldia, c.nivel_peligro_inundacion,
       c.estrato_ids, c.celda_urbana, c.km_via,
       l.colonia,
       f.familia, f.rol, f.sistema, f.en_variable_objetivo,
       n.canal, n.tipo_canal
FROM dw.hechos_evento h
JOIN dw.dim_tiempo t   USING (id_tiempo)
JOIN dw.dim_hora hr    USING (id_hora)
JOIN dw.dim_celda c    USING (id_celda)
JOIN dw.dim_colonia l  USING (id_colonia)
JOIN dw.dim_familia f  USING (id_familia)
JOIN dw.dim_canal n    USING (id_canal)
LEFT JOIN geo.alcaldias a ON a.cve_mun = h.cve_mun;

\echo '=== Validacion: el modelo conserva todos los eventos ==='
SELECT (SELECT COUNT(*) FROM stg.hechos_evento) AS staging,
       (SELECT COUNT(*) FROM dw.hechos_evento)  AS hechos,
       (SELECT COUNT(*) FROM dw.v_hechos)       AS vista,
       CASE WHEN (SELECT COUNT(*) FROM stg.hechos_evento) = (SELECT COUNT(*) FROM dw.v_hechos)
            THEN 'coincide' ELSE 'NO COINCIDE' END AS resultado;

SELECT 'dim_tiempo' AS dimension, COUNT(*) AS miembros FROM dw.dim_tiempo UNION ALL
SELECT 'dim_hora', COUNT(*) FROM dw.dim_hora UNION ALL
SELECT 'dim_celda', COUNT(*) FROM dw.dim_celda UNION ALL
SELECT 'dim_colonia', COUNT(*) FROM dw.dim_colonia UNION ALL
SELECT 'dim_familia', COUNT(*) FROM dw.dim_familia UNION ALL
SELECT 'dim_canal', COUNT(*) FROM dw.dim_canal UNION ALL
SELECT 'dim_ubicacion', COUNT(*) FROM dw.dim_ubicacion;
