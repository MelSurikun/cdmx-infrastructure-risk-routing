"""S5 tarea 21 · Ruteo adaptativo: los niveles de riesgo de cada celda son el peso de sus calles.

Contrato con la app (t24) y con la Tabla 10 de la P01 ("rutas: Ruteo -> Salida, GeoJSON con origen, destino,
escenario, lambda, longitud y exposicion de cada ruta"):

    red = cargar_red()          # una sola vez (tarda unos segundos; en Streamlit, con st.cache_resource)
    ruta(red, origen, destino, fecha, escenario="seco", lam=1.0, eventos=None) -> dict (GeoJSON Feature)
        origen, destino   (lat, lon) en grados
        fecha             "AAAA-MM-DD" o Timestamp: dia t de los niveles (riesgo de t+1 a t+3 con lo sabido al
                          cierre de t); los encharcamientos activos son los de la ventana de Knox previa a ese cierre
                          (o previa a la hora, si 'fecha' la trae)
        escenario         "seco" | "lluvia" | "encharcamiento"
        lam               lambda >= 0 (0 = la ruta mas corta; el plan usa 0, 0.5, 1 y 2)
        eventos           lista de eventos externos (ver normalizar_eventos): alertas de Waze tal como vienen en su
                          JSON (type, subtype, location {x: lon, y: lat}, pubMillis) o puntos marcados en el mapa
                          ({"lat", "lon", "tipo", "fecha_hora"}); asi el historial de Waze se conecta sin cambiar codigo
        errores           ValueError si un punto queda a mas de SNAP_MAXIMO (1 km) de la red vial, si el origen y
                          el destino caen en el mismo nodo o si no hay ruta entre ellos (la app lo muestra como aviso)
        perfil            "coche" (el de siempre, evaluado en el CE5) | "moto" | "camion" (ver PERFILES)
        detalle           True agrega 'tramos' a las propiedades (para animar la vista de manejo de la app)
    comparar(red, origen, destino, fecha, escenario, lams=(0, 0.5, 1, 2), eventos=None, perfil="coche")
        -> GeoJSON FeatureCollection
    niveles_del_dia(red, fecha) -> DataFrame celda_h3, nivel, riesgo (para el mapa de niveles de la app)

Perfiles de vehiculo (rediseno de la app, 2026-12-06). Son supuestos de diseno para mostrar como se reparte el
trafico segun el vehiculo; solo el del coche se evaluo en el CE5 (src/evaluar_ruteo.py). Sin 'perfil' todo da
exactamente lo mismo que antes.
    coche   el costo de abajo, sin cambios
    moto    en lluvia y encharcamiento los pasos a desnivel (OSM tunnel=yes: deprimidos y tuneles) quedan bloqueados
            y el peligro del Atlas pesa el doble; un bache externo cuenta como critico a RADIO_BACHE_MOTO (60 m)
    camion  tolera el agua: el Atlas pesa PESO_ATLAS_CAMION (0.15) y los encharcamientos no bloquean (solo suben el
            riesgo); pasa por los pasos a desnivel y su costo es x1.5 en calles residenciales (prefiere avenidas)
    El tiempo estimado (minutos_estimados) es largo / velocidad del perfil, mas lento en lluvia: tambien supuesto.

Costo de cada calle (arista dirigida del grafo de src/grafo_vial.py):
    costo = longitud x (1 + lam x riesgo)
    riesgo = peso del nivel de su celda ese dia (bajo 0, medio 1/3, alto 2/3, critico 1)
             + en lluvia y encharcamiento: PESO_ATLAS x (peligro - 1) / 4, con el peligro de inundacion del Atlas
               (1 a 5) en el punto medio de la calle: costo fijo del escenario de lluvia
             + en encharcamiento y con eventos externos de inundacion: las calles a <= radio de Knox (t10) de un
               encharcamiento activo (reportado dentro de la ventana de Knox) se tratan como criticas (riesgo 1), y
               las calles a <= RADIO_BLOQUEO quedan bloqueadas; si no hay ruta sin cruzar un bloqueo, la ruta lo cruza
               y lo marca en cruza_bloqueo
             + baches externos: la calle a <= RADIO_PUNTUAL se trata como critica; cierres: se bloquea

Medidas de cada ruta (propiedades del GeoJSON):
    exposicion            promedio por metro del peso del nivel (0 a 1); comparable entre escenarios
    exposicion_escenario  promedio por metro del riesgo con que se ruteo (nivel + Atlas + cercania a encharcamientos)
    metros_por_nivel, metros_cerca_inundacion, desvio_pct y exposicion_evitada_pct (contra lambda = 0, en comparar)

Niveles de riesgo (en orden de preferencia):
    1. data/processed/predicciones.parquet de t19 (Juan): celda_h3, fecha, nivel; si trae 'escenario', se usa el
       del escenario pedido (seco o lluvia)
    2. provisional: p_mejor de data/processed/probabilidades_modelos.parquet (t17) con los cortes de src/metricas.py
       fijados en la validacion de julio, igual que el notebook 05

Uso: python src/ruteo.py   (prueba Zocalo -> Ciudad Universitaria en los tres escenarios y comprueba que la ruta
     cambia con el escenario; guarda data/processed/rutas_prueba.geojson)
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy import sparse
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import metricas as M  # noqa: E402

ARCH_PREDICCIONES = cfg.DIR_PROCESSED / "predicciones.parquet"           # t19 (Juan)
ARCH_PROBABILIDADES = cfg.DIR_PROCESSED / "probabilidades_modelos.parquet"  # t17
ARCH_KNOX_PARAMETROS = cfg.DIR_PROCESSED / "knox_parametros.json"          # t10
ARCH_RUTAS_PRUEBA = cfg.DIR_PROCESSED / "rutas_prueba.geojson"

ESCENARIOS = ("seco", "lluvia", "encharcamiento")
PESO_NIVEL = {"bajo": 0.0, "medio": 1 / 3, "alto": 2 / 3, "critico": 1.0}
PESO_ATLAS = 0.5
RADIO_BLOQUEO = 100.0          # m: la calle encharcada misma
RADIO_PUNTUAL = 30.0           # m: bache o cierre reportado sobre una calle
PASO_MUESTREO = 25.0           # m entre puntos de muestreo a lo largo de cada calle (para medir cercania)
GRANDE = 1e9                   # costo de una calle bloqueada (finito, para detectar si la ruta lo cruza)
PREVIO_KNOX = {"radio_m": 500, "ventana_h": 72, "regla": "H1 del acta de la P01 (aun no hay knox_parametros.json)"}

# Perfiles de vehiculo (supuestos de diseno; ver el docstring). Velocidades medias urbanas en km/h y factor de
# velocidad con lluvia o encharcamiento.
RADIO_BACHE_MOTO = 60.0
TUNEL_MAX_M = 3000.0   # aristas con tunnel=yes mas largas: tramos de carretera simplificados por osmnx en los que el
                       # tunel es una parte chica (Av. Miguel Hidalgo en el sur rural, Mexico-Toluca de cuota)
PESO_ATLAS_CAMION = 0.15
VIAS_RESIDENCIALES = ("residential", "living_street", "unclassified")
PERFILES = {
    "coche": {"nombre": "Coche", "peso_atlas": PESO_ATLAS, "radio_bache": RADIO_PUNTUAL, "bloquea_tuneles": (),
              "inundacion_bloquea": True, "factor_via": {}, "velocidad_kmh": 24.0, "factor_lluvia": 0.80},
    "moto": {"nombre": "Moto", "peso_atlas": 2 * PESO_ATLAS, "radio_bache": RADIO_BACHE_MOTO,
             "bloquea_tuneles": ("lluvia", "encharcamiento"), "inundacion_bloquea": True, "factor_via": {},
             "velocidad_kmh": 28.0, "factor_lluvia": 0.70},
    "camion": {"nombre": "Camion", "peso_atlas": PESO_ATLAS_CAMION, "radio_bache": RADIO_PUNTUAL,
               "bloquea_tuneles": (), "inundacion_bloquea": False,
               "factor_via": {t: 1.5 for t in VIAS_RESIDENCIALES}, "velocidad_kmh": 18.0, "factor_lluvia": 0.85},
}

# Waze (especificacion del Waze Data Feed): HAZARD y WEATHERHAZARD se usan indistintamente; manda el subtype
WAZE_INUNDACION = {"HAZARD_WEATHER_FLOOD"}
WAZE_BACHE = {"HAZARD_ON_ROAD_POT_HOLE"}
WAZE_CIERRE_TIPOS = {"ROAD_CLOSED"}

_A_METROS = Transformer.from_crs(cfg.CRS_GEO, cfg.CRS_METROS, always_xy=True)


@dataclass
class Red:
    """Grafo vial listo para rutear rapido (se arma una vez con cargar_red)."""
    nodos: np.ndarray            # id de OSM de cada nodo (fila de la matriz)
    xy_nodos: np.ndarray         # coordenadas de los nodos en metros (EPSG:6372)
    lonlat_nodos: np.ndarray     # coordenadas de los nodos en grados
    u: np.ndarray                # nodo origen (indice) de cada arista
    v: np.ndarray                # nodo destino (indice) de cada arista
    largo: np.ndarray            # m
    celda: np.ndarray            # indice de la celda H3 de cada arista (-1 si no esta en la malla)
    celdas: np.ndarray           # celda_h3 de cada indice
    peligro: np.ndarray          # peligro del Atlas (1 a 5; nan sin dato) en el punto medio de la arista
    geometria: list              # lista de coordenadas (lon, lat) de cada arista
    par: np.ndarray              # indice del par (u, v) de cada arista (aristas paralelas comparten par)
    clave_par: np.ndarray        # u * n_nodos + v de cada par, en orden creciente
    matriz: sparse.csr_matrix    # estructura de la matriz de pares (los datos se reemplazan en cada consulta)
    par_en_csr: np.ndarray       # par que ocupa cada posicion de matriz.data
    arbol_nodos: cKDTree
    arbol_muestras: cKDTree      # puntos cada PASO_MUESTREO m sobre las calles
    arista_muestra: np.ndarray   # arista de cada punto de muestreo
    niveles: pd.DataFrame        # celda_h3, fecha, nivel (y escenario si viene de t19)
    fuente_niveles: str
    encharcamientos: pd.DataFrame  # fecha_hora, x, y de los encharcamientos con coordenada
    knox: dict
    tunel: np.ndarray | None = None     # True si la arista es paso a desnivel o tunel (OSM tunnel=yes, <= TUNEL_MAX_M)
    tipo_via: np.ndarray | None = None  # highway de OSM (primer valor) de cada arista
    calle: np.ndarray | None = None     # nombre de la calle de cada arista ("" sin nombre)


# ---------------------------------------------------------------- carga

def _cargar_niveles() -> tuple[pd.DataFrame, str]:
    if ARCH_PREDICCIONES.exists():
        n = pd.read_parquet(ARCH_PREDICCIONES)
        n["fecha"] = pd.to_datetime(n["fecha"])
        return n, "t19 (data/processed/predicciones.parquet)"
    if not ARCH_PROBABILIDADES.exists():
        raise FileNotFoundError("Faltan los niveles: correr src/modelos.py (t17) o la t19")
    p = pd.read_parquet(ARCH_PROBABILIDADES, columns=["celda_h3", "fecha", "conjunto", "p_mejor"])
    p["fecha"] = pd.to_datetime(p["fecha"])
    julio = (p["conjunto"] == "validacion") & (p["fecha"].dt.month == 7)
    cortes = M.cortes_niveles(p.loc[julio, "p_mejor"])
    p["nivel"] = M.asignar_niveles(p["p_mejor"], cortes).astype(str)
    return (p[["celda_h3", "fecha", "nivel", "p_mejor"]],
            f"provisional: p_mejor de t17 con cortes de julio {np.round(cortes, 3).tolist()} (t19 pendiente)")


def _parametros_knox() -> dict:
    if ARCH_KNOX_PARAMETROS.exists():
        return json.loads(ARCH_KNOX_PARAMETROS.read_text(encoding="utf-8"))
    return dict(PREVIO_KNOX)


def _muestrear(geometrias_m: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Puntos cada PASO_MUESTREO m sobre cada arista (incluye los extremos)."""
    puntos, ids = [], []
    for k, g in enumerate(geometrias_m):
        seg = np.diff(g, axis=0)
        largo = np.hypot(seg[:, 0], seg[:, 1])
        total = largo.sum()
        n = max(2, int(np.ceil(total / PASO_MUESTREO)) + 1)
        s = np.linspace(0, total, n)
        acum = np.concatenate([[0], np.cumsum(largo)])
        x = np.interp(s, acum, g[:, 0])
        y = np.interp(s, acum, g[:, 1])
        puntos.append(np.column_stack([x, y]))
        ids.append(np.full(n, k))
    return np.vstack(puntos), np.concatenate(ids)


def _valores_osm(valor) -> list[str]:
    """Atributo de OSM como lista de textos: osmnx guarda en el graphml las listas como "['a', 'b']"."""
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return []
    if isinstance(valor, (list, tuple)):
        return [str(x) for x in valor]
    texto = str(valor).strip()
    if texto.startswith("[") and texto.endswith("]"):
        import ast
        try:
            return [str(x) for x in ast.literal_eval(texto)]
        except (ValueError, SyntaxError):
            pass
    return [texto] if texto else []


def cargar_red() -> Red:
    import geopandas as gpd
    import h3
    import osmnx as ox

    G = ox.load_graphml(cfg.ARCH_GRAFO)
    nodos = np.array(list(G.nodes))
    pos = {n: k for k, n in enumerate(nodos)}
    lonlat = np.array([[G.nodes[n]["x"], G.nodes[n]["y"]] for n in nodos])
    xy = np.column_stack(_A_METROS.transform(lonlat[:, 0], lonlat[:, 1]))

    u, v, largo, celda_txt, geoms, tunel, tipo_via, calle = [], [], [], [], [], [], [], []
    for a, b, d in G.edges(data=True):
        u.append(pos[a]); v.append(pos[b]); largo.append(float(d["length"]))
        celda_txt.append(d.get("celda_h3"))
        g = d.get("geometry")
        geoms.append(np.asarray(g.coords) if g is not None else lonlat[[pos[a], pos[b]]])
        tunel.append("yes" in _valores_osm(d.get("tunnel")) and float(d["length"]) <= TUNEL_MAX_M)
        tipo_via.append(d.get("tipo_via") or (_valores_osm(d.get("highway")) or ["sin_dato"])[0])
        calle.append((_valores_osm(d.get("name")) or [""])[0])
    u, v, largo = np.array(u), np.array(v), np.array(largo)

    celdas = pd.read_parquet(cfg.ARCH_CELDAS, columns=["celda_h3"])["celda_h3"].to_numpy()
    idx_celda = {c: k for k, c in enumerate(celdas)}
    medio = np.array([g[len(g) // 2] if len(g) > 2 else g.mean(axis=0) for g in geoms])
    faltan = [k for k, c in enumerate(celda_txt) if c is None]
    for k in faltan:
        celda_txt[k] = h3.latlng_to_cell(medio[k, 1], medio[k, 0], cfg.RES_H3)
    celda = np.array([idx_celda.get(c, -1) for c in celda_txt])

    # Peligro del Atlas (por AGEB) en el punto medio de cada calle
    ageb = gpd.read_parquet(cfg.DIR_CAPAS / "ageb.parquet")
    col_peligro = "peligro_inundacion" if "peligro_inundacion" in ageb.columns else \
        [c for c in ageb.columns if c.startswith("peligro")][0]
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(medio[:, 0], medio[:, 1]), crs=cfg.CRS_GEO)
    j = gpd.sjoin(pts, ageb[[col_peligro, "geometry"]].to_crs(cfg.CRS_GEO), how="left", predicate="within")
    j = j[~j.index.duplicated(keep="first")]
    peligro = j[col_peligro].reindex(range(len(pts))).to_numpy(dtype=float)

    # Pares (u, v): una entrada por par en la matriz; las aristas paralelas compiten por el menor costo
    clave = u.astype(np.int64) * len(nodos) + v
    clave_par, par = np.unique(clave, return_inverse=True)
    pu, pv = clave_par // len(nodos), clave_par % len(nodos)
    matriz = sparse.csr_matrix((np.arange(1, len(clave_par) + 1, dtype=np.float64), (pu, pv)),
                               shape=(len(nodos), len(nodos)))
    par_en_csr = matriz.data.astype(np.int64) - 1

    todas = np.vstack(geoms)
    xm, ym = _A_METROS.transform(todas[:, 0], todas[:, 1])
    cortes = np.cumsum([len(g) for g in geoms])[:-1]
    geoms_m = np.split(np.column_stack([xm, ym]), cortes)
    muestras, arista_muestra = _muestrear(geoms_m)

    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia", "fecha_hora", "nivel_ubicacion", "lat_ubic", "lon_ubic"])
    h = h[(h["familia"] == cfg.FAMILIA_PRIMARIA) & (h["nivel_ubicacion"] == 1) & h["lat_ubic"].notna()].copy()
    h["fecha_hora"] = pd.to_datetime(h["fecha_hora"])
    h["x"], h["y"] = _A_METROS.transform(h["lon_ubic"].to_numpy(), h["lat_ubic"].to_numpy())

    niveles, fuente = _cargar_niveles()
    return Red(nodos=nodos, xy_nodos=xy, lonlat_nodos=lonlat, u=u, v=v, largo=largo, celda=celda, celdas=celdas,
               peligro=peligro, geometria=geoms, par=par, clave_par=clave_par, matriz=matriz,
               par_en_csr=par_en_csr, arbol_nodos=cKDTree(xy), arbol_muestras=cKDTree(muestras),
               arista_muestra=arista_muestra, niveles=niveles, fuente_niveles=fuente,
               encharcamientos=h[["fecha_hora", "x", "y"]].reset_index(drop=True), knox=_parametros_knox(),
               tunel=np.array(tunel, dtype=bool), tipo_via=np.array(tipo_via, dtype=object),
               calle=np.array(calle, dtype=object))


# ---------------------------------------------------------------- riesgo del dia

def niveles_del_dia(red: Red, fecha, escenario: str = "seco") -> pd.DataFrame:
    """Nivel y riesgo de cada celda el dia pedido (celdas sin prediccion: nivel 'sin_dato', riesgo 0)."""
    fecha = pd.Timestamp(fecha).normalize()
    n = red.niveles[red.niveles["fecha"] == fecha]
    if "escenario" in n.columns:
        n = n[n["escenario"] == ("seco" if escenario == "seco" else "lluvia")]
    salida = pd.DataFrame({"celda_h3": red.celdas})
    salida = salida.merge(n[["celda_h3", "nivel"]], on="celda_h3", how="left")
    salida["nivel"] = salida["nivel"].fillna("sin_dato")
    salida["riesgo"] = salida["nivel"].map(PESO_NIVEL).fillna(0.0)
    return salida


def normalizar_eventos(eventos) -> pd.DataFrame:
    """Convierte eventos externos a columnas tipo ('inundacion', 'bache', 'cierre', 'otro'), x, y (m) y fecha_hora.
    Acepta alertas de Waze ({"type", "subtype", "location": {"x": lon, "y": lat}, "pubMillis"}) y puntos simples
    ({"lat", "lon", "tipo": "encharcamiento"|"inundacion"|"bache"|"cierre", "fecha_hora"})."""
    filas = []
    for e in eventos or []:
        if "location" in e:                                   # formato Waze
            lon, lat = float(e["location"]["x"]), float(e["location"]["y"])
            sub, tipo_w = str(e.get("subtype") or ""), str(e.get("type") or "")
            tipo = ("inundacion" if sub in WAZE_INUNDACION else "bache" if sub in WAZE_BACHE
                    else "cierre" if tipo_w in WAZE_CIERRE_TIPOS else "otro")
            cuando = pd.to_datetime(e["pubMillis"], unit="ms", utc=True).tz_convert("America/Mexico_City") \
                .tz_localize(None) if e.get("pubMillis") is not None else pd.NaT
        else:
            lat, lon = float(e["lat"]), float(e["lon"])
            t = str(e.get("tipo", "inundacion")).lower()
            tipo = "inundacion" if t in ("encharcamiento", "inundacion", "flood") else t if t in ("bache", "cierre") \
                else "otro"
            cuando = pd.to_datetime(e.get("fecha_hora")) if e.get("fecha_hora") is not None else pd.NaT
        x, y = _A_METROS.transform(lon, lat)
        filas.append({"tipo": tipo, "x": x, "y": y, "fecha_hora": cuando})
    return pd.DataFrame(filas, columns=["tipo", "x", "y", "fecha_hora"])


def _aristas_cerca(red: Red, xy: np.ndarray, radio: float) -> np.ndarray:
    if len(xy) == 0:
        return np.array([], dtype=np.int64)
    listas = red.arbol_muestras.query_ball_point(xy, r=radio)
    if not any(len(l) for l in listas):
        return np.array([], dtype=np.int64)
    return np.unique(red.arista_muestra[np.concatenate([np.asarray(l, dtype=np.int64) for l in listas])])


def encharcamientos_activos(red: Red, fecha) -> pd.DataFrame:
    """Encharcamientos reportados dentro de la ventana de Knox que termina al cierre del dia 'fecha' (el dia t de
    los niveles: la ruta es para despues de ese cierre). Si 'fecha' trae hora, la ventana termina en esa hora."""
    t = pd.Timestamp(fecha)
    fin = t + pd.Timedelta(days=1) if t == t.normalize() else t
    ini = fin - pd.Timedelta(hours=float(red.knox["ventana_h"]))
    e = red.encharcamientos
    return e[(e["fecha_hora"] >= ini) & (e["fecha_hora"] < fin)]


def _perfil(perfil: str) -> dict:
    if perfil not in PERFILES:
        raise ValueError(f"perfil debe ser uno de {tuple(PERFILES)}")
    return PERFILES[perfil]


def _requiere_atributos(red: Red) -> None:
    if red.tunel is None or red.tipo_via is None:
        raise ValueError("La red no trae tunel ni tipo_via (se armo con un ruteo.py anterior): volver a cargar_red()")


def riesgo_aristas(red: Red, fecha, escenario: str, eventos=None, perfil: str = "coche") -> dict:
    """Riesgo de cada arista y aristas bloqueadas para el dia, escenario y perfil de vehiculo pedidos."""
    if escenario not in ESCENARIOS:
        raise ValueError(f"escenario debe ser uno de {ESCENARIOS}")
    pf = _perfil(perfil)
    if perfil != "coche":
        _requiere_atributos(red)
    niv = niveles_del_dia(red, fecha, escenario)
    riesgo_celda = niv["riesgo"].to_numpy()
    nivel_celda = niv["nivel"].to_numpy()
    riesgo = np.where(red.celda >= 0, riesgo_celda[np.maximum(red.celda, 0)], 0.0)
    nivel = np.where(red.celda >= 0, nivel_celda[np.maximum(red.celda, 0)], "sin_dato")
    if escenario in ("lluvia", "encharcamiento"):
        riesgo = riesgo + pf["peso_atlas"] * np.nan_to_num((red.peligro - 1) / 4, nan=0.0)
    bloqueadas = np.zeros(len(red.largo), dtype=bool)
    tuneles_bloqueados = 0
    if escenario in pf["bloquea_tuneles"]:
        bloqueadas[red.tunel] = True
        tuneles_bloqueados = int(red.tunel.sum())
    factor = np.ones(len(red.largo))
    for tipo, f in pf["factor_via"].items():
        factor[red.tipo_via == tipo] = f
    ext = normalizar_eventos(eventos)
    n_ench = 0
    puntos_inund = ext.loc[ext["tipo"] == "inundacion", ["x", "y"]].to_numpy()
    if escenario == "encharcamiento":
        act = encharcamientos_activos(red, fecha)
        n_ench = len(act)
        puntos_inund = np.vstack([puntos_inund, act[["x", "y"]].to_numpy()]) if len(act) else puntos_inund
    cerca = _aristas_cerca(red, puntos_inund, float(red.knox["radio_m"]))
    riesgo[cerca] = np.maximum(riesgo[cerca], 1.0)
    cerca_inundacion = np.zeros(len(red.largo), dtype=bool)
    cerca_inundacion[cerca] = True
    if pf["inundacion_bloquea"]:
        bloqueadas[_aristas_cerca(red, puntos_inund, RADIO_BLOQUEO)] = True
    baches = ext.loc[ext["tipo"] == "bache", ["x", "y"]].to_numpy()
    cerca_bache = _aristas_cerca(red, baches, pf["radio_bache"])
    riesgo[cerca_bache] = np.maximum(riesgo[cerca_bache], 1.0)
    bloqueadas[_aristas_cerca(red, ext.loc[ext["tipo"] == "cierre", ["x", "y"]].to_numpy(), RADIO_PUNTUAL)] = True
    return {"riesgo": riesgo, "nivel": nivel, "bloqueadas": bloqueadas, "cerca_inundacion": cerca_inundacion,
            "factor": factor, "perfil": perfil, "tuneles_bloqueados": tuneles_bloqueados,
            "encharcamientos_activos": n_ench, "celdas_con_nivel": int((niv["nivel"] != "sin_dato").sum()),
            "eventos_externos": int(len(ext)), "eventos_ignorados": int((ext["tipo"] == "otro").sum())}


def minutos_estimados(longitud_m: float, perfil: str = "coche", escenario: str = "seco") -> float:
    """Tiempo de viaje supuesto: largo / velocidad media urbana del perfil, mas lento con lluvia o encharcamiento."""
    pf = _perfil(perfil)
    vel = pf["velocidad_kmh"] * (pf["factor_lluvia"] if escenario in ("lluvia", "encharcamiento") else 1.0)
    return longitud_m / 1000 / vel * 60


# ---------------------------------------------------------------- rutas

SNAP_MAXIMO = 1000.0           # m: un punto mas lejos de la red vial se considera fuera de la CDMX


def _nodo(red: Red, punto) -> int:
    lat, lon = punto
    x, y = _A_METROS.transform(lon, lat)
    dist, k = red.arbol_nodos.query([x, y])
    if dist > SNAP_MAXIMO:
        raise ValueError(f"El punto ({lat:.5f}, {lon:.5f}) queda a {dist:,.0f} m de la red vial de la CDMX")
    return int(k)


def _matriz_costo(red: Red, costo: np.ndarray) -> tuple[sparse.csr_matrix, np.ndarray]:
    """Matriz de pares de nodos con el costo de su arista paralela mas barata, y el indice de esa arista por par."""
    orden = np.lexsort((costo, red.par))                       # por par y, dentro del par, por costo
    primeras = np.searchsorted(red.par[orden], np.arange(len(red.clave_par)))
    elegida = orden[primeras]                                  # arista mas barata de cada par
    m = red.matriz.copy()
    m.data = np.maximum(costo[elegida][red.par_en_csr], 1e-6)
    return m, elegida


def _caminos(red: Red, costo: np.ndarray, pares_od, limites=None) -> list[tuple[np.ndarray, float]]:
    """Dijkstra para varios pares con el mismo costo; devuelve (aristas usadas, costo total) de cada par.
    limites (opcional) acota la busqueda de cada par con una cota superior de su costo optimo, por ejemplo el costo
    de la ruta mas corta con este mismo costo: el resultado es el mismo y la busqueda termina antes."""
    m, elegida = _matriz_costo(red, costo)
    salida = []
    for k, (o, d) in enumerate(pares_od):
        lim = np.inf if limites is None else float(limites[k]) * (1 + 1e-9) + 1.0
        dist, pred = dijkstra(m, directed=True, indices=o, return_predecessors=True, limit=lim)
        if not np.isfinite(dist[d]) and np.isfinite(lim):
            dist, pred = dijkstra(m, directed=True, indices=o, return_predecessors=True)
        if not np.isfinite(dist[d]):
            raise ValueError("No hay ruta entre el origen y el destino")
        nodos = [d]
        while nodos[-1] != o:
            nodos.append(int(pred[nodos[-1]]))
        nodos = np.array(nodos[::-1], dtype=np.int64)
        pares = np.searchsorted(red.clave_par, nodos[:-1] * len(red.nodos) + nodos[1:])
        salida.append((elegida[pares], float(dist[d])))
    return salida


def _camino(red: Red, costo: np.ndarray, o: int, d: int) -> tuple[np.ndarray, float]:
    """Dijkstra sobre la matriz de pares (cada par usa su arista paralela mas barata); devuelve las aristas usadas."""
    return _caminos(red, costo, [(o, d)])[0]


def _tramos(red: Red, r: dict, aristas: np.ndarray) -> list[dict]:
    """Tramos de la ruta para animarla: aristas seguidas con el mismo nivel, celda, calle y condicion se juntan.
    'inicio' es el indice de su primer punto en las coordenadas del LineString (el ultimo es el 'inicio' del
    siguiente tramo, o el final de la linea)."""
    tramos, inicio = [], 0
    for k in aristas:
        t = {"inicio": inicio, "m": float(red.largo[k]), "nivel": str(r["nivel"][k]),
             "celda": str(red.celdas[red.celda[k]]) if red.celda[k] >= 0 else None,
             "calle": str(red.calle[k]) if red.calle is not None else "",
             "tipo_via": str(red.tipo_via[k]) if red.tipo_via is not None else "",
             "tunel": bool(red.tunel[k]) if red.tunel is not None else False,
             "cerca_inundacion": bool(r["cerca_inundacion"][k]), "bloqueado": bool(r["bloqueadas"][k])}
        inicio += len(red.geometria[k]) - 1
        if tramos and all(tramos[-1][c] == t[c] for c in ("nivel", "celda", "calle", "tipo_via", "tunel",
                                                            "cerca_inundacion", "bloqueado")):
            tramos[-1]["m"] += t["m"]
        else:
            tramos.append(t)
    for t in tramos:
        t["m"] = round(t["m"], 1)
    return tramos


def ruta(red: Red, origen, destino, fecha, escenario: str = "seco", lam: float = 1.0, eventos=None,
         perfil: str = "coche", detalle: bool = False, _riesgo: dict | None = None) -> dict:
    """Ruta de menor costo; devuelve un GeoJSON Feature (LineString en lon, lat) con sus propiedades."""
    if lam < 0:
        raise ValueError("lam debe ser >= 0")
    r = _riesgo or riesgo_aristas(red, fecha, escenario, eventos, perfil)
    if r.get("perfil", "coche") != perfil:
        raise ValueError("El riesgo precalculado es de otro perfil de vehiculo")
    costo = red.largo * r["factor"] * (1 + lam * r["riesgo"])
    costo = np.where(r["bloqueadas"], GRANDE, costo)
    o, d = _nodo(red, origen), _nodo(red, destino)
    if o == d:  # si no, la ruta sale vacia: un LineString sin coordenadas
        raise ValueError("El origen y el destino quedan en el mismo punto de la red vial")
    aristas, costo_total = _camino(red, costo, o, d)
    largo = red.largo[aristas]
    riesgo_nivel = np.array([PESO_NIVEL.get(x, 0.0) for x in r["nivel"][aristas]])
    coords = [red.geometria[aristas[0]][0].tolist()] if len(aristas) else []
    for k in aristas:
        coords.extend(red.geometria[k][1:].tolist())
    metros = {nv: float(largo[r["nivel"][aristas] == nv].sum()) for nv in list(PESO_NIVEL) + ["sin_dato"]}
    longitud = float(largo.sum())
    extra = {}
    if red.tunel is not None:
        extra["metros_tunel"] = round(float(largo[red.tunel[aristas]].sum()), 1)
        extra["metros_residencial"] = round(float(largo[np.isin(red.tipo_via[aristas], VIAS_RESIDENCIALES)].sum()), 1)
    if detalle:
        _requiere_atributos(red)
        extra["tramos"] = _tramos(red, r, aristas)
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": coords},
        "properties": {
            "origen": [float(origen[0]), float(origen[1])], "destino": [float(destino[0]), float(destino[1])],
            "fecha": str(pd.Timestamp(fecha).date()), "escenario": escenario, "lambda": float(lam),
            "perfil": perfil, "minutos_estimados": round(minutos_estimados(longitud, perfil, escenario), 1),
            "tuneles_bloqueados": r["tuneles_bloqueados"],
            "longitud_m": round(longitud, 1),
            "exposicion": round(float((largo * riesgo_nivel).sum() / max(longitud, 1e-9)), 4),
            "exposicion_m": round(float((largo * riesgo_nivel).sum()), 1),
            "exposicion_escenario": round(float((largo * r["riesgo"][aristas]).sum() / max(longitud, 1e-9)), 4),
            "exposicion_escenario_m": round(float((largo * r["riesgo"][aristas]).sum()), 1),
            "metros_por_nivel": {k: round(v, 1) for k, v in metros.items()},
            "metros_cerca_inundacion": round(float(largo[r["cerca_inundacion"][aristas]].sum()), 1),
            "celdas_con_nivel": r["celdas_con_nivel"],
            "cruza_bloqueo": bool(r["bloqueadas"][aristas].any()),
            "encharcamientos_activos": r["encharcamientos_activos"],
            "eventos_externos": r["eventos_externos"], "eventos_ignorados": r["eventos_ignorados"],
            "aristas_bloqueadas": int(r["bloqueadas"].sum()),
            "radio_knox_m": float(red.knox["radio_m"]), "ventana_knox_h": float(red.knox["ventana_h"]),
            "fuente_niveles": red.fuente_niveles, "n_aristas": int(len(aristas)),
            **extra,
        },
    }


def comparar(red: Red, origen, destino, fecha, escenario: str = "seco", lams=(0, 0.5, 1, 2), eventos=None,
             perfil: str = "coche", detalle: bool = False) -> dict:
    """La ruta corta (lambda 0) contra las seguras, con el desvio y la exposicion evitada de cada una."""
    r = riesgo_aristas(red, fecha, escenario, eventos, perfil)
    rutas = [ruta(red, origen, destino, fecha, escenario, lam, eventos, perfil, detalle, _riesgo=r)
             for lam in sorted(set([0, *lams]))]
    base = rutas[0]["properties"]
    for f in rutas:
        p = f["properties"]
        p["desvio_pct"] = round(100 * (p["longitud_m"] / base["longitud_m"] - 1), 2) \
            if base["longitud_m"] > 0 else 0.0
        p["exposicion_evitada_pct"] = round(100 * (1 - p["exposicion_escenario_m"] / base["exposicion_escenario_m"]), 2) \
            if base["exposicion_escenario_m"] > 0 else 0.0
        p["exposicion_niveles_evitada_pct"] = round(100 * (1 - p["exposicion_m"] / base["exposicion_m"]), 2) \
            if base["exposicion_m"] > 0 else 0.0
    return {"type": "FeatureCollection", "features": rutas}


def main() -> None:
    t0 = time.perf_counter()
    red = cargar_red()
    print(f"Red cargada: {len(red.nodos):,} nodos, {len(red.largo):,} aristas; niveles: {red.fuente_niveles}; "
          f"Knox: radio {red.knox['radio_m']} m, ventana {red.knox['ventana_h']} h ({time.perf_counter() - t0:.0f} s)")
    zocalo, cu = (19.4326, -99.1332), (19.3320, -99.1870)
    # Dia de prueba: el dia de la prueba (ago a dic) con mas encharcamientos reportados
    e = red.encharcamientos
    prueba = e[e["fecha_hora"] >= "2023-08-01"]
    fecha = prueba["fecha_hora"].dt.normalize().value_counts().idxmax()
    print(f"Fecha de prueba: {fecha.date()} ({(prueba['fecha_hora'].dt.normalize() == fecha).sum()} encharcamientos)")
    todas, geometrias = [], {}
    for esc in ESCENARIOS:
        t1 = time.perf_counter()
        fc = comparar(red, zocalo, cu, fecha, esc)
        for f in fc["features"]:
            p = f["properties"]
            todas.append({k: p[k] for k in ("escenario", "lambda", "longitud_m", "desvio_pct", "exposicion",
                                            "exposicion_escenario", "exposicion_evitada_pct",
                                            "metros_cerca_inundacion", "cruza_bloqueo", "encharcamientos_activos")})
            geometrias[(esc, p["lambda"])] = tuple(map(tuple, f["geometry"]["coordinates"]))
        print(f"  {esc}: {len(fc['features'])} rutas en {time.perf_counter() - t1:.1f} s")
    tabla = pd.DataFrame(todas)
    print(tabla.to_string(index=False))
    distintas = len({geometrias[(esc, 1.0)] for esc in ESCENARIOS})
    cambia = distintas > 1
    print(f"\nRutas distintas con lambda = 1 entre los {len(ESCENARIOS)} escenarios: {distintas}; "
          f"criterio de hecho (la ruta cambia con el escenario): {'cumple' if cambia else 'NO cumple'}")
    salida = {"type": "FeatureCollection",
              "features": [f for esc in ESCENARIOS for f in comparar(red, zocalo, cu, fecha, esc)["features"]]}
    ARCH_RUTAS_PRUEBA.write_text(json.dumps(salida, ensure_ascii=False), encoding="utf-8")
    print(f"Guardado {ARCH_RUTAS_PRUEBA.relative_to(cfg.RAIZ)} ({time.perf_counter() - t0:.0f} s)")
    if not cambia:
        sys.exit(1)


if __name__ == "__main__":
    main()
