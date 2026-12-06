"""Verificacion independiente de src/ruteo.py (t21), contra networkx sobre el grafo original de osmnx.

1. Distancia mas corta: para pares al azar, el largo de la ruta de ruteo.py (lambda = 0) es igual al de
   networkx.shortest_path_length sobre el grafo de grafo.graphml (entre aristas paralelas, la mas corta).
2. Costo con riesgo: con lambda = 1 y los niveles de un dia, el costo total coincide con el de networkx usando el
   mismo costo por arista.
3. Continuidad: cada ruta empieza en el origen, termina en el destino y cada arista empieza donde acaba la anterior;
   el LineString del GeoJSON no tiene saltos de mas de 1 m.
4. Propiedades del GeoJSON: metros_por_nivel suma longitud_m; exposicion esta entre 0 y 1.
5. Bloqueos: en el escenario de encharcamiento, si existe una ruta sin calles bloqueadas, la ruta no cruza ninguna.
6. Errores claros: con el mismo punto como origen y destino, o con un punto fuera de la red vial, comparar() lanza
   ValueError con un mensaje que la app muestra como aviso (antes el primer caso era una division entre 0).
7. Perfiles de vehiculo (rediseno de la app, 2026-12-06):
   - perfil="coche" da la misma ruta y las mismas medidas que llamar sin perfil, en los tres escenarios;
   - en lluvia y encharcamiento la moto no pasa por pasos a desnivel (si hay ruta sin ellos); en seco si puede;
   - el camion no tiene calles bloqueadas por encharcamiento, y su costo con el x1.5 en calles residenciales
     coincide con el de networkx usando el mismo costo por arista;
   - los tramos de detalle=True suman la longitud de la ruta y sus indices caen dentro del LineString.
Uso: python src/verificar_ruteo.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402
import osmnx as ox  # noqa: E402
from pyproj import Geod  # noqa: E402

import config as cfg  # noqa: E402
import evaluar_ruteo as E  # noqa: E402
import ruteo as R  # noqa: E402

FECHA = "2023-08-21"
N_PARES = 8
fallas = []


def revisar(condicion: bool, texto: str) -> None:
    print(("  ok    " if condicion else "  FALLA ") + texto, flush=True)
    if not condicion:
        fallas.append(texto)


t0 = time.perf_counter()
red = R.cargar_red()
G = ox.load_graphml(cfg.ARCH_GRAFO)
H = nx.DiGraph()
for a, b, d in G.edges(data=True):
    w = float(d["length"])
    if not H.has_edge(a, b) or w < H[a][b]["w"]:
        H.add_edge(a, b, w=w)
print(f"Red de ruteo.py: {len(red.nodos):,} nodos y {len(red.largo):,} aristas; grafo de osmnx: "
      f"{G.number_of_nodes():,} nodos y {G.number_of_edges():,} aristas ({time.perf_counter() - t0:.0f} s)")
revisar(len(red.nodos) == G.number_of_nodes() and len(red.largo) == G.number_of_edges(),
        "ruteo.py carga todos los nodos y aristas del grafo")

niv = R.niveles_del_dia(red, FECHA)
riesgo = E.riesgo_por_arista(red, niv["riesgo"].to_numpy())
costo = red.largo * (1 + riesgo)
C = nx.DiGraph()
for k in range(len(red.largo)):
    a, b = int(red.u[k]), int(red.v[k])
    if not C.has_edge(a, b) or costo[k] < C[a][b]["w"]:
        C.add_edge(a, b, w=float(costo[k]))

geod = Geod(ellps="WGS84")
pares = E.pares_od(red, np.random.default_rng(11), N_PARES)
print(f"\n{N_PARES} pares al azar de 3 a 15 km; dia {FECHA}")
for o, d in pares:
    aristas, dist = R._camino(red, red.largo, o, d)
    largo = float(red.largo[aristas].sum())
    d_nx = nx.shortest_path_length(H, red.nodos[o], red.nodos[d], weight="w")
    continua = (red.u[aristas[0]] == o and red.v[aristas[-1]] == d
                and bool(np.all(red.v[aristas[:-1]] == red.u[aristas[1:]])))
    a1, c1 = R._camino(red, costo, o, d)
    c_nx = nx.shortest_path_length(C, o, d, weight="w")
    revisar(abs(largo - d_nx) < 1e-6 and abs(dist - largo) < 1e-6 and continua,
            f"par {o}->{d}: largo {largo:,.1f} m = networkx {d_nx:,.1f} m; continua {continua}")
    revisar(abs(c1 - c_nx) < 1e-6 and abs(float(costo[a1].sum()) - c1) < 1e-6,
            f"           costo lambda 1: {c1:,.1f} = networkx {c_nx:,.1f}")

print("\nGeoJSON de ruta() en los tres escenarios (Zocalo -> Ciudad Universitaria)")
origen, destino = (19.4326, -99.1332), (19.3320, -99.1870)
for esc in R.ESCENARIOS:
    f = R.ruta(red, origen, destino, FECHA, esc, 1.0)
    p, xy = f["properties"], np.array(f["geometry"]["coordinates"])
    saltos = geod.inv(xy[:-1, 0], xy[:-1, 1], xy[1:, 0], xy[1:, 1])[2]
    largo_linea = float(np.sum(saltos))
    revisar(abs(sum(p["metros_por_nivel"].values()) - p["longitud_m"]) < 1.0,
            f"{esc}: metros_por_nivel suma {sum(p['metros_por_nivel'].values()):,.1f} = longitud {p['longitud_m']:,.1f}")
    revisar(0 <= p["exposicion"] <= 1 and 0 <= p["exposicion_escenario"] <= 2,
            f"{esc}: exposicion {p['exposicion']:.4f}, exposicion_escenario {p['exposicion_escenario']:.4f}")
    revisar(abs(largo_linea - p["longitud_m"]) / p["longitud_m"] < 0.01,
            f"{esc}: largo geodesico del LineString {largo_linea:,.0f} m contra longitud_m {p['longitud_m']:,.0f} m")

print("\nBloqueos del escenario de encharcamiento")
r = R.riesgo_aristas(red, FECHA, "encharcamiento")
for o, d in pares:
    a_ruta, _ = R._camino(red, np.where(r["bloqueadas"], R.GRANDE, red.largo * (1 + r["riesgo"])), o, d)
    _, c_alt = R._camino(red, np.where(r["bloqueadas"], 1e15, red.largo), o, d)
    cruza = bool(r["bloqueadas"][a_ruta].any())
    revisar((not cruza) or c_alt >= 1e15, f"par {o}->{d}: cruza bloqueo {cruza}; hay ruta sin bloqueos {c_alt < 1e15}")

print("\nAlerta de Waze (HAZARD_WEATHER_FLOOD) a la mitad de la ruta corta Zocalo -> CU")
corta, _ = R._camino(red, red.largo, R._nodo(red, origen), R._nodo(red, destino))
lon, lat = red.geometria[corta[len(corta) // 2]][0]
alerta = [{"type": "WEATHERHAZARD", "subtype": "HAZARD_WEATHER_FLOOD", "location": {"x": float(lon), "y": float(lat)}}]
r_w = R.riesgo_aristas(red, FECHA, "seco", alerta)
revisar(bool(r_w["bloqueadas"][corta].any()), f"la ruta corta cruza la zona bloqueada por la alerta "
        f"({int(r_w['bloqueadas'].sum())} calles bloqueadas)")
for lam in (0.0, 1.0):
    f = R.ruta(red, origen, destino, FECHA, "seco", lam, alerta)["properties"]
    revisar(not f["cruza_bloqueo"] and f["eventos_externos"] == 1,
            f"lambda {lam}: con la alerta la ruta no cruza el bloqueo ({f['longitud_m']:,.0f} m)")

print("\nErrores que la app muestra como aviso")
for texto, a, b in (("origen y destino en el mismo punto", origen, origen),
                    ("destino en Puebla, fuera de la red vial", origen, (19.0414, -98.2063))):
    try:
        R.comparar(red, a, b, FECHA, "seco", lams=(1.0,))
        revisar(False, f"{texto}: no dio ValueError")
    except ValueError as e:
        revisar(True, f"{texto}: ValueError ({e})")

print("\nPerfiles de vehiculo")
for esc in R.ESCENARIOS:
    sin = R.ruta(red, origen, destino, FECHA, esc, 1.0)
    con = R.ruta(red, origen, destino, FECHA, esc, 1.0, perfil="coche")
    revisar(sin == con, f"{esc}: perfil='coche' da la misma ruta y medidas que sin perfil "
            f"({con['properties']['longitud_m']:,.0f} m)")

r_moto = {esc: R.riesgo_aristas(red, FECHA, esc, perfil="moto") for esc in R.ESCENARIOS}
revisar(not r_moto["seco"]["bloqueadas"][red.tunel].any(), "seco: la moto puede usar los pasos a desnivel")
usa_tunel = 0
for o, d in pares:
    a_coche, _ = R._camino(red, red.largo * (1 + R.riesgo_aristas(red, FECHA, "lluvia")["riesgo"]), o, d)
    usa_tunel += bool(red.tunel[a_coche].any())
    for esc in ("lluvia", "encharcamiento"):
        r = r_moto[esc]
        a_moto, _ = R._camino(red, np.where(r["bloqueadas"], R.GRANDE, red.largo * (1 + r["riesgo"])), o, d)
        _, c_alt = R._camino(red, np.where(r["bloqueadas"], 1e15, red.largo), o, d)
        revisar(not red.tunel[a_moto].any() or c_alt >= 1e15,
                f"{esc}, par {o}->{d}: la moto no pasa por pasos a desnivel "
                f"(el coche en lluvia {'si' if red.tunel[a_coche].any() else 'no'} pasa)")
print(f"  (en lluvia el coche pasa por un paso a desnivel en {usa_tunel} de {len(pares)} pares)")

r_cam = R.riesgo_aristas(red, FECHA, "encharcamiento", perfil="camion")
bloq_moto = r_moto["encharcamiento"]["bloqueadas"]
revisar(not r_cam["bloqueadas"].any() and bloq_moto.any(),
        f"encharcamiento: el camion no tiene calles bloqueadas (la moto tiene {int(bloq_moto.sum()):,})")
costo_cam = red.largo * r_cam["factor"] * (1 + r_cam["riesgo"])
revisar(bool(np.all(r_cam["factor"][np.isin(red.tipo_via, R.VIAS_RESIDENCIALES)] == 1.5))
        and bool(np.all(r_cam["factor"][~np.isin(red.tipo_via, R.VIAS_RESIDENCIALES)] == 1.0)),
        "camion: x1.5 solo en calles residenciales")
K = nx.DiGraph()
for k in range(len(red.largo)):
    a, b = int(red.u[k]), int(red.v[k])
    if not K.has_edge(a, b) or costo_cam[k] < K[a][b]["w"]:
        K.add_edge(a, b, w=float(costo_cam[k]))
for o, d in pares[:3]:
    _, c1 = R._camino(red, costo_cam, o, d)
    c_nx = nx.shortest_path_length(K, o, d, weight="w")
    revisar(abs(c1 - c_nx) < 1e-6, f"camion, par {o}->{d}: costo {c1:,.1f} = networkx {c_nx:,.1f}")

for pf in R.PERFILES:
    f = R.ruta(red, origen, destino, FECHA, "lluvia", 1.0, perfil=pf, detalle=True)
    p, n = f["properties"], len(f["geometry"]["coordinates"])
    inicios = [t["inicio"] for t in p["tramos"]]
    revisar(abs(sum(t["m"] for t in p["tramos"]) - p["longitud_m"]) < 1.0 and inicios[0] == 0
            and all(a < b for a, b in zip(inicios, inicios[1:])) and inicios[-1] < n - 1,
            f"{pf}: {len(p['tramos'])} tramos suman {sum(t['m'] for t in p['tramos']):,.0f} m = longitud "
            f"{p['longitud_m']:,.0f} m; {p['minutos_estimados']} min; {p['metros_tunel']:,.0f} m en pasos a desnivel")

print(f"\n{'TODO OK' if not fallas else f'{len(fallas)} FALLAS'} ({time.perf_counter() - t0:.0f} s)")
sys.exit(1 if fallas else 0)
