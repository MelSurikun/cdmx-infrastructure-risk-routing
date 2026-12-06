"""S5 tarea 23 · Evaluacion final del modelo (P6 §20, evaluacion de patrones).

Junta en un solo lugar lo que hay que decir del mejor modelo (LightGBM, t17) con los niveles de t19:

    1. Metricas en la prueba (agosto a diciembre de 2023) de todos los modelos, y la diferencia de PR-AUC de LightGBM
       contra la linea base con un intervalo bootstrap por dias (se remuestrean dias completos, porque las celdas de
       un mismo dia no son independientes: comparten lluvia).
    2. Desempeno por mes (validacion fuera de muestra de febrero a julio y prueba): muestra el efecto del hueco de
       captura de abril y que la ventaja sobre la linea base se mantiene todo el ano.
    3. Falsos negativos con los niveles de t19: fallas reales que quedaron en bajo o medio. Se describen por nivel,
       tipo de zona (t14), historia reciente de la celda y encharcamientos.
    4. Desempeno por alcaldia: PR-AUC, recall en alto + critico y factor de subregistro (t11), para revisar el sesgo
       de reporte (lo pide el objetivo v2).
    5. Criterios de exito del objetivo v2 y de la Practica 01 (CE3 Knox y CE5 ruteo): cumplido o no.

Salidas
    data/processed/evaluacion_final.json       resumen (metricas, bootstrap, criterios)
    data/processed/evaluacion_mensual.csv      PR-AUC por mes de LightGBM y de la linea base
    data/processed/evaluacion_alcaldia.csv     desempeno por alcaldia
    data/processed/falsos_negativos.csv        perfil de los falsos negativos contra los aciertos
    docs/figuras/evaluacion_1_mensual.png, evaluacion_2_alcaldia.png, evaluacion_3_falsos_negativos.png

Uso: python src/evaluacion_final.py     (menos de un minuto)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import metricas as M  # noqa: E402
import modelos as MO  # noqa: E402
from estilo_graficas import COLOR_NIVEL, SERIES, TEXTO_SECUNDARIO, aplicar_estilo, guardar  # noqa: E402

ARCH_RESUMEN = cfg.DIR_PROCESSED / "evaluacion_final.json"
ARCH_MENSUAL = cfg.DIR_PROCESSED / "evaluacion_mensual.csv"
ARCH_ALCALDIA = cfg.DIR_PROCESSED / "evaluacion_alcaldia.csv"
ARCH_FN = cfg.DIR_PROCESSED / "falsos_negativos.csv"
N_BOOT = 300
SEMILLA = 2023
MESES = {2: "feb", 3: "mar", 4: "abr", 5: "may", 6: "jun", 7: "jul", 8: "ago", 9: "sep", 10: "oct", 11: "nov",
         12: "dic"}
COLOR_MODELO = {"LightGBM": SERIES[0], "línea base": "#9c9c9c"}


def cargar(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Probabilidades de validacion y prueba + niveles de t19 + variables de la celda-dia + tipo de zona."""
    df = MO.cargar_tabla() if df is None else df
    prob = pd.read_parquet(MO.ARCH_PROBABILIDADES)
    pred = pd.read_parquet(cfg.DIR_PROCESSED / "predicciones.parquet")[["celda_h3", "fecha", "nivel", "temporada"]]
    cols = ["celda_h3", "fecha", "alcaldia", "en_hueco_abril", "dias_con_falla_30d", "ench_celda_3d",
            "ench_vecinas_3d", "factor_subregistro", "area_km2"]
    for t in (pred,):
        t["fecha"] = t["fecha"].astype(prob["fecha"].dtype)
    d = (prob.merge(df[cols], on=["celda_h3", "fecha"], how="left", validate="one_to_one")
         .merge(pred, on=["celda_h3", "fecha"], how="left", validate="one_to_one"))
    if cfg.ARCH_TIPOLOGIAS.exists():
        tip = pd.read_parquet(cfg.ARCH_TIPOLOGIAS)[["celda_h3", "tipologia"]]
        d = d.merge(tip, on="celda_h3", how="left", validate="many_to_one")
    d["mes"] = pd.to_datetime(d["fecha"]).dt.month
    # La linea base de validacion solo se guardo para julio: se completa de febrero a junio con la misma definicion
    # (tasa de y por celda en los meses anteriores, MO.linea_base), igual que la validacion mensual de LightGBM
    for mes in range(2, 7):
        este = (d["conjunto"] == "validacion") & (d["mes"] == mes) & d["p_linea_base"].isna()
        previo = df[df["fecha"] < pd.Timestamp(cfg.ANIO, mes, 1)]
        d.loc[este, "p_linea_base"] = MO.linea_base(previo, d.loc[este])
    return d


# ---------------------------------------------------------------- 1. metricas y bootstrap

def metricas_prueba() -> pd.DataFrame:
    m = pd.read_csv(cfg.ARCH_METRICAS)
    m = m[m["conjunto"] == "prueba"].drop_duplicates("modelo", keep="last")
    cols = ["modelo", "pr_auc", "roc_auc", "brier", "recall_alto_critico", "pai_alto_critico"]
    return m[cols].reset_index(drop=True)


def bootstrap_dias(prueba: pd.DataFrame, n: int = N_BOOT, semilla: int = SEMILLA) -> dict:
    """Diferencia de PR-AUC (LightGBM - linea base) remuestreando dias completos."""
    rng = np.random.default_rng(semilla)
    fechas = prueba["fecha"].unique()
    grupos = {f: idx for f, idx in prueba.groupby("fecha").indices.items()}
    y, p1, p0 = prueba["y"].to_numpy(), prueba["p_mejor"].to_numpy(), prueba["p_linea_base"].to_numpy()
    difs = []
    for _ in range(n):
        idx = np.concatenate([grupos[f] for f in rng.choice(fechas, size=len(fechas), replace=True)])
        difs.append(average_precision_score(y[idx], p1[idx]) - average_precision_score(y[idx], p0[idx]))
    difs = np.array(difs)
    obs = average_precision_score(y, p1) - average_precision_score(y, p0)
    return {"dif_pr_auc": float(obs), "ic95": [float(np.percentile(difs, 2.5)), float(np.percentile(difs, 97.5))],
            "replicas": n, "dias": int(len(fechas)), "pct_replicas_a_favor": float(100 * (difs > 0).mean())}


# ---------------------------------------------------------------- 2. por mes

def por_mes(d: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for (conjunto, mes), g in d.groupby(["conjunto", "mes"]):
        if g["p_mejor"].isna().all():
            continue
        g = g.dropna(subset=["p_mejor", "p_linea_base"])
        if g.empty:
            continue
        filas.append({"conjunto": conjunto, "mes": mes, "celdas_dia": len(g), "tasa_positivos": g["y"].mean(),
                      "pr_auc_lightgbm": average_precision_score(g["y"], g["p_mejor"]),
                      "pr_auc_linea_base": average_precision_score(g["y"], g["p_linea_base"]),
                      "pct_en_hueco_abril": 100 * g["en_hueco_abril"].mean()})
    t = pd.DataFrame(filas).sort_values("mes").reset_index(drop=True)
    t["ventaja"] = t["pr_auc_lightgbm"] - t["pr_auc_linea_base"]
    return t


# ---------------------------------------------------------------- 3. falsos negativos

def falsos_negativos(prueba: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    pos = prueba[prueba["y"] == 1].copy()
    nivel = pos["nivel"].astype(str)
    pos["grupo"] = np.where(nivel.isin(["alto", "critico"]), "acierto (alto o crítico)",
                            np.where(nivel == "medio", "falso negativo en medio", "falso negativo en bajo"))
    pos["sin_falla_30d"] = pos["dias_con_falla_30d"] == 0
    pos["encharcamiento_3d"] = (pos["ench_celda_3d"] + pos["ench_vecinas_3d"]) > 0
    pos["una_sola_falla"] = pos["n_fallas_72h"] == 1
    resumen = pos.groupby("grupo").agg(
        celdas_dia=("y", "size"), fallas=("n_fallas_72h", "sum"), fallas_por_celda_dia=("n_fallas_72h", "mean"),
        pct_una_sola_falla=("una_sola_falla", "mean"), pct_sin_falla_30d=("sin_falla_30d", "mean"),
        pct_con_encharcamiento_3d=("encharcamiento_3d", "mean"), factor_subregistro=("factor_subregistro", "mean"))
    for c in ["pct_una_sola_falla", "pct_sin_falla_30d", "pct_con_encharcamiento_3d"]:
        resumen[c] *= 100
    resumen["pct_celdas_dia_positivas"] = 100 * resumen["celdas_dia"] / len(pos)
    resumen["pct_fallas"] = 100 * resumen["fallas"] / pos["n_fallas_72h"].sum()
    extra = {}
    if "tipologia" in pos:
        extra["por_tipologia_pct"] = (pd.crosstab(pos["tipologia"], pos["grupo"], normalize="columns") * 100).round(1)
    extra["top_alcaldias_bajo"] = (pos.loc[pos["grupo"] == "falso negativo en bajo", "alcaldia"]
                                   .value_counts().head(5))
    return resumen.reset_index(), extra


# ---------------------------------------------------------------- 4. por alcaldia

def por_alcaldia(prueba: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for a, g in prueba.groupby("alcaldia"):
        ac = g["nivel"].astype(str).isin(["alto", "critico"])
        filas.append({"alcaldia": a, "celdas_dia": len(g), "tasa_positivos": g["y"].mean(),
                      "pr_auc_lightgbm": average_precision_score(g["y"], g["p_mejor"]),
                      "pr_auc_linea_base": average_precision_score(g["y"], g["p_linea_base"]),
                      "recall_alto_critico": ac[g["y"] == 1].mean(),
                      "pct_alto_critico": 100 * ac.mean(),
                      "factor_subregistro": g["factor_subregistro"].mean(),
                      "encharcamientos_3d_pct": 100 * ((g["ench_celda_3d"] + g["ench_vecinas_3d"]) > 0).mean()})
    t = pd.DataFrame(filas)
    return t.sort_values("pr_auc_lightgbm", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------- 5. criterios

def criterios(met: pd.DataFrame, boot: dict, alc: pd.DataFrame) -> pd.DataFrame:
    with open(cfg.DIR_PROCESSED / "niveles_cortes.json", encoding="utf-8") as f:
        niv = json.load(f)["validez_prueba"]
    with open(cfg.DIR_PROCESSED / "knox_parametros.json", encoding="utf-8") as f:
        knox = json.load(f)["veredicto_h1_500m_72h"]["recta_despues"]
    with open(cfg.DIR_PROCESSED / "evaluacion_ruteo.json", encoding="utf-8") as f:
        rut = json.load(f)
    ce5 = next(x for x in rut["ce5_por_lambda"] if x["medida"] == "fallas_100m" and x["lambda"] == 1.0)
    lg = met.set_index("modelo").loc["lightgbm"]
    lb = met.set_index("modelo").loc["linea_base_tasa_celda"]
    peores = alc.nsmallest(3, "pr_auc_lightgbm")
    filas = [
        {"criterio": "Éxito del objetivo v2: el mejor modelo supera a la línea base en PR-AUC en la prueba",
         "resultado": f"LightGBM {lg.pr_auc:.3f} contra {lb.pr_auc:.3f}; diferencia {boot['dif_pr_auc']:+.3f} "
                      f"(IC95 por días {boot['ic95'][0]:+.3f} a {boot['ic95'][1]:+.3f})",
         "cumple": boot["ic95"][0] > 0},
        {"criterio": "Niveles válidos (objetivo v2): la tasa real sube de bajo a crítico, en las dos temporadas",
         "resultado": "tasa real " + ", ".join(f"{100 * v:.0f}%" for v in niv["total"]["tasa_real_por_nivel"])
                      + f"; monótona en lluvias y en seca",
         "cumple": bool(niv["lluvias"]["monotona"] and niv["seca"]["monotona"])},
        {"criterio": "PAI en alto + crítico mayor que 1 (las zonas marcadas concentran más fallas que su área)",
         "resultado": f"PAI {lg.pai_alto_critico:.2f} (línea base {lb.pai_alto_critico:.2f})",
         "cumple": lg.pai_alto_critico > 1},
        {"criterio": "Recall en alto + crítico (sin umbral fijado; se reporta)",
         "resultado": f"{100 * niv['total']['recall_alto_critico']:.1f}% de las celdas-día con falla, marcando "
                      f"{niv['total']['pct_celdas_dia_alto_critico']:.1f}% de las celdas-día",
         "cumple": None},
        {"criterio": "Calibración (Brier y curva, t18; sin umbral fijado; se reporta)",
         "resultado": f"Brier {lg.brier:.3f} (línea base {lb.brier:.3f}); sobreestima de octubre a diciembre",
         "cumple": None},
        {"criterio": "Desempeño por alcaldía (objetivo v2: revisar sesgo de reporte)",
         "resultado": f"PR-AUC de {alc.pr_auc_lightgbm.min():.2f} a {alc.pr_auc_lightgbm.max():.2f}; LightGBM supera "
                      f"a la línea base en {int((alc.pr_auc_lightgbm > alc.pr_auc_linea_base).sum())} de "
                      f"{len(alc)} alcaldías; las más bajas: "
                      + ", ".join(f"{a} ({v:.2f}, recall {100 * r:.0f}%)" for a, v, r in
                                  zip(peores.alcaldia, peores.pr_auc_lightgbm, peores.recall_alto_critico)),
         "cumple": None},
        {"criterio": "CE3 (P01): exceso de fallas a ≤ 500 m y ≤ 72 h después de un encharcamiento (Knox, t10)",
         "resultado": f"O/E {knox['razon_oe']:.2f} (IC95 {knox['ic95'][0]:.2f} a {knox['ic95'][1]:.2f}), "
                      f"p ajustado {knox['p_ajustado']:.3f}",
         "cumple": bool(knox["robusto"])},
        {"criterio": "CE5 (P01): la ruta propuesta se expone menos que alternativas con el mismo desvío, con desvío "
                     "mediano ≤ 15% (t22, λ = 1)",
         "resultado": f"{ce5['dif_promedio_placebo']:+.2f} fallas por ruta contra el placebo (IC95 "
                      f"{ce5['ic95_dif_placebo'][0]:+.2f} a {ce5['ic95_dif_placebo'][1]:+.2f}); desvío mediano "
                      f"{ce5['desvio_mediano_pct']:.1f}%",
         "cumple": bool(ce5["cumple"])},
    ]
    t = pd.DataFrame(filas)
    t["cumple"] = pd.Series([f["cumple"] for f in filas], dtype=object)   # None = se reporta, sin umbral fijado
    return t


# ---------------------------------------------------------------- figuras

def fig_mensual(t: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = np.arange(len(t))
    for col, nombre in [("pr_auc_linea_base", "línea base"), ("pr_auc_lightgbm", "LightGBM")]:
        ax.plot(x, t[col], marker="o", markersize=7, color=COLOR_MODELO[nombre], label=nombre,
                markeredgecolor="white", markeredgewidth=1.5)
    ax.set_xticks(x, [MESES[m] for m in t["mes"]])
    i_prueba = int((t["conjunto"] == "prueba").idxmax())
    ax.axvspan(i_prueba - 0.5, len(t) - 0.5, color="#f2f2f2", zorder=0)
    ax.text((i_prueba - 0.5 + len(t) - 0.5) / 2, 0.985, "prueba\n(entrenado con ene a jul)",
            transform=ax.get_xaxis_transform(), va="top", ha="center", fontsize=8.5, color=TEXTO_SECUNDARIO)
    ax.text((i_prueba - 1) / 2, 0.985, "validación fuera de muestra\n(cada mes, con los meses anteriores)",
            transform=ax.get_xaxis_transform(), va="top", ha="center", fontsize=8.5, color=TEXTO_SECUNDARIO)
    if 4 in set(t["mes"]):
        i4 = int(t.index[t["mes"] == 4][0])
        ax.annotate("hueco de captura\n(12 al 30 de abril)", (i4, t.loc[i4, "pr_auc_lightgbm"]),
                    xytext=(i4 + 0.35, t["pr_auc_lightgbm"].min() - 0.02), fontsize=8.5, color=TEXTO_SECUNDARIO,
                    arrowprops={"arrowstyle": "-", "color": TEXTO_SECUNDARIO, "linewidth": 0.8})
    ax.set_ylabel("PR-AUC del mes")
    ax.set_ylim(min(t[["pr_auc_lightgbm", "pr_auc_linea_base"]].min()) - 0.06, 0.9)
    ax.legend(loc="lower left")
    ax.set_title("LightGBM supera a la línea base todos los meses, también en la prueba")
    return fig


def fig_alcaldia(t: pd.DataFrame):
    t = t.sort_values("pr_auc_lightgbm")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 6), sharey=True, gridspec_kw={"wspace": 0.08})
    yy = np.arange(len(t))
    a1.hlines(yy, t["pr_auc_linea_base"], t["pr_auc_lightgbm"], color="#d0d0d0", linewidth=1.2)
    a1.scatter(t["pr_auc_linea_base"], yy, s=40, color=COLOR_MODELO["línea base"], label="línea base", zorder=3)
    a1.scatter(t["pr_auc_lightgbm"], yy, s=46, color=COLOR_MODELO["LightGBM"], label="LightGBM", zorder=3,
               edgecolor="white", linewidth=1.2)
    a1.scatter(t["tasa_positivos"], yy, s=40, marker="|", color=TEXTO_SECUNDARIO, label="tasa de positivos (azar)")
    a1.set_yticks(yy, t["alcaldia"], fontsize=8.5)
    a1.set_xlabel("PR-AUC en la prueba")
    a1.grid(axis="y", visible=False)
    a1.legend(loc="lower right", fontsize=8)
    a1.set_title("PR-AUC por alcaldía")
    b = a2.barh(yy, 100 * t["recall_alto_critico"], color=COLOR_NIVEL["alto"], height=0.62, edgecolor="white")
    a2.bar_label(b, labels=[f"{100 * v:.0f}%  (subregistro {f:.2f})" for v, f in
                            zip(t["recall_alto_critico"], t["factor_subregistro"])],
                 padding=3, fontsize=7.5, color=TEXTO_SECUNDARIO)
    a2.set_xlim(0, 100)
    a2.set_xlabel("% de las celdas-día con falla que quedaron en alto o crítico")
    a2.grid(axis="y", visible=False)
    a2.set_title("Recall en alto + crítico (factor de subregistro de t11)")
    rho_tasa = t["recall_alto_critico"].corr(t["tasa_positivos"], method="spearman")
    rho_sub = t["recall_alto_critico"].corr(t["factor_subregistro"], method="spearman")
    fig.suptitle("El modelo marca más fallas donde más se reporta: entre alcaldías, el recall sigue a la tasa de "
                 f"reporte (Spearman {rho_tasa:.2f})\ny al factor de subregistro (Spearman {rho_sub:.2f})",
                 x=0.06, ha="left", fontsize=12, fontweight="bold", y=1.02)
    return fig


def fig_falsos_negativos(fn: pd.DataFrame, extra: dict):
    orden = ["acierto (alto o crítico)", "falso negativo en medio", "falso negativo en bajo"]
    f = fn.set_index("grupo").loc[orden]
    medidas = [("pct_sin_falla_30d", "sin fallas en los 30 días previos"),
               ("pct_una_sola_falla", "una sola falla en las 72 h"),
               ("pct_con_encharcamiento_3d", "encharcamiento en la celda o vecinas (3 días)")]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), gridspec_kw={"width_ratios": [1.25, 1], "wspace": 0.45})
    ax = axes[0]
    alto = 0.26
    yy = np.arange(len(medidas))[::-1]
    colores = [COLOR_NIVEL["critico"], COLOR_NIVEL["medio"], COLOR_NIVEL["bajo"]]
    for j, (g, c) in enumerate(zip(orden, colores)):
        v = [f.loc[g, m] for m, _ in medidas]
        b = ax.barh(yy + (1 - j) * alto, v, height=alto * 0.9, color=c, label=g, edgecolor="white")
        ax.bar_label(b, labels=[f"{x:.0f}%" for x in v], padding=2, fontsize=7.5, color=TEXTO_SECUNDARIO)
    ax.set_yticks(yy, [e for _, e in medidas], fontsize=9)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("% de las celdas-día con falla de cada grupo")
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title("Los falsos negativos son celdas sin historia reciente\ny con una sola falla")
    ax2 = axes[1]
    if "por_tipologia_pct" in extra:
        p = extra["por_tipologia_pct"][orden]
        izquierda = np.zeros(len(orden))
        from clustering import COLORES
        for tip in [t for t in COLORES if t in p.index]:
            v = p.loc[tip].to_numpy()
            ax2.barh(range(len(orden))[::-1], v, left=izquierda, color=COLORES[tip], height=0.55,
                     edgecolor="white", linewidth=1.5, label=tip)
            izquierda += v
        ax2.set_yticks(range(len(orden))[::-1], orden, fontsize=9)
        ax2.set_xlim(0, 100)
        ax2.set_xlabel("% por tipo de zona (t14)")
        ax2.grid(axis="y", visible=False)
        ax2.legend(loc="upper center", bbox_to_anchor=(0.45, -0.18), ncol=2, fontsize=7.5)
        ax2.set_title("Y caen más en zonas esporádicas\no de fugas que en las inundables")
    return fig


def ejecutar(df: pd.DataFrame | None = None) -> dict:
    d = cargar(df)
    prueba = d[d["conjunto"] == "prueba"].reset_index(drop=True)
    met = metricas_prueba()
    boot = bootstrap_dias(prueba)
    mes = por_mes(d)
    fn, extra = falsos_negativos(prueba)
    alc = por_alcaldia(prueba)
    crit = criterios(met, boot, alc)
    return {"d": d, "prueba": prueba, "metricas": met, "bootstrap": boot, "mensual": mes, "fn": fn, "fn_extra": extra,
            "alcaldia": alc, "criterios": crit}


def main() -> None:
    aplicar_estilo()
    pd.set_option("display.width", 220, "display.max_colwidth", 140)
    r = ejecutar()
    print("1. Metricas en la prueba:")
    print(r["metricas"].round(4).to_string(index=False))
    b = r["bootstrap"]
    print(f"\nDiferencia de PR-AUC LightGBM - linea base: {b['dif_pr_auc']:+.4f} (IC95 por dias {b['ic95'][0]:+.4f} a "
          f"{b['ic95'][1]:+.4f}; {b['replicas']} replicas de {b['dias']} dias; a favor en {b['pct_replicas_a_favor']:.0f}%)")
    print("\n2. PR-AUC por mes:")
    print(r["mensual"].round(3).to_string(index=False))
    print("\n3. Falsos negativos (celdas-dia con falla real):")
    print(r["fn"].round(2).to_string(index=False))
    if "por_tipologia_pct" in r["fn_extra"]:
        print("\n   % por tipo de zona:")
        print(r["fn_extra"]["por_tipologia_pct"].to_string())
    print("\n   Alcaldias con mas falsos negativos en bajo:")
    print(r["fn_extra"]["top_alcaldias_bajo"].to_string())
    print("\n4. Por alcaldia:")
    print(r["alcaldia"].round(3).to_string(index=False))
    print("\n5. Criterios:")
    for _, c in r["criterios"].iterrows():
        marca = "se reporta" if c["cumple"] is None or pd.isna(c["cumple"]) else "CUMPLE" if c["cumple"] else "NO CUMPLE"
        print(f"  [{marca}] {c['criterio']}\n           {c['resultado']}")
    r["mensual"].to_csv(ARCH_MENSUAL, index=False, encoding="utf-8")
    r["alcaldia"].to_csv(ARCH_ALCALDIA, index=False, encoding="utf-8")
    r["fn"].to_csv(ARCH_FN, index=False, encoding="utf-8")
    with open(ARCH_RESUMEN, "w", encoding="utf-8") as f:
        json.dump({"metricas_prueba": r["metricas"].round(4).to_dict(orient="records"), "bootstrap_dias": b,
                   "criterios": r["criterios"].to_dict(orient="records")}, f, ensure_ascii=False, indent=2)
    for nombre, f in [("evaluacion_1_mensual", fig_mensual(r["mensual"])),
                      ("evaluacion_2_alcaldia", fig_alcaldia(r["alcaldia"])),
                      ("evaluacion_3_falsos_negativos", fig_falsos_negativos(r["fn"], r["fn_extra"]))]:
        guardar(f, nombre)
        plt.close(f)
    print(f"\nGuardado {ARCH_RESUMEN.name}, {ARCH_MENSUAL.name}, {ARCH_ALCALDIA.name}, {ARCH_FN.name} y "
          "evaluacion_1_mensual.png, evaluacion_2_alcaldia.png, evaluacion_3_falsos_negativos.png")


if __name__ == "__main__":
    main()
