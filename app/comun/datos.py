"""Datos de la app, cargados una vez por servidor.

La red vial (src/ruteo.py, cargar_red) tarda cerca de un minuto: se empieza a cargar en un hilo en cuanto se abre
cualquier página (precargar_red), para que al llegar a "El recorrido" ya esté lista o falte poco. El resto son
lecturas de data/processed/ en st.cache_data.
"""

from __future__ import annotations

import pickle
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))
import config as cfg  # noqa: E402
import ruteo as R  # noqa: E402

FECHA_MIN, FECHA_MAX, FECHA_EJEMPLO = date(2023, 2, 1), date(2023, 12, 28), date(2023, 8, 21)
FAMILIAS_FALLA = ["fuga", "bache", "desazolve", "coladera", "socavon"]  # fallas secundarias (y del modelo)

# ---------------------------------------------------------------- red vial en segundo plano
# cargar_red() arma la red en Python puro durante cerca de un minuto. En un hilo del servidor acapara el intérprete
# (GIL) y la app deja de responder; por eso se arma en un proceso aparte que la guarda en CACHE_RED (pickle), y el
# servidor solo la lee (unos segundos). El caché se rehace solo si cambia alguna de sus entradas o src/ruteo.py.

CACHE_RED = cfg.DIR_PROCESSED / "red_vial_cache.pkl"
ENTRADAS_RED = [cfg.ARCH_GRAFO, R.ARCH_PREDICCIONES, R.ARCH_KNOX_PARAMETROS, cfg.ARCH_HECHOS, cfg.ARCH_CELDAS,
                cfg.DIR_CAPAS / "ageb.parquet", RAIZ / "src" / "ruteo.py"]
_ARMAR = ("import os, pickle, sys; sys.path.insert(0, sys.argv[1]); import ruteo; red = ruteo.cargar_red(); "
          "tmp = sys.argv[2] + '.tmp'; pickle.dump(red, open(tmp, 'wb'), protocol=pickle.HIGHEST_PROTOCOL); "
          "os.replace(tmp, sys.argv[2])")
_RED: dict = {"red": None, "proceso": None}
_CANDADO = threading.Lock()


def _cache_vigente() -> bool:
    if not CACHE_RED.exists():
        return False
    t = CACHE_RED.stat().st_mtime
    return all(not p.exists() or p.stat().st_mtime <= t for p in ENTRADAS_RED)


def precargar_red() -> None:
    """Si no hay caché vigente, lanza el proceso que la arma (sin esperar)."""
    with _CANDADO:
        if _RED["red"] is not None or _RED["proceso"] is not None or _cache_vigente():
            return
        bitacora = open(CACHE_RED.with_suffix(".log"), "w", encoding="utf-8")  # errores del proceso (si los hay)
        _RED["proceso"] = subprocess.Popen([sys.executable, "-c", _ARMAR, str(RAIZ / "src"), str(CACHE_RED)],
                                           stdout=subprocess.DEVNULL, stderr=bitacora)


def red_lista() -> bool:
    """True si red_vial() ya no tiene que esperar a que se arme la red."""
    p = _RED["proceso"]
    return _RED["red"] is not None or (_cache_vigente() and (p is None or p.poll() is not None))


def red_vial() -> R.Red:
    """Espera a que termine el proceso (si falta), lee el caché una vez por servidor y devuelve la red."""
    with _CANDADO:
        if _RED["red"] is not None:
            return _RED["red"]
    precargar_red()
    p = _RED["proceso"]
    if p is not None:
        if p.wait() != 0:
            _RED["proceso"] = None
            err = CACHE_RED.with_suffix(".log").read_text(encoding="utf-8", errors="replace")
            raise RuntimeError("No se pudo armar la red vial:\n" + err[-2000:])
    with _CANDADO:
        if _RED["red"] is None:
            with open(CACHE_RED, "rb") as f:
                _RED["red"] = pickle.load(f)
        return _RED["red"]


# ---------------------------------------------------------------- tablas

@st.cache_data(show_spinner=False)
def celdas() -> gpd.GeoDataFrame:
    g = gpd.read_parquet(cfg.ARCH_CELDAS, columns=["celda_h3", "alcaldia", "geometry"]).to_crs(cfg.CRS_GEO)
    g["geometry"] = g.geometry.simplify(0.0001)
    return g


@st.cache_data(show_spinner=False)
def serie_diaria() -> pd.DataFrame:
    s = pd.read_csv(cfg.DIR_PROCESSED / "tableau" / "serie_diaria_familia.csv", parse_dates=["fecha"])
    s["fallas"] = s[[c for c in FAMILIAS_FALLA if c in s.columns]].sum(axis=1)
    return s


ARCH_CLIMA = cfg.DIR_PROCESSED / "clima_2023.csv"


@st.cache_data(show_spinner=False)
def clima() -> pd.DataFrame | None:
    """Clima diario de 2023 (src/clima_2023.py): clase lluvia / normal / soleado y escenario sugerido.
    None si no se ha corrido el script (la app entonces deja elegir el clima a mano)."""
    if not ARCH_CLIMA.exists():
        return None
    return pd.read_csv(ARCH_CLIMA, parse_dates=["fecha"])


def clima_del_dia(fecha) -> dict | None:
    c = clima()
    if c is None:
        return None
    fila = c[c["fecha"] == pd.Timestamp(fecha)]
    return None if fila.empty else fila.iloc[0].to_dict()


HUECO_ABRIL = (date(2023, 4, 12), date(2023, 4, 30))   # casi sin captura de SACMEX (src/modelado.py)
NOMBRE_FAMILIA = {"fuga": "Fugas de agua", "bache": "Baches", "desazolve": "Desazolve", "coladera": "Coladeras",
                  "socavon": "Socavones", "encharcamiento": "Encharcamientos"}


@st.cache_data(show_spinner=False)
def predicciones() -> pd.DataFrame:
    """Nivel de riesgo de cada celda y día (t19), del 1 de febrero al 28 de diciembre. Es la misma tabla que usa el
    ruteo; se lee aparte para que el calendario no tenga que esperar a la red vial."""
    n = pd.read_parquet(R.ARCH_PREDICCIONES, columns=["celda_h3", "fecha", "conjunto", "nivel"])
    n["fecha"] = pd.to_datetime(n["fecha"])
    return n


@st.cache_data(show_spinner=False)
def calendario_2023() -> pd.DataFrame:
    """Una fila por día de 2023: celdas por nivel, % en alto o crítico, fallas por familia y clima."""
    n = predicciones()
    por_nivel = (n.groupby(["fecha", "nivel"]).size().unstack(fill_value=0)
                 .reindex(columns=["bajo", "medio", "alto", "critico"], fill_value=0))
    por_nivel["celdas"] = por_nivel.sum(axis=1)
    por_nivel["pct_alto_critico"] = 100 * (por_nivel["alto"] + por_nivel["critico"]) / por_nivel["celdas"]
    por_nivel["conjunto"] = n.groupby("fecha")["conjunto"].first()
    dias = pd.DataFrame({"fecha": pd.date_range("2023-01-01", "2023-12-31", freq="D")})
    s = serie_diaria()
    t = dias.merge(s, on="fecha", how="left").merge(por_nivel.reset_index(), on="fecha", how="left")
    cl = clima()
    if cl is not None:
        t = t.merge(cl[["fecha", "lluvia_max_mm", "temp_max", "temp_min", "horas_lluvia", "clase"]], on="fecha",
                    how="left")
    t["hueco"] = t["fecha"].dt.date.between(*HUECO_ABRIL)
    return t


@st.cache_data(show_spinner=False)
def niveles_de(fecha: str) -> gpd.GeoDataFrame:
    n = predicciones()
    return celdas().merge(n.loc[n["fecha"] == pd.Timestamp(fecha), ["celda_h3", "nivel"]], on="celda_h3")


@st.cache_data(show_spinner=False)
def cifras_inicio() -> dict:
    """Cifras de la portada, calculadas de las salidas del proyecto (nada escrito a mano)."""
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia"])
    conteo = h["familia"].value_counts()
    met = pd.read_csv(cfg.ARCH_METRICAS)
    lgb = met[(met["conjunto"] == "prueba") & (met["modelo"] == "lightgbm")].iloc[0]
    s = serie_diaria()
    rango = s[(s["fecha"].dt.date >= FECHA_MIN) & (s["fecha"].dt.date <= FECHA_MAX)]
    peor = rango.loc[rango["encharcamiento"].idxmax()]
    return {
        "reportes": int(len(h)),
        "fallas": int(conteo.reindex(FAMILIAS_FALLA).fillna(0).sum()),
        "encharcamientos": int(conteo.get("encharcamiento", 0)),
        "celdas": int(len(pd.read_parquet(cfg.ARCH_CELDAS, columns=["celda_h3"]))),
        "pr_auc": float(lgb["pr_auc"]),
        "peor_dia": peor["fecha"].date(),
        "peor_dia_ench": int(peor["encharcamiento"]),
        "peor_dia_fallas": int(peor["fallas"]),
    }
