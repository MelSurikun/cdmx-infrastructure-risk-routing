"""S2 tarea 8 · Llena stg.hechos_evento y data/processed/hechos_evento.parquet.

Une SACMEX y *0311, asigna nivel de ubicacion, alcaldia, colonia, AGEB, codigo postal y celda H3.
Requiere haber corrido sql/01 a sql/06 y src/capas.py.

Uso: python src/hechos_evento.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bd  # noqa: E402
import config as cfg  # noqa: E402
from capas import normalizar  # noqa: E402

CONSULTA_SACMEX = """
SELECT 'sacmex' AS fuente, id_stg::TEXT AS id_origen, familia, reporte AS tipo_original, fecha_hora,
       medio_recepcion AS canal, latitud AS lat, longitud AS lon, NULL::TEXT AS cp_declarado,
       alcaldia_catalogo AS alcaldia_declarada, NULL::TEXT AS estatus, NULL::DATE AS fecha_concluido, hueco_abril
FROM stg.v_reportes_agua
"""

CONSULTA_0311 = """
SELECT '0311' AS fuente, id_folio AS id_origen, familia, tema_solicitud AS tipo_original, fecha_hora,
       tipo_de_entrada AS canal, latitud AS lat, longitud AS lon, codigo_postal_solicitud AS cp_declarado,
       NULLIF(TRIM(alcaldia_solicitud), '') AS alcaldia_declarada, estatus, fecha_concluido, hueco_abril
FROM stg.solicitudes_0311
WHERE familia <> 'otro'
"""


def unir_poligonos(puntos: gpd.GeoDataFrame, capa: gpd.GeoDataFrame, columnas: list[str]) -> pd.DataFrame:
    """Punto en poligono; si un punto cae en dos poligonos (bordes) se queda el primero."""
    j = gpd.sjoin(puntos[["geometry"]], capa[columnas + ["geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated(keep="first")]
    return j[columnas]


def main() -> None:
    eventos = pd.concat([bd.leer(CONSULTA_SACMEX), bd.leer(CONSULTA_0311)], ignore_index=True)
    eventos = eventos.sort_values(["fecha_hora", "fuente", "id_origen"]).reset_index(drop=True)
    eventos["fecha_hora"] = pd.to_datetime(eventos["fecha_hora"])
    eventos["fecha"] = eventos["fecha_hora"].dt.normalize()
    print(f"Eventos leidos: {len(eventos):,}")

    alc = gpd.read_parquet(cfg.DIR_CAPAS / "alcaldias.parquet")
    col = gpd.read_parquet(cfg.DIR_CAPAS / "colonias.parquet")
    cps = gpd.read_parquet(cfg.DIR_CAPAS / "codigos_postales.parquet")
    agb = gpd.read_parquet(cfg.DIR_CAPAS / "ageb.parquet")

    # Nivel 1: coordenada dentro del poligono de la CDMX
    con_coord = eventos["lat"].notna() & eventos["lon"].notna() & (eventos["lat"] != 0) & (eventos["lon"] != 0)
    puntos = gpd.GeoDataFrame(eventos.loc[con_coord, []],
                              geometry=gpd.points_from_xy(eventos.loc[con_coord, "lon"], eventos.loc[con_coord, "lat"]),
                              crs=cfg.CRS_GEO)
    dentro = unir_poligonos(puntos, alc, ["cve_mun"])["cve_mun"].notna()
    eventos["coord_en_cdmx"] = False
    eventos.loc[dentro[dentro].index, "coord_en_cdmx"] = True

    # Nivel 2: codigo postal declarado que existe en la capa de CP
    cp_decl = eventos["cp_declarado"].astype("string").str.strip()
    cp_decl = cp_decl.where(cp_decl.str.fullmatch(r"\d{4,5}", na=False)).str.zfill(5)
    rep = cps.set_index("cp")[["lat_rep", "lon_rep"]]
    cp_existe = cp_decl.isin(rep.index)

    nivel = np.select(
        [eventos["coord_en_cdmx"], cp_existe, eventos["alcaldia_declarada"].notna()], [1, 2, 3], default=4)
    eventos["nivel_ubicacion"] = nivel.astype("int16")
    eventos["lat_ubic"] = np.where(nivel == 1, eventos["lat"], np.nan)
    eventos["lon_ubic"] = np.where(nivel == 1, eventos["lon"], np.nan)
    es2 = nivel == 2
    eventos.loc[es2, "lat_ubic"] = rep.loc[cp_decl[es2], "lat_rep"].to_numpy()
    eventos.loc[es2, "lon_ubic"] = rep.loc[cp_decl[es2], "lon_rep"].to_numpy()

    # Cruces espaciales con el punto usado (niveles 1 y 2)
    ubic = eventos["lat_ubic"].notna()
    pts = gpd.GeoDataFrame(eventos.loc[ubic, []],
                           geometry=gpd.points_from_xy(eventos.loc[ubic, "lon_ubic"], eventos.loc[ubic, "lat_ubic"]),
                           crs=cfg.CRS_GEO)
    for capa, columnas in [(alc, ["cve_mun", "alcaldia"]), (col, ["cve_colonia", "colonia"]),
                           (agb, ["ageb"]), (cps, ["cp"])]:
        res = unir_poligonos(pts, capa, columnas)
        for c in columnas:
            eventos.loc[res.index, c] = res[c]
    # El CP declarado manda en el nivel 2 (el punto representativo cae dentro de ese CP)
    eventos.loc[es2, "cp"] = cp_decl[es2]

    # Nivel 3: alcaldia declarada (texto) a clave
    nombre_a_cve = dict(zip(alc["alcaldia_norm"], alc["cve_mun"]))
    nombre_a_txt = dict(zip(alc["alcaldia_norm"], alc["alcaldia"]))
    es3 = nivel == 3
    norm = eventos.loc[es3, "alcaldia_declarada"].map(normalizar)
    eventos.loc[es3, "cve_mun"] = norm.map(nombre_a_cve)
    eventos.loc[es3, "alcaldia"] = norm.map(nombre_a_txt)

    eventos["celda_h3"] = None
    eventos.loc[ubic, "celda_h3"] = [h3.latlng_to_cell(la, lo, cfg.RES_H3)
                                     for la, lo in zip(eventos.loc[ubic, "lat_ubic"], eventos.loc[ubic, "lon_ubic"])]

    eventos["id_evento"] = np.arange(1, len(eventos) + 1)
    columnas = ["id_evento", "fuente", "id_origen", "familia", "tipo_original", "fecha_hora", "fecha", "canal",
                "lat", "lon", "nivel_ubicacion", "lat_ubic", "lon_ubic", "cve_mun", "alcaldia", "cve_colonia",
                "colonia", "ageb", "cp", "celda_h3", "estatus", "fecha_concluido", "hueco_abril", "coord_en_cdmx"]
    hechos = eventos[columnas].copy()
    hechos["fecha"] = hechos["fecha"].dt.date

    cfg.DIR_PROCESSED.mkdir(parents=True, exist_ok=True)
    hechos.to_parquet(cfg.ARCH_HECHOS, index=False)
    bd.ejecutar_archivo(cfg.DIR_SQL / "06_hechos_evento.sql")
    bd.copiar(hechos, "stg.hechos_evento")
    bd.ejecutar("CREATE INDEX ON stg.hechos_evento (fecha); CREATE INDEX ON stg.hechos_evento (celda_h3); "
                "CREATE INDEX ON stg.hechos_evento (familia); ANALYZE stg.hechos_evento;")

    print(f"Guardado {cfg.ARCH_HECHOS.relative_to(cfg.RAIZ)} y stg.hechos_evento ({len(hechos):,} filas)\n")
    resumen = pd.crosstab([hechos["fuente"], hechos["familia"]], hechos["nivel_ubicacion"], margins=True)
    print("Eventos por fuente, familia y nivel de ubicacion:\n", resumen.to_string())
    print(f"\nCon celda H3: {hechos['celda_h3'].notna().mean():.2%}; "
          f"SACMEX con coordenada fuera del poligono: {((hechos.fuente == 'sacmex') & ~hechos.coord_en_cdmx).sum():,}")


if __name__ == "__main__":
    main()
