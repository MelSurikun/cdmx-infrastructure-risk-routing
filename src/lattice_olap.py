"""Lattice de cuboides sobre dw.v_hechos (metodo de la Practica 04 aplicado al proyecto).

Dimensiones y jerarquias (del nivel mas fino al mas agregado; despues de la ultima viene "todo"):
    familia : familia -> rol
    espacio : celda_h3 -> alcaldia
    tiempo  : mes -> temporada
    canal   : tipo_canal -> fuente

1. Genera de forma recursiva todos los cuboides: 2^4 = 16 de la lattice base (nivel mas fino o "todo")
   y 3^4 = 81 con jerarquias.
2. Ejecuta cada cuboide de la lattice base y mide filas y tiempo.
3. Elige que cuboides materializar con el algoritmo greedy de Harinarayan, Rajaraman y Ullman (1996):
   en cada paso materializa el que mas reduce el costo total de responder todos los cuboides,
   donde responder un cuboide cuesta las filas del ancestro materializado mas pequenio.
4. Exporta los 8 cubos de negocio (dw.mv_c*) a data/processed/olap/ en CSV (para Tableau y el reporte).

Salidas: data/processed/olap/lattice_costos.csv, lattice_hru.csv, cubo_c*.csv
Uso: python src/lattice_olap.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bd  # noqa: E402
import config as cfg  # noqa: E402

DIMENSIONES = {
    "familia": ["familia", "rol"],
    "espacio": ["celda_h3", "alcaldia"],
    "tiempo": ["mes", "temporada"],
    "canal": ["tipo_canal", "fuente"],
}
CUBOS_NEGOCIO = ["mv_c1_fallas_alcaldia_mes", "mv_c2_coocurrencia_celda_semana", "mv_c3_desfase_encharcamiento",
                 "mv_c4_canal_calidad", "mv_c5_cronicidad_celda", "mv_c6_hora_dia", "mv_c7_peligro_familia",
                 "mv_c8_atencion"]


def generar_cuboides(dims: list[str], niveles: dict[str, list[str]], i: int = 0, actual: tuple = ()):
    """Recorre recursivamente cada dimension eligiendo un nivel o "todo" (None)."""
    if i == len(dims):
        yield actual
        return
    for opcion in niveles[dims[i]] + [None]:
        yield from generar_cuboides(dims, niveles, i + 1, actual + (opcion,))


def columnas(cuboide: tuple) -> list[str]:
    return [c for c in cuboide if c is not None]


def nombre(cuboide: tuple) -> str:
    cols = columnas(cuboide)
    return " x ".join(cols) if cols else "total"


def medir(cuboide: tuple) -> dict:
    cols = columnas(cuboide)
    sel = ", ".join(cols + ["SUM(n_eventos) AS eventos"])
    grupo = f" GROUP BY {', '.join(cols)}" if cols else ""
    consulta = f"SELECT {sel} FROM dw.v_hechos{grupo}"
    t0 = time.perf_counter()
    df = bd.leer(consulta)
    seg = time.perf_counter() - t0
    return {"cuboide": nombre(cuboide), "dimensiones": len(cols), "filas": len(df), "segundos": round(seg, 3),
            "total_eventos": int(df["eventos"].sum())}


def hru(costos: pd.DataFrame, cuboides: list[tuple], k: int = 4) -> pd.DataFrame:
    """Greedy HRU sobre la lattice base. El cuboide superior (todas las dimensiones) siempre se materializa."""
    tam = dict(zip(costos["cuboide"], costos["filas"]))
    conj = {nombre(c): set(columnas(c)) for c in cuboides}
    superior = max(conj, key=lambda n: len(conj[n]))
    materializados = [superior]

    def costo_de(w: str, mats: list[str]) -> int:
        return min(tam[v] for v in mats if conj[w] <= conj[v])

    pasos = [{"paso": 0, "materializa": superior, "beneficio": 0,
              "costo_total": sum(costo_de(w, materializados) for w in conj)}]
    for paso in range(1, k + 1):
        mejor, mejor_b = None, 0
        for v in conj:
            if v in materializados:
                continue
            b = sum(max(0, costo_de(w, materializados) - tam[v]) for w in conj if conj[w] <= conj[v])
            if b > mejor_b:
                mejor, mejor_b = v, b
        if mejor is None:
            break
        materializados.append(mejor)
        pasos.append({"paso": paso, "materializa": mejor, "beneficio": mejor_b,
                      "costo_total": sum(costo_de(w, materializados) for w in conj)})
    return pd.DataFrame(pasos)


def main() -> None:
    cfg.DIR_OLAP.mkdir(parents=True, exist_ok=True)
    dims = list(DIMENSIONES)

    base = {d: [DIMENSIONES[d][0]] for d in dims}
    cuboides_base = list(generar_cuboides(dims, base))
    cuboides_jer = list(generar_cuboides(dims, DIMENSIONES))
    print(f"Cuboides: {len(cuboides_base)} en la lattice base y {len(cuboides_jer)} con jerarquias")
    por_nivel = pd.Series([len(columnas(c)) for c in cuboides_jer]).value_counts().sort_index()
    print("Cuboides con jerarquias por numero de dimensiones:", por_nivel.to_dict())

    costos = pd.DataFrame([medir(c) for c in cuboides_base]).sort_values(["dimensiones", "filas"])
    assert costos["total_eventos"].nunique() == 1, "algun cuboide no suma lo mismo que la tabla de hechos"
    costos.to_csv(cfg.DIR_OLAP / "lattice_costos.csv", index=False)
    print("\nCosto de la lattice base:\n", costos.to_string(index=False))

    pasos = hru(costos, cuboides_base)
    pasos.to_csv(cfg.DIR_OLAP / "lattice_hru.csv", index=False)
    print("\nSeleccion greedy HRU de cuboides a materializar:\n", pasos.to_string(index=False))

    for cubo in CUBOS_NEGOCIO:
        df = bd.leer(f"SELECT * FROM dw.{cubo}")
        df.to_csv(cfg.DIR_OLAP / f"{cubo.replace('mv_', 'cubo_')}.csv", index=False)
    print(f"\nExportados {len(CUBOS_NEGOCIO)} cubos de negocio a {cfg.DIR_OLAP.relative_to(cfg.RAIZ)}")


if __name__ == "__main__":
    main()
