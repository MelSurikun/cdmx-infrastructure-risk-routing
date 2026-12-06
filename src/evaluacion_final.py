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
    5. Criterios de exito del acta de la Practica 01 (tabla 8: CE1 datos, CE2 ubicacion, CE3 Knox, CE4 exposicion,
       CE5 ruteo, CE6 equidad, CE7 interpretabilidad) y del objetivo v2: cumple, no cumple, parcial o se reporta.
       CE2 usa el CSV crudo del *0311 2023 (data/raw/locatel0311-2023.csv) para el codigo postal declarado.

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


# ---------------------------------------------------------------- 5. criterios del acta (P01, tabla 8) y del objetivo v2

ARCH_RAW_0311 = cfg.DIR_RAW / "locatel0311-2023.csv"
CLAVE_CONTENIDO = ["fuente", "familia", "tipo_original", "fecha_hora", "lat", "lon", "canal"]
TOLERANCIA_CP_M = 250


def ce1_datos() -> dict:
    """CE1: ninguna fila repetida ni coordenada fuera de la ciudad en los conjuntos de analisis (hechos_evento)."""
    h = pd.read_parquet(cfg.ARCH_HECHOS)
    fuera = ~h["coord_en_cdmx"] & h["lat"].notna()
    return {"eventos": len(h), "ids_repetidos": int(h.duplicated(["fuente", "id_origen"]).sum()),
            "filas_mismo_contenido": int(h.duplicated(CLAVE_CONTENIDO).sum()),
            "coord_fuera_de_cdmx": int(fuera.sum()),
            "coord_fuera_usadas_como_punto": int((fuera & (h["nivel_ubicacion"] == 1)).sum()),
            "coord_fuera_ubicadas_por_cp": int((fuera & (h["nivel_ubicacion"] == 2)).sum())}


def ce2_ubicacion() -> dict:
    """CE2: % de solicitudes *0311 con unidad espacial (niveles 1 a 3) y, en el subconjunto de control (coordenada
    dentro de la CDMX y codigo postal declarado que existe en la capa), % cuya coordenada cae dentro de su CP o a
    <= 250 m de el."""
    import geopandas as gpd
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["fuente", "id_origen", "nivel_ubicacion", "lat_ubic", "lon_ubic"])
    h = h[h["fuente"] == "0311"]
    r = {"solicitudes": len(h), "pct_con_unidad_espacial": float(100 * (h["nivel_ubicacion"] <= 3).mean()),
         "pct_con_coordenada": float(100 * (h["nivel_ubicacion"] == 1).mean()),
         "por_nivel": h["nivel_ubicacion"].value_counts().sort_index().to_dict()}
    if not ARCH_RAW_0311.exists():
        return r
    raw = pd.read_csv(ARCH_RAW_0311, usecols=["id_folio", "codigo_postal_solicitud"], dtype=str)
    cps = gpd.read_parquet(cfg.DIR_CAPAS / "codigos_postales.parquet").to_crs(cfg.CRS_METROS).set_index("cp")
    c = h[h["nivel_ubicacion"] == 1].merge(raw, left_on="id_origen", right_on="id_folio", how="left")
    c = c[c["codigo_postal_solicitud"].isin(cps.index)]
    pts = gpd.GeoSeries(gpd.points_from_xy(c["lon_ubic"], c["lat_ubic"]), crs=cfg.CRS_GEO).to_crs(cfg.CRS_METROS)
    dist = pts.distance(gpd.GeoSeries(cps.geometry.loc[c["codigo_postal_solicitud"]].to_numpy(), crs=cfg.CRS_METROS),
                        align=False)
    r.update({"control": len(c), "pct_control_dentro_cp": float(100 * (dist == 0).mean()),
              "pct_control_a_250m": float(100 * (dist <= TOLERANCIA_CP_M).mean())})
    return r


def ce4_exposicion(prueba: pd.DataFrame, frac: float = 0.10) -> dict:
    """CE4: % de las fallas de la prueba que caen en el 10% de celdas-dia con mayor indice, y su PAI, contra la linea
    base de conteo historico (particion temporal: ajuste en ene a jul, prueba en ago a dic)."""
    n, area = prueba["n_fallas_72h"].to_numpy(), prueba["area_km2"].to_numpy()
    r = {"fraccion": frac}
    for col, nombre in [("p_mejor", "lightgbm"), ("p_linea_base", "linea_base")]:
        marca = M._marcar_top(prueba[col].to_numpy(), frac)
        r[f"pct_fallas_{nombre}"] = float(100 * n[marca].sum() / n.sum())
        r[f"pai_{nombre}"] = float(M.pai(n, prueba[col].to_numpy(), area, frac))
    return r


def ce6_equidad(prueba: pd.DataFrame, df: pd.DataFrame) -> dict:
    """CE6: correlacion (Spearman, por celda) entre el indice de exposicion (p media de la prueba) y el IDS, antes y
    despues de corregir por subregistro (momios / factor_subregistro de t11: una celda que reporta la mitad de lo
    esperado por su perfil social duplica sus momios). El acta lo pedia por AGEB; el indice del proyecto es por celda."""
    est = df.drop_duplicates("celda_h3").set_index("celda_h3")[["ids", "pob"]]
    p = prueba["p_mejor"].clip(1e-6, 1 - 1e-6)
    momios = p / (1 - p) / prueba["factor_subregistro"]
    prueba = prueba.assign(p_corregida=(momios / (1 + momios)).to_numpy())
    g = prueba.groupby("celda_h3").agg(indice=("p_mejor", "mean"), indice_corregido=("p_corregida", "mean"))
    g = g.join(est)
    g = g[(g["pob"] > 0) & g["ids"].notna()]
    antes = float(g["indice"].corr(g["ids"], method="spearman"))
    despues = float(g["indice_corregido"].corr(g["ids"], method="spearman"))
    return {"celdas": len(g), "spearman_antes": antes, "spearman_despues": despues,
            "baja_en_valor_absoluto": abs(despues) < abs(antes)}


def _fila(fuente: str, criterio: str, resultado: str, estado: str) -> dict:
    return {"fuente": fuente, "criterio": criterio, "resultado": resultado, "estado": estado}


def criterios(met: pd.DataFrame, boot: dict, alc: pd.DataFrame, c1: dict, c2: dict, c4: dict, c6: dict) -> pd.DataFrame:
    """estado: 'cumple', 'no cumple', 'parcial' o 'se reporta' (sin umbral fijado)."""
    with open(cfg.DIR_PROCESSED / "niveles_cortes.json", encoding="utf-8") as f:
        niv = json.load(f)["validez_prueba"]
    with open(cfg.DIR_PROCESSED / "knox_parametros.json", encoding="utf-8") as f:
        kp = json.load(f)
    knox = kp["veredicto_h1_500m_72h"]["recta_despues"]
    with open(cfg.DIR_PROCESSED / "evaluacion_ruteo.json", encoding="utf-8") as f:
        rut = json.load(f)
    ce5 = next(x for x in rut["ce5_por_lambda"] if x["medida"] == "fallas_100m" and x["lambda"] == 1.0)
    lg = met.set_index("modelo").loc["lightgbm"]
    lb = met.set_index("modelo").loc["linea_base_tasa_celda"]
    peores = alc.nsmallest(3, "pr_auc_lightgbm")
    si = lambda x: "cumple" if x else "no cumple"
    ce2_ok = c2["pct_con_unidad_espacial"] >= 90 and c2.get("pct_control_a_250m", 0) >= 90
    filas = [
        _fila("acta P01", "CE1 · Datos: conteos trazables; ninguna fila repetida ni coordenada fuera de la ciudad "
              "en los conjuntos de análisis",
              f"{c1['eventos']:,} eventos con conteo por paso (docs/evidencias/12_ejemplos_etl.txt); "
              f"{c1['ids_repetidos']} folios repetidos; {c1['coord_fuera_de_cdmx']} coordenadas fuera de la CDMX, "
              f"ninguna usada como punto ({c1['coord_fuera_ubicadas_por_cp']} se ubicaron por su CP y el resto "
              f"quedó sin celda); {c1['filas_mismo_contenido']} filas con el mismo contenido que otra pero folio "
              "distinto (se conservan)",
              si(c1["ids_repetidos"] == 0 and c1["coord_fuera_usadas_como_punto"] == 0)),
        _fila("acta P01", "CE2 · Ubicación: ≥ 90% de las solicitudes *0311 con unidad espacial y nivel; en el control, "
              "≥ 90% de las coordenadas dentro de su CP o a ≤ 250 m",
              f"{c2['pct_con_unidad_espacial']:.1f}% con unidad espacial (P01: 39.9% solo con coordenada); "
              + (f"control: {c2['pct_control_a_250m']:.1f}% a ≤ 250 m de su CP ({c2['pct_control_dentro_cp']:.1f}% "
                 f"dentro), {c2['control']:,} solicitudes" if "control" in c2 else "sin el CSV crudo para el control"),
              si(ce2_ok)),
        _fila("acta P01", "CE3 · Dependencias: IC95 con ≥ 999 permutaciones, corrección por comparaciones múltiples "
              "y mismo signo sin abril (Knox, t10)",
              f"O/E {knox['razon_oe']:.2f} (IC95 {knox['ic95'][0]:.2f} a {knox['ic95'][1]:.2f}) a ≤ 500 m y ≤ 72 h "
              f"después; {kp['n_permutaciones']} permutaciones, Benjamini-Hochberg (p ajustado "
              f"{knox['p_ajustado']:.3f}); el exceso se mantiene sin abril y en las dos mitades del año",
              si(knox["robusto"])),
        _fila("acta P01", "CE4 · Exposición: % de las fallas de la prueba en el 10% con mayor índice y PAI, mejor que la "
              "línea base de conteo histórico, con partición temporal",
              f"10% de celdas-día con mayor índice: {c4['pct_fallas_lightgbm']:.1f}% de las fallas con LightGBM "
              f"contra {c4['pct_fallas_linea_base']:.1f}% con la línea base; PAI {c4['pai_lightgbm']:.2f} contra "
              f"{c4['pai_linea_base']:.2f}; PR-AUC {lg.pr_auc:.3f} contra {lb.pr_auc:.3f} (IC95 de la diferencia "
              f"{boot['ic95'][0]:+.3f} a {boot['ic95'][1]:+.3f}); ajuste ene a jul, prueba ago a dic",
              si(c4["pct_fallas_lightgbm"] > c4["pct_fallas_linea_base"] and boot["ic95"][0] > 0)),
        _fila("acta P01", "CE5 · Ruteo: exposición mediana menor que alternativas con el mismo desvío, con desvío "
              "mediano ≤ 15% (t22, λ = 1)",
              f"{ce5['dif_promedio_placebo']:+.2f} fallas por ruta contra el placebo (IC95 "
              f"{ce5['ic95_dif_placebo'][0]:+.2f} a {ce5['ic95_dif_placebo'][1]:+.2f}); desvío mediano "
              f"{ce5['desvio_mediano_pct']:.1f}%",
              si(ce5["cumple"])),
        _fila("acta P01", "CE6 · Equidad: la correlación entre el índice de exposición y el IDS baja en valor absoluto "
              "después de corregir el subregistro",
              f"Spearman por celda ({c6['celdas']:,} celdas con población): {c6['spearman_antes']:+.2f} antes y "
              f"{c6['spearman_despues']:+.2f} después de dividir los momios entre el factor de subregistro (t11). "
              "La baja es en parte mecánica: el factor se calcula con el IDS",
              si(c6["baja_en_valor_absoluto"])),
        _fila("acta P01", "CE7 · Interpretabilidad: supuestos declarados y explicación con tablas o coeficientes; "
              "validación del patrocinador",
              "SHAP (t20), coeficientes de la binomial negativa (t11), perfiles del clustering (t14) y supuestos en el "
              "diccionario de variables y en este notebook; falta la validación del profesor",
              "parcial"),
        _fila("objetivo v2", "Éxito: el mejor modelo supera a la línea base en PR-AUC en la prueba",
              f"LightGBM {lg.pr_auc:.3f} contra {lb.pr_auc:.3f}; diferencia {boot['dif_pr_auc']:+.3f} "
              f"(IC95 por días {boot['ic95'][0]:+.3f} a {boot['ic95'][1]:+.3f})", si(boot["ic95"][0] > 0)),
        _fila("objetivo v2", "Niveles válidos: la tasa real sube de bajo a crítico, en las dos temporadas",
              "tasa real " + ", ".join(f"{100 * v:.0f}%" for v in niv["total"]["tasa_real_por_nivel"])
              + "; monótona en lluvias y en seca", si(niv["lluvias"]["monotona"] and niv["seca"]["monotona"])),
        _fila("objetivo v2", "Recall y PAI en alto + crítico (sin umbral fijado)",
              f"{100 * niv['total']['recall_alto_critico']:.1f}% de las celdas-día con falla, marcando "
              f"{niv['total']['pct_celdas_dia_alto_critico']:.1f}% de las celdas-día; PAI {lg.pai_alto_critico:.2f} "
              f"(línea base {lb.pai_alto_critico:.2f})", "se reporta"),
        _fila("objetivo v2", "Calibración (Brier y curva, t18; sin umbral fijado)",
              f"Brier {lg.brier:.3f} (línea base {lb.brier:.3f}); sobreestima de octubre a diciembre", "se reporta"),
        _fila("objetivo v2", "Desempeño por alcaldía (revisar el sesgo de reporte)",
              f"PR-AUC de {alc.pr_auc_lightgbm.min():.2f} a {alc.pr_auc_lightgbm.max():.2f}; LightGBM supera a la "
              f"línea base en {int((alc.pr_auc_lightgbm > alc.pr_auc_linea_base).sum())} de {len(alc)} alcaldías; "
              "las más bajas: " + ", ".join(f"{a} ({v:.2f}, recall {100 * r:.0f}%)" for a, v, r in
                                            zip(peores.alcaldia, peores.pr_auc_lightgbm, peores.recall_alto_critico)),
              "se reporta"),
    ]
    return pd.DataFrame(filas)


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
    df = MO.cargar_tabla() if df is None else df
    d = cargar(df)
    prueba = d[d["conjunto"] == "prueba"].reset_index(drop=True)
    met = metricas_prueba()
    boot = bootstrap_dias(prueba)
    mes = por_mes(d)
    fn, extra = falsos_negativos(prueba)
    alc = por_alcaldia(prueba)
    c1, c2, c4, c6 = ce1_datos(), ce2_ubicacion(), ce4_exposicion(prueba), ce6_equidad(prueba, df)
    crit = criterios(met, boot, alc, c1, c2, c4, c6)
    return {"d": d, "prueba": prueba, "metricas": met, "bootstrap": boot, "mensual": mes, "fn": fn, "fn_extra": extra,
            "alcaldia": alc, "ce": {"ce1": c1, "ce2": c2, "ce4": c4, "ce6": c6}, "criterios": crit}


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
        print(f"  [{c['estado'].upper()}] ({c['fuente']}) {c['criterio']}\n           {c['resultado']}")
    r["mensual"].to_csv(ARCH_MENSUAL, index=False, encoding="utf-8")
    r["alcaldia"].to_csv(ARCH_ALCALDIA, index=False, encoding="utf-8")
    r["fn"].to_csv(ARCH_FN, index=False, encoding="utf-8")
    with open(ARCH_RESUMEN, "w", encoding="utf-8") as f:
        json.dump({"metricas_prueba": r["metricas"].round(4).to_dict(orient="records"), "bootstrap_dias": b,
                   "criterios_acta": r["ce"], "criterios": r["criterios"].to_dict(orient="records")},
                  f, ensure_ascii=False, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    for nombre, f in [("evaluacion_1_mensual", fig_mensual(r["mensual"])),
                      ("evaluacion_2_alcaldia", fig_alcaldia(r["alcaldia"])),
                      ("evaluacion_3_falsos_negativos", fig_falsos_negativos(r["fn"], r["fn_extra"]))]:
        guardar(f, nombre)
        plt.close(f)
    print(f"\nGuardado {ARCH_RESUMEN.name}, {ARCH_MENSUAL.name}, {ARCH_ALCALDIA.name}, {ARCH_FN.name} y "
          "evaluacion_1_mensual.png, evaluacion_2_alcaldia.png, evaluacion_3_falsos_negativos.png")


if __name__ == "__main__":
    main()
