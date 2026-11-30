"""S1 tarea 5 · Malla H3 de la CDMX con variables de contexto por celda.

La malla son las celdas cuyo centro cae dentro del poligono de la CDMX, mas las celdas de borde que
tienen al menos un evento con ubicacion dentro de la CDMX (para no perder eventos de orilla).
Cada celda recibe, por cruce de areas con las AGEB urbanas:
    pob                 poblacion 2020 (suma proporcional al area de cada AGEB dentro de la celda)
    pct_sin_internet    % de viviendas sin internet (promedio ponderado por poblacion)
    ids, estrato_ids    Indice de Desarrollo Social 2020 (promedio ponderado por poblacion y estrato dominante)
    peligro_inundacion  nivel 1 a 5 del Atlas de Riesgo (promedio ponderado por area) y peligro_inundacion_max
    pct_area_urbana     % del area de la celda cubierta por AGEB urbanas
y de la red vial (si ya se corrio src/grafo_vial.py): km_via, densidad_vial, pct_vias_primarias.

Salidas: data/processed/celdas_h3.parquet (res 8) y data/processed/celdas_h3_res9.parquet (solo para comparar).
Uso: python src/malla_h3.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
from shapely.geometry import Polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from capas import a_postgres  # noqa: E402


def poligono_celda(c: str) -> Polygon:
    return Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)])


def celdas_cdmx(res: int, hechos: pd.DataFrame) -> gpd.GeoDataFrame:
    alc = gpd.read_parquet(cfg.DIR_CAPAS / "alcaldias.parquet")
    cdmx = alc.geometry.union_all()
    celdas = set(h3.geo_to_cells(cdmx, res))
    ub = hechos[hechos["lat_ubic"].notna()]
    celdas |= {h3.latlng_to_cell(la, lo, res) for la, lo in zip(ub["lat_ubic"], ub["lon_ubic"])}
    celdas = sorted(celdas)
    g = gpd.GeoDataFrame({"celda_h3": celdas}, geometry=[poligono_celda(c) for c in celdas], crs=cfg.CRS_GEO)
    centro = [h3.cell_to_latlng(c) for c in celdas]
    g["lat"], g["lon"] = [p[0] for p in centro], [p[1] for p in centro]
    g["area_km2"] = [h3.cell_area(c, unit="km^2") for c in celdas]

    # Alcaldia: la de mayor area dentro de la celda
    gm = g.to_crs(cfg.CRS_METROS)
    inter = gpd.overlay(gm[["celda_h3", "geometry"]], alc.to_crs(cfg.CRS_METROS)[["cve_mun", "alcaldia", "geometry"]],
                        how="intersection", keep_geom_type=True)
    inter["a"] = inter.area
    dom = inter.sort_values("a", ascending=False).drop_duplicates("celda_h3")
    g = g.merge(dom[["celda_h3", "cve_mun", "alcaldia"]], on="celda_h3", how="left")
    frac = inter.groupby("celda_h3")["a"].sum() / (gm.set_index("celda_h3").area)
    g["pct_area_cdmx"] = (100 * g["celda_h3"].map(frac).fillna(0)).clip(upper=100)
    return g


def contexto_ageb(g: gpd.GeoDataFrame) -> pd.DataFrame:
    agb = gpd.read_parquet(cfg.DIR_CAPAS / "ageb.parquet").to_crs(cfg.CRS_METROS)
    agb["area_ageb"] = agb.area
    inter = gpd.overlay(g.to_crs(cfg.CRS_METROS)[["celda_h3", "geometry"]],
                        agb[["ageb", "pob", "pct_sin_internet", "ids", "estrato_ids", "peligro_inundacion",
                             "area_ageb", "geometry"]], how="intersection", keep_geom_type=True)
    inter["a"] = inter.area
    inter["pob_parte"] = inter["pob"].fillna(0) * inter["a"] / inter["area_ageb"]

    def pondera(df, col, peso):
        ok = df[col].notna() & (df[peso] > 0)
        if not ok.any():
            return np.nan
        return np.average(df.loc[ok, col], weights=df.loc[ok, peso])

    filas = []
    for celda, d in inter.groupby("celda_h3"):
        estr = d.dropna(subset=["estrato_ids"]).groupby("estrato_ids")["pob_parte"].sum()
        filas.append({
            "celda_h3": celda,
            "pob": d["pob_parte"].sum(),
            "pct_sin_internet": pondera(d, "pct_sin_internet", "pob_parte"),
            "ids": pondera(d, "ids", "pob_parte"),
            "estrato_ids": estr.idxmax() if len(estr) and estr.max() > 0 else None,
            "peligro_inundacion": pondera(d, "peligro_inundacion", "a"),
            "peligro_inundacion_max": d["peligro_inundacion"].max(),
            "area_urbana_m2": d["a"].sum(),
        })
    return pd.DataFrame(filas)


def main() -> None:
    hechos = pd.read_parquet(cfg.ARCH_HECHOS, columns=["lat_ubic", "lon_ubic"])

    g = celdas_cdmx(cfg.RES_H3, hechos)
    ctx = contexto_ageb(g)
    g = g.merge(ctx, on="celda_h3", how="left")
    g["pob"] = g["pob"].fillna(0)
    g["pct_area_urbana"] = (100 * g["area_urbana_m2"].fillna(0) / (g["area_km2"] * 1e6)).clip(upper=100)
    g["densidad_pob"] = g["pob"] / g["area_km2"]
    g = g.drop(columns="area_urbana_m2")

    if cfg.ARCH_VIALIDAD_CELDA.exists():
        vial = pd.read_parquet(cfg.ARCH_VIALIDAD_CELDA)
        g = g.merge(vial[["celda_h3", "km_via", "pct_vias_primarias"]], on="celda_h3", how="left")
        g["km_via"] = g["km_via"].fillna(0)
        g["pct_vias_primarias"] = g["pct_vias_primarias"].fillna(0)
        g["densidad_vial"] = g["km_via"] / g["area_km2"]
    else:
        print("Aviso: falta data/processed/vialidad_celda.parquet (correr src/grafo_vial.py y repetir)")

    g.to_parquet(cfg.ARCH_CELDAS, index=False)
    a_postgres(g, "celdas_h3")
    print(f"Guardado {cfg.ARCH_CELDAS.relative_to(cfg.RAIZ)} y geo.celdas_h3: {len(g):,} celdas res {cfg.RES_H3}, "
          f"{g.area_km2.sum():,.0f} km2, poblacion {g.pob.sum():,.0f}")
    print(f"  celdas urbanas (>= 50% de area en AGEB urbana): {(g.pct_area_urbana >= 50).sum():,}")

    g9 = celdas_cdmx(cfg.RES_H3_COMPARACION, hechos)
    g9.to_parquet(cfg.ARCH_CELDAS_RES9, index=False)
    print(f"Guardado {cfg.ARCH_CELDAS_RES9.relative_to(cfg.RAIZ)}: {len(g9):,} celdas res {cfg.RES_H3_COMPARACION}")


if __name__ == "__main__":
    main()
