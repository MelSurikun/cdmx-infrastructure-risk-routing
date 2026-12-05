"""S5 tarea 22 · Evaluacion del ruteo con el CE5 de la Practica 01.

CE5: "Exposicion mediana de la ruta propuesta en una muestra de pares de origen y destino en dias con encharcamientos.
Menor que la de alternativas aleatorias con el mismo desvio, con un desvio mediano de 15% o menos."

Diseno (fijado antes de la corrida completa)
    dias        los de la prueba (agosto a diciembre de 2023) con al menos un encharcamiento con coordenada
    pares       N_PARES origenes y destinos por dia: nodos de la red al azar, de 3 a 15 km en linea recta
    rutas       corta (lambda = 0); propuesta con los niveles del dia y lambda de 0.25 a 4 (frontera del OT6);
                placebo: las mismas lambda (0.5, 1, 2 y 4) con los niveles del dia barajados entre celdas (cada nivel
                conserva su numero de celdas, pero en lugares al azar), N_PLACEBOS mapas por dia. El placebo gasta un
                desvio parecido sin saber donde estan las fallas; la diferencia con la propuesta es lo que aporta el
                modelo. Ademas, la ruta del escenario de encharcamiento de src/ruteo.py con lambda = 1
    exposicion  principal (realizada, fuera de muestra): fallas objetivo con coordenada (nivel 1) reportadas de t+1
                a t+3 a <= 100 m de la ruta ("exposicion historica" del OT6 medida con lo que paso despues del dia t).
                Secundaria: fraccion del largo de la ruta en celdas con falla real de t+1 a t+3 (y = 1, la misma
                variable objetivo del modelo). Tambien: exposicion predicha (peso del nivel por metro) y
                encharcamientos reales de t+1 a t+3 a <= 100 m y a <= el radio de Knox (el plan pide el % de rutas
                que los esquivan)
    pareo       para cada dia, par y lambda, los placebos con desvio a +-3 puntos del de la propuesta (si no hay, el
                mas cercano); su exposicion es la mediana de esos placebos
Regla de decision
    lambda principal = 1. Cumple el CE5 si el desvio mediano de la propuesta es <= 15%, su exposicion mediana es <= la
    de los placebos pareados y la diferencia promedio por par (propuesta - placebo) tiene IC del 95% (bootstrap de
    dias) por debajo de 0. Las lambda 0.5, 2 y 4 se reportan con la misma regla y con la prueba de Wilcoxon de una
    cola ajustada por Holm sobre las cuatro lambda; la medida secundaria, con la misma regla, como apoyo.

Salidas (data/processed/):
    evaluacion_ruteo.parquet   una fila por dia, par y ruta
    evaluacion_ruteo.json      resumen del CE5 por lambda, rutas que esquivan encharcamientos y frontera del OT6

Uso: python src/evaluar_ruteo.py            (unos 40 minutos)
     python src/evaluar_ruteo.py --rapido   (5 dias y 3 placebos, para probar)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import wilcoxon

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import ruteo as R  # noqa: E402

ARCH_EVALUACION = cfg.DIR_PROCESSED / "evaluacion_ruteo.parquet"
ARCH_RESUMEN = cfg.DIR_PROCESSED / "evaluacion_ruteo.json"
SEMILLA = 2023
N_PARES = 10
N_PLACEBOS = 8
LAMBDA_PRINCIPAL = 1.0
LAMBDAS = (0.25, 0.5, 1.0, 2.0, 4.0)          # frontera
LAMBDAS_CE5 = (0.5, 1.0, 2.0, 4.0)            # con placebo
RADIO_EXPOSICION = 100.0                      # m
DIST_MIN, DIST_MAX = 3000.0, 15000.0
TOLERANCIA_DESVIO = 3.0                       # puntos porcentuales
DESVIO_MAXIMO = 15.0                          # % (CE5)
N_BOOTSTRAP = 2000
MEDIDAS = {"fallas_100m": "fallas reales de t+1 a t+3 a <= 100 m de la ruta",
           "fraccion_celdas_con_falla": "fraccion del largo de la ruta en celdas con falla real de t+1 a t+3"}


def eventos_con_coordenada(familias: list[str]) -> pd.DataFrame:
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia", "fecha", "nivel_ubicacion", "lat_ubic", "lon_ubic"])
    h = h[h["familia"].isin(familias) & (h["nivel_ubicacion"] == 1) & h["lat_ubic"].notna()].copy()
    h["fecha"] = pd.to_datetime(h["fecha"])
    h["x"], h["y"] = R._A_METROS.transform(h["lon_ubic"].to_numpy(), h["lat_ubic"].to_numpy())
    return h[["fecha", "familia", "x", "y"]].reset_index(drop=True)


def incidencia(red: R.Red, xy: np.ndarray, radio: float) -> sparse.csr_matrix:
    """Matriz eventos x aristas: 1 si la arista pasa a <= radio del evento."""
    filas, cols = [], []
    for k, puntos in enumerate(red.arbol_muestras.query_ball_point(xy, r=radio) if len(xy) else []):
        if puntos:
            a = np.unique(red.arista_muestra[np.asarray(puntos, dtype=np.int64)])
            filas.append(np.full(len(a), k)); cols.append(a)
    if not filas:
        return sparse.csr_matrix((len(xy), len(red.largo)))
    f, c = np.concatenate(filas), np.concatenate(cols)
    return sparse.csr_matrix((np.ones(len(f)), (f, c)), shape=(len(xy), len(red.largo)))


def eventos_en_ruta(A: sparse.csr_matrix, aristas: np.ndarray) -> int:
    """Cuantos eventos distintos quedan cerca de alguna arista de la ruta."""
    if A.shape[0] == 0:
        return 0
    mascara = np.zeros(A.shape[1])
    mascara[aristas] = 1.0
    return int((A @ mascara > 0).sum())


def riesgo_por_arista(red: R.Red, riesgo_celda: np.ndarray) -> np.ndarray:
    return np.where(red.celda >= 0, riesgo_celda[np.maximum(red.celda, 0)], 0.0)


def objetivo_por_dia(red: R.Red) -> pd.DataFrame:
    """y (falla de t+1 a t+3) de cada celda y dia, columnas en el orden de red.celdas (NaN sin dato)."""
    y = pd.read_parquet(R.ARCH_PROBABILIDADES, columns=["celda_h3", "fecha", "y"])
    y["fecha"] = pd.to_datetime(y["fecha"])
    return y.pivot(index="fecha", columns="celda_h3", values="y").reindex(columns=red.celdas)


def dias_con_encharcamiento(red: R.Red) -> list[pd.Timestamp]:
    e = red.encharcamientos
    d = e.loc[(e["fecha_hora"] >= "2023-08-01") & (e["fecha_hora"] < "2023-12-29"), "fecha_hora"].dt.normalize()
    return sorted(d.unique())


def pares_od(red: R.Red, rng: np.random.Generator, n: int) -> list[tuple[int, int]]:
    salida = []
    while len(salida) < n:
        o, d = rng.integers(0, len(red.nodos), size=2)
        if DIST_MIN <= np.hypot(*(red.xy_nodos[o] - red.xy_nodos[d])) <= DIST_MAX:
            salida.append((int(o), int(d)))
    return salida


def evaluar(red: R.Red, dias: list, n_pares: int = N_PARES, n_placebos: int = N_PLACEBOS,
            semilla: int = SEMILLA, verbose: bool = True) -> pd.DataFrame:
    rng = np.random.default_rng(semilla)
    fallas = eventos_con_coordenada(cfg.FAMILIAS_OBJETIVO)
    ench = eventos_con_coordenada([cfg.FAMILIA_PRIMARIA])
    y_dia = objetivo_por_dia(red)
    radio_knox = float(red.knox["radio_m"])
    filas = []
    t0 = time.perf_counter()
    for n_dia, fecha in enumerate(dias):
        fecha = pd.Timestamp(fecha)
        ventana = lambda e: e[(e["fecha"] > fecha) & (e["fecha"] <= fecha + pd.Timedelta(days=cfg.HORIZONTE_DIAS))]
        fallas_fut, ench_fut = ventana(fallas), ventana(ench)
        A = incidencia(red, fallas_fut[["x", "y"]].to_numpy(), RADIO_EXPOSICION)
        B_cerca = incidencia(red, ench_fut[["x", "y"]].to_numpy(), R.RADIO_BLOQUEO)
        B_knox = incidencia(red, ench_fut[["x", "y"]].to_numpy(), radio_knox)
        y_arista = riesgo_por_arista(red, np.nan_to_num(y_dia.loc[fecha].to_numpy(dtype=float)))
        niv = R.niveles_del_dia(red, fecha)
        riesgo_celda = niv["riesgo"].to_numpy()
        con_dato = np.where(niv["nivel"].to_numpy() != "sin_dato")[0]
        riesgo_real = riesgo_por_arista(red, riesgo_celda)
        placebos = []
        for _ in range(n_placebos):
            rc = riesgo_celda.copy()
            rc[con_dato] = rng.permutation(rc[con_dato])
            placebos.append(riesgo_por_arista(red, rc))
        r_ench = R.riesgo_aristas(red, fecha, "encharcamiento")
        costo_ench = np.where(r_ench["bloqueadas"], R.GRANDE, red.largo * (1 + LAMBDA_PRINCIPAL * r_ench["riesgo"]))
        pares = pares_od(red, rng, n_pares)
        cortas = [a for a, _ in R._caminos(red, red.largo, pares)]
        largo_corta = [float(red.largo[a].sum()) for a in cortas]

        def rutas(costo):
            # la ruta corta, con este costo, es una cota del costo optimo de cada par
            return [a for a, _ in R._caminos(red, costo, pares, [costo[a].sum() for a in cortas])]

        def fila(k, ruta, lam, aristas, riesgo_mapa, **extra):
            largo = red.largo[aristas]
            total = max(float(largo.sum()), 1e-9)
            return {"fecha": fecha, "par": k, "origen": pares[k][0], "destino": pares[k][1],
                    "fallas_t1_t3": len(fallas_fut), "encharcamientos_t1_t3": len(ench_fut),
                    "encharcamientos_activos": int(r_ench["encharcamientos_activos"]),
                    "ruta": ruta, "lambda": lam, "longitud_m": float(largo.sum()),
                    "desvio_pct": 100 * (float(largo.sum()) / largo_corta[k] - 1),
                    "exposicion_predicha": float((largo * riesgo_real[aristas]).sum() / total),
                    "riesgo_usado": float((largo * riesgo_mapa[aristas]).sum() / total),
                    "fallas_100m": eventos_en_ruta(A, aristas),
                    "fraccion_celdas_con_falla": float((largo * y_arista[aristas]).sum() / total),
                    "encharcamientos_100m": eventos_en_ruta(B_cerca, aristas),
                    "encharcamientos_radio_knox": eventos_en_ruta(B_knox, aristas),
                    "metros_cerca_encharcamiento_activo": float(largo[r_ench["cerca_inundacion"][aristas]].sum()),
                    "cruza_bloqueo": bool(r_ench["bloqueadas"][aristas].any()), **extra}

        filas += [fila(k, "corta", 0.0, a, riesgo_real) for k, a in enumerate(cortas)]
        for lam in LAMBDAS:
            filas += [fila(k, "propuesta", lam, a, riesgo_real)
                      for k, a in enumerate(rutas(red.largo * (1 + lam * riesgo_real)))]
        filas += [fila(k, "escenario_encharcamiento", LAMBDA_PRINCIPAL, a, r_ench["riesgo"])
                  for k, a in enumerate(rutas(costo_ench))]
        for j, rp in enumerate(placebos):
            for lam in LAMBDAS_CE5:
                filas += [fila(k, "placebo", lam, a, rp, placebo=j)
                          for k, a in enumerate(rutas(red.largo * (1 + lam * rp)))]
        if verbose:
            print(f"  {n_dia + 1}/{len(dias)} {fecha.date()}: {len(fallas_fut)} fallas y {len(ench_fut)} "
                  f"encharcamientos en t+1 a t+3 ({time.perf_counter() - t0:.0f} s)", flush=True)
    ev = pd.DataFrame(filas)
    ev["fallas_100m_km"] = ev["fallas_100m"] / (ev["longitud_m"] / 1000)
    return ev


def _ic_bootstrap_dias(dif: pd.Series, dias: np.ndarray, n: int = N_BOOTSTRAP, semilla: int = SEMILLA):
    """IC del 95% de la diferencia promedio por par, remuestreando dias completos (los pares de un dia comparten
    lluvia y fallas; no son independientes)."""
    rng = np.random.default_rng(semilla)
    grupos = [g.to_numpy() for _, g in dif.groupby(dias)]
    medias = [np.concatenate([grupos[i] for i in rng.integers(0, len(grupos), size=len(grupos))]).mean()
              for _ in range(n)]
    return float(np.percentile(medias, 2.5)), float(np.percentile(medias, 97.5))


def holm(p: list[float]) -> list[float]:
    orden = np.argsort(p)
    m = len(p)
    ajust = np.empty(m)
    acumulado = 0.0
    for rango, i in enumerate(orden):
        acumulado = max(acumulado, min(1.0, (m - rango) * p[i]))
        ajust[i] = acumulado
    return ajust.tolist()


def comparar_lambda(ev: pd.DataFrame, lam: float, medida: str = "fallas_100m") -> tuple[dict, pd.DataFrame]:
    """Propuesta contra placebos pareados por desvio (y contra la corta) en una medida de exposicion realizada."""
    clave = ["fecha", "par"]
    prop = ev[(ev["ruta"] == "propuesta") & (ev["lambda"] == lam)].set_index(clave)
    corta = ev[ev["ruta"] == "corta"].set_index(clave)
    plac = ev[(ev["ruta"] == "placebo") & (ev["lambda"] == lam)]
    pareados = []
    for (fecha, par), g in plac.groupby(clave):
        d = prop.loc[(fecha, par), "desvio_pct"]
        cerca = g[(g["desvio_pct"] - d).abs() <= TOLERANCIA_DESVIO]
        if cerca.empty:
            cerca = g.loc[[(g["desvio_pct"] - d).abs().idxmin()]]
        pareados.append({"fecha": fecha, "par": par, "placebos_pareados": len(cerca),
                         "desvio_placebo": float(cerca["desvio_pct"].median()),
                         "placebo": float(cerca[medida].median())})
    comp = prop[["desvio_pct", medida, "exposicion_predicha"]].rename(columns={medida: "propuesta"})
    comp = comp.join(pd.DataFrame(pareados).set_index(clave))
    comp = comp.join(corta[[medida]].rename(columns={medida: "corta"}))
    comp["dif"] = comp["propuesta"] - comp["placebo"]
    comp["dif_corta"] = comp["propuesta"] - comp["corta"]
    dias = comp.index.get_level_values("fecha").to_numpy()
    ic = _ic_bootstrap_dias(comp["dif"], dias)
    ic_corta = _ic_bootstrap_dias(comp["dif_corta"], dias)
    no_cero = comp["dif"] != 0
    p = float(wilcoxon(comp.loc[no_cero, "dif"], alternative="less").pvalue) if no_cero.sum() > 10 else 1.0
    desvio = float(comp["desvio_pct"].median())
    r4 = lambda x: round(float(x), 4)
    res = {"medida": medida, "lambda": lam, "pares": int(len(comp)),
           "desvio_mediano_pct": round(desvio, 2), "desvio_p90_pct": round(float(comp["desvio_pct"].quantile(0.9)), 2),
           "desvio_mediano_placebo_pct": round(float(comp["desvio_placebo"].median()), 2),
           "placebos_pareados_mediana": float(comp["placebos_pareados"].median()),
           "mediana_propuesta": r4(comp["propuesta"].median()), "mediana_placebo": r4(comp["placebo"].median()),
           "mediana_corta": r4(comp["corta"].median()),
           "promedio_propuesta": r4(comp["propuesta"].mean()), "promedio_placebo": r4(comp["placebo"].mean()),
           "promedio_corta": r4(comp["corta"].mean()),
           "dif_promedio_placebo": r4(comp["dif"].mean()), "ic95_dif_placebo": [r4(ic[0]), r4(ic[1])],
           "dif_promedio_corta": r4(comp["dif_corta"].mean()), "ic95_dif_corta": [r4(ic_corta[0]), r4(ic_corta[1])],
           "pct_pares_menor_que_placebo": round(100 * float((comp["dif"] < 0).mean()), 1),
           "pct_pares_mayor_que_placebo": round(100 * float((comp["dif"] > 0).mean()), 1),
           "wilcoxon_p": p}
    res["cumple"] = bool(desvio <= DESVIO_MAXIMO and res["mediana_propuesta"] <= res["mediana_placebo"]
                         and ic[1] < 0)
    return res, comp.reset_index()


def resumir(ev: pd.DataFrame) -> dict:
    por_medida = {}
    for medida in MEDIDAS:
        filas = [comparar_lambda(ev, lam, medida)[0] for lam in LAMBDAS_CE5]
        for r, p in zip(filas, holm([r["wilcoxon_p"] for r in filas])):
            r["wilcoxon_p_holm"] = p
        por_medida[medida] = filas
    principal = next(r for r in por_medida["fallas_100m"] if r["lambda"] == LAMBDA_PRINCIPAL)
    secundaria = next(r for r in por_medida["fraccion_celdas_con_falla"] if r["lambda"] == LAMBDA_PRINCIPAL)
    clave = ["fecha", "par"]
    # Encharcamientos reales de t+1 a t+3: % de rutas que no pasan cerca de ninguno
    sel = ev[(ev["encharcamientos_t1_t3"] > 0) & (ev["ruta"] != "placebo") & ev["lambda"].isin([0.0, LAMBDA_PRINCIPAL])]
    esquivan = {}
    for col, nombre in (("encharcamientos_100m", "a_100m"), ("encharcamientos_radio_knox", "a_radio_knox")):
        esquivan[nombre] = {r: round(100 * float((g[col] == 0).mean()), 1) for r, g in sel.groupby("ruta")}
    esquivan["pares"] = int((sel["ruta"] == "corta").sum())
    corta = ev[ev["ruta"] == "corta"].set_index(clave)
    esc = ev[ev["ruta"] == "escenario_encharcamiento"].set_index(clave)
    escenario = {"desvio_mediano_pct": round(float(esc["desvio_pct"].median()), 2),
                 "fallas_promedio": round(float(esc["fallas_100m"].mean()), 3),
                 "fallas_promedio_corta": round(float(corta["fallas_100m"].mean()), 3),
                 "metros_cerca_activos_promedio": round(float(esc["metros_cerca_encharcamiento_activo"].mean()), 1),
                 "metros_cerca_activos_promedio_corta": round(float(corta["metros_cerca_encharcamiento_activo"].mean()), 1),
                 "pct_pares_con_metros_cerca_corta": round(100 * float((corta["metros_cerca_encharcamiento_activo"] > 0).mean()), 1),
                 "pct_pares_con_metros_cerca": round(100 * float((esc["metros_cerca_encharcamiento_activo"] > 0).mean()), 1),
                 "pct_cruza_bloqueo": round(100 * float(esc["cruza_bloqueo"].mean()), 1),
                 "pct_cruza_bloqueo_corta": round(100 * float(corta["cruza_bloqueo"].mean()), 1)}
    frontera = (ev[ev["ruta"].isin(["corta", "propuesta"])].groupby("lambda")
                .agg(desvio_mediano=("desvio_pct", "median"), desvio_p90=("desvio_pct", lambda x: x.quantile(0.9)),
                     exposicion_predicha=("exposicion_predicha", "mean"), fallas_100m=("fallas_100m", "mean"),
                     fallas_100m_km=("fallas_100m_km", "mean"),
                     fraccion_celdas_con_falla=("fraccion_celdas_con_falla", "mean")).round(4).reset_index())
    return {"dias": int(ev["fecha"].nunique()), "pares": int((ev["ruta"] == "corta").sum()),
            "placebos_por_dia": int(ev.loc[ev["ruta"] == "placebo", "placebo"].nunique()),
            "radio_exposicion_m": RADIO_EXPOSICION, "tolerancia_desvio_pp": TOLERANCIA_DESVIO,
            "lambda_principal": LAMBDA_PRINCIPAL, "medidas": MEDIDAS,
            "cumple_ce5": principal["cumple"], "cumple_con_medida_secundaria": secundaria["cumple"],
            "ce5_por_lambda": por_medida["fallas_100m"], "secundaria_por_lambda": por_medida["fraccion_celdas_con_falla"],
            "regla": ("lambda 1: desvio mediano <= 15%, mediana de fallas <= la del placebo pareado y diferencia "
                      "promedio con IC95 < 0; las demas lambda y la medida secundaria con la misma regla y Wilcoxon "
                      "ajustado por Holm"),
            "esquivan_encharcamientos_futuros_pct": esquivan, "escenario_encharcamiento": escenario,
            "frontera": frontera.to_dict(orient="records")}


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--rapido", action="store_true", help="5 dias y 3 placebos (prueba)")
    args = a.parse_args()
    t0 = time.perf_counter()
    red = R.cargar_red()
    dias = dias_con_encharcamiento(red)
    print(f"Red cargada ({time.perf_counter() - t0:.0f} s); niveles: {red.fuente_niveles}; "
          f"Knox: radio {red.knox['radio_m']} m, ventana {red.knox['ventana_h']} h")
    print(f"Dias de la prueba con encharcamientos: {len(dias)}", flush=True)
    if args.rapido:
        dias = dias[:5]
    ev = evaluar(red, dias, n_placebos=3 if args.rapido else N_PLACEBOS)
    ev.to_parquet(ARCH_EVALUACION, index=False)
    res = resumir(ev)
    res["fuente_niveles"] = red.fuente_niveles
    ARCH_RESUMEN.write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    columnas = ["lambda", "desvio_mediano_pct", "desvio_mediano_placebo_pct", "mediana_propuesta", "mediana_placebo",
                "mediana_corta", "promedio_propuesta", "promedio_placebo", "dif_promedio_placebo", "ic95_dif_placebo",
                "pct_pares_menor_que_placebo", "pct_pares_mayor_que_placebo", "wilcoxon_p_holm", "cumple"]
    for clave in ("ce5_por_lambda", "secundaria_por_lambda"):
        print(f"\n{clave}:")
        print(pd.DataFrame(res[clave])[columnas].to_string(index=False))
    print(json.dumps({k: res[k] for k in ("cumple_ce5", "cumple_con_medida_secundaria",
                                           "esquivan_encharcamientos_futuros_pct", "escenario_encharcamiento")},
                     indent=2, ensure_ascii=False))
    print(pd.DataFrame(res["frontera"]).to_string(index=False))
    print(f"Guardado {ARCH_EVALUACION.relative_to(cfg.RAIZ)} y {ARCH_RESUMEN.relative_to(cfg.RAIZ)} "
          f"({time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    main()
