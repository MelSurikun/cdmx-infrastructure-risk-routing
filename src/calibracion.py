"""S4 tarea 18 · Desbalance y calibracion del mejor modelo (LightGBM, t17).

Preguntas
    1. Calibracion: cuando el modelo dice p, ¿pasa la falla en una fraccion p de las celdas-dia? Curva de
       calibracion (sklearn.calibration.calibration_curve, 10 grupos con el mismo numero de celdas-dia) y Brier, en
       la validacion fuera de muestra (febrero a julio sin abril) y en la prueba (agosto a diciembre), y p media
       contra tasa real por mes.
    2. Recalibracion: Platt (logistica sobre logit(p)) e isotonica, ajustadas en la validacion sin abril y medidas en
       la prueba. Las dos son monotonas, asi que no cambian el orden de las celdas ni los niveles de t19 (cortes por
       cuantil); solo cambian la lectura de p como probabilidad.
    3. Desbalance (23.7% de positivos): el mismo LightGBM (hiperparametros de t17, enero a julio sin el hueco de abril
       y con embargo) sin ajuste, con class_weight="balanced" y con submuestreo aleatorio de la clase 0 hasta 1:1
       (imblearn RandomUnderSampler). Se comparan PR-AUC, ROC-AUC, Brier y recall en alto + critico en la prueba.

Salidas
    data/processed/calibracion.csv          una fila por variante y conjunto (Brier, PR-AUC, ROC-AUC, recall, p media)
    data/processed/calibracion_curvas.csv   puntos de las curvas de calibracion
    data/processed/calibracion_mensual.csv  p media y tasa real por mes
    docs/figuras/calibracion_1_curva.png, calibracion_2_por_mes.png

Uso: python src/calibracion.py            (unos 4 minutos: ajusta dos LightGBM)
     python src/calibracion.py --sin-desbalance   (solo calibracion, segundos)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import metricas as M  # noqa: E402
import modelos as MO  # noqa: E402

ARCH_CALIBRACION = cfg.DIR_PROCESSED / "calibracion.csv"
ARCH_CURVAS = cfg.DIR_PROCESSED / "calibracion_curvas.csv"
ARCH_MENSUAL = cfg.DIR_PROCESSED / "calibracion_mensual.csv"
MES_HUECO = 4
N_GRUPOS = 10


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def fila(variante: str, conjunto: str, y, p, nota: str = "") -> dict:
    f = M.evaluar(variante, y, p, conjunto=conjunto, notas=nota)
    f["p_media"] = float(np.mean(p))
    return f


def calibracion(probs: pd.DataFrame) -> tuple[list[dict], pd.DataFrame, pd.DataFrame]:
    val = probs[(probs["conjunto"] == "validacion") & (probs["mes"] != MES_HUECO)]
    te = probs[probs["conjunto"] == "prueba"]
    filas = [fila("lightgbm", "validacion_sin_abril", val["y"], val["p_mejor"]),
             fila("lightgbm", "prueba", te["y"], te["p_mejor"])]

    # Recalibracion ajustada en la validacion y medida en la prueba
    platt = LogisticRegression(C=1e6).fit(_logit(val["p_mejor"]), val["y"])
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(val["p_mejor"], val["y"])
    p_platt = platt.predict_proba(_logit(te["p_mejor"]))[:, 1]
    p_iso = iso.predict(te["p_mejor"])
    filas += [fila("lightgbm_platt", "prueba", te["y"], p_platt, "Platt ajustado en la validacion sin abril"),
              fila("lightgbm_isotonica", "prueba", te["y"], p_iso, "isotonica ajustada en la validacion sin abril")]

    curvas = []
    grupos = [("validación (feb a jul, sin abril)", val),
              ("prueba, lluvias (ago y sep)", te[te["mes"].isin(cfg.MESES_LLUVIA)]),
              ("prueba, seca (oct a dic)", te[~te["mes"].isin(cfg.MESES_LLUVIA)])]
    for nombre, g in grupos:
        real, pred = calibration_curve(g["y"], g["p_mejor"], n_bins=N_GRUPOS, strategy="quantile")
        curvas.append(pd.DataFrame({"grupo": nombre, "p_predicha": pred, "tasa_real": real}))
    mensual = (probs[probs["mes"] != MES_HUECO].groupby(["mes", "conjunto"])
               .agg(p_media=("p_mejor", "mean"), tasa_real=("y", "mean"), celdas_dia=("y", "size"))
               .reset_index())
    return filas, pd.concat(curvas, ignore_index=True), mensual


def desbalance() -> list[dict]:
    from imblearn.under_sampling import RandomUnderSampler

    mejor = json.loads(MO.ARCH_MEJOR.read_text(encoding="utf-8"))
    nombre, variables = mejor["mejor_modelo"], mejor["variables"]
    params = mejor["hiperparametros"][nombre]
    df = MO.cargar_tabla()
    # mismo orden de filas que src/modelos.py (LightGBM sortea sus submuestras segun el orden)
    train = df[df["particion"] == "entrenamiento"].sort_values(["fecha", "celda_h3"]).reset_index(drop=True)
    test = df[df["particion"] == "prueba"].sort_values(["fecha", "celda_h3"]).reset_index(drop=True)
    ok = MO.filas_ajuste(train, cfg.FIN_ENTRENAMIENTO)
    X, y = train.loc[ok, variables], train.loc[ok, "y"]
    print(f"Desbalance: {nombre} {params}; {len(X):,} filas de ajuste, {100 * y.mean():.1f}% de positivos")

    filas = []
    variantes = [("sin_ajuste", "pesos iguales (el modelo de t17)"),
                 ("class_weight_balanced", "class_weight='balanced'"),
                 ("submuestreo_1a1", "RandomUnderSampler de la clase 0 hasta 1:1")]
    for etiqueta, nota in variantes:
        t0 = time.perf_counter()
        m = MO.pipeline(nombre, params, variables)
        Xa, ya = X, y
        if etiqueta == "class_weight_balanced":
            m.set_params(clf__class_weight="balanced")
        elif etiqueta == "submuestreo_1a1":
            Xa, ya = RandomUnderSampler(random_state=MO.SEMILLA).fit_resample(X, y)
        m.fit(Xa, ya)
        p = m.predict_proba(test[variables])[:, 1]
        filas.append(fila(f"{nombre}_{etiqueta}", "prueba", test["y"], p, f"{nota}; {len(Xa):,} filas de ajuste"))
        print(f"  {etiqueta:22s} PR-AUC {filas[-1]['pr_auc']:.4f}  Brier {filas[-1]['brier']:.4f}  "
              f"p media {filas[-1]['p_media']:.3f} ({time.perf_counter() - t0:.0f} s)", flush=True)
    return filas


def figuras(curvas: pd.DataFrame, mensual: pd.DataFrame) -> list[Path]:
    import matplotlib.pyplot as plt
    from estilo_graficas import SERIES, TEXTO_SECUNDARIO, aplicar_estilo, guardar

    aplicar_estilo()
    rutas = []
    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    ax.plot([0, 1], [0, 1], color=TEXTO_SECUNDARIO, linewidth=1, linestyle="--", label="calibración perfecta")
    for color, (nombre, g) in zip(SERIES, curvas.groupby("grupo", sort=False)):
        ax.plot(g["p_predicha"], g["tasa_real"], marker="o", markersize=4, color=color, label=nombre)
    ax.set_xlabel("probabilidad predicha (promedio del grupo)")
    ax.set_ylabel("tasa real de fallas en las 72 h siguientes")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_title("Curva de calibración de LightGBM")
    ax.legend(loc="upper left", fontsize=8)
    fig.tight_layout()
    rutas.append(guardar(fig, "calibracion_1_curva"))
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.4))
    nombres = ["", "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    etiquetas = [nombres[m] for m in mensual["mes"]]
    ax.plot(etiquetas, 100 * mensual["tasa_real"], marker="o", color=SERIES[1], label="tasa real")
    ax.plot(etiquetas, 100 * mensual["p_media"], marker="o", color=SERIES[0], label="probabilidad media predicha")
    i = etiquetas.index("ago")
    ax.axvline(i - 0.5, color=TEXTO_SECUNDARIO, linewidth=1, linestyle="--")
    ax.text(i - 0.4, 31.5, "prueba →", fontsize=8, color=TEXTO_SECUNDARIO, va="top")
    ax.set_ylim(10, 32)
    ax.set_ylabel("celdas-día (%)")
    ax.set_title("De octubre a diciembre el modelo sobreestima la probabilidad")
    ax.legend(loc="lower left")
    fig.tight_layout()
    rutas.append(guardar(fig, "calibracion_2_por_mes"))
    plt.close(fig)
    return rutas


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--sin-desbalance", action="store_true", help="solo calibracion, sin ajustar modelos")
    args = a.parse_args()
    t0 = time.perf_counter()

    probs = pd.read_parquet(MO.ARCH_PROBABILIDADES, columns=["fecha", "conjunto", "y", "p_mejor"])
    probs["mes"] = pd.to_datetime(probs["fecha"]).dt.month
    filas, curvas, mensual = calibracion(probs)
    if not args.sin_desbalance:
        filas += desbalance()
    tabla = pd.DataFrame(filas)
    tabla.to_csv(ARCH_CALIBRACION, index=False)
    curvas.to_csv(ARCH_CURVAS, index=False)
    mensual.to_csv(ARCH_MENSUAL, index=False)
    rutas = figuras(curvas, mensual)

    print("\nCalibracion y desbalance:")
    print(tabla[["modelo", "conjunto", "pr_auc", "roc_auc", "brier", "recall_alto_critico", "p_media"]]
          .round(4).to_string(index=False))
    print("\np media contra tasa real por mes (sin abril):")
    print(mensual.round(3).to_string(index=False))
    print(f"\nGuardado {ARCH_CALIBRACION.relative_to(cfg.RAIZ)}, {ARCH_CURVAS.relative_to(cfg.RAIZ)}, "
          f"{ARCH_MENSUAL.relative_to(cfg.RAIZ)} y {', '.join(r.name for r in rutas)} "
          f"({time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    main()
