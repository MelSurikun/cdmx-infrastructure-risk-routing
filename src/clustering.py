"""S3 tarea 14 · Tipologias de zonas con clustering (K-Means y DBSCAN) sobre el cubo C5.

Pregunta (docs/analisis_cubos.md, pregunta 2): ¿que tipos de zona hay segun su perfil de fallas?

Dataset (P6 §17.1): el cubo C5, cronicidad por celda (dw.mv_c5_cronicidad_celda, exportado a
data/processed/olap/cubo_c5_cronicidad_celda.csv). Se elige porque esta al grano de la celda H3, el mismo del modelo y
del ruteo, y porque mide la fuerza que mas pesa en la prediccion: que la falla es cronica de ciertos lugares (el 42% de
las celdas concentra el 97.5% de las fallas). Se completa con el perfil de fallas de cada celda (con el mismo filtro
que C5: las 5 familias objetivo con nivel de ubicacion 1 o 2) y con la parte inundable del cubo C7 (encharcamientos y
peligro del Atlas).

Universo: las celdas con al menos una falla en 2023. Las celdas sin fallas reportadas forman su propio tipo y no
entran al clustering (meterlas solo agrega un grupo obvio y aplasta la escala de las demas).

Variables del clustering (estandarizadas)
    log_fallas_km      log(1 + fallas del año / km de via de la celda, con minimo 1 km)   intensidad
    meses_con_falla    meses con al menos una falla (0 a 12)                               cronicidad
    coef_variacion     desviacion / media de las fallas mensuales                          regularidad
    pct_fuga           fugas / fallas de la celda, suavizado hacia la mezcla de la ciudad  perfil
    pct_bache          baches / fallas de la celda, suavizado igual                        perfil
    log_ench_km2       log(1 + encharcamientos de SACMEX por km²)                          inundable
    peligro_inundacion peligro del Atlas (1 a 5; sin dato = mediana)                       inundable
    El resto del perfil (desazolve, coladera y socavon: drenaje) es 1 - pct_fuga - pct_bache. El suavizado
    (pseudoconteo de SUAVIZADO fallas con la mezcla de la ciudad) evita que una celda con 2 fallas tenga 100% de algo.

Metodo
    K-Means   k de 2 a 8: inercia (codo) y silueta. Regla fijada antes de ver los grupos: el k de 3 a 5 con mayor
              silueta (la P6 pide entre 3 y 5 tipos interpretables). n_init = 50, semilla fija
    DBSCAN    min_samples = 2 x numero de variables; eps = percentil 90 de la distancia al min_samples-esimo vecino
              (grafica de k-distancia). Se compara con K-Means: DBSCAN busca regiones densas y marca como ruido las
              celdas atipicas
Contexto para interpretar (no entra al clustering): poblacion, IDS, % sin internet, densidad vial, alcaldia y
factor_subregistro (t11).

Salidas
    data/processed/tipologias_celda.parquet   celda_h3, tipologia, cluster_kmeans, cluster_dbscan y las variables
    data/processed/clustering_k.csv           inercia y silueta por k
    data/processed/clustering_perfiles.csv    centroides en unidades originales y contexto por tipologia

Uso: python src/clustering.py      (segundos)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

ARCH_C5 = cfg.DIR_OLAP / "cubo_c5_cronicidad_celda.csv"
ARCH_K = cfg.DIR_PROCESSED / "clustering_k.csv"
ARCH_PERFILES = cfg.DIR_PROCESSED / "clustering_perfiles.csv"
ARCH_RESUMEN = cfg.DIR_PROCESSED / "clustering_resumen.json"

VARIABLES = ["log_fallas_km", "meses_con_falla", "coef_variacion", "pct_fuga", "pct_bache", "log_ench_km2",
             "peligro_inundacion"]
CONTEXTO = ["pob", "ids", "pct_sin_internet", "densidad_vial", "km_via", "factor_subregistro"]
DRENAJE = ["desazolve", "coladera", "socavon"]
SUAVIZADO = 10            # pseudoconteo de fallas con la mezcla de la ciudad
KS = range(2, 9)
K_PERMITIDOS = (3, 4, 5)
SEMILLA = 2023
SIN_FALLAS = "sin fallas reportadas"


def construir() -> pd.DataFrame:
    """Una fila por celda: cubo C5 + perfil de fallas + parte inundable + contexto."""
    c5 = pd.read_csv(ARCH_C5, encoding="utf-8")
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia", "nivel_ubicacion", "celda_h3", "fuente"])
    obj = h[h["familia"].isin(cfg.FAMILIAS_OBJETIVO) & h["nivel_ubicacion"].isin(cfg.NIVELES_UBICACION_OBJETIVO)
            & h["celda_h3"].notna()]
    fam = obj.pivot_table(index="celda_h3", columns="familia", aggfunc="size", fill_value=0)
    ench = (h[(h["familia"] == cfg.FAMILIA_PRIMARIA) & h["celda_h3"].notna()]
            .groupby("celda_h3").size().rename("encharcamientos"))
    celdas = pd.read_parquet(cfg.ARCH_CELDAS).drop(columns="geometry", errors="ignore")
    sub = pd.read_parquet(cfg.ARCH_SUBREGISTRO, columns=["celda_h3", "factor_subregistro"])

    d = (c5.merge(celdas[["celda_h3", "area_km2", "peligro_inundacion"] + CONTEXTO[:-1]], on="celda_h3", how="left")
         .merge(sub, on="celda_h3", how="left").merge(fam, on="celda_h3", how="left").merge(ench, on="celda_h3",
                                                                                            how="left"))
    for f in cfg.FAMILIAS_OBJETIVO + ["encharcamientos"]:
        d[f] = d[f].fillna(0).astype(int) if f in d else 0
    total = d[cfg.FAMILIAS_OBJETIVO].sum(axis=1)
    mezcla = d[cfg.FAMILIAS_OBJETIVO].sum() / total.sum()
    d["pct_fuga"] = (d["fuga"] + SUAVIZADO * mezcla["fuga"]) / (total + SUAVIZADO)
    d["pct_bache"] = (d["bache"] + SUAVIZADO * mezcla["bache"]) / (total + SUAVIZADO)
    d["pct_drenaje"] = (d[DRENAJE].sum(axis=1) + SUAVIZADO * mezcla[DRENAJE].sum()) / (total + SUAVIZADO)
    d["fallas_km"] = d["fallas_anio"] / d["km_via"].clip(lower=1)
    d["log_fallas_km"] = np.log1p(d["fallas_km"])
    d["ench_km2"] = d["encharcamientos"] / d["area_km2"]
    d["log_ench_km2"] = np.log1p(d["ench_km2"])
    d["peligro_inundacion"] = d["peligro_inundacion"].fillna(d["peligro_inundacion"].median())
    d["coef_variacion"] = d["coef_variacion"].fillna(d["coef_variacion"].median())
    d.attrs["coinciden_con_c5"] = bool((total == d["fallas_anio"]).all())
    return d


def elegir_k(X: np.ndarray) -> pd.DataFrame:
    filas = []
    for k in KS:
        km = KMeans(n_clusters=k, n_init=50, random_state=SEMILLA).fit(X)
        filas.append({"k": k, "inercia": km.inertia_, "silueta": silhouette_score(X, km.labels_)})
    return pd.DataFrame(filas)


def dbscan(X: np.ndarray) -> tuple[np.ndarray, dict, pd.DataFrame]:
    """DBSCAN con eps = percentil 90 de la k-distancia, y sensibilidad con los percentiles 50 a 95."""
    min_samples = 2 * X.shape[1]
    dist = NearestNeighbors(n_neighbors=min_samples).fit(X).kneighbors(X)[0][:, -1]
    sens = []
    for pct in (50, 75, 90, 95):
        eps = float(np.percentile(dist, pct))
        e = DBSCAN(eps=eps, min_samples=min_samples).fit_predict(X)
        sens.append({"percentil": pct, "eps": round(eps, 3), "grupos": int(len(set(e) - {-1})),
                     "ruido": int((e == -1).sum()), "pct_ruido": round(100 * (e == -1).mean(), 1)})
    eps = float(np.percentile(dist, 90))
    etiquetas = DBSCAN(eps=eps, min_samples=min_samples).fit_predict(X)
    return etiquetas, {"min_samples": min_samples, "eps": round(eps, 3), "k_distancias": np.sort(dist)}, \
        pd.DataFrame(sens)


def nombrar(perfiles: pd.DataFrame) -> dict[int, str]:
    """Nombre de cada grupo de K-Means con reglas fijas sobre los centroides (no depende del numero de grupo):
    el de menos meses con falla es el esporadico; de los demas, el de mayor proporcion de fugas es el de fugas y el de
    mas encharcamientos por km² es el inundable; si hubiera mas grupos, se nombran por su intensidad."""
    nombres = {}
    orden = perfiles.sort_values("meses_con_falla")
    nombres[int(orden.index[0])] = "esporádica de baja intensidad"
    resto = perfiles.drop(index=orden.index[0])
    fugas = int(resto["pct_fuga"].idxmax())
    nombres[fugas] = "crónica de fugas"
    resto = resto.drop(index=fugas)
    if len(resto):
        inund = int(resto["log_ench_km2"].idxmax())
        nombres[inund] = "crónica inundable (drenaje y baches)"
        for j in resto.drop(index=inund).sort_values("log_fallas_km").index:
            nombres[int(j)] = f"crónica, intensidad {perfiles.loc[j, 'fallas_km']:.1f} fallas por km"
    return nombres


def utilidad(tip: pd.DataFrame) -> pd.DataFrame:
    """Para cada tipologia: tasa real de falla en 72 h y % de celdas-dia en alto + critico en la prueba (t19)."""
    pred = pd.read_parquet(cfg.DIR_PROCESSED / "predicciones.parquet", columns=["celda_h3", "fecha", "conjunto", "nivel"])
    y = pd.read_parquet(cfg.DIR_PROCESSED / "probabilidades_modelos.parquet", columns=["celda_h3", "fecha", "y"])
    p = pred[pred["conjunto"] == "prueba"].merge(y, on=["celda_h3", "fecha"]).merge(
        tip[["celda_h3", "tipologia"]], on="celda_h3")
    return (p.assign(alto_critico=p["nivel"].isin(["alto", "critico"]))
            .groupby("tipologia").agg(tasa_real_72h=("y", "mean"), pct_alto_critico=("alto_critico", "mean"))
            .mul(100).round(1))


def ejecutar() -> dict:
    d = construir()
    con = d[d["fallas_anio"] > 0].reset_index(drop=True)
    escala = StandardScaler().fit(con[VARIABLES])
    X = escala.transform(con[VARIABLES])
    tabla_k = elegir_k(X)
    k = int(tabla_k[tabla_k["k"].isin(K_PERMITIDOS)].sort_values("silueta", ascending=False)["k"].iloc[0])
    km = KMeans(n_clusters=k, n_init=50, random_state=SEMILLA).fit(X)
    con["cluster_kmeans"] = km.labels_
    con["cluster_dbscan"], info_db, sens_db = dbscan(X)

    cols = VARIABLES + ["fallas_anio", "fallas_km", "ench_km2", "pct_drenaje"] + CONTEXTO
    perf = con.groupby("cluster_kmeans")[cols].mean()
    nombres = nombrar(perf)
    con["tipologia"] = con["cluster_kmeans"].map(nombres)
    tip = pd.concat([con, d[d["fallas_anio"] == 0].assign(tipologia=SIN_FALLAS, cluster_kmeans=-1,
                                                          cluster_dbscan=-2)], ignore_index=True)
    perfiles = tip.groupby("tipologia")[cols].mean()
    # sin fallas no hay mezcla ni variacion: el suavizado solo dejaria la mezcla de la ciudad
    perfiles.loc[SIN_FALLAS, ["coef_variacion", "pct_fuga", "pct_bache", "pct_drenaje"]] = float("nan")
    perfiles.insert(0, "celdas", tip.groupby("tipologia").size())
    perfiles.insert(1, "pct_fallas", 100 * tip.groupby("tipologia")["fallas_anio"].sum() / tip["fallas_anio"].sum())
    perfiles["alcaldias_principales"] = tip.groupby("tipologia")["alcaldia"].agg(
        lambda s: ", ".join(f"{a} ({n})" for a, n in s.value_counts().head(3).items()))
    perfiles = perfiles.join(utilidad(tip))
    z = pd.DataFrame(km.cluster_centers_, columns=VARIABLES).rename(index=nombres)
    con_db = con["cluster_dbscan"] >= 0
    return {"d": d, "con": con, "tip": tip, "X": X, "tabla_k": tabla_k, "k": k, "perfiles": perfiles,
            "centroides_z": z, "nombres": nombres, "info_db": info_db, "sens_db": sens_db,
            "silueta": float(tabla_k.loc[tabla_k["k"] == k, "silueta"].iloc[0]),
            "ari_dbscan": float(adjusted_rand_score(con.loc[con_db, "cluster_kmeans"], con.loc[con_db, "cluster_dbscan"]))}


# ---------------------------------------------------------------- figuras

COLORES = {"crónica de fugas": "#257de0", "crónica inundable (drenaje y baches)": "#6a4ce2",
           "esporádica de baja intensidad": "#f2a600", SIN_FALLAS: "#d9d9d9"}
ETIQUETAS = {"log_fallas_km": "fallas por km de vía (log)", "meses_con_falla": "meses con falla",
             "coef_variacion": "variación mensual", "pct_fuga": "% fugas", "pct_bache": "% baches",
             "log_ench_km2": "encharcamientos por km² (log)", "peligro_inundacion": "peligro del Atlas"}


def color(tipo: str) -> str:
    return COLORES.get(tipo, "#00b894")


def fig_k(r: dict):
    import matplotlib.pyplot as plt
    from estilo_graficas import SERIES, TEXTO_SECUNDARIO
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.2))
    t = r["tabla_k"]
    a1.plot(t["k"], t["inercia"], marker="o", color=SERIES[0])
    a1.set_title("Codo: inercia por k"); a1.set_xlabel("k"); a1.set_ylabel("inercia (suma de distancias²)")
    a2.plot(t["k"], t["silueta"], marker="o", color=SERIES[0])
    a2.axvspan(2.5, 5.5, color=SERIES[3], alpha=0.12, lw=0)
    a2.scatter([r["k"]], [r["silueta"]], s=90, color=SERIES[1], zorder=3, label=f"k elegido = {r['k']}")
    a2.text(4, t["silueta"].min(), "rango permitido (3 a 5)", ha="center", va="bottom", fontsize=8,
            color=TEXTO_SECUNDARIO)
    a2.set_title("Silueta por k"); a2.set_xlabel("k"); a2.set_ylabel("silueta media"); a2.legend(loc="upper right")
    fig.tight_layout()
    return fig


def fig_perfiles(r: dict):
    import matplotlib.pyplot as plt
    from estilo_graficas import TEXTO
    z = r["centroides_z"]
    p = r["perfiles"].loc[z.index]
    fig, ax = plt.subplots(figsize=(10, 3.3))
    im = ax.imshow(z.to_numpy(), cmap="RdBu_r", vmin=-2, vmax=2, aspect="auto")
    ax.set_xticks(range(len(VARIABLES)), [ETIQUETAS[v] for v in VARIABLES], rotation=25, ha="right")
    ax.set_yticks(range(len(z)), [f"{n} ({int(p.loc[n, 'celdas'])})" for n in z.index])
    originales = {"log_fallas_km": ("fallas_km", "{:.1f}"), "meses_con_falla": ("meses_con_falla", "{:.1f}"),
                  "coef_variacion": ("coef_variacion", "{:.2f}"), "pct_fuga": ("pct_fuga", "{:.0%}"),
                  "pct_bache": ("pct_bache", "{:.0%}"), "log_ench_km2": ("ench_km2", "{:.1f}"),
                  "peligro_inundacion": ("peligro_inundacion", "{:.1f}")}
    for i, n in enumerate(z.index):
        for j, v in enumerate(VARIABLES):
            col, fmt = originales[v]
            ax.text(j, i, fmt.format(p.loc[n, col]), ha="center", va="center", fontsize=8,
                    color="white" if abs(z.iloc[i, j]) > 1.2 else TEXTO)
    ax.grid(False)
    fig.colorbar(im, ax=ax, label="desviaciones estándar", shrink=0.9)
    ax.set_title("Centroides de K-Means (texto: valor promedio del grupo)")
    fig.tight_layout()
    return fig


def fig_mapa(r: dict):
    import geopandas as gpd
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    g = gpd.read_parquet(cfg.ARCH_CELDAS, columns=["celda_h3", "geometry"]).merge(r["tip"][["celda_h3", "tipologia"]],
                                                                                  on="celda_h3")
    alc = gpd.read_parquet(cfg.DIR_CAPAS / "alcaldias.parquet").to_crs(g.crs)
    fig, ax = plt.subplots(figsize=(7.5, 8))
    g.plot(ax=ax, color=g["tipologia"].map(color), edgecolor="white", linewidth=0.15)
    alc.boundary.plot(ax=ax, color="#191919", linewidth=0.5)
    orden = [n for n in COLORES if n in set(g["tipologia"])]
    cuenta = g["tipologia"].value_counts()
    ax.legend(handles=[Patch(color=color(n), label=f"{n} ({cuenta[n]})") for n in orden], loc="lower left",
              fontsize=8)
    ax.set_axis_off()
    ax.set_title("Tipologías de zona (K-Means sobre el cubo C5, k = %d)" % r["k"])
    fig.tight_layout()
    return fig


def fig_dbscan(r: dict):
    import matplotlib.pyplot as plt
    from sklearn.decomposition import PCA
    from estilo_graficas import SERIES, TEXTO_SECUNDARIO
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    kd = r["info_db"]["k_distancias"]
    a1.plot(np.arange(len(kd)), kd, color=SERIES[0])
    for _, s in r["sens_db"].iterrows():
        a1.axhline(s["eps"], color=SERIES[1] if s["percentil"] == 90 else TEXTO_SECUNDARIO, lw=1,
                   ls="-" if s["percentil"] == 90 else ":")
        a1.text(5, s["eps"], f"p{int(s['percentil'])}: {int(s['grupos'])} grupo(s), {s['pct_ruido']}% ruido",
                fontsize=7, va="bottom", color=TEXTO_SECUNDARIO)
    a1.set_title(f"k-distancia (k = {r['info_db']['min_samples']})")
    a1.set_xlabel("celdas ordenadas"); a1.set_ylabel(f"distancia al vecino {r['info_db']['min_samples']}")
    pc = PCA(n_components=2, random_state=SEMILLA).fit_transform(r["X"])
    con = r["con"]
    for n in r["centroides_z"].index:
        m = (con["tipologia"] == n).to_numpy()
        a2.scatter(pc[m, 0], pc[m, 1], s=6, color=color(n), label=n, alpha=0.7)
    ruido = (con["cluster_dbscan"] == -1).to_numpy()
    a2.scatter(pc[ruido, 0], pc[ruido, 1], s=40, facecolors="none", edgecolors="#191919", lw=1,
               label=f"ruido de DBSCAN ({ruido.sum()})")
    a2.set_title("Celdas en las dos primeras componentes principales")
    a2.set_xlabel("componente 1"); a2.set_ylabel("componente 2"); a2.legend(fontsize=7, loc="best", markerscale=2)
    fig.tight_layout()
    return fig


def main() -> None:
    from estilo_graficas import aplicar_estilo, guardar
    import matplotlib.pyplot as plt

    r = ejecutar()
    d, tip = r["d"], r["tip"]
    print(f"Celdas: {len(d):,}; con fallas (entran al clustering): {len(r['con']):,}; sin fallas: "
          f"{(d['fallas_anio'] == 0).sum():,}; conteos iguales al cubo C5: {d.attrs['coinciden_con_c5']}")
    print("\nK-Means, inercia y silueta por k:")
    print(r["tabla_k"].round(3).to_string(index=False))
    print(f"k elegido (mayor silueta entre 3 y 5): {r['k']} (silueta {r['silueta']:.3f})")
    with pd.option_context("display.width", 250, "display.max_columns", 40, "display.max_colwidth", 80):
        print("\nPerfiles por tipologia:")
        print(r["perfiles"].round(2).T.to_string())
    print(f"\nDBSCAN: min_samples {r['info_db']['min_samples']}, eps {r['info_db']['eps']} (percentil 90 de la "
          f"k-distancia); sensibilidad:")
    print(r["sens_db"].to_string(index=False))
    print(f"ARI entre DBSCAN (sin ruido) y K-Means: {r['ari_dbscan']:.3f}")

    salida = tip[["celda_h3", "alcaldia", "tipologia", "cluster_kmeans", "cluster_dbscan", "fallas_anio"] + VARIABLES]
    salida.to_parquet(cfg.ARCH_TIPOLOGIAS, index=False)
    r["tabla_k"].to_csv(ARCH_K, index=False)
    r["perfiles"].to_csv(ARCH_PERFILES)
    ARCH_RESUMEN.write_text(json.dumps({
        "k": r["k"], "silueta": round(r["silueta"], 4), "nombres": {str(k): v for k, v in r["nombres"].items()},
        "dbscan": {"min_samples": r["info_db"]["min_samples"], "eps": r["info_db"]["eps"],
                   "sensibilidad": r["sens_db"].to_dict(orient="records"), "ari_con_kmeans": round(r["ari_dbscan"], 4)},
        "celdas_por_tipologia": tip["tipologia"].value_counts().to_dict()}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    aplicar_estilo()
    rutas = []
    for nombre, f in [("clustering_1_k", fig_k), ("clustering_2_perfiles", fig_perfiles),
                      ("clustering_3_mapa", fig_mapa), ("clustering_4_dbscan", fig_dbscan)]:
        fig = f(r)
        rutas.append(guardar(fig, nombre))
        plt.close(fig)
    print(f"\nGuardado {cfg.ARCH_TIPOLOGIAS.relative_to(cfg.RAIZ)}, {ARCH_K.relative_to(cfg.RAIZ)}, "
          f"{ARCH_PERFILES.relative_to(cfg.RAIZ)}, {ARCH_RESUMEN.relative_to(cfg.RAIZ)} y "
          f"{', '.join(x.name for x in rutas)}")


if __name__ == "__main__":
    main()
