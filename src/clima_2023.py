"""Rediseno de la app · Clima diario de 2023 en la CDMX (Open-Meteo) cruzado con los encharcamientos reportados.

Fuente: API historica de Open-Meteo (https://open-meteo.com/en/docs/historical-weather-api, sin clave; datos de
reanalisis ERA5 / ERA5-Land de Copernicus, licencia CC BY 4.0). Se piden 4 puntos de la ciudad para no depender de
uno solo: en la CDMX puede llover fuerte en el sur y nada en el norte el mismo dia.

Salida: data/processed/clima_2023.csv, un renglon por dia del 2023:
    fecha, lluvia_mm (promedio de los 4 puntos), lluvia_max_mm (el punto con mas lluvia), horas_lluvia (maximo),
    nubosidad_pct (promedio), horas_sol (promedio), temp_max, temp_min (promedio), encharcamientos (reportados ese
    dia, todos), encharcamientos_ubicados (los que tienen coordenada: los que usa el ruteo), clase, escenario
Clase del dia (para el cielo de la vista de manejo y el calendario):
    lluvia   si lluvia_max_mm >= 2 o hubo encharcamientos reportados
    soleado  si lluvia_max_mm < 0.5 y nubosidad_pct < 40
    normal   el resto
Escenario sugerido para el ruteo (src/ruteo.py):
    encharcamiento  si hubo encharcamientos con coordenada ese dia (la ventana de Knox es de 24 h y termina al cierre)
    lluvia          si la clase es lluvia
    seco            el resto
El JSON crudo se guarda en data/raw/clima/open_meteo_2023.json con su huella SHA-256 (ver docs/fuentes_datos.md).

Uso: python src/clima_2023.py            (descarga si falta el JSON crudo)
     python src/clima_2023.py --forzar   (vuelve a descargar)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

ARCH_CRUDO = cfg.DIR_RAW / "clima" / "open_meteo_2023.json"
ARCH_CLIMA = cfg.DIR_PROCESSED / "clima_2023.csv"
URL = "https://archive-api.open-meteo.com/v1/archive"

# nombre, lat, lon (un punto por zona de la ciudad)
PUNTOS = [
    ("norte", 19.4840, -99.1170),     # La Villa, Gustavo A. Madero
    ("centro", 19.4326, -99.1332),    # Zocalo, Cuauhtemoc
    ("sur", 19.3100, -99.1700),       # Coyoacan / Tlalpan
    ("oriente", 19.3570, -99.0630),   # Iztapalapa
]
VARIABLES = ["precipitation_sum", "precipitation_hours", "cloud_cover_mean", "sunshine_duration",
             "temperature_2m_max", "temperature_2m_min"]

LLUVIA_MM = 2.0
SECO_MM = 0.5
NUBES_SOLEADO = 40.0


def url_consulta() -> str:
    params = {
        "latitude": ",".join(f"{p[1]:.4f}" for p in PUNTOS),
        "longitude": ",".join(f"{p[2]:.4f}" for p in PUNTOS),
        "start_date": cfg.FECHA_INICIO, "end_date": cfg.FECHA_FIN,
        "daily": ",".join(VARIABLES), "timezone": "America/Mexico_City",
    }
    return URL + "?" + urllib.parse.urlencode(params, safe=",")


def descargar(forzar: bool = False) -> Path:
    if ARCH_CRUDO.exists() and not forzar:
        return ARCH_CRUDO
    ARCH_CRUDO.parent.mkdir(parents=True, exist_ok=True)
    url = url_consulta()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ruteo-cdmx-escuela"}),
                                timeout=60) as r:
        contenido = r.read()
    datos = json.loads(contenido)
    if isinstance(datos, dict) and datos.get("error"):
        raise RuntimeError(f"Open-Meteo respondio con error: {datos.get('reason')}")
    ARCH_CRUDO.write_bytes(contenido)
    print(f"Descargado {ARCH_CRUDO.relative_to(cfg.RAIZ)} ({len(contenido):,} bytes) el {dt.date.today()}")
    print(f"  URL: {url}")
    return ARCH_CRUDO


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def clima_por_punto(ruta: Path) -> pd.DataFrame:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if isinstance(datos, dict):                 # un solo punto: Open-Meteo devuelve un objeto y no una lista
        datos = [datos]
    if len(datos) != len(PUNTOS):
        raise ValueError(f"Se esperaban {len(PUNTOS)} puntos y llegaron {len(datos)}")
    tablas = []
    for (nombre, _, _), d in zip(PUNTOS, datos):
        t = pd.DataFrame(d["daily"])
        t["punto"] = nombre
        tablas.append(t)
    t = pd.concat(tablas, ignore_index=True)
    t["fecha"] = pd.to_datetime(t["time"])
    return t.drop(columns="time")


def encharcamientos_por_dia() -> pd.DataFrame:
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia", "fecha_hora", "nivel_ubicacion", "lat_ubic"])
    h = h[h["familia"] == cfg.FAMILIA_PRIMARIA].copy()
    h["fecha"] = pd.to_datetime(h["fecha_hora"]).dt.normalize()
    h["ubicado"] = (h["nivel_ubicacion"] == 1) & h["lat_ubic"].notna()     # el mismo filtro que src/ruteo.py
    return h.groupby("fecha").agg(encharcamientos=("familia", "size"), encharcamientos_ubicados=("ubicado", "sum"))


def clasificar(t: pd.DataFrame) -> pd.DataFrame:
    t = t.copy()
    lluvia = (t["lluvia_max_mm"] >= LLUVIA_MM) | (t["encharcamientos"] > 0)
    soleado = (t["lluvia_max_mm"] < SECO_MM) & (t["nubosidad_pct"] < NUBES_SOLEADO)
    t["clase"] = np.select([lluvia, soleado], ["lluvia", "soleado"], "normal")
    t["escenario"] = np.select([t["encharcamientos_ubicados"] > 0, t["clase"] == "lluvia"],
                               ["encharcamiento", "lluvia"], "seco")
    return t


def armar(ruta: Path) -> pd.DataFrame:
    p = clima_por_punto(ruta)
    g = p.groupby("fecha")
    t = pd.DataFrame({
        "lluvia_mm": g["precipitation_sum"].mean(),
        "lluvia_max_mm": g["precipitation_sum"].max(),
        "horas_lluvia": g["precipitation_hours"].max(),
        "nubosidad_pct": g["cloud_cover_mean"].mean(),
        "horas_sol": g["sunshine_duration"].mean() / 3600,
        "temp_max": g["temperature_2m_max"].mean(),
        "temp_min": g["temperature_2m_min"].mean(),
    })
    t = t.join(encharcamientos_por_dia(), how="left").fillna({"encharcamientos": 0, "encharcamientos_ubicados": 0})
    t[["encharcamientos", "encharcamientos_ubicados"]] = t[["encharcamientos", "encharcamientos_ubicados"]].astype(int)
    t = clasificar(t).round(2).reset_index()
    t["fecha"] = t["fecha"].dt.date
    return t


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--forzar", action="store_true", help="vuelve a descargar el JSON de Open-Meteo")
    args = ap.parse_args()
    crudo = descargar(args.forzar)
    t = armar(crudo)
    ARCH_CLIMA.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(ARCH_CLIMA, index=False)
    print(f"SHA-256 de {crudo.relative_to(cfg.RAIZ)}: {sha256(crudo)}")
    print(f"Guardado {ARCH_CLIMA.relative_to(cfg.RAIZ)}: {len(t)} dias")
    print("\nDias por clase y escenario:")
    print(pd.crosstab(t["clase"], t["escenario"], margins=True).to_string())
    mes = pd.to_datetime(t["fecha"]).dt.month
    print("\nPor mes (lluvia promedio en mm y dias de cada clase):")
    print(t.assign(mes=mes).groupby("mes").agg(lluvia_mm=("lluvia_mm", "sum"),
                                               lluvia=("clase", lambda s: (s == "lluvia").sum()),
                                               normal=("clase", lambda s: (s == "normal").sum()),
                                               soleado=("clase", lambda s: (s == "soleado").sum()),
                                               encharcamientos=("encharcamientos", "sum")).round(1).to_string())
    peor = t.loc[t["encharcamientos"].idxmax()]
    print(f"\nDia con mas encharcamientos: {peor['fecha']} ({peor['encharcamientos']}, lluvia max "
          f"{peor['lluvia_max_mm']} mm, clase {peor['clase']}, escenario {peor['escenario']})")


if __name__ == "__main__":
    main()
