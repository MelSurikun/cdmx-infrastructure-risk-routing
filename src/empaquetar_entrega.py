"""S6 tarea 26 · Entregable 3 de la P6: datos históricos + código fuente en un ZIP con huellas SHA-256.

Qué hace
    1. Comprueba que los archivos de data/raw/ tengan la huella SHA-256 que dice docs/fuentes_datos.md (si alguno no
       coincide, se detiene: el ZIP llevaría datos distintos a los documentados).
    2. Arma el ZIP con el código (src/, sql/, notebooks/ ejecutados, app/), la documentación (docs/, modelos/,
       README.md, ESTADO_DEL_PROYECTO.md, requirements.txt), los datos crudos que usa el proyecto y, salvo
       --sin-procesados, las salidas de data/processed/.
    3. Agrega dentro del ZIP SHA256SUMS.txt (una línea por archivo) y ENTREGA.md (qué contiene y cómo comprobarlo).

Qué no entra
    - data/raw/ de otros años (SACMEX 2018 a 2021, *0311 2019 a 2022 y 2024): el proyecto no los usa.
    - data/processed/grafo.graphml y data/processed/cache_osmnx/ (unos 200 MB): se vuelven a descargar de
      OpenStreetMap con python src/grafo_vial.py.
    - .venv/, .git/, temp/, __pycache__/, .ipynb_checkpoints/ y cualquier .env (la contraseña de PostgreSQL nunca
      se escribe en archivos: se lee de PGPASSWORD).

Uso
    python src/empaquetar_entrega.py                    # temp/entrega/E3_entregable3_datos_y_codigo.zip
    python src/empaquetar_entrega.py --sin-procesados   # solo código, documentación y datos crudos
    python src/empaquetar_entrega.py --verificar <carpeta donde se descomprimió el ZIP>
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import zipfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

RAIZ = cfg.RAIZ
SALIDA = RAIZ / "temp" / "entrega" / "E3_entregable3_datos_y_codigo.zip"
CARPETAS_CODIGO = ["src", "sql", "notebooks", "app", "docs", "modelos"]
ARCHIVOS_RAIZ = ["README.md", "ESTADO_DEL_PROYECTO.md", "requirements.txt", ".gitignore"]
CRUDOS = ["ReportesAgua20222024.csv", "locatel0311-2023.csv", "capas"]
FUERA_PROCESADOS = {"grafo.graphml", "cache_osmnx"}
IGNORAR_PARTES = {"__pycache__", ".ipynb_checkpoints", ".venv", ".git", "temp", ".streamlit"}
IGNORAR_SUFIJOS = {".pyc", ".log"}


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _incluir(ruta: Path) -> bool:
    if any(p in IGNORAR_PARTES for p in ruta.parts):
        return False
    if ruta.name.startswith(".env") or ruta.name == "secrets.toml" or ruta.suffix in IGNORAR_SUFIJOS:
        return False
    return ruta.is_file()


def huellas_documentadas() -> dict[str, str]:
    """Ruta relativa a data/raw/ -> SHA-256, leída de las tablas de docs/fuentes_datos.md."""
    texto = (RAIZ / "docs" / "fuentes_datos.md").read_text(encoding="utf-8")
    huellas = {}
    for linea in texto.splitlines():
        m = re.match(r"\|\s*`([^`]+)`\s*\|.*`([0-9a-f]{64})`\s*\|\s*$", linea)
        if m:
            nombre = m.group(1)
            huellas[nombre if "/" not in nombre else f"capas/{nombre}"] = m.group(2)
    return huellas


def verificar_crudos() -> list[tuple[str, str]]:
    filas = []
    for rel, esperado in huellas_documentadas().items():
        ruta = cfg.DIR_RAW / rel
        if not ruta.exists():
            filas.append((rel, "no está en data/raw (no entra al ZIP)"))
            continue
        filas.append((rel, "coincide" if sha256(ruta) == esperado else "NO COINCIDE"))
    return filas


def archivos(con_procesados: bool) -> list[Path]:
    lista = [RAIZ / a for a in ARCHIVOS_RAIZ if (RAIZ / a).exists()]
    for c in CARPETAS_CODIGO:
        lista += sorted(p for p in (RAIZ / c).rglob("*") if _incluir(p.relative_to(RAIZ)))
    for c in CRUDOS:
        r = cfg.DIR_RAW / c
        lista += [r] if r.is_file() else sorted(p for p in r.rglob("*") if _incluir(p.relative_to(RAIZ)))
    if con_procesados:
        for p in sorted(cfg.DIR_PROCESSED.rglob("*")):
            rel = p.relative_to(cfg.DIR_PROCESSED)
            if rel.parts[0] not in FUERA_PROCESADOS and _incluir(p.relative_to(RAIZ)):
                lista.append(p)
    return lista


def _entrega_md(n: int, con_procesados: bool) -> str:
    procesados = ("- `data/processed/`: salidas de los scripts (hechos, malla, tabla de modelado, cubos en CSV, "
                  "modelos, predicciones, rutas, métricas), sin el grafo vial ni su caché.\n" if con_procesados else
                  "- `data/processed/`: no se incluye; se regenera con los pasos del README.\n")
    return f"""# Entregable 3 · Datos históricos y código fuente (Equipo 3)

Generado el {date.today().isoformat()} con `python src/empaquetar_entrega.py`. Contiene {n} archivos.

## Qué contiene

- `src/`, `sql/`, `app/`: código del proyecto (Python, SQL de PostgreSQL y la app de Streamlit).
- `notebooks/`: notebooks 01 a 09, ejecutados de principio a fin, con sus salidas.
- `docs/`, `modelos/`: tablero, bitácora, fuentes, diccionario de variables, arquitectura, figuras y evidencias.
- `data/raw/`: los datos históricos que usa el proyecto: `ReportesAgua20222024.csv` (SACMEX),
  `locatel0311-2023.csv` (*0311) y las capas geográficas de `capas/`.
{procesados}- `README.md`: pasos para reproducir todo, en orden. `requirements.txt`: versiones exactas.

No incluye el grafo vial (`data/processed/grafo.graphml`, unos 150 MB), que se descarga de OpenStreetMap con
`python src/grafo_vial.py` (OpenStreetMap cambia con el tiempo,
así que las cifras del ruteo pueden variar un poco), ni la contraseña de PostgreSQL, que se lee de la variable de entorno `PGPASSWORD`.

## Cómo comprobar que los archivos no cambiaron

`SHA256SUMS.txt` tiene la huella SHA-256 de cada archivo. Las huellas de los datos crudos son las mismas de
`docs/fuentes_datos.md`, que a su vez son las de la descarga del portal de datos abiertos.

- Con Python, desde la carpeta donde se descomprimió el ZIP:
  `python src/empaquetar_entrega.py --verificar .`
- En PowerShell, un archivo: `Get-FileHash data/raw/locatel0311-2023.csv -Algorithm SHA256`
- En Linux o macOS: `sha256sum -c SHA256SUMS.txt` (o `shasum -a 256 -c SHA256SUMS.txt`)
"""


def empaquetar(con_procesados: bool) -> None:
    print("1. Huellas de data/raw contra docs/fuentes_datos.md:")
    revision = verificar_crudos()
    for rel, estado in revision:
        print(f"   {estado:<40} {rel}")
    if any(e == "NO COINCIDE" for _, e in revision):
        sys.exit("Alguna huella no coincide: revisa data/raw antes de empaquetar.")
    lista = archivos(con_procesados)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    sumas, total = [], 0
    with zipfile.ZipFile(SALIDA, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in lista:
            rel = p.relative_to(RAIZ).as_posix()
            z.write(p, rel)
            sumas.append(f"{sha256(p)}  {rel}")
            total += p.stat().st_size
        z.writestr("SHA256SUMS.txt", "\n".join(sumas) + "\n")
        z.writestr("ENTREGA.md", _entrega_md(len(lista), con_procesados))
    print(f"\n2. {len(lista):,} archivos ({total / 1e6:,.1f} MB sin comprimir) + SHA256SUMS.txt y ENTREGA.md")
    por_carpeta: dict[str, int] = {}
    for p in lista:
        rel = p.relative_to(RAIZ)
        clave = "/".join(rel.parts[:2]) if rel.parts[0] == "data" else rel.parts[0]
        por_carpeta[clave] = por_carpeta.get(clave, 0) + p.stat().st_size
    for k, v in sorted(por_carpeta.items(), key=lambda x: -x[1]):
        print(f"   {k:<28} {v / 1e6:8.1f} MB")
    print(f"\n3. Guardado {SALIDA.relative_to(RAIZ)}: {SALIDA.stat().st_size / 1e6:,.1f} MB comprimido")
    print(f"   SHA-256 del ZIP: {sha256(SALIDA)}")


def verificar(carpeta: Path) -> None:
    sumas = (carpeta / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    malos = [rel for h, rel in (s.split("  ", 1) for s in sumas if s)
             if not (carpeta / rel).exists() or sha256(carpeta / rel) != h]
    print(f"{len(sumas) - len(malos):,} de {len(sumas):,} archivos coinciden con SHA256SUMS.txt")
    for rel in malos:
        print(f"   distinto o faltante: {rel}")
    print("TODO OK" if not malos else "HAY DIFERENCIAS")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sin-procesados", action="store_true")
    ap.add_argument("--verificar", type=Path, metavar="CARPETA")
    a = ap.parse_args()
    if a.verificar:
        verificar(a.verificar)
    else:
        empaquetar(not a.sin_procesados)


if __name__ == "__main__":
    main()
