"""S4 tareas 17, 34 y 35 · Arbol de decision (entropia), Random Forest y LightGBM sobre la tabla celda x dia.

Misma tabla, particion, metricas y niveles que la linea base (notebooks/05_baseline.ipynb): entrenamiento de enero
a julio, prueba de agosto a diciembre de 2023, PR-AUC y niveles con src/metricas.py. El analisis completo esta en
notebooks/06_modelos.ipynb; este modulo tiene las funciones y un main() que deja todas las salidas sin el notebook.

Decisiones para que el entrenamiento no use informacion que no tendria en la prueba:
    hueco de abril   no entran al ajuste las filas cuya ventana [t, t+3] toca el hueco de captura del 12 al 30 de
                     abril: ahi y = 0 es falta de registro, no ausencia de falla (en_hueco_abril de modelado.py)
    embargo          no entran al ajuste las filas del 29 al 31 de julio: su ventana objetivo (t+1 a t+3) cae en
                     agosto, que es la prueba. La validacion temporal usa el mismo hueco (gap = 3 dias)
    mes              no se usa como variable: agosto a diciembre nunca aparecen en el entrenamiento, asi que un
                     OneHotEncoder les daria solo ceros y un arbol los mandaria a la rama de julio. La estacionalidad
                     entra con temporada_lluvias y con los encharcamientos de la ciudad (aproximacion de lluvia)

Variables nuevas (solo usan informacion hasta el dia t; validar_fuga_extra() lo comprueba igual que
src/validar_fuga.py, recalculando con los eventos cortados en t):
    tasa_hist_celda     proporcion de dias s <= t-3 con y = 1 en la celda (la ventana de y_s termina en s+3 <= t),
                        suavizada hacia la tasa de toda la ciudad con un peso de 30 dias: (k + 30 p0) / (n + 30)
    tasa_hist_vecinas   lo mismo con las 6 celdas vecinas juntas
    dias_con_falla_30d  dias de los ultimos 30 (t-29 a t) con al menos una falla objetivo en la celda

Transformacion (t35): una sola ColumnTransformer para los tres modelos (ver preparador()):
    dia_semana, temporada_lluvias      OneHotEncoder            (Spark: StringIndexer + OneHotEncoder)
    conteos                            mediana, log(1 + x), z   (Spark: Imputer + SQLTransformer + StandardScaler)
    resto (contexto, tasas, factor)    mediana, z               (Spark: Imputer + StandardScaler)
    todo junto                         una matriz               (Spark: VectorAssembler)

Salidas (data/processed/):
    probabilidades_modelos.parquet  celda_h3, fecha, conjunto ('validacion' feb a jul, de modelos entrenados con
                                    los meses anteriores; 'prueba' ago a dic, entrenados con ene a jul), y, n_fallas_72h,
                                    temporada_lluvias, p_<modelo> y p_mejor (el modelo con mejor PR-AUC en validacion)
    modelos/<modelo>.joblib         pipeline ajustado con ene a jul (para SHAP de t20 y para la app)
    modelos/mejor_modelo.json       nombre, hiperparametros, variables y metricas del mejor modelo
    cv_modelos.csv                  PR-AUC de cada combinacion de hiperparametros en la validacion temporal
    metricas_umbral.csv             t34: matriz de confusion, accuracy, precision, recall y F1 en alto + critico
    metricas_modelos.csv            se agregan las filas de estos modelos con M.guardar_metricas (no se tocan las
                                    de la linea base ni de la regresion logistica)

Uso:
    python src/modelos.py                  # todo: validacion, ajuste, prueba y salidas (unos 27 minutos)
    python src/modelos.py --validar-fuga   # solo la prueba de fuga de las tres variables nuevas
    python src/modelos.py --revisar-orilla # rejilla de LightGBM por debajo de su orilla, solo con la validacion
                                           # temporal (unos 8 minutos; escribe cv_orilla_lightgbm.csv)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import ParameterGrid, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import metricas as M  # noqa: E402
from variables import eventos_modelables, matriz_conteos, matriz_vecinas, suma_futura, suma_ventana  # noqa: E402

# Salidas de este modulo (propuesta: pasarlas a config.py como ARCH_*)
ARCH_PROBABILIDADES = cfg.DIR_PROCESSED / "probabilidades_modelos.parquet"
DIR_MODELOS = cfg.DIR_PROCESSED / "modelos"
ARCH_MEJOR = DIR_MODELOS / "mejor_modelo.json"
ARCH_CV = cfg.DIR_PROCESSED / "cv_modelos.csv"
ARCH_METRICAS_UMBRAL = cfg.DIR_PROCESSED / "metricas_umbral.csv"

SEMILLA = 2023
PESO_PREVIO = 30          # dias de peso de la tasa de la ciudad en tasa_hist_celda
EMBARGO_DIAS = cfg.HORIZONTE_DIAS
N_PLIEGUES = 4

CONTROL = {"celda_h3", "fecha", "y", "n_fallas_72h", "particion", "en_hueco_abril", "historia_completa",
           "area_km2", "alcaldia"}
EXTRA = ["tasa_hist_celda", "tasa_hist_vecinas", "dias_con_falla_30d"]
CATEGORICAS = ["dia_semana", "temporada_lluvias"]
EXCLUIDAS = ["mes"]       # ver docstring


# ---------------------------------------------------------------- variables nuevas

def variables_extra(hechos: pd.DataFrame, celdas: pd.DataFrame, fechas: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Matrices celda x dia de las tres variables nuevas (solo eventos con fecha <= t)."""
    hechos = eventos_modelables(hechos)
    lista = celdas["celda_h3"].tolist()
    obj = matriz_conteos(hechos, lista, fechas, cfg.FAMILIAS_OBJETIVO)
    nd = obj.shape[1]
    h = cfg.HORIZONTE_DIAS

    # y_s = 1 si hubo falla en s+1 a s+h; se conoce el dia t solo si s + h <= t
    futuro = suma_futura(obj, h)
    y = np.where(np.isnan(futuro), 0.0, (futuro > 0).astype(np.float64))
    acum = np.cumsum(y, axis=1)                       # acum[:, s] = suma de y_0 .. y_s
    k = np.zeros_like(acum)
    k[:, h:] = acum[:, : nd - h]                      # suma de y_s con s <= t - h
    n = np.maximum(0, np.arange(nd) - h + 1).astype(np.float64)   # cuantos s <= t - h hay
    with np.errstate(invalid="ignore", divide="ignore"):
        p0 = k.sum(axis=0) / (n * k.shape[0])          # tasa de la ciudad con los mismos dias
    tasa = (k + PESO_PREVIO * p0) / (n + PESO_PREVIO)
    tasa[:, n == 0] = np.nan

    A = matriz_vecinas(lista)
    k_vec = np.asarray(A @ k)
    n_vec = np.asarray(A.sum(axis=1)).reshape(-1, 1) * n.reshape(1, -1)
    with np.errstate(invalid="ignore", divide="ignore"):
        tasa_vec = (k_vec + PESO_PREVIO * p0) / (n_vec + PESO_PREVIO)
    tasa_vec[:, n == 0] = np.nan

    con_falla = (obj > 0).astype(np.float32)
    return {
        "tasa_hist_celda": tasa.astype(np.float32),
        "tasa_hist_vecinas": tasa_vec.astype(np.float32),
        "dias_con_falla_30d": suma_ventana(con_falla, 30),
        "n_fallas_72h": suma_futura(obj, h),          # solo para comprobar que la prueba detecta el futuro
    }


def _leer_hechos() -> pd.DataFrame:
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia", "fecha", "celda_h3", "nivel_ubicacion"])
    h["fecha"] = pd.to_datetime(h["fecha"])
    return h


def validar_fuga_extra(n_fechas: int = 8, semilla: int = SEMILLA) -> bool:
    """Misma prueba que src/validar_fuga.py, para las variables nuevas: con los eventos cortados en t,
    el renglon del dia t no debe cambiar (y la variable objetivo si)."""
    hechos = _leer_hechos()
    celdas = pd.read_parquet(cfg.ARCH_CELDAS, columns=["celda_h3"])
    fechas = pd.date_range(cfg.FECHA_INICIO, cfg.FECHA_FIN, freq="D")
    completo = variables_extra(hechos, celdas, fechas)
    rng = np.random.default_rng(semilla)
    cortes = sorted(rng.choice(np.arange(10, len(fechas) - cfg.HORIZONTE_DIAS), size=n_fechas, replace=False))
    errores, detecta = [], False
    for j in cortes:
        t = fechas[j]
        truncado = variables_extra(hechos[hechos["fecha"] <= t], celdas, fechas)
        for nombre, m in completo.items():
            iguales = np.allclose(m[:, j], truncado[nombre][:, j], equal_nan=True)
            if nombre == "n_fallas_72h":
                detecta |= not iguales
            elif not iguales:
                errores.append(f"{t.date()} {nombre}")
        print(f"corte {t.date()}: {'ok' if not errores else 'FALLA'}")
    if not detecta:
        print("AVISO: la variable objetivo no cambio al truncar; la prueba no esta detectando el futuro")
        return False
    if errores:
        print("FALLA: usan informacion posterior a t:\n  " + "\n  ".join(errores))
        return False
    print(f"OK: {len(EXTRA)} variables nuevas en {len(cortes)} fechas de corte; ninguna usa fechas posteriores a t")
    return True


# ---------------------------------------------------------------- datos

def cargar_tabla() -> pd.DataFrame:
    """modelado.parquet + variables nuevas + area y alcaldia de la celda."""
    df = pd.read_parquet(cfg.ARCH_MODELADO)
    celdas = pd.read_parquet(cfg.ARCH_CELDAS).drop(columns="geometry", errors="ignore")
    fechas = pd.date_range(cfg.FECHA_INICIO, cfg.FECHA_FIN, freq="D")
    extra = variables_extra(_leer_hechos(), celdas[["celda_h3"]], fechas)
    nc, nd = len(celdas), len(fechas)
    largo = pd.DataFrame({"celda_h3": np.repeat(celdas["celda_h3"].to_numpy(), nd),
                          "fecha": np.tile(fechas.to_numpy(), nc)})
    largo["fecha"] = largo["fecha"].astype(df["fecha"].dtype)
    for nombre in EXTRA:
        largo[nombre] = extra[nombre].reshape(-1)
    df = df.merge(largo, on=["celda_h3", "fecha"], how="left", validate="one_to_one")
    df = df.merge(celdas[["celda_h3", "area_km2", "alcaldia"]], on="celda_h3", how="left", validate="many_to_one")
    return df


def variables_modelo(df: pd.DataFrame, con_mes: bool = False, con_extra: bool = True) -> list[str]:
    fuera = set(CONTROL)
    if not con_mes:
        fuera |= set(EXCLUIDAS)
    if not con_extra:
        fuera |= set(EXTRA)
    return [c for c in df.columns if c not in fuera]


def es_conteo(c: str) -> bool:
    """Mismo criterio que el notebook 05 (log(1 + x) en conteos y magnitudes)."""
    return (c.startswith(("ench_", "hist_", "fallas_")) or c == "dias_con_falla_30d"
            or c in ("dias_desde_ultima_falla", "pob", "km_via", "densidad_pob", "densidad_vial"))


def filas_ajuste(d: pd.DataFrame, hasta: pd.Timestamp | str | None = None) -> pd.Series:
    """Filas que si entran al ajuste: sin hueco de abril y con embargo de 3 dias antes de 'hasta'."""
    ok = d["en_hueco_abril"] == 0
    if hasta is not None:
        ok &= d["fecha"] <= pd.Timestamp(hasta) - pd.Timedelta(days=EMBARGO_DIAS)
    return ok


# ---------------------------------------------------------------- transformacion y modelos (t35)

def preparador(variables: list[str]) -> ColumnTransformer:
    cat = [c for c in variables if c in CATEGORICAS]
    cont = [c for c in variables if c not in cat and es_conteo(c)]
    resto = [c for c in variables if c not in cat and c not in cont]
    return ColumnTransformer([
        ("categoricas", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat),
        ("conteos", Pipeline([("imp", SimpleImputer(strategy="median")),
                              ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
                              ("esc", StandardScaler())]), cont),
        ("resto", Pipeline([("imp", SimpleImputer(strategy="median")), ("esc", StandardScaler())]), resto),
    ], verbose_feature_names_out=False)


@dataclass
class Especificacion:
    nombre: str
    construir: object                     # funcion params -> clasificador
    rejilla: dict = field(default_factory=dict)
    nota: str = ""


def _arbol(p):
    return DecisionTreeClassifier(criterion="entropy", random_state=SEMILLA, **p)


def _bosque(p):
    return RandomForestClassifier(n_estimators=200, max_features="sqrt", max_samples=0.5, n_jobs=-1,
                                  random_state=SEMILLA, **p)


def _lgbm(p):
    return LGBMClassifier(learning_rate=0.03, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                          reg_lambda=1.0, random_state=SEMILLA, n_jobs=-1, verbose=-1,
                          deterministic=True, force_col_wise=True, **p)


MODELOS = {
    "arbol_entropia": Especificacion(
        "arbol_entropia", _arbol, {"max_depth": [6, 8, 10, 12], "min_samples_leaf": [100, 500]},
        "criterio entropia (ganancia de informacion, como ID3)"),
    "random_forest": Especificacion(
        "random_forest", _bosque, {"min_samples_leaf": [20, 100], "max_depth": [None, 16]},
        "200 arboles, max_features sqrt, max_samples 0.5"),
    "lightgbm": Especificacion(
        "lightgbm", _lgbm, {"num_leaves": [15, 31, 63], "min_child_samples": [50, 200],
                            "n_estimators": [300, 600]},
        "learning_rate 0.03, subsample 0.8, colsample 0.8"),
}


def pipeline(nombre: str, params: dict, variables: list[str]) -> Pipeline:
    return Pipeline([("prep", preparador(variables)), ("clf", MODELOS[nombre].construir(params))])


# ---------------------------------------------------------------- validacion temporal

def validacion_temporal(train: pd.DataFrame, nombre: str, variables: list[str],
                        n_pliegues: int = N_PLIEGUES, verbose: bool = True) -> pd.DataFrame:
    """PR-AUC por pliegue (TimeSeriesSplit por dias, hueco de 3 dias) para cada combinacion de la rejilla.
    Las filas del hueco de abril y las del 29 al 31 de julio (su objetivo cae en agosto, que es la prueba) no se
    usan ni para ajustar ni para calificar."""
    dias = np.sort(train["fecha"].unique())
    tss = TimeSeriesSplit(n_splits=n_pliegues, gap=EMBARGO_DIAS)
    limpio = filas_ajuste(train, cfg.FIN_ENTRENAMIENTO)
    filas = []
    for params in ParameterGrid(MODELOS[nombre].rejilla):
        t0, puntajes = time.perf_counter(), []
        for i_tr, i_va in tss.split(dias):
            tr = train["fecha"].isin(dias[i_tr]) & limpio
            va = train["fecha"].isin(dias[i_va]) & limpio
            m = pipeline(nombre, params, variables).fit(train.loc[tr, variables], train.loc[tr, "y"])
            puntajes.append(average_precision_score(train.loc[va, "y"], m.predict_proba(train.loc[va, variables])[:, 1]))
        filas.append({"modelo": nombre, "params": json.dumps(params, sort_keys=True), "pr_auc_medio": np.mean(puntajes),
                      "pr_auc_min": np.min(puntajes), "pr_auc_por_pliegue": np.round(puntajes, 4).tolist(),
                      "segundos": round(time.perf_counter() - t0, 1)})
        if verbose:
            print(f"  {nombre} {params}: PR-AUC medio {np.mean(puntajes):.4f} ({filas[-1]['segundos']} s)", flush=True)
    return pd.DataFrame(filas).sort_values("pr_auc_medio", ascending=False).reset_index(drop=True)


def mejores_parametros(cv: pd.DataFrame, nombre: str) -> dict:
    return json.loads(cv[cv["modelo"] == nombre].sort_values("pr_auc_medio", ascending=False)["params"].iloc[0])


def ajustar(nombre: str, params: dict, d: pd.DataFrame, variables: list[str], hasta=None) -> Pipeline:
    ok = filas_ajuste(d, hasta)
    return pipeline(nombre, params, variables).fit(d.loc[ok, variables], d.loc[ok, "y"])


def validacion_mensual(df: pd.DataFrame, nombre: str, params: dict, variables: list[str],
                       meses=range(2, 8)) -> pd.Series:
    """Prediccion de cada mes de febrero a julio con un modelo entrenado solo con los meses anteriores
    (embargo de 3 dias). Julio es la validacion con la que se fijan los cortes de los niveles, como en el 05."""
    p = pd.Series(np.nan, index=df.index)
    for mes in meses:
        ini = pd.Timestamp(cfg.ANIO, mes, 1)
        fin = ini + pd.offsets.MonthEnd(0)
        previo = df["fecha"] < ini
        m = ajustar(nombre, params, df[previo], variables, hasta=ini - pd.Timedelta(days=1))
        este = (df["fecha"] >= ini) & (df["fecha"] <= fin)
        p[este] = m.predict_proba(df.loc[este, variables])[:, 1]
    return p


# ---------------------------------------------------------------- referencias del notebook 05 (sin cambios de metodo)

def linea_base(entrena: pd.DataFrame, aplica: pd.DataFrame) -> np.ndarray:
    """Tasa de y por celda en el entrenamiento (definicion del notebook 05)."""
    tasa = entrena.groupby("celda_h3")["y"].mean()
    return aplica["celda_h3"].map(tasa).fillna(entrena["y"].mean()).to_numpy()


def logistica_05(train: pd.DataFrame, test: pd.DataFrame, variables: list[str]) -> tuple[np.ndarray, np.ndarray, float]:
    """Regresion logistica del notebook 05 (mismas variables, transformacion, C y validacion), recalculada con
    la tabla actual. Devuelve las probabilidades de julio (validacion), las de la prueba y el C elegido."""
    conteos = [c for c in variables if c.startswith(("ench_", "hist_", "fallas_")) or c in
               ("dias_desde_ultima_falla", "pob", "km_via", "densidad_pob", "densidad_vial")]

    def modelo(C):
        prep = ColumnTransformer([
            ("conteos", Pipeline([("imp", SimpleImputer(strategy="median")), ("log", FunctionTransformer(np.log1p)),
                                  ("esc", StandardScaler())]), conteos),
            ("resto", Pipeline([("imp", SimpleImputer(strategy="median")), ("esc", StandardScaler())]),
             [v for v in variables if v not in conteos]),
        ])
        return Pipeline([("prep", prep), ("clf", LogisticRegression(C=C, class_weight="balanced", max_iter=3000))])

    train = train.sort_values("fecha").reset_index(drop=True)
    dias = np.sort(train["fecha"].unique())
    resultados = []
    for C in [0.01, 0.1, 1.0]:
        punt = []
        for i_tr, i_va in TimeSeriesSplit(n_splits=4).split(dias):
            tr, va = train["fecha"].isin(dias[i_tr]), train["fecha"].isin(dias[i_va])
            m = modelo(C).fit(train.loc[tr, variables], train.loc[tr, "y"])
            punt.append(average_precision_score(train.loc[va, "y"], m.predict_proba(train.loc[va, variables])[:, 1]))
        resultados.append((np.mean(punt), C))
    C = max(resultados)[1]
    valid = train["fecha"] >= "2023-07-01"
    p_val = modelo(C).fit(train.loc[~valid, variables], train.loc[~valid, "y"]).predict_proba(train.loc[valid, variables])[:, 1]
    p_test = modelo(C).fit(train[variables], train["y"]).predict_proba(test[variables])[:, 1]
    return p_val, p_test, C


# ---------------------------------------------------------------- t34: metricas en el umbral de alto + critico

def metricas_umbral(modelo: str, y, p, corte: float | None = None, criterio: str = "top_15") -> dict:
    """Matriz de confusion y metricas cuando se marca como positivo lo que cae en alto + critico.
    criterio 'top_15': el 15% de celdas-dia con mayor probabilidad (igual que recall_alto_critico de metricas.py).
    criterio 'cortes_julio': probabilidad >= corte de alto fijado en la validacion de julio (operacion real)."""
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    pred = M._marcar_top(p, M.FRACCION_ALTO_CRITICO) if criterio == "top_15" else p >= corte
    tp = int((pred & (y == 1)).sum()); fp = int((pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum()); tn = int((~pred & (y == 0)).sum())
    precision = tp / max(tp + fp, 1); recall = tp / max(tp + fn, 1)
    return {"modelo": modelo, "criterio": criterio, "pct_marcado": 100 * pred.mean(), "tp": tp, "fp": fp, "fn": fn,
            "tn": tn, "accuracy": (tp + tn) / len(y), "precision": precision, "recall": recall,
            "f1": 2 * precision * recall / max(precision + recall, 1e-12), "especificidad": tn / max(tn + fp, 1),
            "pr_auc": float(average_precision_score(y, p))}


def nombres_transformados(m: Pipeline) -> list[str]:
    return list(m.named_steps["prep"].get_feature_names_out())


# ---------------------------------------------------------------- todo junto

COLUMNAS_SALIDA = ["celda_h3", "fecha", "y", "n_fallas_72h", "temporada_lluvias"]


def entrenar_y_evaluar(train: pd.DataFrame, test: pd.DataFrame, variables: list[str], cv: pd.DataFrame,
                       df: pd.DataFrame | None = None, verbose: bool = True) -> dict:
    """Ajusta los tres modelos con enero a julio (hiperparametros elegidos en la validacion temporal), predice la
    prueba y la validacion mensual, y calcula metricas: M.evaluar, t34 y sensibilidades del mejor modelo.
    La linea base y la logistica del notebook 05 se recalculan como referencia (no se guardan en metricas_modelos)."""
    params = {n: mejores_parametros(cv, n) for n in MODELOS}
    cv_mejor = {n: float(cv.loc[cv["modelo"] == n, "pr_auc_medio"].max()) for n in MODELOS}
    mejor = max(cv_mejor, key=cv_mejor.get)
    prob, val = test[COLUMNAS_SALIDA].copy(), train[COLUMNAS_SALIDA].copy()
    julio = (val["fecha"] >= "2023-07-01").to_numpy()

    # Referencias del notebook 05
    variables_05 = [c for c in train.columns if c not in CONTROL and c not in EXTRA]
    val.loc[julio, "p_linea_base"] = linea_base(train[~julio], train[julio])
    prob["p_linea_base"] = linea_base(train, test)
    p_val_log, prob["p_regresion_logistica"], C = logistica_05(train, test, variables_05)
    val.loc[julio, "p_regresion_logistica"] = p_val_log
    referencias = {"linea_base": "linea_base_tasa_celda", "regresion_logistica": f"regresion_logistica (C={C})"}

    filas, comparacion, umbral, ajustados = [], [], [], {}
    for n in list(referencias) + list(MODELOS):
        if n in MODELOS:
            t0 = time.perf_counter()
            m = ajustar(n, params[n], train, variables, hasta=cfg.FIN_ENTRENAMIENTO)
            ajustados[n] = m
            prob[f"p_{n}"] = m.predict_proba(test[variables])[:, 1]
            val[f"p_{n}"] = validacion_mensual(train, n, params[n], variables).to_numpy()
            fila = M.evaluar(n, test["y"], prob[f"p_{n}"], test["n_fallas_72h"], test["area_km2"],
                             notas=f"{MODELOS[n].nota}; {json.dumps(params[n], sort_keys=True)}; sin hueco de abril, "
                                   f"embargo de 3 dias, sin mes, con tasa_hist (src/modelos.py)")
            filas.append(fila)
            if verbose:
                print(f"  {n}: PR-AUC prueba {fila['pr_auc']:.4f} ({time.perf_counter() - t0:.0f} s)", flush=True)
        else:
            fila = M.evaluar(referencias[n], test["y"], prob[f"p_{n}"], test["n_fallas_72h"], test["area_km2"],
                             notas="referencia del notebook 05 recalculada con la tabla actual")
        comparacion.append(fila)
        corte_alto = M.cortes_niveles(val.loc[julio, f"p_{n}"])[1]
        umbral += [metricas_umbral(n, test["y"], prob[f"p_{n}"]),
                   metricas_umbral(n, test["y"], prob[f"p_{n}"], corte_alto, "cortes_julio")]

    # Sensibilidades del mejor modelo, con los mismos hiperparametros
    fuente = df if df is not None else pd.concat([train, test])
    sensibilidades = [("sin_tasa_hist", variables_modelo(fuente, con_extra=False), True, "sin las 3 variables nuevas"),
                      ("con_mes", variables_modelo(fuente, con_mes=True), True, "con mes como variable"),
                      ("con_abril", variables, False, "entrenado con las filas del hueco de abril")]
    for etiqueta, vs, sin_abril, nota in sensibilidades:
        corte = pd.Timestamp(cfg.FIN_ENTRENAMIENTO) - pd.Timedelta(days=EMBARGO_DIAS)
        ok = (train["fecha"] <= corte) & ((train["en_hueco_abril"] == 0) | (not sin_abril))
        m = pipeline(mejor, params[mejor], vs).fit(train.loc[ok, vs], train.loc[ok, "y"])
        filas.append(M.evaluar(f"{mejor}_{etiqueta}", test["y"], m.predict_proba(test[vs])[:, 1],
                               test["n_fallas_72h"], test["area_km2"], notas=f"sensibilidad de {mejor}: {nota}"))
        if verbose:
            print(f"  sensibilidad {mejor}_{etiqueta}: PR-AUC prueba {filas[-1]['pr_auc']:.4f}", flush=True)

    prob["p_mejor"], val["p_mejor"] = prob[f"p_{mejor}"], val[f"p_{mejor}"]
    return {"params": params, "cv_mejor": cv_mejor, "mejor": mejor, "prob": prob, "val": val, "filas": filas,
            "comparacion": pd.DataFrame(comparacion), "umbral": pd.DataFrame(umbral), "ajustados": ajustados,
            "variables": variables, "C_logistica": C}


def guardar_salidas(s: dict) -> None:
    DIR_MODELOS.mkdir(parents=True, exist_ok=True)
    for n, m in s["ajustados"].items():
        joblib.dump(m, DIR_MODELOS / f"{n}.joblib", compress=3)
    val = s["val"][s["val"]["fecha"] >= "2023-02-01"].assign(conjunto="validacion")
    salida = pd.concat([val, s["prob"].assign(conjunto="prueba")], ignore_index=True)
    salida.to_parquet(ARCH_PROBABILIDADES, index=False)
    s["umbral"].to_csv(ARCH_METRICAS_UMBRAL, index=False)
    M.guardar_metricas(s["filas"])
    resumen = {
        "mejor_modelo": s["mejor"], "criterio": "mayor PR-AUC medio en la validacion temporal (4 pliegues por dias)",
        "pr_auc_validacion_temporal": {k: round(v, 4) for k, v in s["cv_mejor"].items()},
        "hiperparametros": s["params"], "variables": s["variables"],
        "metricas_prueba": {f["modelo"]: {k: round(float(f[k]), 4) for k in
                                          ("pr_auc", "roc_auc", "brier", "recall_alto_critico", "pai_alto_critico")}
                            for f in s["filas"]},
        "archivos": {"probabilidades": str(ARCH_PROBABILIDADES.relative_to(cfg.RAIZ)),
                     "modelo": str((DIR_MODELOS / f"{s['mejor']}.joblib").relative_to(cfg.RAIZ))},
    }
    ARCH_MEJOR.write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")


# El mejor LightGBM queda en la orilla de su rejilla (las hojas y los arboles mas chicos). Esta rejilla revisa, solo
# con la validacion temporal y sin tocar la prueba, si menos hojas, menos arboles o hojas mas grandes mejoran
REJILLA_ORILLA = {"num_leaves": [7, 15], "min_child_samples": [200, 500], "n_estimators": [150, 300]}
ARCH_CV_ORILLA = cfg.DIR_PROCESSED / "cv_orilla_lightgbm.csv"


def revisar_orilla() -> pd.DataFrame:
    df = cargar_tabla()
    train = df[df["particion"] == "entrenamiento"].sort_values(["fecha", "celda_h3"]).reset_index(drop=True)
    original = MODELOS["lightgbm"].rejilla
    MODELOS["lightgbm"].rejilla = REJILLA_ORILLA
    try:
        cv = validacion_temporal(train, "lightgbm", variables_modelo(df))
    finally:
        MODELOS["lightgbm"].rejilla = original
    cv.to_csv(ARCH_CV_ORILLA, index=False)
    print(f"Guardado {ARCH_CV_ORILLA.relative_to(cfg.RAIZ)}")
    return cv


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--validar-fuga", action="store_true")
    p.add_argument("--revisar-orilla", action="store_true")
    args = p.parse_args()
    if args.validar_fuga:
        sys.exit(0 if validar_fuga_extra() else 1)
    if args.revisar_orilla:
        revisar_orilla()
        return

    t_total = time.perf_counter()
    if not validar_fuga_extra():
        sys.exit(1)
    df = cargar_tabla()
    train = df[df["particion"] == "entrenamiento"].sort_values(["fecha", "celda_h3"]).reset_index(drop=True)
    test = df[df["particion"] == "prueba"].sort_values(["fecha", "celda_h3"]).reset_index(drop=True)
    variables = variables_modelo(df)
    print(f"\n{len(variables)} variables; entrenamiento {len(train):,} filas, de ellas "
          f"{int(filas_ajuste(train, cfg.FIN_ENTRENAMIENTO).sum()):,} entran al ajuste; prueba {len(test):,}")

    cv = pd.concat([validacion_temporal(train, n, variables) for n in MODELOS], ignore_index=True)
    cv.to_csv(ARCH_CV, index=False)
    s = entrenar_y_evaluar(train, test, variables, cv, df)
    guardar_salidas(s)
    print(f"\nMejor modelo (PR-AUC medio de la validacion temporal): {s['mejor']}")
    print(s["comparacion"][["modelo", "pr_auc", "roc_auc", "brier", "recall_alto_critico", "pai_alto_critico"]]
          .round(4).to_string(index=False))
    print(f"\nGuardado {ARCH_PROBABILIDADES.relative_to(cfg.RAIZ)}, {ARCH_CV.relative_to(cfg.RAIZ)}, "
          f"{ARCH_METRICAS_UMBRAL.relative_to(cfg.RAIZ)}, modelos/ y filas en metricas_modelos.csv "
          f"({time.perf_counter() - t_total:.0f} s)")


if __name__ == "__main__":
    main()
