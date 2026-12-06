"""S3 tarea 33 · Excepciones en el cubo C1 (P6 §18, deteccion de desviaciones; exploracion guiada por descubrimiento).

Pregunta: en el cubo C1 (alcaldia x mes x familia), ¿que celdas tienen muchos mas o muchos menos eventos de lo que se
esperaria por sus totales?

Idea de Sarawagi, Agrawal y Megiddo (1998, "Discovery-driven exploration of OLAP data cubes"): el valor esperado de
una celda del cubo sale de los agregados de menor nivel, y una excepcion es una celda cuyo residuo estandarizado es
grande. Aqui el esperado es el del modelo log-lineal sin interaccion triple [AM][AF][MF], ajustado con ajuste
proporcional iterativo (IPF): respeta los totales alcaldia x mes (cuanto reporta cada alcaldia cada mes), alcaldia x
familia (la mezcla de fallas de cada alcaldia) y mes x familia (la estacionalidad de cada familia). Lo que queda es lo
que no explican esos tres totales juntos: una familia que se dispara en una alcaldia en un mes concreto.

    residuo = (observado - esperado) / raiz(esperado)     (residuo de Pearson)
    phi = chi cuadrada de Pearson / grados de libertad    (sobredispersion: los conteos de reportes varian mas que
                                                           un Poisson; aqui phi es cerca de 5)
    residuo_ajustado = residuo / raiz(phi)
    excepcion si |residuo_ajustado| >= 3 y el esperado es de al menos 5 eventos (con 1,152 celdas, al azar se
    esperarian unas 3 por encima de ese umbral)

Datos: nivel_agregacion = 0 del cubo (data/processed/olap/cubo_c1_fallas_alcaldia_mes.csv), 16 alcaldias (sin la
fila 'sin dato'), 12 meses y 6 familias (encharcamiento, fuga, socavon de SACMEX; bache, coladera, desazolve del
*0311 y de SACMEX). Abril tiene el hueco de captura, pero como el modelo respeta el total alcaldia x mes, el hueco
solo genera excepciones si afecto a una familia mas que a otras en una alcaldia.

Salidas
    data/processed/excepciones_c1.csv      todas las celdas con observado, esperado, residuo y O/E
    docs/figuras/excepciones_1_residuos.png

Uso: python src/excepciones_c1.py     (segundos)
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from estilo_graficas import COLOR_NIVEL, SERIES, TEXTO_SECUNDARIO, aplicar_estilo, guardar  # noqa: E402

ARCH_C1 = cfg.DIR_OLAP / "cubo_c1_fallas_alcaldia_mes.csv"
ARCH_EXCEPCIONES = cfg.DIR_PROCESSED / "excepciones_c1.csv"
UMBRAL = 3.0          # sobre el residuo ajustado por sobredispersion
ESPERADO_MIN = 5.0
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def cubo() -> tuple[np.ndarray, list[str], list[int], list[str]]:
    c1 = pd.read_csv(ARCH_C1, encoding="utf-8")
    b = c1[(c1["nivel_agregacion"] == 0) & (c1["alcaldia"] != "sin dato")].copy()
    b["mes"] = b["mes"].astype(int)
    alc = sorted(b["alcaldia"].unique())
    meses = list(range(1, 13))
    fam = sorted(b["familia"].unique())
    o = np.zeros((len(alc), len(meses), len(fam)))
    ia, im, jf = (pd.Index(alc).get_indexer(b["alcaldia"]), b["mes"].to_numpy() - 1,
                  pd.Index(fam).get_indexer(b["familia"]))
    np.add.at(o, (ia, im, jf), b["eventos"].to_numpy())
    return o, alc, meses, fam


def ipf(o: np.ndarray, iteraciones: int = 500, tol: float = 1e-8) -> tuple[np.ndarray, int]:
    """Esperado del modelo [AM][AF][MF]: ajusta una tabla de unos a los tres totales de dos vias."""
    e = np.ones_like(o)
    am, af, mf = o.sum(axis=2), o.sum(axis=1), o.sum(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        for k in range(iteraciones):
            previo = e.copy()
            e *= np.nan_to_num(am / e.sum(axis=2))[:, :, None]
            e *= np.nan_to_num(af / e.sum(axis=1))[:, None, :]
            e *= np.nan_to_num(mf / e.sum(axis=0))[None, :, :]
            if np.abs(e - previo).max() < tol:
                return e, k + 1
    return e, iteraciones


def excepciones() -> tuple[pd.DataFrame, dict]:
    o, alc, meses, fam = cubo()
    e, iteraciones = ipf(o)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(e > 0, (o - e) / np.sqrt(e), 0.0)
    ia, im, jf = np.meshgrid(range(len(alc)), range(len(meses)), range(len(fam)), indexing="ij")
    t = pd.DataFrame({"alcaldia": np.array(alc)[ia.ravel()], "mes": np.array(meses)[im.ravel()],
                      "familia": np.array(fam)[jf.ravel()], "observado": o.ravel(), "esperado": e.ravel(),
                      "residuo": r.ravel()})
    t["o_sobre_e"] = t["observado"] / t["esperado"].where(t["esperado"] > 0)
    chi2 = float((t["residuo"] ** 2).sum())
    gl = (len(alc) - 1) * (len(meses) - 1) * (len(fam) - 1)
    phi = chi2 / gl
    t["residuo_ajustado"] = t["residuo"] / np.sqrt(phi)
    t["excepcion"] = (t["residuo_ajustado"].abs() >= UMBRAL) & (t["esperado"] >= ESPERADO_MIN)
    t["sentido"] = np.where(t["residuo"] > 0, "más de lo esperado", "menos de lo esperado")
    info = {"iteraciones_ipf": iteraciones, "celdas": len(t), "eventos": float(o.sum()), "chi2_pearson": chi2,
            "grados_libertad": gl, "phi": phi, "excepciones": int(t["excepcion"].sum()),
            "max_error_margenes": float(max(np.abs(e.sum(axis=2) - o.sum(axis=2)).max(),
                                            np.abs(e.sum(axis=1) - o.sum(axis=1)).max(),
                                            np.abs(e.sum(axis=0) - o.sum(axis=0)).max()))}
    t = t.sort_values("residuo", key=np.abs, ascending=False).reset_index(drop=True)
    return t, info


def fig_residuos(t: pd.DataFrame):
    fams = sorted(t["familia"].unique())
    alc = sorted(t["alcaldia"].unique())
    fig, axes = plt.subplots(2, 3, figsize=(15, 10.5), sharex=True, sharey=True,
                             gridspec_kw={"hspace": 0.18, "wspace": 0.06})
    cmap = LinearSegmentedColormap.from_list("div", [SERIES[1], "#f2f2f2", COLOR_NIVEL["critico"]])
    lim = 4
    for ax, f in zip(axes.ravel(), fams):
        m = (t[t["familia"] == f].pivot(index="alcaldia", columns="mes", values="residuo_ajustado").reindex(alc))
        im = ax.imshow(m.to_numpy().clip(-lim, lim), cmap=cmap, vmin=-lim, vmax=lim, aspect="auto",
                       interpolation="nearest")
        exc = t[(t["familia"] == f) & t["excepcion"]]
        for _, x in exc.iterrows():
            ax.text(x["mes"] - 1, alc.index(x["alcaldia"]), f"{x['residuo_ajustado']:+.1f}", ha="center",
                    va="center", fontsize=6.5, color="white" if abs(x["residuo_ajustado"]) > lim * 0.6 else "#191919")
        ax.set_title(f"{f} ({int(t.loc[t['familia'] == f, 'observado'].sum()):,} eventos)", fontsize=10)
        ax.set_xticks(range(12), MESES, fontsize=7.5)
        ax.set_yticks(range(len(alc)), alc, fontsize=7.5)
        ax.grid(False)
    cb = fig.colorbar(im, ax=axes, shrink=0.5, pad=0.015)
    cb.set_label(f"residuo ajustado por sobredispersión (recortado a ±{lim})", color=TEXTO_SECUNDARIO)
    cb.outline.set_visible(False)
    fig.suptitle(f"Excepciones del cubo C1: azul, más eventos de lo esperado por los totales alcaldía × mes, "
                 f"alcaldía × familia y mes × familia;\nnaranja, menos. Con número, las excepciones: |residuo ajustado| ≥ {UMBRAL:.0f}",
                 x=0.06, ha="left", fontsize=12, fontweight="bold", y=0.98)
    return fig


def main() -> None:
    aplicar_estilo()
    pd.set_option("display.width", 200)
    t, info = excepciones()
    print(f"Cubo C1 al nivel mas fino: {info['celdas']} celdas (16 alcaldias x 12 meses x 6 familias), "
          f"{info['eventos']:,.0f} eventos")
    print(f"IPF del modelo [AM][AF][MF]: {info['iteraciones_ipf']} iteraciones; error maximo en los totales de dos "
          f"vias {info['max_error_margenes']:.1e}")
    print(f"Chi cuadrada de Pearson {info['chi2_pearson']:,.0f} con {info['grados_libertad']} grados de libertad: "
          f"sobredispersion phi = {info['phi']:.2f}")
    print(f"Excepciones (|residuo ajustado| >= {UMBRAL:.0f} y esperado >= {ESPERADO_MIN:.0f}): {info['excepciones']}")
    exc = t[t["excepcion"]]
    print("\nPor familia y sentido:")
    print(pd.crosstab(exc["familia"], exc["sentido"]).to_string())
    print("\nPor mes:")
    print(exc["mes"].value_counts().sort_index().to_string())
    print("\nTodas las excepciones:")
    cols = ["alcaldia", "mes", "familia", "observado", "esperado", "o_sobre_e", "residuo", "residuo_ajustado"]
    print(exc[cols].round(2).to_string(index=False))
    t.to_csv(ARCH_EXCEPCIONES, index=False, encoding="utf-8")
    f = fig_residuos(t)
    guardar(f, "excepciones_1_residuos")
    plt.close(f)
    print(f"\nGuardado {ARCH_EXCEPCIONES.name} y excepciones_1_residuos.png")


if __name__ == "__main__":
    main()
