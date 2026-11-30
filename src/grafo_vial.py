"""S1 tarea 6 · Grafo vial de la CDMX desde OpenStreetMap.

Descarga la red para autos dentro del poligono de la CDMX, se queda con la componente fuertemente
conexa principal (respeta el sentido de circulacion) y agrega a cada arista la celda H3 de su punto medio.
Salidas:
    data/processed/grafo.graphml          grafo dirigido con length, highway, oneway, celda_h3
    data/processed/vialidad_celda.parquet km de via y % de vias primarias por celda (variables 5.3)

Uso: python src/grafo_vial.py   (la descarga tarda varios minutos la primera vez; osmnx guarda cache)
"""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import h3
import networkx as nx
import osmnx as ox
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402


def poligono_cdmx():
    alc = gpd.read_file(cfg.DIR_CAPAS_RAW / "alcaldias" / "alcaldias.geojson").to_crs(cfg.CRS_GEO)
    return alc.geometry.union_all()


def primer_valor(v):
    return v[0] if isinstance(v, list) else v


def main() -> None:
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(cfg.DIR_PROCESSED / "cache_osmnx")
    ox.settings.log_console = False

    print("Descargando red vial (drive) de OpenStreetMap ...")
    G = ox.graph_from_polygon(poligono_cdmx(), network_type="drive", simplify=True)
    n0, m0 = G.number_of_nodes(), G.number_of_edges()
    G = ox.truncate.largest_component(G, strongly=True)
    print(f"nodos {n0:,} -> {G.number_of_nodes():,} ; aristas {m0:,} -> {G.number_of_edges():,} "
          f"({100 * G.number_of_nodes() / n0:.2f}% de nodos en la componente fuertemente conexa)")

    aristas = ox.graph_to_gdfs(G, nodes=False, fill_edge_geometry=True)
    medio = aristas.geometry.interpolate(0.5, normalized=True)
    celdas = [h3.latlng_to_cell(p.y, p.x, cfg.RES_H3) for p in medio]
    aristas["celda_h3"] = celdas
    aristas["tipo_via"] = aristas["highway"].map(primer_valor)
    nx.set_edge_attributes(G, aristas["celda_h3"].to_dict(), "celda_h3")
    nx.set_edge_attributes(G, aristas["tipo_via"].to_dict(), "tipo_via")

    # Prueba: ruta mas corta entre dos puntos conocidos (Zocalo -> Ciudad Universitaria)
    o = ox.distance.nearest_nodes(G, X=-99.1332, Y=19.4326)
    d = ox.distance.nearest_nodes(G, X=-99.1870, Y=19.3320)
    ruta = nx.shortest_path(G, o, d, weight="length")
    largo = nx.path_weight(G, ruta, weight="length")
    print(f"Ruta de prueba Zocalo -> CU: {len(ruta)} nodos, {largo / 1000:.1f} km")

    cfg.DIR_PROCESSED.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, cfg.ARCH_GRAFO)
    print(f"Guardado {cfg.ARCH_GRAFO.relative_to(cfg.RAIZ)}")

    # Vialidad por celda. Las aristas de doble sentido aparecen dos veces en el grafo dirigido,
    # asi que se cuenta la longitud de cada par (u, v) una sola vez.
    a = aristas.reset_index()[["u", "v", "length", "tipo_via", "celda_h3"]].copy()
    a["par"] = [tuple(sorted(x)) for x in zip(a["u"], a["v"])]
    a = a.drop_duplicates(["par", "length"])
    a["primaria"] = a["tipo_via"].isin(cfg.VIAS_PRIMARIAS)
    vial = a.groupby("celda_h3").agg(
        km_via=("length", lambda s: s.sum() / 1000),
        km_primaria=("length", lambda s: s[a.loc[s.index, "primaria"]].sum() / 1000),
        n_segmentos=("length", "size"),
    ).reset_index()
    vial["pct_vias_primarias"] = 100 * vial["km_primaria"] / vial["km_via"]
    vial.to_parquet(cfg.ARCH_VIALIDAD_CELDA, index=False)
    print(f"Guardado {cfg.ARCH_VIALIDAD_CELDA.relative_to(cfg.RAIZ)}: {len(vial):,} celdas con vias, "
          f"{vial.km_via.sum():,.0f} km en total")


if __name__ == "__main__":
    main()
