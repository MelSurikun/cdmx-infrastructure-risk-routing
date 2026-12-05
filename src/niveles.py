"""S4 tarea 19 · Niveles de riesgo por temporada (seca y lluvias) para el ruteo y la app.

Parte de p_mejor de data/processed/probabilidades_modelos.parquet (t17, LightGBM): la prediccion fuera de muestra de
febrero a julio (validacion mensual: cada mes con un modelo entrenado solo con los meses anteriores) y la de la prueba
(agosto a diciembre, modelo entrenado de enero a julio).

Problema que resuelve: los cortes fijados en julio (notebook 05 y niveles provisionales de src/ruteo.py) se
desplazan en la prueba. La probabilidad media baja menos que la tasa real de agosto a diciembre, asi que con los
cortes de julio el porcentaje de celdas-dia en alto + critico cae de 15% en agosto a 9% en diciembre.

Metodo
    temporada   lluvias = meses de cfg.MESES_LLUVIA (junio a septiembre); seca = el resto
    cortes      los de src/metricas.py (critico 5%, alto 10%, medio 25%, bajo 60%), fijados en la validacion de cada
                temporada: seca con febrero, marzo y mayo (sin abril, por el hueco de datos); lluvias con junio y
                julio. Cada dia se clasifica con los cortes de su temporada
    validez     la tasa real de fallas sube de forma monotona de bajo a critico en la prueba, en total y en cada
                temporada (metricas.tabla_niveles)

Por que temporada y no escenario: al modelo casi no le importa la temporada como variable (si a un dia de la prueba
se le cambia temporada_lluvias, la probabilidad cambia a lo mas 0.006 en el 95% de las celdas-dia): el efecto de la
lluvia ya entra por los encharcamientos recientes. Por eso predicciones.parquet trae un solo nivel por celda y dia
(columna 'temporada', no 'escenario') y src/ruteo.py lo usa en sus tres escenarios; lo que cambia entre escenarios
es el peligro del Atlas (lluvia) y el bloqueo cerca de encharcamientos con el radio y la ventana de Knox.

Salidas
    data/processed/predicciones.parquet   celda_h3, fecha, conjunto, temporada, p, nivel (febrero a diciembre)
    data/processed/niveles_cortes.json    cortes por temporada, meses con que se fijaron y validez en la prueba
    data/processed/niveles_tabla.csv      tasa real por nivel en la prueba (total y por temporada)
    docs/figuras/niveles_1_tasa_real.png, niveles_2_por_mes.png

Uso: python src/niveles.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import metricas as M  # noqa: E402

ARCH_PROBABILIDADES = cfg.DIR_PROCESSED / "probabilidades_modelos.parquet"
ARCH_PREDICCIONES = cfg.DIR_PROCESSED / "predicciones.parquet"
ARCH_CORTES = cfg.DIR_PROCESSED / "niveles_cortes.json"
ARCH_TABLA = cfg.DIR_PROCESSED / "niveles_tabla.csv"

MES_HUECO = 4                      # abril: hueco de datos de la fuente, fuera de los cortes
ALTO_CRITICO = ["alto", "critico"]


def cargar() -> pd.DataFrame:
    p = pd.read_parquet(ARCH_PROBABILIDADES,
                        columns=["celda_h3", "fecha", "conjunto", "y", "n_fallas_72h", "p_mejor"])
    p["fecha"] = pd.to_datetime(p["fecha"])
    p["mes"] = p["fecha"].dt.month
    p["temporada"] = np.where(p["mes"].isin(cfg.MESES_LLUVIA), "lluvias", "seca")
    return p.rename(columns={"p_mejor": "p"})


def fijar_cortes(p: pd.DataFrame) -> dict:
    """Cortes de cada temporada con la validacion de esa temporada (sin el mes del hueco)."""
    val = p[(p["conjunto"] == "validacion") & (p["mes"] != MES_HUECO)]
    cortes = {}
    for temp, g in val.groupby("temporada"):
        cortes[temp] = {"cortes": M.cortes_niveles(g["p"]).round(6).tolist(),
                        "meses_validacion": sorted(int(m) for m in g["mes"].unique()),
                        "celdas_dia": int(len(g))}
    return cortes


def asignar(p: pd.DataFrame, cortes: dict) -> pd.Categorical:
    nivel = pd.Series(pd.NA, index=p.index, dtype="object")
    for temp, c in cortes.items():
        m = p["temporada"] == temp
        nivel[m] = M.asignar_niveles(p.loc[m, "p"], c["cortes"]).astype(str)
    return pd.Categorical(nivel, categories=M.NIVELES, ordered=True)


def validez(prueba: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Tasa real por nivel en la prueba, en total y por temporada; monotonia y recall en alto + critico."""
    tablas, resumen = [], {}
    for nombre, g in [("total", prueba)] + list(prueba.groupby("temporada")):
        t, mono = M.tabla_niveles(g["y"], g["nivel"])
        tablas.append(t.reset_index().assign(grupo=nombre))
        ac = g["nivel"].isin(ALTO_CRITICO)
        resumen[nombre] = {"monotona": mono,
                           "recall_alto_critico": round(float(g.loc[ac, "y"].sum() / g["y"].sum()), 4),
                           "pct_celdas_dia_alto_critico": round(float(100 * ac.mean()), 2),
                           "tasa_real_por_nivel": t["tasa_real"].round(4).tolist()}
    return pd.concat(tablas, ignore_index=True), resumen


def por_mes(p: pd.DataFrame, cortes: dict) -> pd.DataFrame:
    """% de celdas-dia en alto + critico por mes de la prueba: cortes por temporada contra los de julio."""
    prueba = p[p["conjunto"] == "prueba"]
    julio = M.cortes_niveles(p.loc[(p["conjunto"] == "validacion") & (p["mes"] == 7), "p"])
    con_julio = pd.Series(M.asignar_niveles(prueba["p"], julio).astype(str), index=prueba.index)
    return pd.DataFrame({
        "por_temporada": 100 * prueba["nivel"].isin(ALTO_CRITICO).groupby(prueba["mes"]).mean(),
        "cortes_de_julio": 100 * con_julio.isin(ALTO_CRITICO).groupby(prueba["mes"]).mean(),
        "tasa_real": 100 * prueba.groupby("mes")["y"].mean(),
    })


def figuras(tabla: pd.DataFrame, mensual: pd.DataFrame) -> list[Path]:
    import matplotlib.pyplot as plt
    from estilo_graficas import COLOR_NIVEL, SERIES, TEXTO_SECUNDARIO, aplicar_estilo, guardar

    aplicar_estilo()
    rutas = []
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    for ax, grupo in zip(axes, ["seca", "lluvias"]):
        t = tabla[tabla["grupo"] == grupo]
        b = ax.bar([n.replace("critico", "crítico") for n in t["nivel"].astype(str)], 100 * t["tasa_real"],
                   color=[COLOR_NIVEL[n] for n in t["nivel"].astype(str)], width=0.7, edgecolor="white")
        ax.bar_label(b, labels=[f"{100 * v:.0f}%" for v in t["tasa_real"]], padding=2, fontsize=8,
                     color=TEXTO_SECUNDARIO)
        meses = "octubre a diciembre" if grupo == "seca" else "agosto y septiembre"
        ax.set_title(f"Temporada {grupo} ({meses})")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("celdas-día con falla en las 72 h siguientes (%)")
    fig.suptitle("Tasa real de fallas por nivel de riesgo en la prueba", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout()
    rutas.append(guardar(fig, "niveles_1_tasa_real"))
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.4))
    etiquetas = ["ago", "sep", "oct", "nov", "dic"]
    ax.plot(etiquetas, mensual["cortes_de_julio"], marker="o", color=SERIES[1], label="cortes de julio (provisional)")
    ax.plot(etiquetas, mensual["por_temporada"], marker="o", color=SERIES[0], label="cortes por temporada (t19)")
    ax.axhline(15, color=TEXTO_SECUNDARIO, linewidth=1, linestyle="--")
    ax.text(3.5, 14.6, "15% de diseño", ha="center", va="top", fontsize=8, color=TEXTO_SECUNDARIO)
    ax.set_ylim(0, 22)
    ax.set_ylabel("celdas-día en alto + crítico (%)")
    ax.set_title("Con los cortes de julio, alto + crítico se encoge mes a mes")
    ax.legend(loc="lower left")
    fig.tight_layout()
    rutas.append(guardar(fig, "niveles_2_por_mes"))
    plt.close(fig)
    return rutas


def main() -> None:
    p = cargar()
    cortes = fijar_cortes(p)
    p["nivel"] = asignar(p, cortes)
    prueba = p[p["conjunto"] == "prueba"]
    tabla, resumen = validez(prueba)
    mensual = por_mes(p, cortes)

    print("Cortes por temporada (fijados en la validacion, sin abril):")
    for temp, c in cortes.items():
        print(f"  {temp:8s} {np.round(c['cortes'], 3).tolist()}  meses {c['meses_validacion']}")
    print("\nValidez en la prueba (agosto a diciembre):")
    for nombre, r in resumen.items():
        print(f"  {nombre:8s} monotona {r['monotona']}; tasa real bajo a critico {r['tasa_real_por_nivel']}; "
              f"recall alto + critico {r['recall_alto_critico']:.3f}; {r['pct_celdas_dia_alto_critico']}% de "
              f"celdas-dia en alto + critico")
    print("\n% de celdas-dia en alto + critico por mes de la prueba:")
    print(mensual.round(1).to_string())

    salida = p[["celda_h3", "fecha", "conjunto", "temporada", "p", "nivel"]].copy()
    salida["nivel"] = salida["nivel"].astype(str)
    salida.to_parquet(ARCH_PREDICCIONES, index=False)
    tabla.to_csv(ARCH_TABLA, index=False)
    ARCH_CORTES.write_text(json.dumps({
        "fuente": "p_mejor de probabilidades_modelos.parquet (t17)",
        "proporciones": {"critico": 0.05, "alto": 0.10, "medio": 0.25, "bajo": 0.60},
        "cortes": cortes, "validez_prueba": resumen,
        "pct_alto_critico_por_mes": mensual.round(2).to_dict(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    rutas = figuras(tabla, mensual)

    ok = all(r["monotona"] for r in resumen.values())
    print(f"\nGuardado {ARCH_PREDICCIONES.relative_to(cfg.RAIZ)} ({len(salida):,} filas), "
          f"{ARCH_CORTES.relative_to(cfg.RAIZ)}, {ARCH_TABLA.relative_to(cfg.RAIZ)} y "
          f"{', '.join(r.name for r in rutas)}")
    print("VALIDEZ OK: la tasa real sube de bajo a critico en total y en cada temporada" if ok
          else "VALIDEZ FALLA: revisar la tabla por nivel")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
