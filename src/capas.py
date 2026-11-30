"""S1 tarea 4 · Prepara las capas geograficas y de contexto y las carga a PostgreSQL (esquema geo).

Entradas: data/raw/capas/ (ver src/descargar_capas.py).
Salidas:
    data/processed/capas/alcaldias.parquet, colonias.parquet, codigos_postales.parquet, ageb.parquet
    PostgreSQL: geo.alcaldias, geo.colonias, geo.codigos_postales, geo.ageb (atributos + geometria en WKT)

La base no tiene PostGIS instalado, asi que la geometria se guarda como texto WKT en la columna geom_wkt
(se convierte con ST_GeomFromText(geom_wkt, 4326) si despues se instala PostGIS). Los cruces espaciales
se hacen en Python con geopandas.

Uso: python src/capas.py
"""

from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bd  # noqa: E402
import config as cfg  # noqa: E402

ETIQUETAS_PELIGRO = {1: "muy bajo", 2: "bajo", 3: "medio", 4: "alto", 5: "muy alto"}


def normalizar(texto) -> str | None:
    """Mayusculas sin acentos ni espacios extra, para comparar nombres de distintas fuentes."""
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return None
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    t = " ".join(t.upper().replace(".", " ").split())
    return t or None


def alcaldias() -> gpd.GeoDataFrame:
    g = gpd.read_file(cfg.DIR_CAPAS_RAW / "alcaldias" / "alcaldias.geojson").to_crs(cfg.CRS_GEO)
    g = g.rename(columns={"CVEGEO": "cvegeo", "CVE_MUN": "cve_mun", "NOMGEO": "alcaldia"})
    g["alcaldia_norm"] = g["alcaldia"].map(normalizar)
    return g[["cvegeo", "cve_mun", "alcaldia", "alcaldia_norm", "geometry"]]


def colonias() -> gpd.GeoDataFrame:
    g = gpd.read_file(cfg.DIR_CAPAS_RAW / "colonias" / "colonias.geojson").to_crs(cfg.CRS_GEO)
    g = g.rename(columns={"CVEUT": "cve_colonia", "NOMUT": "colonia", "NOMDT": "alcaldia_colonia"})
    g["cve_mun"] = g["CVEDT"].astype(int).map("{:03d}".format)
    return g[["cve_colonia", "colonia", "cve_mun", "alcaldia_colonia", "geometry"]]


def codigos_postales() -> gpd.GeoDataFrame:
    g = gpd.read_file(cfg.DIR_CAPAS_RAW / "codigos_postales" / "codigos_postales.geojson").to_crs(cfg.CRS_GEO)
    g = g.rename(columns={"d_cp": "cp"})
    g["cp"] = g["cp"].astype(str).str.zfill(5)
    # Punto representativo: siempre cae dentro del poligono (el centroide puede caer fuera)
    rep = g.to_crs(cfg.CRS_METROS).representative_point().to_crs(cfg.CRS_GEO)
    g["lat_rep"], g["lon_rep"] = rep.y, rep.x
    g["area_km2"] = g.to_crs(cfg.CRS_METROS).area / 1e6
    return g[["cp", "lat_rep", "lon_rep", "area_km2", "geometry"]]


def ageb() -> gpd.GeoDataFrame:
    """AGEB urbanas con poblacion, % de viviendas sin internet, IDS y peligro por inundacion."""
    dem = gpd.read_file(cfg.DIR_CAPAS_RAW / "censo_ageb_demografia" / "censo_ageb_demografia.geojson")
    dem = dem[dem.geometry.notna()].to_crs(cfg.CRS_GEO)
    dem = dem[["ageb", "alc", "pob", "geometry"]].rename(columns={"alc": "alcaldia_ageb"})

    inet = gpd.read_file(cfg.DIR_CAPAS_RAW / "censo_ageb_internet" / "censo_ageb_internet.geojson")
    inet = pd.DataFrame(inet.drop(columns="geometry"))[["ageb", "p_vph_n"]]
    inet["pct_sin_internet"] = 100 - inet["p_vph_n"]

    ids = pd.read_csv(cfg.DIR_CAPAS_RAW / "ids_ageb" / "ids_ageb.csv", dtype={"folio_ageb": str}, encoding="latin-1")
    ids = ids.rename(columns={"folio_ageb": "ageb", "idsm": "ids", "e_idsm": "estrato_ids"})
    ids["estrato_ids"] = ids["estrato_ids"].str.lower().replace({"sin información": None})
    ids = ids[["ageb", "ids", "estrato_ids"]]

    atlas = gpd.read_file(cfg.DIR_CAPAS_RAW / "atlas_inundaciones" / "atlas_de_riesgo_inundaciones"
                          / "atlas_de_riesgo_inundaciones.shp")
    # El Atlas repite algunas AGEB en dos poligonos; se toma el nivel de peligro mas alto
    atlas = (pd.DataFrame(atlas.drop(columns="geometry"))
             .groupby("cvegeo", as_index=False)["int2"].max()
             .rename(columns={"cvegeo": "ageb", "int2": "peligro_inundacion"}))

    g = dem.merge(inet[["ageb", "pct_sin_internet"]], on="ageb", how="left") \
           .merge(ids, on="ageb", how="left") \
           .merge(atlas, on="ageb", how="left")
    g["peligro_inundacion_txt"] = g["peligro_inundacion"].map(ETIQUETAS_PELIGRO)
    g["area_km2"] = g.to_crs(cfg.CRS_METROS).area / 1e6
    return gpd.GeoDataFrame(g, geometry="geometry", crs=cfg.CRS_GEO)


def a_postgres(g: gpd.GeoDataFrame, tabla: str) -> None:
    """Reemplaza geo.<tabla>. Borra en cascada lo que dependa de ella (dw.v_hechos y los cubos dw.mv_c*):
    hay que volver a correr sql/08 y sql/09 despues (src/actualizar_cubos.py ya lo hace)."""
    df = pd.DataFrame(g.drop(columns="geometry"))
    df["geom_wkt"] = g.geometry.to_wkt()
    with bd.conectar() as con:
        dependientes = con.execute(
            "SELECT COUNT(*) FROM pg_depend d JOIN pg_rewrite r ON r.oid = d.objid "
            "WHERE d.refobjid = to_regclass(%s)", (f"geo.{tabla}",)).fetchone()[0]
        if dependientes:
            print(f"  aviso: geo.{tabla} tiene vistas dependientes; se borran en cascada (correr sql/08 y sql/09)")
        con.execute(f"DROP TABLE IF EXISTS geo.{tabla} CASCADE")
    with bd.motor().begin() as con:
        df.to_sql(tabla, con, schema="geo", if_exists="replace", index=False, chunksize=2000)


def main() -> None:
    cfg.DIR_CAPAS.mkdir(parents=True, exist_ok=True)
    bd.ejecutar("CREATE SCHEMA IF NOT EXISTS geo;")
    capas = {"alcaldias": alcaldias(), "colonias": colonias(), "codigos_postales": codigos_postales(), "ageb": ageb()}
    for nombre, g in capas.items():
        g.to_parquet(cfg.DIR_CAPAS / f"{nombre}.parquet", index=False)
        a_postgres(g, nombre)
        print(f"{nombre:18s} {len(g):6,} filas -> data/processed/capas/{nombre}.parquet y geo.{nombre}")

    a = capas["ageb"]
    print(f"\nAGEB: poblacion total {a.pob.sum():,.0f}; con IDS {a.ids.notna().mean():.1%}; "
          f"con peligro de inundacion {a.peligro_inundacion.notna().mean():.1%}; "
          f"con % sin internet {a.pct_sin_internet.notna().mean():.1%}")


if __name__ == "__main__":
    main()
