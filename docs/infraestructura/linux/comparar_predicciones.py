"""Carga los modelos de data/processed/modelos/ (ajustados en otra computadora) y compara sus probabilidades de la
prueba con las de probabilidades_modelos.parquet. Lo corre dentro_del_contenedor.sh desde la raíz del repositorio."""
import json
import sys
import time

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, "src")
import modelos as M  # noqa: E402

t0 = time.perf_counter()
df = M.cargar_tabla()
variables = json.loads((M.DIR_MODELOS / "mejor_modelo.json").read_text(encoding="utf-8"))["variables"]
prob = pd.read_parquet(M.ARCH_PROBABILIDADES)
prueba = prob[prob["conjunto"] == "prueba"]
x = prueba[["celda_h3", "fecha", "p_arbol_entropia", "p_random_forest", "p_lightgbm"]].merge(
    df, on=["celda_h3", "fecha"], how="left", validate="one_to_one")
print(f"tabla de prueba: {len(x):,} filas y {len(variables)} variables ({time.perf_counter() - t0:.0f} s)")
for n in ["arbol_entropia", "random_forest", "lightgbm"]:
    t1 = time.perf_counter()
    m = joblib.load(M.DIR_MODELOS / f"{n}.joblib")
    p = m.predict_proba(x[variables])[:, 1]
    d = np.abs(p - x[f"p_{n}"].to_numpy())
    print(f"{n}: diferencia máxima con lo guardado {d.max():.1e} ({time.perf_counter() - t1:.0f} s)")
