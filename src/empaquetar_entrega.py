"""S6 tarea 26 · Carpeta de entrega de la P6 (Proyecto_Equipo3) con el entregable 3 en un ZIP con huellas SHA-256.

La carpeta temp/entrega/Proyecto_Equipo3/ tiene una subcarpeta por entregable (1 reporte, 2 acta, 3 datos y código,
4 presentación, 5 video), la copia de docs/evidencias/ y un LEEME.md con lo que hay en cada una. El script solo
escribe el ZIP, las evidencias y el LEEME: lo que se ponga a mano en las otras subcarpetas no se toca.

Qué hace con el ZIP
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
    - data/processed/red_vial_cache.pkl (unos 170 MB): la app la vuelve a armar sola la primera vez que abre.
    - .venv/, .git/, temp/, __pycache__/, .ipynb_checkpoints/ y cualquier .env (la contraseña de PostgreSQL nunca
      se escribe en archivos: se lee de PGPASSWORD).

Uso
    python src/empaquetar_entrega.py                    # temp/entrega/Proyecto_Equipo3/ (con el ZIP adentro)
    python src/empaquetar_entrega.py --sin-procesados   # solo código, documentación y datos crudos
    python src/empaquetar_entrega.py --verificar <carpeta donde se descomprimió el ZIP>
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
import zipfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

RAIZ = cfg.RAIZ
CARPETA = RAIZ / "temp" / "entrega" / "Proyecto_Equipo3"
# subcarpeta -> qué va en ella (para el LEEME)
ENTREGABLES = {
    "Entregable1_Reporte_Final": "Reporte final del proyecto (Word y PDF)",
    "Entregable2_Acta_Constitutiva": "Acta constitutiva final",
    "Entregable3_Datos_y_Codigo": "Datos históricos y código fuente (ZIP con huellas SHA-256)",
    "Entregable4_Presentacion": "Presentación PPT o PDF (10 a 15 diapositivas)",
    "Entregable5_Video": "Video MP4 tipo Pecha Kucha (máximo 7 minutos)",
    "Evidencias": "Evidencias de ejecución por sección de la P6 (copia de docs/evidencias/)",
}
SALIDA = CARPETA / "Entregable3_Datos_y_Codigo" / "E3_datos_y_codigo.zip"
CARPETAS_CODIGO = ["src", "sql", "notebooks", "app", "docs", "modelos"]
ARCHIVOS_RAIZ = ["README.md", "ESTADO_DEL_PROYECTO.md", "requirements.txt", ".gitignore", ".streamlit/config.toml"]
CRUDOS = ["ReportesAgua20222024.csv", "locatel0311-2023.csv", "capas", "clima"]
FUERA_PROCESADOS = {"grafo.graphml", "cache_osmnx", "red_vial_cache.pkl"}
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
            # las capas se documentan sin el prefijo capas/; otras carpetas (clima/) van tal cual
            if "/" in nombre and not (cfg.DIR_RAW / nombre).exists():
                nombre = f"capas/{nombre}"
            huellas[nombre] = m.group(2)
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
                  "modelos, predicciones, rutas, métricas, clima de 2023), sin el grafo vial ni sus cachés.\n"
                  if con_procesados else
                  "- `data/processed/`: no se incluye; se regenera con los pasos del README.\n")
    return f"""# Entregable 3 · Datos históricos y código fuente (Equipo 3)

Generado el {date.today().isoformat()} con `python src/empaquetar_entrega.py`. Contiene {n} archivos.

## Qué contiene

- `src/`, `sql/`, `app/`: código del proyecto (Python, SQL de PostgreSQL y la app Tomber de Streamlit, con su
  tema en `.streamlit/config.toml`).
- `docs/tableau/eda_fallas_cdmx.twbx`: libro de Tableau (3 tableros) con sus datos empaquetados.
- `notebooks/`: notebooks 01 a 09, ejecutados de principio a fin, con sus salidas.
- `docs/`, `modelos/`: tablero, bitácora, fuentes, diccionario de variables, arquitectura, figuras y evidencias.
- `data/raw/`: los datos históricos que usa el proyecto: `ReportesAgua20222024.csv` (SACMEX),
  `locatel0311-2023.csv` (*0311), las capas geográficas de `capas/` y el clima diario de 2023 de Open-Meteo en
  `clima/`.
{procesados}- `README.md`: pasos para reproducir todo, en orden. `requirements.txt`: versiones exactas.

No incluye el grafo vial (`data/processed/grafo.graphml`, unos 150 MB), que se descarga de OpenStreetMap con
`python src/grafo_vial.py` (OpenStreetMap cambia con el tiempo,
así que las cifras del ruteo pueden variar un poco), ni la caché de la red vial de la app (`red_vial_cache.pkl`), que
la app vuelve a armar sola, ni la contraseña de PostgreSQL, que se lee de la variable de entorno `PGPASSWORD`.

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
    huella_zip = sha256(SALIDA)
    print(f"\n3. Guardado {SALIDA.relative_to(RAIZ)}: {SALIDA.stat().st_size / 1e6:,.1f} MB comprimido")
    print(f"   SHA-256 del ZIP: {huella_zip}")
    armar_carpeta(huella_zip)


def armar_carpeta(huella_zip: str) -> None:
    """Subcarpetas de los cinco entregables, copia de las evidencias y LEEME.md. No borra nada de lo que haya."""
    for sub in ENTREGABLES:
        (CARPETA / sub).mkdir(parents=True, exist_ok=True)
    origen = RAIZ / "docs" / "evidencias"
    copiadas = 0
    for p in sorted(origen.iterdir()):
        if p.is_file():
            shutil.copy2(p, CARPETA / "Evidencias" / p.name)
            copiadas += 1
    filas = []
    for sub, que in ENTREGABLES.items():
        dentro = sorted(p.name for p in (CARPETA / sub).iterdir() if p.is_file())
        if sub == "Evidencias":
            estado = f"{len(dentro)} archivos; el índice por sección está en `Evidencias/README.md`"
        else:
            estado = ", ".join(f"`{n}`" for n in dentro) if dentro else "**pendiente**"
        filas.append(f"| `{sub}/` | {que} | {estado} |")
    leeme = f"""# Proyecto_Equipo3 · Práctica 6, Proyecto Integrador Final

**Caracterización de fallas de infraestructura y ruteo adaptativo ante eventos críticos en la CDMX**

Minería de Datos · Grupo 5AV1, equipo 3 · ESCOM, Instituto Politécnico Nacional
Profesor: Roberto Eswart Zagal Flores
Integrantes: Juan De Dios Morales Martínez, Melanie Hernández López y Santiago Alexey Corona Cubeiro

Carpeta generada el {date.today().isoformat()} con `python src/empaquetar_entrega.py`.

| Carpeta | Entregable | Contenido |
| --- | --- | --- |
{chr(10).join(filas)}

## Entregable 3

`Entregable3_Datos_y_Codigo/E3_datos_y_codigo.zip` trae el código, los notebooks ejecutados, la documentación, los
datos crudos de 2023 y las salidas de los scripts. Adentro, `ENTREGA.md` explica qué contiene y `README.md` cómo
reproducir todo paso a paso. Huella SHA-256 del ZIP:

    {huella_zip}

Para comprobarla en PowerShell: `Get-FileHash Entregable3_Datos_y_Codigo/E3_datos_y_codigo.zip -Algorithm SHA256`.
Después de descomprimirlo, `python src/empaquetar_entrega.py --verificar .` revisa la huella de cada archivo.
"""
    (CARPETA / "LEEME.md").write_text(leeme, encoding="utf-8")
    print(f"\n4. Carpeta {CARPETA.relative_to(RAIZ)}: {copiadas} evidencias copiadas y LEEME.md")
    for fila in filas:
        print("   " + fila)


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
