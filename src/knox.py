"""S2 tarea 10 · Prueba de Knox: encharcamiento -> falla secundaria (patrones secuenciales).

Sigue el OT3 y el CE3 del acta de la Practica 01 y sus hipotesis:
    H1  hay un exceso de fallas secundarias a menos de 500 m y dentro de las 72 horas posteriores a un
        encharcamiento, respecto de lo que se obtiene al permutar las fechas dentro del mismo mes
    H2  si el efecto se propaga por las calles, el exceso es mas nitido medido sobre la red vial que en linea recta
    H3  si hay encadenamiento, el exceso despues del encharcamiento es mayor que antes; si es igual antes y despues,
        la explicacion mas probable es una causa comun (la lluvia)

Eventos: encharcamientos de SACMEX y fallas secundarias (bache, coladera, desazolve, fuga y socavon, de *0311 y de
SACMEX) de 2023 con coordenada (nivel de ubicacion 1: el punto de un codigo postal no sirve para medir 100 m).
Pares: cada encharcamiento contra cada falla a <= 2,000 m en linea recta y dentro de su mes +- 7 dias.

Para cada distancia d (100, 250, 500, 1,000 y 2,000 m), desfase h (1, 6, 24, 72 y 168 horas) y sentido (la falla
despues del encharcamiento o antes):
    observado    pares con distancia <= d y |desfase| <= h (tipo 'acumulado', la celda clasica de Knox). Tambien
                 por bandas, para ver hasta donde llega el exceso: 'banda_distancia' (d anterior < distancia <= d,
                 desfase <= h) y 'banda_desfase' (distancia <= d, h anterior < desfase <= h)
    esperado     promedio de 999 permutaciones de las fechas de los encharcamientos dentro del mismo mes (se conservan
                 los lugares, la hora del dia y la estacionalidad; solo se rompe el vinculo espacio-tiempo)
    razon_oe     observado / esperado; equivale al lift de la regla encharcamiento -> falla (Han et al., 2011)
    p_valor      (1 + permutaciones con conteo >= observado) / (1 + 999), una cola
    p_ajustado   Benjamini-Hochberg sobre las 50 celdas (2 sentidos x 25) de cada tabla (comparaciones multiples)
    envolvente   percentiles 2.5 y 97.5 de la razon en las permutaciones (lo que da el azar)
    ic           intervalo de confianza del 95% de la razon por bootstrap de encharcamientos (999 remuestreos; cada
                 encharcamiento entra con todos sus pares, porque los pares de un mismo evento no son independientes)
Robustez (CE3), con las mismas permutaciones: sin abril y por mitades del ano (segun el mes del encharcamiento).
    significativo  p_ajustado < 0.05 y razon > 1
    robusto        significativo, y razon > 1 sin abril y en las dos mitades del ano
H2 y H3 se miden con la diferencia de razones (red - recta; despues - antes) y su IC por bootstrap pareado.

Salidas (data/processed/):
    knox.csv              una fila por tipo, metodo (recta, red), sentido, distancia y desfase
    knox_desglose.csv     razon O/E por subconjunto, familia, fuente y mes en la celda de H1 y en la del ruteo
    knox_parametros.json  radio y ventana para el ruteo (t21), regla con que se eligieron (el radio mide solo el
                          exceso local, por encima del regional de 1 a 2 km) y veredicto de H1 a H3

Uso: python src/knox.py            (unos minutos: carga el grafo y hace 999 permutaciones)
     python src/knox.py --rapido   (99 permutaciones y 99 remuestreos, para probar)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy import sparse
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

DISTANCIAS = np.array([100, 250, 500, 1000, 2000])          # m
DESFASES = np.array([1, 6, 24, 72, 168])                     # horas (1 hora a 7 dias)
N_PERMUTACIONES = 999
N_BOOTSTRAP = 999
SEMILLA = 2023
ALFA = 0.05
METODOS = ("recta", "red")
SENTIDOS = ("despues", "antes")
FUENTES = ("0311", "sacmex")
TIPOS = {"acumulado": (True, True), "banda_distancia": (False, True), "banda_desfase": (True, False)}
SUBCONJUNTOS = {"todo": (range(1, 13), True), "sin_abril": ([m for m in range(1, 13) if m != 4], False),
                "ene_jun": (range(1, 7), True), "jul_dic": (range(7, 13), True)}
HIPOTESIS = {"distancia_m": 500, "desfase_h": 72}             # H1 del acta de la P01
ARCH_DESGLOSE = cfg.DIR_PROCESSED / "knox_desglose.csv"
ARCH_PARAMETROS = cfg.DIR_PROCESSED / "knox_parametros.json"
_A_METROS = Transformer.from_crs(cfg.CRS_GEO, cfg.CRS_METROS, always_xy=True)


# ---------------------------------------------------------------- datos

def eventos() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Encharcamientos y fallas secundarias de 2023 con coordenada (nivel 1), con x, y en metros (EPSG:6372)."""
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["fuente", "familia", "fecha_hora", "nivel_ubicacion",
                                                  "lat_ubic", "lon_ubic"])
    h = h[(h["nivel_ubicacion"] == 1) & h["lat_ubic"].notna()].copy()
    h["fecha_hora"] = pd.to_datetime(h["fecha_hora"])
    h = h[h["fecha_hora"].dt.year == cfg.ANIO]
    h["x"], h["y"] = _A_METROS.transform(h["lon_ubic"].to_numpy(), h["lat_ubic"].to_numpy())
    h["horas"] = (h["fecha_hora"] - pd.Timestamp(cfg.FECHA_INICIO)).dt.total_seconds() / 3600
    h["mes"] = h["fecha_hora"].dt.month
    ench = h[h["familia"] == cfg.FAMILIA_PRIMARIA].reset_index(drop=True)
    fallas = h[h["familia"].isin(cfg.FAMILIAS_OBJETIVO)].reset_index(drop=True)
    return ench, fallas


def pares(ench: pd.DataFrame, fallas: pd.DataFrame, d_max: float = float(DISTANCIAS.max())) -> pd.DataFrame:
    """Pares (encharcamiento i, falla j) a <= d_max en linea recta que pueden caer en algun desfase bajo alguna
    permutacion: la falla esta dentro del mes del encharcamiento +- 7 dias."""
    arbol = cKDTree(fallas[["x", "y"]].to_numpy())
    vecinos = arbol.query_ball_point(ench[["x", "y"]].to_numpy(), r=d_max)
    i = np.repeat(np.arange(len(ench)), [len(v) for v in vecinos])
    j = np.concatenate([np.asarray(v, dtype=np.int64) for v in vecinos])
    d = np.hypot(ench["x"].to_numpy()[i] - fallas["x"].to_numpy()[j],
                 ench["y"].to_numpy()[i] - fallas["y"].to_numpy()[j])
    inicio = pd.to_datetime(pd.DataFrame({"year": cfg.ANIO, "month": ench["mes"], "day": 1}))
    ini = ((inicio - pd.Timestamp(cfg.FECHA_INICIO)).dt.total_seconds() / 3600).to_numpy()
    fin = ini + inicio.dt.days_in_month.to_numpy() * 24
    tf = fallas["horas"].to_numpy()[j]
    ok = (tf >= ini[i] - DESFASES.max()) & (tf <= fin[i] + DESFASES.max())
    return pd.DataFrame({"i": i[ok], "j": j[ok], "d_recta": d[ok]})


def red_no_dirigida(G) -> tuple[sparse.csr_matrix, np.ndarray]:
    """Matriz de adyacencia sin sentido de circulacion (el agua y las cuadrillas no siguen los sentidos): entre dos
    nodos queda la arista mas corta de cualquiera de los dos sentidos. Devuelve tambien los nodos en metros."""
    nodos = list(G.nodes)
    pos = {n: k for k, n in enumerate(nodos)}
    a = np.fromiter((pos[u] for u, v in G.edges()), dtype=np.int64)
    b = np.fromiter((pos[v] for u, v in G.edges()), dtype=np.int64)
    largo = np.fromiter((float(d["length"]) for _, _, d in G.edges(data=True)), dtype=np.float64)
    par = pd.DataFrame({"a": np.minimum(a, b), "b": np.maximum(a, b), "largo": largo})
    par = par[par["a"] != par["b"]].groupby(["a", "b"], as_index=False)["largo"].min()
    n = len(nodos)
    W = sparse.csr_matrix((par["largo"].to_numpy(), (par["a"].to_numpy(), par["b"].to_numpy())), shape=(n, n))
    x, y = _A_METROS.transform(np.array([G.nodes[k]["x"] for k in nodos]), np.array([G.nodes[k]["y"] for k in nodos]))
    return W, np.column_stack([x, y])


def distancia_red(ench: pd.DataFrame, fallas: pd.DataFrame, p: pd.DataFrame,
                  d_max: float = float(DISTANCIAS.max())) -> np.ndarray:
    """Distancia sobre la red vial: ruta mas corta entre los nodos mas cercanos a cada evento, mas el tramo de cada
    punto a su nodo. inf si pasa de d_max."""
    import osmnx as ox
    W, xy = red_no_dirigida(ox.load_graphml(cfg.ARCH_GRAFO))
    arbol = cKDTree(xy)
    snap_e, nodo_e = arbol.query(ench[["x", "y"]].to_numpy())
    snap_f, nodo_f = arbol.query(fallas[["x", "y"]].to_numpy())
    pi, pj = p["i"].to_numpy(), p["j"].to_numpy()
    fuentes, fila = np.unique(nodo_e[pi], return_inverse=True)
    resultado = np.full(len(p), np.inf)
    for ini in range(0, len(fuentes), 100):
        dist = dijkstra(W, directed=False, indices=fuentes[ini:ini + 100], limit=d_max)
        k = np.where((fila >= ini) & (fila < ini + 100))[0]
        resultado[k] = dist[fila[k] - ini, nodo_f[pj[k]]] + snap_e[pi[k]] + snap_f[pj[k]]
    resultado[resultado > d_max] = np.inf
    return resultado


# ---------------------------------------------------------------- conteos y permutaciones

def permutaciones_por_mes(meses: np.ndarray, n: int, semilla: int) -> np.ndarray:
    """n permutaciones de los indices de los encharcamientos; cada una baraja solo dentro de su mes."""
    rng = np.random.default_rng(semilla)
    grupos = [np.where(meses == m)[0] for m in np.unique(meses)]
    salida = np.empty((n, len(meses)), dtype=np.int64)
    for k in range(n):
        perm = np.arange(len(meses))
        for g in grupos:
            perm[g] = rng.permutation(g)
        salida[k] = perm
    return salida


def conteos_permutados(ench: pd.DataFrame, fallas: pd.DataFrame, p: pd.DataFrame, d_red: np.ndarray,
                       n_perm: int, semilla: int = SEMILLA) -> dict:
    """Conteos no acumulados, observados y de cada permutacion (las mismas para todo lo demas).
    fino      [metodo, mes del encharcamiento, falla en abril, familia, fuente, sentido, distancia, desfase]
    por_ench  [encharcamiento, metodo, sentido, distancia, desfase] (para el bootstrap)"""
    nd, nt, nf, ne = len(DISTANCIAS), len(DESFASES), len(cfg.FAMILIAS_OBJETIVO), len(ench)
    pi, pj = p["i"].to_numpy(), p["j"].to_numpy()
    dcls = [np.searchsorted(DISTANCIAS, p["d_recta"].to_numpy()), np.searchsorted(DISTANCIAS, d_red)]
    fam = pd.Categorical(fallas["familia"], categories=cfg.FAMILIAS_OBJETIVO).codes[pj].astype(np.int64)
    fuente = pd.Categorical(fallas["fuente"], categories=FUENTES).codes[pj].astype(np.int64)
    if (fam < 0).any() or (fuente < 0).any():
        raise ValueError("familia o fuente fuera de las categorias esperadas")
    abril = (fallas["mes"].to_numpy()[pj] == 4).astype(np.int64)
    base = (((ench["mes"].to_numpy()[pi] - 1) * 2 + abril) * nf + fam) * 2 + fuente
    celdas = 2 * nd * nt
    te, tf = ench["horas"].to_numpy(), fallas["horas"].to_numpy()[pj]

    def contar(t_ench: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        delta = tf - t_ench[pi]
        tcls = np.searchsorted(DESFASES, np.abs(delta))
        sentido = (delta < 0).astype(np.int64)
        fino, por_ench = [], []
        for m in range(2):
            ok = (dcls[m] < nd) & (tcls < nt) & (delta != 0)
            celda = (sentido[ok] * nd + dcls[m][ok]) * nt + tcls[ok]
            fino.append(np.bincount(base[ok] * celdas + celda, minlength=12 * 2 * nf * 2 * celdas))
            por_ench.append(np.bincount(pi[ok] * celdas + celda, minlength=ne * celdas).reshape(ne, 2, nd, nt))
        return (np.stack(fino).reshape(2, 12, 2, nf, 2, 2, nd, nt).astype(np.int32),
                np.stack(por_ench, axis=1).astype(np.float64))

    obs_fino, obs_ench = contar(te)
    perms = permutaciones_por_mes(ench["mes"].to_numpy(), n_perm, semilla)
    nulos_fino = np.empty((n_perm,) + obs_fino.shape, dtype=np.int32)
    esp_ench = np.zeros_like(obs_ench)
    for k in range(n_perm):
        nulos_fino[k], e = contar(te[perms[k]])
        esp_ench += e
    esp_ench /= n_perm
    return {"obs_fino": obs_fino, "nulos_fino": nulos_fino, "obs_ench": obs_ench, "esp_ench": esp_ench}


def reducir(fino: np.ndarray, meses=range(1, 13), con_abril: bool = True, familias=None, fuentes=None) -> np.ndarray:
    """Suma el tensor fino (con o sin el eje de permutaciones al frente) a [..., metodo, sentido, distancia, desfase]."""
    w_mes = np.isin(np.arange(1, 13), list(meses))
    w_abril = np.array([True, con_abril])
    w_fam = np.ones(len(cfg.FAMILIAS_OBJETIVO), bool) if familias is None else np.isin(cfg.FAMILIAS_OBJETIVO, familias)
    w_fuente = np.ones(len(FUENTES), bool) if fuentes is None else np.isin(FUENTES, fuentes)
    w = (w_mes[:, None, None, None] & w_abril[None, :, None, None] & w_fam[None, None, :, None]
         & w_fuente[None, None, None, :]).astype(np.int64)
    k = fino.ndim - 8
    return np.tensordot(fino.astype(np.int64), w, axes=([k + 1, k + 2, k + 3, k + 4], [0, 1, 2, 3]))


def acumular(c: np.ndarray, tipo: str) -> np.ndarray:
    """Conteos no acumulados [..., sentido, distancia, desfase] -> acumulados segun el tipo de tabla."""
    acum_d, acum_t = TIPOS[tipo]
    c = np.asarray(c, dtype=np.float64)
    if acum_d:
        c = c.cumsum(axis=-2)
    if acum_t:
        c = c.cumsum(axis=-1)
    return c


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    orden = np.argsort(p)
    m = len(p)
    ajust = np.minimum.accumulate((p[orden] * m / np.arange(1, m + 1))[::-1])[::-1]
    salida = np.empty(m)
    salida[orden] = np.minimum(ajust, 1)
    return salida


def resumen(obs: np.ndarray, nulos: np.ndarray) -> dict:
    """obs [metodo, sentido, distancia, desfase] y nulos [n_perm, ...] -> esperado, razon, p, BH y envolvente."""
    esperado = nulos.mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        razon = np.where(esperado > 0, obs / esperado, np.nan)
        razon_nulos = np.where(esperado > 0, nulos / esperado, np.nan)
        env_inf = np.nanpercentile(razon_nulos, 2.5, axis=0)
        env_sup = np.nanpercentile(razon_nulos, 97.5, axis=0)
    p = (1 + (nulos >= obs).sum(axis=0)) / (1 + len(nulos))
    p_aj = np.stack([benjamini_hochberg(p[m].ravel()).reshape(p[m].shape) for m in range(p.shape[0])])
    return {"observado": obs, "esperado": esperado, "razon_oe": razon, "envolvente_inf": env_inf,
            "envolvente_sup": env_sup, "p_valor": p, "p_ajustado": p_aj}


def bootstrap(obs_ench: np.ndarray, esp_ench: np.ndarray, n_boot: int, semilla: int = SEMILLA) -> tuple:
    """Remuestreo de encharcamientos con reemplazo: O* y E* [n_boot, metodo, sentido, distancia, desfase]."""
    rng = np.random.default_rng(semilla + 1)
    n = obs_ench.shape[0]
    W = rng.multinomial(n, np.full(n, 1 / n), size=n_boot).astype(np.float64)
    forma = (n_boot,) + obs_ench.shape[1:]
    return (W @ obs_ench.reshape(n, -1)).reshape(forma), (W @ esp_ench.reshape(n, -1)).reshape(forma)


def _ic(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanpercentile(x, 2.5, axis=0), np.nanpercentile(x, 97.5, axis=0)


# ---------------------------------------------------------------- tablas

def construir_tabla(c: dict, O_b: np.ndarray, E_b: np.ndarray) -> pd.DataFrame:
    nd, nt = len(DISTANCIAS), len(DESFASES)
    filas = []
    for tipo, (acum_d, acum_t) in TIPOS.items():
        res = {s: resumen(acumular(reducir(c["obs_fino"], meses, abril), tipo),
                          acumular(reducir(c["nulos_fino"], meses, abril), tipo))
               for s, (meses, abril) in SUBCONJUNTOS.items()}
        with np.errstate(invalid="ignore", divide="ignore"):
            rb = acumular(O_b, tipo) / acumular(E_b, tipo)                  # [B, metodo, sentido, d, h]
        ic_inf, ic_sup = _ic(rb)
        dif_da_inf, dif_da_sup = _ic(rb[:, :, 0] - rb[:, :, 1])            # [metodo, d, h]
        dif_rr_inf, dif_rr_sup = _ic(rb[:, 1] - rb[:, 0])                  # [sentido, d, h]
        r = res["todo"]
        for m, metodo in enumerate(METODOS):
            for s, sentido in enumerate(SENTIDOS):
                for a in range(nd):
                    for b in range(nt):
                        i = (m, s, a, b)
                        fila = {"tipo": tipo, "metodo": metodo, "sentido": sentido,
                                "distancia_desde_m": 0 if acum_d or a == 0 else int(DISTANCIAS[a - 1]),
                                "distancia_m": int(DISTANCIAS[a]),
                                "desfase_desde_h": 0 if acum_t or b == 0 else int(DESFASES[b - 1]),
                                "desfase_h": int(DESFASES[b]),
                                **{k: float(v[i]) for k, v in r.items()},
                                "ic_inf": float(ic_inf[i]), "ic_sup": float(ic_sup[i])}
                        for sub in ("sin_abril", "ene_jun", "jul_dic"):
                            fila[f"razon_oe_{sub}"] = float(res[sub]["razon_oe"][i])
                            fila[f"p_ajustado_{sub}"] = float(res[sub]["p_ajustado"][i])
                        if sentido == "despues":
                            antes = (m, 1, a, b)
                            fila["dif_despues_antes"] = float(r["razon_oe"][i] - r["razon_oe"][antes])
                            fila["ic_dif_despues_antes_inf"] = float(dif_da_inf[m, a, b])
                            fila["ic_dif_despues_antes_sup"] = float(dif_da_sup[m, a, b])
                        if metodo == "red":
                            recta = (0, s, a, b)
                            fila["dif_red_recta"] = float(r["razon_oe"][i] - r["razon_oe"][recta])
                            fila["ic_dif_red_recta_inf"] = float(dif_rr_inf[s, a, b])
                            fila["ic_dif_red_recta_sup"] = float(dif_rr_sup[s, a, b])
                        filas.append(fila)
    t = pd.DataFrame(filas)
    t["observado"] = t["observado"].round().astype(int)
    t["significativo"] = (t["p_ajustado"] < ALFA) & (t["razon_oe"] > 1)
    t["robusto"] = (t["significativo"] & (t["razon_oe_sin_abril"] > 1) & (t["razon_oe_ene_jun"] > 1)
                    & (t["razon_oe_jul_dic"] > 1))
    t["n_permutaciones"] = len(c["nulos_fino"])
    t["n_bootstrap"] = len(O_b)
    return t


def _primera_racha(valores, banderas):
    """Mayor valor de la primera racha de banderas verdaderas."""
    ultimo = None
    for v, b in zip(valores, banderas):
        if b:
            ultimo = v
        elif ultimo is not None:
            break
    return ultimo


def elegir_parametros(t: pd.DataFrame, c: dict, O_b: np.ndarray, E_b: np.ndarray) -> dict:
    """Radio y ventana del ruteo (t21), en linea recta y despues del encharcamiento (el ruteo mide cercania en recta).
    ventana_h  ultima banda de desfase de la primera racha con exceso robusto, con distancia <= 500 m (H1)
    radio_m    mayor distancia d < 2 km en que el exceso acumulado (<= d, <= ventana) supera al de la banda de 1 a
               2 km con IC del 95% por bootstrap > 1 (los conjuntos <= d estan anidados, por eso la mayor y no una
               racha). El exceso que no decae con la distancia es la huella regional de
               la tormenta (la lluvia cubre kilometros); el radio mide solo el exceso local, el que esta por encima
    Si algo no resulta, se usan los valores de H1 (500 m y 72 h) y se dice en 'regla'."""
    regla = []
    sel = t[(t["metodo"] == "recta") & (t["sentido"] == "despues")]
    bt = sel[(sel["tipo"] == "banda_desfase") & (sel["distancia_m"] == HIPOTESIS["distancia_m"])].sort_values("desfase_h")
    ventana = _primera_racha(bt["desfase_h"], bt["robusto"])
    if ventana is None:
        ventana = HIPOTESIS["desfase_h"]
        regla.append("ventana: sin bandas de desfase con exceso robusto a <= 500 m; se usa la de H1 (72 h)")
    else:
        regla.append("ventana: ultima banda de desfase de la primera racha con exceso robusto a <= 500 m")
    b = int(np.where(DESFASES == ventana)[0][0])

    def relativa(O, E):  # O, E [..., distancia] no acumulados en distancia, acumulados en desfase hasta la ventana
        with np.errstate(invalid="ignore", divide="ignore"):
            return (O.cumsum(axis=-1) / E.cumsum(axis=-1)) / (O[..., -1:] / E[..., -1:])
    rel = relativa(c["obs_ench"].sum(axis=0)[0, 0].cumsum(axis=-1)[:, b],
                   c["esp_ench"].sum(axis=0)[0, 0].cumsum(axis=-1)[:, b])
    rel_b = relativa(O_b[:, 0, 0].cumsum(axis=-1)[:, :, b], E_b[:, 0, 0].cumsum(axis=-1)[:, :, b])
    ic_inf, ic_sup = _ic(rel_b)
    radio = max((int(d) for d, ok in zip(DISTANCIAS[:-1], ic_inf[:-1] > 1) if ok), default=None)
    if radio is None:
        radio = HIPOTESIS["distancia_m"]
        regla.append("radio: ningun exceso local supera al regional (1 a 2 km); se usa el de H1 (500 m)")
    else:
        regla.append("radio: mayor distancia con exceso acumulado por encima del de la banda de 1 a 2 km (IC95 > 1)")
    return {"radio_m": int(radio), "ventana_h": int(ventana), "regla": "; ".join(regla),
            "exceso_local": {"desfase_h": int(ventana), "referencia": "banda de 1,000 a 2,000 m",
                             "distancia_m": DISTANCIAS[:-1].tolist(),
                             "razon_relativa": np.round(rel[:-1], 3).tolist(),
                             "ic95_inf": np.round(ic_inf[:-1], 3).tolist(), "ic95_sup": np.round(ic_sup[:-1], 3).tolist()}}


def veredictos(t: pd.DataFrame, distancia: int, desfase: int) -> dict:
    """H1 a H3 en una celda acumulada (distancia <= d, desfase <= h)."""
    c = t[(t["tipo"] == "acumulado") & (t["distancia_m"] == distancia) & (t["desfase_h"] == desfase)]
    fila = {(r.metodo, r.sentido): r for r in c.itertuples()}
    rd, ra, red = fila[("recta", "despues")], fila[("recta", "antes")], fila[("red", "despues")]
    h1 = ("se sostiene" if rd.robusto else "significativo pero no robusto" if rd.significativo
          else "no se sostiene")
    if red.ic_dif_red_recta_inf > 0:
        h2 = "se sostiene: el exceso es mayor sobre la red"
    elif red.ic_dif_red_recta_sup < 0:
        h2 = "no se sostiene: el exceso es menor sobre la red"
    else:
        h2 = "no se distingue: el IC de la diferencia incluye 0"
    if not rd.significativo:
        h3 = "sin exceso despues del encharcamiento"
    elif rd.ic_dif_despues_antes_inf > 0:
        h3 = "compatible con encadenamiento: el exceso despues es mayor que antes"
    elif ra.significativo:
        h3 = "causa comun: hay exceso antes y despues y la diferencia no es significativa"
    else:
        h3 = "no concluyente: exceso solo despues, pero la diferencia con antes no es significativa"

    def resumen_fila(r):
        return {"observado": int(r.observado), "esperado": round(float(r.esperado), 1),
                "razon_oe": round(float(r.razon_oe), 3), "ic95": [round(float(r.ic_inf), 3), round(float(r.ic_sup), 3)],
                "p_ajustado": round(float(r.p_ajustado), 4), "robusto": bool(r.robusto)}
    return {"distancia_m": distancia, "desfase_h": desfase, "H1": h1, "H2": h2, "H3": h3,
            "recta_despues": resumen_fila(rd), "recta_antes": resumen_fila(ra), "red_despues": resumen_fila(red),
            "dif_despues_antes": round(float(rd.dif_despues_antes), 3),
            "ic95_dif_despues_antes": [round(float(rd.ic_dif_despues_antes_inf), 3),
                                       round(float(rd.ic_dif_despues_antes_sup), 3)],
            "dif_red_recta": round(float(red.dif_red_recta), 3),
            "ic95_dif_red_recta": [round(float(red.ic_dif_red_recta_inf), 3), round(float(red.ic_dif_red_recta_sup), 3)]}


def desglose(c: dict, ench: pd.DataFrame, celdas: list[tuple[str, int, int]]) -> pd.DataFrame:
    """Razon O/E acumulada por subconjunto, familia, fuente y mes en las celdas pedidas (etiqueta, d, h)."""
    grupos = [("subconjunto", s, dict(meses=SUBCONJUNTOS[s][0], con_abril=SUBCONJUNTOS[s][1])) for s in SUBCONJUNTOS]
    grupos += [("familia", f, dict(familias=[f])) for f in cfg.FAMILIAS_OBJETIVO]
    grupos += [("fuente", f, dict(fuentes=[f])) for f in FUENTES]
    grupos += [("mes", str(int(m)), dict(meses=[int(m)])) for m in sorted(ench["mes"].unique())]
    filas = []
    for grupo, valor, kw in grupos:
        r = resumen(acumular(reducir(c["obs_fino"], **kw), "acumulado"),
                    acumular(reducir(c["nulos_fino"], **kw), "acumulado"))
        n_ench = int(ench["mes"].isin(list(kw["meses"])).sum()) if "meses" in kw else len(ench)
        for etiqueta, dist, desf in celdas:
            a, b = int(np.where(DISTANCIAS == dist)[0][0]), int(np.where(DESFASES == desf)[0][0])
            for m, metodo in enumerate(METODOS):
                for s, sentido in enumerate(SENTIDOS):
                    i = (m, s, a, b)
                    filas.append({"celda": etiqueta, "grupo": grupo, "valor": valor, "metodo": metodo,
                                  "sentido": sentido, "distancia_m": dist, "desfase_h": desf,
                                  "encharcamientos": n_ench, **{k: float(v[i]) for k, v in r.items()}})
    d = pd.DataFrame(filas).drop(columns="p_ajustado")   # el BH de resumen() es sobre 50 celdas, aqui no aplica
    d["observado"] = d["observado"].round().astype(int)
    d["significativo"] = (d["p_valor"] < ALFA) & (d["razon_oe"] > 1)
    return d


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--rapido", action="store_true", help="99 permutaciones y 99 remuestreos (prueba)")
    args = a.parse_args()
    n_perm = 99 if args.rapido else N_PERMUTACIONES
    n_boot = 99 if args.rapido else N_BOOTSTRAP
    t0 = time.perf_counter()

    ench, fallas = eventos()
    p = pares(ench, fallas)
    print(f"Encharcamientos con coordenada: {len(ench):,}; fallas secundarias con coordenada: {len(fallas):,}")
    print(f"Pares a <= {DISTANCIAS.max():,} m en recta y en el mes +- 7 dias: {len(p):,}")
    d_red = distancia_red(ench, fallas, p)
    print(f"  de ellos a <= {DISTANCIAS.max():,} m sobre la red: {np.isfinite(d_red).sum():,} "
          f"({time.perf_counter() - t0:.0f} s)", flush=True)

    c = conteos_permutados(ench, fallas, p, d_red, n_perm)
    # Comprobaciones internas: el tensor fino y el de encharcamientos cuentan lo mismo
    if not np.array_equal(reducir(c["obs_fino"]), c["obs_ench"].sum(axis=0).astype(np.int64)):
        raise AssertionError("el conteo por encharcamiento no coincide con el tensor fino")
    if not np.allclose(reducir(c["nulos_fino"]).mean(axis=0), c["esp_ench"].sum(axis=0)):
        raise AssertionError("el esperado por encharcamiento no coincide con el de las permutaciones")
    print(f"{n_perm} permutaciones listas ({time.perf_counter() - t0:.0f} s)", flush=True)

    O_b, E_b = bootstrap(c["obs_ench"], c["esp_ench"], n_boot)
    t = construir_tabla(c, O_b, E_b)
    t.to_csv(cfg.ARCH_KNOX, index=False)
    param = elegir_parametros(t, c, O_b, E_b)
    d = desglose(c, ench, [("hipotesis_h1", HIPOTESIS["distancia_m"], HIPOTESIS["desfase_h"]),
                           ("ruteo", param["radio_m"], param["ventana_h"])])
    d.to_csv(ARCH_DESGLOSE, index=False)

    salida = {**param,
              "veredicto_h1_500m_72h": veredictos(t, HIPOTESIS["distancia_m"], HIPOTESIS["desfase_h"]),
              "veredicto_celda_ruteo": veredictos(t, param["radio_m"], param["ventana_h"]),
              "n_permutaciones": n_perm, "n_bootstrap": n_boot, "encharcamientos": len(ench),
              "fallas": len(fallas), "pares": len(p), "pares_red": int(np.isfinite(d_red).sum()),
              "fuente": str(cfg.ARCH_KNOX.relative_to(cfg.RAIZ))}
    ARCH_PARAMETROS.write_text(json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")

    ver = t[(t["tipo"] == "acumulado") & (t["sentido"] == "despues") & (t["desfase_h"] == HIPOTESIS["desfase_h"])]
    print("\nRazon O/E acumulada despues del encharcamiento, desfase <= 72 h:")
    print(ver[["metodo", "distancia_m", "observado", "esperado", "razon_oe", "ic_inf", "ic_sup", "p_ajustado",
               "robusto"]].round(3).to_string(index=False))
    for k in ("veredicto_h1_500m_72h", "veredicto_celda_ruteo"):
        v = salida[k]
        print(f"\n{k} ({v['distancia_m']} m, {v['desfase_h']} h):\n  H1: {v['H1']}\n  H2: {v['H2']}\n  H3: {v['H3']}")
    print(f"\nParametros para el ruteo: radio {param['radio_m']} m, ventana {param['ventana_h']} h\n  {param['regla']}")
    print(f"  exceso local relativo a la banda de 1 a 2 km: {param['exceso_local']}")
    print(f"Guardado {cfg.ARCH_KNOX.relative_to(cfg.RAIZ)}, {ARCH_DESGLOSE.relative_to(cfg.RAIZ)} y "
          f"{ARCH_PARAMETROS.relative_to(cfg.RAIZ)} ({time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    main()
