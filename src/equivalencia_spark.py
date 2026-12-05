"""S4 tarea 35 · Equivalencia del pipeline de transformacion con Spark ML, comprobada con datos y no solo descrita.

Arma en Spark ML el mismo preprocesamiento que preparador() de src/modelos.py, lo ajusta con las mismas filas y compara
las dos matrices celda por celda. Despues entrena arboles con Spark sobre esa matriz y compara su PR-AUC en la prueba
con el de scikit-learn.

    scikit-learn (src/modelos.py)                  Spark ML (pyspark.ml)
    OneHotEncoder(handle_unknown="ignore")         StringIndexer(handleInvalid="keep") + OneHotEncoder(dropLast=True)
    SimpleImputer(strategy="median")               Imputer(strategy="median", relativeError=0)
    FunctionTransformer(np.log1p)                  SQLTransformer con LOG1P(x)
    StandardScaler()                               VectorAssembler + StandardScaler(withMean=True, withStd=True)
    ColumnTransformer (junta las columnas)         VectorAssembler
    DecisionTreeClassifier(criterion="entropy",    DecisionTreeClassifier(impurity="entropy", maxDepth,
        max_depth, min_samples_leaf)                   minInstancesPerNode, maxBins)

Diferencias conocidas, que la comparacion mide en lugar de suponer:
    StandardScaler  Spark divide entre la desviacion estandar muestral (n - 1); scikit-learn entre la poblacional (n)
    Imputer         Spark toma la mediana con approxQuantile (con relativeError = 0 es un valor de los datos) y
                    numpy promedia los dos valores centrales cuando n es par. Para comprobar que es la unica
                    diferencia, se repite el pipeline de scikit-learn imputando con las medianas de Spark
    arbol           desde Spark 2.4 (SPARK-3159) el arbol de clasificacion junta las hojas hermanas que predicen la
                    misma clase aunque sus probabilidades sean distintas (SPARK-34591; no se puede apagar desde
                    PySpark). Pierde resolucion para ordenar celdas por riesgo. Un arbol de regresion sobre y (0/1)
                    con impureza de varianza predice la proporcion de la hoja y solo junta hojas con el mismo valor;
                    se compara con el arbol Gini de scikit-learn, que usa el mismo criterio (varianza de y = Gini / 2)
    PR-AUC          BinaryClassificationEvaluator(areaUnderPR) interpola la curva con trapecios y
                    average_precision_score suma escalones. Ademas, por omision lee rawPrediction, que en un arbol de
                    Spark son los conteos de la hoja y no la proporcion: hay que pasarle rawPredictionCol="probability"

Requisitos: pyspark 4 y Java 17 o 21 (variable JAVA_HOME). No esta en requirements.txt porque es una comprobacion aparte
del flujo principal. Uso: JAVA_HOME=<ruta> python src/equivalencia_spark.py  (unos 35 s en la Mac M4)
Salida: data/processed/equivalencia_spark.json
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import modelos as MO  # noqa: E402

ARCH_EQUIVALENCIA = cfg.DIR_PROCESSED / "equivalencia_spark.json"
N_MUESTRA = 20_000
MAX_BINS = (32, 256)


def _spark():
    if not os.environ.get("JAVA_HOME"):
        raise SystemExit("Falta JAVA_HOME (Java 17 o 21). En macOS con Homebrew: "
                         "export JAVA_HOME=/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home")
    from pyspark.sql import SparkSession
    return (SparkSession.builder.master("local[*]").appName("equivalencia_t35")
            .config("spark.driver.memory", "6g").config("spark.ui.enabled", "false")
            .config("spark.sql.execution.arrow.pyspark.enabled", "true")
            .config("spark.sql.session.timeZone", "UTC").getOrCreate())


def pipeline_spark(cat: list[str], cont: list[str], resto: list[str]):
    from pyspark.ml import Pipeline
    from pyspark.ml.feature import (Imputer, OneHotEncoder, SQLTransformer, StandardScaler, StringIndexer,
                                    VectorAssembler)
    numericas = cont + resto
    log = ", ".join(f"LOG1P(`{c}_imp`) AS `{c}_log`" for c in cont)
    return Pipeline(stages=[
        StringIndexer(inputCols=cat, outputCols=[f"{c}_idx" for c in cat], stringOrderType="alphabetAsc",
                      handleInvalid="keep"),
        OneHotEncoder(inputCols=[f"{c}_idx" for c in cat], outputCols=[f"{c}_ohe" for c in cat], dropLast=True),
        Imputer(inputCols=numericas, outputCols=[f"{c}_imp" for c in numericas], strategy="median", relativeError=0.0),
        SQLTransformer(statement=f"SELECT *, {log} FROM __THIS__"),
        VectorAssembler(inputCols=[f"{c}_log" for c in cont] + [f"{c}_imp" for c in resto], outputCol="numericas"),
        StandardScaler(inputCol="numericas", outputCol="numericas_z", withMean=True, withStd=True),
        VectorAssembler(inputCols=[f"{c}_ohe" for c in cat] + ["numericas_z"], outputCol="features"),
    ])


def hermanas_spark(texto: str) -> tuple[int, int]:
    """Pares de hojas hermanas en toDebugString de Spark y cuantos predicen la misma clase."""
    lineas = [x.strip() for x in texto.splitlines()]
    total = iguales = 0
    for i in range(len(lineas) - 3):
        a, b, c, d = lineas[i:i + 4]
        if a.startswith("If") and b.startswith("Predict") and c.startswith("Else") and d.startswith("Predict"):
            total += 1
            iguales += int(b == d)
    return total, iguales


def hermanas_sklearn(arbol) -> tuple[int, int]:
    """Lo mismo en un arbol de scikit-learn: pares de hojas hermanas y cuantos tienen la misma clase mayoritaria."""
    t = arbol.tree_
    hoja = t.children_left == -1
    total = iguales = 0
    for nodo in np.where(~hoja)[0]:
        i, d = t.children_left[nodo], t.children_right[nodo]
        if hoja[i] and hoja[d]:
            total += 1
            iguales += int(np.argmax(t.value[i]) == np.argmax(t.value[d]))
    return total, iguales


def main() -> None:
    t0 = time.perf_counter()
    df = MO.cargar_tabla()
    variables = MO.variables_modelo(df)
    train = df[df["particion"] == "entrenamiento"]
    test = df[df["particion"] == "prueba"].reset_index(drop=True)
    ajuste = train[MO.filas_ajuste(train, cfg.FIN_ENTRENAMIENTO)].reset_index(drop=True)
    cat = [c for c in variables if c in MO.CATEGORICAS]
    cont = [c for c in variables if c not in cat and MO.es_conteo(c)]
    resto = [c for c in variables if c not in cat and c not in cont]

    prep = MO.preparador(variables).fit(ajuste[variables])
    nombres_sk = list(prep.get_feature_names_out())
    muestra = test.sample(N_MUESTRA, random_state=MO.SEMILLA).reset_index(drop=True)
    X_sk = prep.transform(muestra[variables])

    spark = _spark()
    columnas = cat + cont + resto

    def a_spark(d: pd.DataFrame, con_y: bool):
        p = d[columnas].astype("float64").copy()
        for c in cat:
            p[c] = d[c].astype(int).astype(str)
        p["fila"] = np.arange(len(d))
        if con_y:
            p["label"] = d["y"].astype("float64")
        return spark.createDataFrame(p)

    s_ajuste = a_spark(ajuste, True).cache()
    modelo = pipeline_spark(cat, cont, resto).fit(s_ajuste)
    salida = modelo.transform(a_spark(muestra, False)).select("fila", "features").toPandas().sort_values("fila")
    X_sp = np.vstack([v.toArray() for v in salida["features"]])

    # Parametros ajustados en cada lado
    st = modelo.stages
    imp_sk = np.concatenate([prep.named_transformers_["conteos"].named_steps["imp"].statistics_,
                             prep.named_transformers_["resto"].named_steps["imp"].statistics_])
    sur = st[2].surrogateDF.toPandas().iloc[0]
    imp_sp = np.array([sur[c] for c in cont + resto])
    esc_sk_media = np.concatenate([prep.named_transformers_[k].named_steps["esc"].mean_ for k in ("conteos", "resto")])
    esc_sk_escala = np.concatenate([prep.named_transformers_[k].named_steps["esc"].scale_ for k in ("conteos", "resto")])
    esc_sp_media, esc_sp_desv = st[5].mean.toArray(), st[5].std.toArray()
    n = len(ajuste)
    n_ohe = X_sk.shape[1] - len(cont) - len(resto)
    correccion = np.ones(X_sk.shape[1])
    correccion[n_ohe:] = np.sqrt(n / (n - 1))     # Spark divide entre la desviacion muestral; se lleva a la poblacional
    dif = np.abs(X_sk - X_sp)
    dif_corr = np.abs(X_sk - X_sp * correccion)
    por_columna = pd.Series(dif_corr.max(axis=0), index=nombres_sk)

    # Unica diferencia esperada: la mediana cuando n es par. Se repite scikit-learn imputando con las medianas de Spark
    medianas_spark = dict(zip(cont + resto, imp_sp))
    prep_misma = MO.preparador(variables).fit(ajuste[variables].fillna(medianas_spark))
    X_sk_misma = prep_misma.transform(muestra[variables].fillna(medianas_spark))
    dif_misma = np.abs(X_sk_misma - X_sp * correccion)
    distintas = [{"variable": c, "mediana_sklearn": float(a), "mediana_spark": float(b),
                  "pct_faltantes_ajuste": round(100 * float(ajuste[c].isna().mean()), 3),
                  "max_dif_matriz": float(por_columna[c])}
                 for c, a, b in zip(cont + resto, imp_sk, imp_sp) if abs(a - b) > 1e-12]

    res = {
        "filas_ajuste": int(n), "filas_comparadas": int(len(muestra)), "columnas_sklearn": int(X_sk.shape[1]),
        "columnas_spark": int(X_sp.shape[1]), "nombres": nombres_sk,
        "categoricas": cat, "conteos_log1p": cont, "resto": resto,
        "medianas_iguales": not distintas, "medianas_distintas": distintas,
        "max_dif_media": float(np.max(np.abs(esc_sk_media - esc_sp_media))),
        "razon_desviacion_spark_sklearn": [float(np.min(esc_sp_desv / esc_sk_escala)),
                                           float(np.max(esc_sp_desv / esc_sk_escala))],
        "razon_teorica_n_entre_n_menos_1": float(np.sqrt(n / (n - 1))),
        "max_dif_abs": float(dif.max()),
        "max_dif_abs_corrigiendo_desviacion": float(dif_corr.max()),
        "columnas_con_dif_mayor_1e-9": int((por_columna > 1e-9).sum()),
        "max_dif_abs_con_las_mismas_medianas": float(dif_misma.max()),
        "matrices_iguales_con_las_mismas_medianas": bool(dif_misma.max() < 1e-9),
    }
    print(f"Transformacion: {X_sk.shape[1]} columnas en scikit-learn y {X_sp.shape[1]} en Spark; maxima diferencia "
          f"{res['max_dif_abs']:.2e}; corrigiendo n - 1: {res['max_dif_abs_corrigiendo_desviacion']:.2e} en "
          f"{res['columnas_con_dif_mayor_1e-9']} columnas; con las mismas medianas: "
          f"{res['max_dif_abs_con_las_mismas_medianas']:.2e}", flush=True)
    for d in distintas:
        print(f"  mediana distinta en {d['variable']}: {d['mediana_sklearn']:.6f} (numpy) contra {d['mediana_spark']:.6f} "
              f"(Spark); {d['pct_faltantes_ajuste']}% de faltantes", flush=True)

    # Arboles: Spark contra scikit-learn con los hiperparametros elegidos en src/modelos.py
    from pyspark.ml.classification import DecisionTreeClassifier
    from pyspark.ml.evaluation import BinaryClassificationEvaluator
    from pyspark.ml.functions import vector_to_array
    from pyspark.ml.regression import DecisionTreeRegressor
    from sklearn.tree import DecisionTreeClassifier as ArbolSk
    params = json.loads(MO.ARCH_MEJOR.read_text(encoding="utf-8"))["hiperparametros"]["arbol_entropia"]
    s_aj = modelo.transform(s_ajuste).select("features", "label").cache()
    s_te = modelo.transform(a_spark(test, True)).select("fila", "features", "label").cache()
    p_sk = pd.read_parquet(MO.ARCH_PROBABILIDADES, columns=["celda_h3", "fecha", "conjunto", "p_arbol_entropia"])
    p_sk = p_sk[p_sk["conjunto"] == "prueba"]
    p_sk = test[["celda_h3", "fecha"]].merge(p_sk, on=["celda_h3", "fecha"], how="left", validate="one_to_one")
    X_aj, X_te = prep.transform(ajuste[variables]), prep.transform(test[variables])
    gini = ArbolSk(criterion="gini", max_depth=params["max_depth"], min_samples_leaf=params["min_samples_leaf"],
                   random_state=MO.SEMILLA).fit(X_aj, ajuste["y"])
    p_gini = gini.predict_proba(X_te)[:, 1]
    arbol_sk = joblib.load(MO.DIR_MODELOS / "arbol_entropia.joblib").named_steps["clf"]
    pares, iguales = hermanas_sklearn(arbol_sk)
    res["arbol"] = {"hiperparametros": params,
                    "sklearn_entropia": {"pr_auc": float(average_precision_score(test["y"], p_sk["p_arbol_entropia"])),
                                         "hojas": int(arbol_sk.get_n_leaves()), "pares_hojas_hermanas": pares,
                                         "pares_misma_clase": iguales},
                    "sklearn_gini": {"pr_auc": float(average_precision_score(test["y"], p_gini)),
                                     "hojas": int(gini.get_n_leaves())}}

    def calificar(pred, p_ref):
        pp = pred.select("fila", vector_to_array("probability")[1].alias("p")).toPandas().sort_values("fila") \
            if "probability" in pred.columns else pred.select("fila", "prediction").toPandas().sort_values("fila") \
            .rename(columns={"prediction": "p"})
        return {"pr_auc": float(average_precision_score(test["y"], pp["p"].to_numpy())),
                "correlacion_con_sklearn": float(np.corrcoef(pp["p"].to_numpy(), p_ref)[0, 1])}

    for bins in MAX_BINS:
        t1 = time.perf_counter()
        arbol = DecisionTreeClassifier(impurity="entropy", maxDepth=params["max_depth"],
                                       minInstancesPerNode=params["min_samples_leaf"], maxBins=bins, seed=MO.SEMILLA)
        ajustado = arbol.fit(s_aj)
        pred = ajustado.transform(s_te).cache()
        r = calificar(pred, p_sk["p_arbol_entropia"].to_numpy())
        r["area_under_pr_spark_por_omision"] = float(
            BinaryClassificationEvaluator(metricName="areaUnderPR").evaluate(pred))
        r["area_under_pr_spark_con_probability"] = float(
            BinaryClassificationEvaluator(metricName="areaUnderPR", rawPredictionCol="probability").evaluate(pred))
        r["hojas"] = int((ajustado.numNodes + 1) // 2)
        r["pares_hojas_hermanas"], r["pares_misma_clase"] = hermanas_spark(ajustado.toDebugString)
        r["segundos"] = round(time.perf_counter() - t1, 1)
        res["arbol"][f"spark_clasificacion_entropia_max_bins_{bins}"] = r
        print(f"Arbol de clasificacion de Spark (entropia, maxBins={bins}): {r}", flush=True)
    t1 = time.perf_counter()
    reg = DecisionTreeRegressor(impurity="variance", maxDepth=params["max_depth"],
                                minInstancesPerNode=params["min_samples_leaf"], maxBins=max(MAX_BINS), seed=MO.SEMILLA)
    ajustado = reg.fit(s_aj)
    r = calificar(ajustado.transform(s_te), p_gini)
    r["hojas"] = int((ajustado.numNodes + 1) // 2)
    r["segundos"] = round(time.perf_counter() - t1, 1)
    res["arbol"][f"spark_regresion_varianza_max_bins_{max(MAX_BINS)}"] = r
    print(f"Arbol de regresion de Spark (varianza, maxBins={max(MAX_BINS)}): {r}", flush=True)
    import pyspark
    res["versiones"] = {"pyspark": pyspark.__version__, "java": spark.sparkContext._jvm.System.getProperty("java.version"),
                        "scikit-learn": sklearn.__version__}
    spark.stop()
    ARCH_EQUIVALENCIA.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Guardado {ARCH_EQUIVALENCIA.relative_to(cfg.RAIZ)} ({time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    main()
