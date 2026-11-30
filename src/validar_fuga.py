"""S3 tarea 12 · Prueba automatica de que ninguna variable usa fechas futuras (criterio de hecho).

Para varias fechas de corte t elegidas al azar, recalcula todas las variables usando SOLO los eventos
con fecha <= t y comprueba que el renglon del dia t sea identico al de la tabla completa. Si alguna
variable cambiara, significaria que usa informacion posterior a t. Tambien comprueba que la variable
objetivo si cambie (es decir, que la prueba es capaz de detectar el uso del futuro).

Uso: python src/validar_fuga.py   (termina con codigo 1 si falla)
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from variables import calcular_variables  # noqa: E402

OBJETIVO = {"n_fallas_72h"}


def main(n_fechas: int = 8, semilla: int = 2023) -> int:
    hechos = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia", "fecha", "celda_h3", "nivel_ubicacion"])
    hechos["fecha"] = pd.to_datetime(hechos["fecha"])
    celdas = pd.read_parquet(cfg.ARCH_CELDAS, columns=["celda_h3"])
    fechas = pd.date_range(cfg.FECHA_INICIO, cfg.FECHA_FIN, freq="D")

    completo = calcular_variables(hechos, celdas, fechas)
    rng = np.random.default_rng(semilla)
    cortes = sorted(rng.choice(np.arange(10, len(fechas) - cfg.HORIZONTE_DIAS), size=n_fechas, replace=False))

    errores = []
    detecta_objetivo = False
    for j in cortes:
        t = fechas[j]
        truncado = calcular_variables(hechos[hechos["fecha"] <= t], celdas, fechas)
        for nombre, m in completo.items():
            a, b = m[:, j], truncado[nombre][:, j]
            iguales = np.allclose(a, b, equal_nan=True)
            if nombre in OBJETIVO:
                detecta_objetivo |= not iguales
            elif not iguales:
                errores.append(f"{t.date()} {nombre}")
        print(f"corte {t.date()}: {'ok' if not errores else 'FALLA'}")

    print(f"\nVariables revisadas: {len(completo) - len(OBJETIVO)} en {len(cortes)} fechas de corte")
    if not detecta_objetivo:
        print("AVISO: la variable objetivo no cambio al truncar; la prueba no esta detectando el futuro")
        return 1
    if errores:
        print("FALLA: estas variables usan informacion posterior a t:\n  " + "\n  ".join(errores))
        return 1
    print("OK: ninguna variable usa fechas posteriores a t (y la objetivo si, como debe ser)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
