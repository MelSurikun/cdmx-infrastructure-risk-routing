"""S4 tarea 20 · Interpretabilidad del mejor modelo (LightGBM, t17) con SHAP (P6 §20, representacion del conocimiento).

Pregunta: ¿que hace que el modelo ponga una celda-dia en riesgo alto o critico?

Metodo: shap.TreeExplainer sobre el LightGBM guardado (data/processed/modelos/lightgbm.joblib, entrenado con enero a
julio sin el hueco de abril), aplicado a todas las celdas-dia de la prueba (agosto a diciembre, 271,350 filas). SHAP
reparte el logit de la probabilidad entre las variables: logit(p) = valor base + suma de los SHAP de la fila. Un SHAP
positivo sube el riesgo y uno negativo lo baja, en unidades de log-momios (e^SHAP es el factor que multiplica los
momios). Las columnas one-hot de dia_semana y temporada_lluvias se suman para volver a la variable original, y las
42 variables se juntan en los 6 grupos de src/correlaciones.py.

Se comprueba que valor base + suma de SHAP reproduce el logit del modelo, y que el modelo da las mismas
probabilidades que predicciones.parquet (t19), de donde salen los niveles.

Ejemplos (21 de agosto de 2023, el dia de la demo de la app):
    1. la celda en nivel critico, con falla real, en la que mas pesan los encharcamientos recientes
    2. un falso negativo: la celda en nivel bajo con mas fallas reales en las 72 horas siguientes

Salidas
    data/processed/shap_importancia.csv  media de |SHAP| y media de SHAP por variable y grupo
    data/processed/shap_niveles.csv      SHAP medio de cada grupo por nivel de riesgo (t19)
    data/processed/shap_ejemplos.csv     contribucion de cada variable en las 2 celdas de ejemplo
    docs/figuras/shap_1_resumen.png, shap_2_por_nivel.png, shap_3_ejemplos.png

Uso: python src/shap_modelo.py     (un par de minutos)
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import metricas as M  # noqa: E402
import modelos as MO  # noqa: E402
from correlaciones import COLOR_GRUPO, GRUPOS, grupo  # noqa: E402
from estilo_graficas import COLOR_NIVEL, SERIES, TEXTO_SECUNDARIO, aplicar_estilo, guardar  # noqa: E402

ARCH_IMPORTANCIA = cfg.DIR_PROCESSED / "shap_importancia.csv"
ARCH_NIVELES = cfg.DIR_PROCESSED / "shap_niveles.csv"
ARCH_EJEMPLOS = cfg.DIR_PROCESSED / "shap_ejemplos.csv"
ARCH_PREDICCIONES = cfg.DIR_PROCESSED / "predicciones.parquet"
FECHA_EJEMPLO = "2023-08-21"
N_MUESTRA = 20_000
SEMILLA = 2023
CATEGORICAS = MO.CATEGORICAS
warnings.filterwarnings("ignore", message="LightGBM binary classifier with TreeExplainer")


def cargar(df: pd.DataFrame | None = None) -> tuple[pd.DataFrame, list[str], object]:
    """Filas de la prueba con sus niveles de t19, la lista de variables y el pipeline guardado."""
    df = MO.cargar_tabla() if df is None else df
    with open(MO.ARCH_MEJOR, encoding="utf-8") as f:
        variables = json.load(f)["variables"]
    test = df[df["particion"] == "prueba"].sort_values(["fecha", "celda_h3"]).reset_index(drop=True)
    pred = pd.read_parquet(ARCH_PREDICCIONES)
    pred = pred[pred["conjunto"] == "prueba"][["celda_h3", "fecha", "p", "nivel", "temporada"]]
    pred["fecha"] = pred["fecha"].astype(test["fecha"].dtype)
    test = test.merge(pred, on=["celda_h3", "fecha"], how="left", validate="one_to_one")
    modelo = joblib.load(MO.DIR_MODELOS / "lightgbm.joblib")
    return test, variables, modelo


def explicar(test: pd.DataFrame, variables: list[str], modelo) -> dict:
    """SHAP de todas las filas de la prueba, por variable original."""
    prep, clf = modelo.named_steps["prep"], modelo.named_steps["clf"]
    xt = prep.transform(test[variables])
    nombres = list(prep.get_feature_names_out())
    explainer = shap.TreeExplainer(clf)
    sv = explainer.shap_values(xt)
    if isinstance(sv, list):                     # versiones viejas: una matriz por clase
        sv = sv[1]
    if sv.ndim == 3:
        sv = sv[:, :, 1]
    base = float(np.ravel(explainer.expected_value)[-1])
    # volver a la variable original (las one-hot se suman)
    origen = [next((c for c in CATEGORICAS if n.startswith(c + "_")), n) for n in nombres]
    sv_df = pd.DataFrame(sv, columns=nombres).T.groupby(origen, sort=False).sum().T[variables]
    # comprobaciones
    p_modelo = modelo.predict_proba(test[variables])[:, 1]
    logit = np.log(p_modelo / (1 - p_modelo))
    error_suma = float(np.abs(base + sv_df.sum(axis=1).to_numpy() - logit).max())
    error_t19 = float(np.abs(p_modelo - test["p"].to_numpy()).max())
    return {"sv": sv_df, "base": base, "p": p_modelo, "error_suma": error_suma, "error_t19": error_t19}


def importancia(sv: pd.DataFrame) -> pd.DataFrame:
    t = pd.DataFrame({"variable": sv.columns, "grupo": [grupo(v) for v in sv.columns],
                      "media_abs_shap": sv.abs().mean().to_numpy(), "media_shap": sv.mean().to_numpy()})
    t["pct_importancia"] = 100 * t["media_abs_shap"] / t["media_abs_shap"].sum()
    return t.sort_values("media_abs_shap", ascending=False).reset_index(drop=True)


def por_grupo(sv: pd.DataFrame) -> pd.DataFrame:
    return sv.T.groupby([grupo(v) for v in sv.columns]).sum().T[GRUPOS]


def por_nivel(test: pd.DataFrame, sg: pd.DataFrame) -> pd.DataFrame:
    t = sg.assign(nivel=test["nivel"].astype(str).to_numpy()).groupby("nivel")[GRUPOS].mean()
    return t.loc[[n for n in M.NIVELES if n in t.index]]


def efecto_encharcamiento(test: pd.DataFrame, sg: pd.DataFrame) -> pd.DataFrame:
    """SHAP medio del grupo de encharcamientos recientes con y sin un encharcamiento en la celda o sus vecinas en los
    ultimos 3 dias, por temporada."""
    hubo = (test["ench_celda_3d"] + test["ench_vecinas_3d"]) > 0
    t = pd.DataFrame({"temporada": test["temporada"], "hubo_encharcamiento_3d": hubo,
                      "shap_encharcamientos": sg["encharcamientos recientes"].to_numpy(), "y": test["y"]})
    r = t.groupby(["temporada", "hubo_encharcamiento_3d"]).agg(
        celdas_dia=("y", "size"), shap_medio=("shap_encharcamientos", "mean"), tasa_real=("y", "mean"))
    r["factor_momios"] = np.exp(r["shap_medio"])
    return r.reset_index()


def ejemplos(test: pd.DataFrame, sv: pd.DataFrame, sg: pd.DataFrame, base: float) -> tuple[pd.DataFrame, list[dict]]:
    dia = (test["fecha"] == pd.Timestamp(FECHA_EJEMPLO)).to_numpy()
    c1 = test.index[dia & (test["nivel"].astype(str) == "critico").to_numpy() & (test["y"] == 1).to_numpy()]
    i1 = sg.loc[c1, "encharcamientos recientes"].idxmax()
    c2 = test.index[dia & (test["nivel"].astype(str) == "bajo").to_numpy() & (test["y"] == 1).to_numpy()]
    i2 = test.loc[c2, "n_fallas_72h"].idxmax()
    filas, info = [], []
    for k, (i, titulo) in enumerate([(i1, "crítico con falla real"),
                                     (i2, "falso negativo (bajo y sí hubo falla)")], start=1):
        r = test.loc[i]
        info.append({"ejemplo": k, "titulo": titulo, "celda_h3": r["celda_h3"], "alcaldia": r["alcaldia"],
                     "fecha": FECHA_EJEMPLO, "p": float(r["p"]), "nivel": str(r["nivel"]), "y": int(r["y"]),
                     "n_fallas_72h": int(r["n_fallas_72h"]), "base": base})
        for v in sv.columns:
            filas.append({"ejemplo": k, "celda_h3": r["celda_h3"], "variable": v, "grupo": grupo(v),
                          "valor": float(r[v]), "shap": float(sv.loc[i, v])})
    return pd.DataFrame(filas), info


# ---------------------------------------------------------------- figuras

def fig_resumen(test: pd.DataFrame, variables: list[str], sv: pd.DataFrame, imp: pd.DataFrame, n: int = 15):
    rng = np.random.default_rng(SEMILLA)
    idx = rng.choice(len(sv), size=min(N_MUESTRA, len(sv)), replace=False)
    top = imp["variable"].head(n).tolist()
    exp = shap.Explanation(values=sv.iloc[idx][top].to_numpy(), data=test.iloc[idx][top].to_numpy(dtype=float),
                           feature_names=top)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 6.2), gridspec_kw={"width_ratios": [1, 1.7], "wspace": 0.55})
    g = imp.groupby("grupo")["pct_importancia"].sum().reindex(GRUPOS).sort_values()
    b = a1.barh(g.index, g.to_numpy(), color=[COLOR_GRUPO[x] for x in g.index], height=0.65, edgecolor="white")
    a1.bar_label(b, labels=[f"{v:.0f}%" for v in g.to_numpy()], padding=3, fontsize=8.5, color=TEXTO_SECUNDARIO)
    a1.grid(axis="y", visible=False)
    a1.set_xlabel("% de la importancia total (media de |SHAP|)")
    a1.set_title("Importancia por grupo de variables")
    cmap = LinearSegmentedColormap.from_list("bajo_alto", [COLOR_NIVEL["bajo"], "#d9d9d9", SERIES[1]])
    plt.sca(a2)
    shap.plots.beeswarm(exp, max_display=n, show=False, plot_size=None, color=cmap, color_bar_label="valor de la variable")
    a2.set_xlabel("SHAP (log-momios): a la derecha sube el riesgo, a la izquierda lo baja")
    a2.set_title(f"Las {n} variables más importantes, {len(idx):,} celdas-día de la prueba al azar")
    a2.tick_params(axis="y", labelsize=8.5)
    fig.axes[-1].set_yticklabels(["bajo", "alto"])  # barra de color que agrega shap (trae Low y High)
    fig.suptitle("El modelo se apoya en la historia de la celda y en el tamaño de la zona; los encharcamientos "
                 "recientes casi no mueven su predicción", x=0.06, ha="left", fontsize=12, fontweight="bold", y=1.0)
    return fig


def fig_por_nivel(tn: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(9, 5.2))
    grupos = GRUPOS[::-1]
    alto = 0.19
    yy = np.arange(len(grupos))
    for j, nivel in enumerate(tn.index):
        b = ax.barh(yy + (j - 1.5) * alto, tn.loc[nivel, grupos].to_numpy(), height=alto * 0.92,
                    color=COLOR_NIVEL[nivel], label=nivel.replace("critico", "crítico"), edgecolor="white", linewidth=0.6)
    ax.set_yticks(yy, grupos)
    ax.axvline(0, color=TEXTO_SECUNDARIO, linewidth=0.8)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("SHAP medio del grupo (log-momios)")
    ax.legend(title="nivel (t19)", loc="lower right", fontsize=8.5, title_fontsize=8.5)
    ax.set_title("Qué separa una celda-día crítica de una baja: la historia de la celda y el tamaño de la zona;\n"
                 "los encharcamientos recientes y la lluvia de la ciudad casi no cuentan")
    return fig


def fig_ejemplos(ej: pd.DataFrame, info: list[dict], n: int = 8):
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.6), gridspec_kw={"wspace": 0.95})
    for ax, i in zip(axes, info):
        e = ej[ej["ejemplo"] == i["ejemplo"]].copy()
        e = e.reindex(e["shap"].abs().sort_values(ascending=False).index)
        top, resto = e.head(n), e.iloc[n:]
        etiquetas = [f"{v} = {x:,.2f}".replace(".00", "") for v, x in zip(top["variable"], top["valor"])]
        valores = list(top["shap"]) + [resto["shap"].sum()]
        etiquetas.append(f"resto ({len(resto)} variables)")
        yy = np.arange(len(valores))[::-1]
        colores = [SERIES[1] if v > 0 else SERIES[0] for v in valores]
        b = ax.barh(yy, valores, color=colores, height=0.65, edgecolor="white")
        ax.bar_label(b, labels=[f"{v:+.2f}" for v in valores], padding=3, fontsize=8, color=TEXTO_SECUNDARIO)
        ax.set_yticks(yy, etiquetas, fontsize=8.5)
        ax.axvline(0, color=TEXTO_SECUNDARIO, linewidth=0.8)
        ax.grid(axis="y", visible=False)
        lo, hi = min(valores + [0]), max(valores + [0])
        ax.set_xlim(lo - 0.25 * (hi - lo) - 0.1, hi + 0.25 * (hi - lo) + 0.1)
        ax.set_xlabel("SHAP (log-momios)")
        nivel = i["nivel"].replace("critico", "crítico")
        fallas = f"{i['n_fallas_72h']} falla{'s' if i['n_fallas_72h'] != 1 else ''}"
        ax.set_title(f"Ejemplo {i['ejemplo']}: {i['titulo']}", fontsize=10, pad=18)
        ax.text(0, 1.01, f"{i['alcaldia']}, {i['fecha']}: p = {i['p']:.2f}, nivel {nivel}; {fallas} en las 72 h "
                "siguientes", transform=ax.transAxes, fontsize=8.5, color=TEXTO_SECUNDARIO)
    fig.text(0.06, -0.02, "Naranja sube el riesgo y azul lo baja. Valor base (logit de la tasa media): "
             f"{info[0]['base']:+.2f}; base + suma de las barras = logit(p).", fontsize=8.5, color=TEXTO_SECUNDARIO)
    return fig


def ejecutar(df: pd.DataFrame | None = None) -> dict:
    test, variables, modelo = cargar(df)
    t0 = time.perf_counter()
    r = explicar(test, variables, modelo)
    r["segundos"] = time.perf_counter() - t0
    sv = r["sv"]
    sg = por_grupo(sv)
    imp = importancia(sv)
    ej, info = ejemplos(test, sv, sg, r["base"])
    r.update({"test": test, "variables": variables, "sg": sg, "imp": imp, "niveles": por_nivel(test, sg),
              "encharcamiento": efecto_encharcamiento(test, sg), "ejemplos": ej, "info": info})
    return r


def main() -> None:
    aplicar_estilo()
    r = ejecutar()
    print(f"SHAP de {len(r['sv']):,} celdas-dia de la prueba en {r['segundos']:.0f} s; valor base {r['base']:+.3f} "
          f"(p = {1 / (1 + np.exp(-r['base'])):.3f})")
    print(f"Comprobacion: |base + suma SHAP - logit(p)| max = {r['error_suma']:.1e}; "
          f"|p del modelo - p de predicciones.parquet| max = {r['error_t19']:.1e}")
    print("\nImportancia por grupo (% de la media de |SHAP|):")
    print(r["imp"].groupby("grupo")["pct_importancia"].sum().reindex(GRUPOS).round(1).to_string())
    print("\nTop 15 variables:")
    print(r["imp"].head(15).round(4).to_string(index=False))
    print("\nSHAP medio de cada grupo por nivel (log-momios):")
    print(r["niveles"].round(3).to_string())
    print("\nEncharcamientos recientes (celda o vecinas, 3 dias) por temporada:")
    print(r["encharcamiento"].round(3).to_string(index=False))
    print("\nEjemplos:")
    for i in r["info"]:
        e = r["ejemplos"][r["ejemplos"]["ejemplo"] == i["ejemplo"]]
        e = e.reindex(e["shap"].abs().sort_values(ascending=False).index).head(6)
        print(f"  {i['ejemplo']}. {i['titulo']}: {i['celda_h3']} ({i['alcaldia']}), p {i['p']:.3f}, nivel {i['nivel']}, "
              f"{i['n_fallas_72h']} fallas en 72 h")
        print(e[["variable", "valor", "shap"]].round(3).to_string(index=False))
    r["imp"].to_csv(ARCH_IMPORTANCIA, index=False, encoding="utf-8")
    r["niveles"].to_csv(ARCH_NIVELES, encoding="utf-8")
    r["ejemplos"].to_csv(ARCH_EJEMPLOS, index=False, encoding="utf-8")
    for nombre, f in [("shap_1_resumen", fig_resumen(r["test"], r["variables"], r["sv"], r["imp"])),
                      ("shap_2_por_nivel", fig_por_nivel(r["niveles"])),
                      ("shap_3_ejemplos", fig_ejemplos(r["ejemplos"], r["info"]))]:
        guardar(f, nombre)
        plt.close(f)
    print(f"\nGuardado {ARCH_IMPORTANCIA.name}, {ARCH_NIVELES.name}, {ARCH_EJEMPLOS.name} y shap_1_resumen.png, "
          "shap_2_por_nivel.png, shap_3_ejemplos.png")


if __name__ == "__main__":
    main()
