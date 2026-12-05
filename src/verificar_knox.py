"""Verificacion independiente de src/knox.py (fuerza bruta, sin el tensor fino).

1. Conteo observado de varias celdas recalculado par por par.
2. Una permutacion recalculada a mano con la misma semilla.
3. Bandas = diferencia de acumulados.
4. Benjamini-Hochberg contra statsmodels.
5. Simulacion sin interaccion: con las horas de los encharcamientos barajadas dentro del mes, la razon debe ser ~1
   y casi ninguna celda significativa.
Uso: python src/verificar_knox.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import knox as K  # noqa: E402
import config as cfg  # noqa: E402
from statsmodels.stats.multitest import multipletests  # noqa: E402

t = pd.read_csv(cfg.ARCH_KNOX)
ench, fallas = K.eventos()
p = K.pares(ench, fallas)
te, tf = ench["horas"].to_numpy(), fallas["horas"].to_numpy()
pi, pj, d = p["i"].to_numpy(), p["j"].to_numpy(), p["d_recta"].to_numpy()
fallo = []


def bruto(tiempos, dist, h, sentido):
    delta = tf[pj] - tiempos[pi]
    ok = (d <= dist) & (np.abs(delta) <= h) & (delta != 0)
    return int((ok & ((delta > 0) if sentido == "despues" else (delta < 0))).sum())


# 1. observados
for dist, h, sentido in [(100, 1, "despues"), (500, 72, "despues"), (500, 72, "antes"), (2000, 168, "despues"),
                         (250, 24, "antes"), (1000, 6, "despues")]:
    o = bruto(te, dist, h, sentido)
    f = t[(t.tipo == "acumulado") & (t.metodo == "recta") & (t.sentido == sentido) & (t.distancia_m == dist)
          & (t.desfase_h == h)]["observado"].iloc[0]
    print(f"observado recta {sentido} <= {dist} m <= {h} h: bruto {o}, knox.csv {f}")
    if o != f:
        fallo.append(f"observado {dist} {h} {sentido}")

# 2. una permutacion con la misma semilla: el promedio de 999 debe coincidir con 'esperado'
perms = K.permutaciones_por_mes(ench["mes"].to_numpy(), K.N_PERMUTACIONES, K.SEMILLA)
for dist, h, sentido in [(500, 72, "despues"), (100, 24, "despues")]:
    vals = [bruto(te[perms[k]], dist, h, sentido) for k in range(K.N_PERMUTACIONES)]
    e = t[(t.tipo == "acumulado") & (t.metodo == "recta") & (t.sentido == sentido) & (t.distancia_m == dist)
          & (t.desfase_h == h)]["esperado"].iloc[0]
    print(f"esperado recta {sentido} <= {dist} m <= {h} h: bruto {np.mean(vals):.3f}, knox.csv {e:.3f}")
    if not np.isclose(np.mean(vals), e):
        fallo.append(f"esperado {dist} {h}")

# 3. bandas = diferencia de acumulados
ac = t[(t.tipo == "acumulado") & (t.metodo == "recta") & (t.sentido == "despues") & (t.desfase_h == 72)].set_index("distancia_m")["observado"]
bd = t[(t.tipo == "banda_distancia") & (t.metodo == "recta") & (t.sentido == "despues") & (t.desfase_h == 72)].set_index("distancia_m")["observado"]
ok_bandas = np.array_equal(bd.to_numpy(), np.diff(np.concatenate([[0], ac.to_numpy()])))
print(f"bandas de distancia = diferencias de acumulados: {ok_bandas}")
if not ok_bandas:
    fallo.append("bandas")

# 4. Benjamini-Hochberg
for (tipo, metodo), g in t.groupby(["tipo", "metodo"]):
    ref = multipletests(g["p_valor"], method="fdr_bh")[1]
    if not np.allclose(ref, g["p_ajustado"]):
        fallo.append(f"BH {tipo} {metodo}")
print(f"Benjamini-Hochberg igual a statsmodels en las {t.groupby(['tipo', 'metodo']).ngroups} tablas: "
      f"{not any(f.startswith('BH') for f in fallo)}")

# 5. sin interaccion: tiempos barajados dentro del mes -> razon ~ 1
rng = np.random.default_rng(7)
te_nulo = te.copy()
for m in np.unique(ench["mes"]):
    g = np.where(ench["mes"].to_numpy() == m)[0]
    te_nulo[g] = te[rng.permutation(g)]
ench_nulo = ench.assign(horas=te_nulo)
c = K.conteos_permutados(ench_nulo, fallas, p, np.full(len(p), np.inf), 199)
O_b, E_b = K.bootstrap(c["obs_ench"], c["esp_ench"], 199)
tn = K.construir_tabla(c, O_b, E_b)
s = tn[(tn.tipo == "acumulado") & (tn.metodo == "recta")]
print(f"sin interaccion: razon mediana {s.razon_oe.median():.3f}; celdas significativas {int(s.significativo.sum())} de {len(s)}")
if not (0.9 < s.razon_oe.median() < 1.1) or s.significativo.sum() > 5:
    fallo.append("simulacion sin interaccion")

print("\nVERIFICACION OK" if not fallo else f"\nFALLAS: {fallo}")
sys.exit(1 if fallo else 0)
