"""Reconstruye en orden toda la cadena desde el staging hasta los cubos y la tabla de modelado.

Sirve para automatizar: cuando el portal publica un nuevo corte, se reemplazan los CSV de data/raw/,
se corren sql/01 a sql/05 (carga y staging) y despues este script deja todo al dia.

Uso (desde la raiz, con $env:PGPASSWORD definido):
    python src/actualizar_cubos.py               # cadena completa (capas, hechos, malla, estrella, cubos, modelado)
    python src/actualizar_cubos.py --solo-cubos  # solo refresca las vistas materializadas y exporta CSV
    python src/actualizar_cubos.py --con-grafo   # ademas vuelve a descargar el grafo vial (tarda)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bd  # noqa: E402
import config as cfg  # noqa: E402
from lattice_olap import CUBOS_NEGOCIO  # noqa: E402

PSQL_WINDOWS = Path(r"C:\Program Files\PostgreSQL\17\bin\psql.exe")


def psql() -> str:
    encontrado = shutil.which("psql")
    if encontrado:
        return encontrado
    if PSQL_WINDOWS.exists():
        return str(PSQL_WINDOWS)
    raise FileNotFoundError("No se encontro psql; agregar la carpeta bin de PostgreSQL al PATH")


def correr_sql(nombre: str) -> None:
    usuario = os.environ.get("PGUSER", "postgres")
    base = os.environ.get("PGDATABASE", "cdmx_riesgo")
    subprocess.run([psql(), "-U", usuario, "-d", base, "-q", "-v", "ON_ERROR_STOP=1", "-f", str(cfg.DIR_SQL / nombre)],
                   check=True, cwd=cfg.RAIZ, stdout=subprocess.DEVNULL)


def correr_py(nombre: str) -> None:
    subprocess.run([sys.executable, str(cfg.RAIZ / "src" / nombre)], check=True, cwd=cfg.RAIZ)


def paso(texto: str, funcion, *args) -> None:
    t0 = time.perf_counter()
    print(f"\n>>> {texto}")
    funcion(*args)
    print(f"    listo en {time.perf_counter() - t0:.1f} s")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--solo-cubos", action="store_true")
    p.add_argument("--con-grafo", action="store_true")
    args = p.parse_args()

    if args.solo_cubos:
        for cubo in CUBOS_NEGOCIO:
            paso(f"REFRESH dw.{cubo}", bd.ejecutar, f"REFRESH MATERIALIZED VIEW dw.{cubo};")
        paso("Exportar cubos y lattice", correr_py, "lattice_olap.py")
        return

    paso("Capas geograficas (src/capas.py)", correr_py, "capas.py")
    if args.con_grafo or not cfg.ARCH_GRAFO.exists():
        paso("Grafo vial (src/grafo_vial.py)", correr_py, "grafo_vial.py")
    paso("Tabla integrada hechos_evento (sql/06 + src/hechos_evento.py)", correr_py, "hechos_evento.py")
    paso("Malla H3 (src/malla_h3.py)", correr_py, "malla_h3.py")
    paso("Calidad de datos (sql/07_calidad.sql)", correr_sql, "07_calidad.sql")
    paso("Modelo estrella (sql/08_modelo_estrella.sql)", correr_sql, "08_modelo_estrella.sql")
    paso("Cubos OLAP (sql/09_cubos_olap.sql)", correr_sql, "09_cubos_olap.sql")
    paso("Lattice y exportacion (src/lattice_olap.py)", correr_py, "lattice_olap.py")
    paso("Sesgo de reporte y factor_subregistro (src/sesgo_reporte.py)", correr_py, "sesgo_reporte.py")
    paso("Tabla de modelado (src/modelado.py)", correr_py, "modelado.py")
    paso("Prueba de fuga de informacion (src/validar_fuga.py)", correr_py, "validar_fuga.py")
    print("\nCadena completa actualizada.")


if __name__ == "__main__":
    main()
