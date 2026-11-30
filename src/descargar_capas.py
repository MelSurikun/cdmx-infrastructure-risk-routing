"""S1 tarea 4 · Descarga las capas geograficas y de contexto del Portal de Datos Abiertos de la CDMX.

Cada capa se guarda en data/raw/capas/<nombre>/ y se registra en data/raw/capas/manifiesto_capas.csv
con URL, fecha de descarga, tamanio y huella SHA-256 (los mismos datos van a docs/fuentes_datos.md).

Uso (desde la raiz del repo):
    python src/descargar_capas.py            # descarga lo que falte
    python src/descargar_capas.py --forzar   # vuelve a descargar todo
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import zipfile
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[1]
DIR_CAPAS = RAIZ / "data" / "raw" / "capas"
MANIFIESTO = DIR_CAPAS / "manifiesto_capas.csv"

PORTAL = "https://datos.cdmx.gob.mx/dataset/"

# nombre, archivo destino, url de descarga, pagina del conjunto, descripcion
CAPAS = [
    ("alcaldias", "alcaldias.geojson",
     "https://datos.cdmx.gob.mx/dataset/bae265a8-d1f6-4614-b399-4184bc93e027/resource/deb5c583-84e2-4e07-a706-1b3a0dbc99b0/download/deb5c583-84e2-4e07-a706-1b3a0dbc99b0.json",
     PORTAL + "alcaldias", "Limite de las 16 alcaldias (poligono de la CDMX)"),
    ("colonias", "colonias.geojson",
     "https://datos.cdmx.gob.mx/dataset/04a1900a-0c2f-41ed-94dc-3d2d5bad4065/resource/8070ee81-9111-437e-a3dd-0c3cc6dce9f4/download/8070ee81-9111-437e-a3dd-0c3cc6dce9f4.json",
     PORTAL + "coloniascdmx", "Colonias de la CDMX (IECM)"),
    ("codigos_postales", "codigos_postales.geojson",
     "https://datos.cdmx.gob.mx/dataset/7abff432-81a0-4956-8691-0865e2722423/resource/95482697-af9d-440a-a65b-4d289e5fcd5c/download/95482697-af9d-440a-a65b-4d289e5fcd5c.json",
     PORTAL + "codigos-postales", "Poligonos de codigo postal (ubicacion nivel 2 del *0311)"),
    ("atlas_inundaciones", "atlas_inundaciones.zip",
     "https://datos.cdmx.gob.mx/dataset/088eef8c-843d-47ef-83f7-cf44a3f96ec9/resource/393b3552-48f2-4208-8798-82dd610a87d9/download/393b3552-48f2-4208-8798-82dd610a87d9.zip",
     PORTAL + "atlas-de-riesgo-inundaciones", "Atlas de Riesgo, peligro por inundacion (SHP)"),
    ("censo_ageb_demografia", "censo_ageb_demografia.geojson",
     "https://datos.cdmx.gob.mx/dataset/6de99912-dad3-4f74-92f5-90bac36daa58/resource/c976b73c-c876-4b2e-a333-44450086680f/download/c976b73c-c876-4b2e-a333-44450086680f.json",
     PORTAL + "caracteristicas-demograficas-de-la-poblacion-ageb-censo-2020", "Censo 2020, poblacion por AGEB"),
    ("censo_ageb_internet", "censo_ageb_internet.geojson",
     "https://datos.cdmx.gob.mx/dataset/06b5cbac-08f4-4267-bf19-474d2ee570d5/resource/647d8c33-99b1-45e8-b9fc-6d123a55800c/download/647d8c33-99b1-45e8-b9fc-6d123a55800c.json",
     PORTAL + "viviendas-con-acceso-a-internet-censo-2020", "Censo 2020, viviendas con internet por AGEB"),
    ("ids_ageb", "ids_ageb.csv",
     "https://datos.cdmx.gob.mx/dataset/46ead7d7-8c8c-4660-b1d6-63f8875e0a93/resource/58d26c6a-80b6-42e6-b2ae-ec0ed4602bb3/download/58d26c6a-80b6-42e6-b2ae-ec0ed4602bb3.csv",
     PORTAL + "indice-de-desarrollo-social-de-la-ciudad-de-mexico-2020", "IDS 2020 de EVALUA por AGEB"),
    ("ids_ageb", "ids_ageb_diccionario.xlsx",
     "https://datos.cdmx.gob.mx/dataset/46ead7d7-8c8c-4660-b1d6-63f8875e0a93/resource/73c1d428-24a5-4bad-a056-b8f32914a690/download/73c1d428-24a5-4bad-a056-b8f32914a690.xlsx",
     PORTAL + "indice-de-desarrollo-social-de-la-ciudad-de-mexico-2020", "Diccionario del IDS 2020 por AGEB"),
]


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def descargar(url: str, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(destino.suffix + ".parcial")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(temporal, "wb") as f:
            for bloque in r.iter_content(1 << 20):
                f.write(bloque)
    temporal.replace(destino)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--forzar", action="store_true", help="vuelve a descargar aunque ya exista")
    args = parser.parse_args()

    filas = []
    hoy = dt.date.today().isoformat()
    previas = {}
    if MANIFIESTO.exists():
        with open(MANIFIESTO, encoding="utf-8") as f:
            previas = {r["archivo"]: r for r in csv.DictReader(f)}

    for nombre, archivo, url, pagina, descripcion in CAPAS:
        destino = DIR_CAPAS / nombre / archivo
        rel = destino.relative_to(RAIZ).as_posix()
        if destino.exists() and not args.forzar:
            print(f"ya existe  {rel}")
            fecha = previas.get(rel, {}).get("fecha_descarga", hoy)
        else:
            print(f"descargando {rel} ...")
            descargar(url, destino)
            fecha = hoy
        if destino.suffix == ".zip":
            with zipfile.ZipFile(destino) as z:
                z.extractall(destino.parent)
        filas.append({
            "nombre": nombre, "archivo": rel, "descripcion": descripcion, "pagina": pagina, "url": url,
            "fecha_descarga": fecha, "bytes": destino.stat().st_size, "sha256": sha256(destino),
        })

    with open(MANIFIESTO, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    print(f"\nManifiesto: {MANIFIESTO.relative_to(RAIZ).as_posix()} ({len(filas)} archivos)")


if __name__ == "__main__":
    main()
