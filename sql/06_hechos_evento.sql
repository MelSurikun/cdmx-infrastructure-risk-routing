-- S2 tarea 8 · Tabla integrada de eventos (contrato de la seccion 6.4 del documento de contexto).
-- Este script solo crea la tabla vacia; la llena src/hechos_evento.py porque los cruces espaciales
-- (punto en poligono, celda H3) se hacen con geopandas y h3 (la base no tiene PostGIS).
--   psql -U postgres -d cdmx_riesgo -f sql/06_hechos_evento.sql
--   python src/hechos_evento.py
--
-- Que entra:
--   SACMEX: todos los reportes de 2023 sin filas repetidas (stg.v_reportes_agua), todas las familias.
--   *0311:  solo los cuatro temas del proyecto (familia <> 'otro'): bache, desazolve, fuga, coladera.
-- nivel_ubicacion:
--   1 coordenada dentro del poligono de la CDMX
--   2 sin coordenada util, pero con codigo postal que existe en la capa de CP (se usa su punto representativo)
--   3 solo alcaldia declarada (sin celda H3)
--   4 sin ubicacion
-- lat y lon son las originales; lat_ubic y lon_ubic son las que se usan para asignar AGEB, colonia y celda.

\encoding UTF8

DROP TABLE IF EXISTS stg.hechos_evento CASCADE;
CREATE TABLE stg.hechos_evento (
    id_evento        BIGINT PRIMARY KEY,
    fuente           TEXT NOT NULL,          -- 'sacmex' o '0311'
    id_origen        TEXT NOT NULL,          -- id_stg (SACMEX) o id_folio (*0311)
    familia          TEXT NOT NULL,          -- encharcamiento, fuga, socavon, otra_drenaje, bache, desazolve, coladera, otro
    tipo_original    TEXT,                   -- reporte (SACMEX) o tema_solicitud (*0311)
    fecha_hora       TIMESTAMP NOT NULL,
    fecha            DATE NOT NULL,
    canal            TEXT,                   -- medio_recepcion (SACMEX) o tipo_de_entrada (*0311)
    lat              DOUBLE PRECISION,
    lon              DOUBLE PRECISION,
    nivel_ubicacion  SMALLINT NOT NULL,
    lat_ubic         DOUBLE PRECISION,
    lon_ubic         DOUBLE PRECISION,
    cve_mun          TEXT,                   -- clave de alcaldia (3 digitos)
    alcaldia         TEXT,
    cve_colonia      TEXT,
    colonia          TEXT,
    ageb             TEXT,
    cp               TEXT,
    celda_h3         TEXT,
    estatus          TEXT,                   -- solo *0311
    fecha_concluido  DATE,                   -- solo *0311
    hueco_abril      BOOLEAN NOT NULL,
    coord_en_cdmx    BOOLEAN NOT NULL        -- refina coord_valida del staging con el poligono real
);

-- Despues de cargar, crear indices (los crea src/hechos_evento.py al final):
-- CREATE INDEX ON stg.hechos_evento (fecha); CREATE INDEX ON stg.hechos_evento (celda_h3);
-- CREATE INDEX ON stg.hechos_evento (familia);
