"""S2 tarea 11 · Modelo de sesgo de reporte (binomial negativa) y variable factor_subregistro.

Los datos son reportes, no fallas: una zona con mas acceso a canales digitales reporta mas. Este script mide
ese efecto con una regresion binomial negativa por celda:

    reportes_0311 ~ ids + pct_sin_internet + peligro_inundacion + densidad_vial,  offset = log(pob)

    reportes_0311  solicitudes *0311 de los 4 temas (bache, coladera, desazolve, fuga) con nivel de
                   ubicacion 1 o 2, SOLO de enero a julio (entrenamiento), para no usar datos de la prueba
    ids, pct_sin_internet           perfil social (lo que explica la propension a reportar)
    peligro_inundacion, densidad_vial  contexto fisico (lo que explica fallas reales); se incluyen para que el
                                    efecto social no absorba el fisico

Las variables se estandarizan, asi cada razon de incidencia (IRR) es el cambio por una desviacion estandar.
Para comparar, se ajusta el mismo modelo con los reportes de SACMEX, que llegan mas por canales institucionales.

Salidas:
    data/processed/subregistro_celda.parquet
        factor_subregistro   propension relativa a reportar por el perfil social de la celda
                             (exp(b_ids * z_ids + b_internet * z_internet), normalizado a media 1).
                             > 1 reporta mas que el promedio; < 1 reporta menos (subregistro)
        residuo_pearson      (observado - esperado) / desviacion del modelo completo
        p_cola_inferior      P(Y <= observado) segun la binomial negativa de la celda
        posible_subregistro  p_cola_inferior < 0.10 (deteccion de desviaciones). Con la sobredispersion
                             tan alta el residuo de Pearson nunca baja de -1/sqrt(alpha), por eso se usa la
                             probabilidad de la cola y no un umbral de residuo
    data/processed/sesgo_coeficientes.csv   coeficientes, IRR, intervalos y valores p de ambos modelos

Uso: python src/sesgo_reporte.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

COVARIABLES = ["ids", "pct_sin_internet", "peligro_inundacion", "densidad_vial"]
SOCIALES = ["ids", "pct_sin_internet"]
UMBRAL_COLA = 0.10


def conteos_por_celda(fuente: str) -> pd.Series:
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["fuente", "familia", "fecha", "celda_h3", "nivel_ubicacion"])
    h["fecha"] = pd.to_datetime(h["fecha"])
    h = h[(h["fuente"] == fuente) & h["celda_h3"].notna()
          & h["nivel_ubicacion"].isin(cfg.NIVELES_UBICACION_OBJETIVO)
          & (h["fecha"] <= cfg.FIN_ENTRENAMIENTO)]
    if fuente == "sacmex":
        h = h[h["familia"].isin(cfg.FAMILIAS_OBJETIVO)]
    return h.groupby("celda_h3").size()


def datos_modelo(fuente: str) -> pd.DataFrame:
    celdas = pd.read_parquet(cfg.ARCH_CELDAS).drop(columns="geometry", errors="ignore")
    d = celdas[["celda_h3", "alcaldia", "pob"] + COVARIABLES].copy()
    d["reportes"] = d["celda_h3"].map(conteos_por_celda(fuente)).fillna(0).astype(int)
    d = d[(d["pob"] >= 100) & d[COVARIABLES].notna().all(axis=1)].copy()
    for v in COVARIABLES:
        d[f"z_{v}"] = (d[v] - d[v].mean()) / d[v].std()
    d["log_pob"] = np.log(d["pob"])
    return d


def ajustar(d: pd.DataFrame):
    formula = "reportes ~ " + " + ".join(f"z_{v}" for v in COVARIABLES)
    nb = smf.negativebinomial(formula, d, offset=d["log_pob"]).fit(disp=0, maxiter=200)
    poisson = smf.glm(formula, d, offset=d["log_pob"], family=sm.families.Poisson()).fit()
    return nb, poisson


def tabla_coeficientes(nb, poisson, fuente: str) -> pd.DataFrame:
    ic = nb.conf_int()
    t = pd.DataFrame({
        "fuente": fuente,
        "termino": nb.params.index,
        "coef": nb.params.values,
        "irr": np.exp(nb.params.values),
        "irr_ic_inf": np.exp(ic[0].values),
        "irr_ic_sup": np.exp(ic[1].values),
        "valor_p": nb.pvalues.values,
    })
    # Prueba de sobredispersion: razon de verosimilitud binomial negativa contra Poisson (alpha = 0)
    lr = 2 * (nb.llf - poisson.llf)
    t.attrs["lr_sobredispersion"] = lr
    t.attrs["p_sobredispersion"] = 0.5 * stats.chi2.sf(lr, 1)  # alpha en la frontera: mezcla 50:50
    t.attrs["pearson_chi2_df_poisson"] = poisson.pearson_chi2 / poisson.df_resid
    return t


def main() -> None:
    d = datos_modelo("0311")
    nb, poisson = ajustar(d)
    coef = tabla_coeficientes(nb, poisson, "0311")

    d_s = datos_modelo("sacmex")
    nb_s, poisson_s = ajustar(d_s)
    coef_s = tabla_coeficientes(nb_s, poisson_s, "sacmex")

    # Propension social a reportar (solo terminos sociales), normalizada a media 1
    lineal = sum(nb.params[f"z_{v}"] * d[f"z_{v}"] for v in SOCIALES)
    d["factor_subregistro"] = np.exp(lineal) / np.exp(lineal).mean()

    # Residuos de Pearson del modelo completo: Var = mu + alpha * mu^2
    alpha = nb.params["alpha"]
    mu = nb.predict(d, offset=d["log_pob"])
    d["esperado"] = mu
    d["residuo_pearson"] = (d["reportes"] - mu) / np.sqrt(mu + alpha * mu ** 2)
    n = 1 / alpha
    d["p_cola_inferior"] = stats.nbinom.cdf(d["reportes"], n, n / (n + mu))
    d["posible_subregistro"] = d["p_cola_inferior"] < UMBRAL_COLA

    salida = d[["celda_h3", "alcaldia", "reportes", "esperado", "residuo_pearson", "p_cola_inferior", "factor_subregistro",
                "posible_subregistro"]].rename(columns={"reportes": "reportes_0311_ene_jul"})
    salida.to_parquet(cfg.ARCH_SUBREGISTRO, index=False)
    tabla = pd.concat([coef, coef_s], ignore_index=True)
    tabla.to_csv(cfg.ARCH_SESGO_COEF, index=False)

    print(f"Celdas en el modelo: {len(d):,} (pob >= 100 y con IDS); reportes *0311 ene a jul: {d.reportes.sum():,}")
    for nombre, t in [("*0311", coef), ("SACMEX", coef_s)]:
        print(f"\nBinomial negativa {nombre}: LR contra Poisson = {t.attrs['lr_sobredispersion']:,.0f} "
              f"(p = {t.attrs['p_sobredispersion']:.2g}); Pearson chi2/gl de Poisson = "
              f"{t.attrs['pearson_chi2_df_poisson']:.1f}")
        print(t[["termino", "irr", "irr_ic_inf", "irr_ic_sup", "valor_p"]].round(3).to_string(index=False))
    print(f"\nfactor_subregistro: min {d.factor_subregistro.min():.2f}, mediana {d.factor_subregistro.median():.2f}, "
          f"max {d.factor_subregistro.max():.2f}")
    print(f"Correlacion entre ids y pct_sin_internet: {np.corrcoef(d.ids, d.pct_sin_internet)[0, 1]:.2f}")
    print(f"Celdas con posible subregistro (P(Y <= obs) < {UMBRAL_COLA}): {int(d.posible_subregistro.sum())}")
    print(f"Guardado {cfg.ARCH_SUBREGISTRO.relative_to(cfg.RAIZ)} y {cfg.ARCH_SESGO_COEF.relative_to(cfg.RAIZ)}")


if __name__ == "__main__":
    main()
