"""El recorrido: maneja un día de 2023 en coche, moto o camión, con el clima de ese día.

Tablero del viaje   origen y destino (lugares o clic en el mini mapa), día, vehículo, clima (el real del día según
                    src/clima_2023.py, o «¿y si…?») y cuánto importa el riesgo (λ)
Estado del viaje    distancia, tiempo estimado (supuesto), riesgo por metro, riesgo evitado contra la ruta más corta,
                    metros cerca de encharcamientos, pasos a desnivel y si cruza una calle bloqueada
Vista de manejo     tercera persona sobre MapLibre (comun/conduccion.py)
Mini mapa           el clic marca origen, destino o eventos simulados (encharcamiento, bache, cierre); si el cambio
                    no tiene ruta, avisa y regresa a la última que sí tuvo (igual que la app clásica)
Perfil de riesgo    el nivel de cada tramo a lo largo del viaje, con pasos a desnivel y zonas cerca de encharcamientos
Distribución        la ruta de los tres vehículos para el mismo viaje (en lluvia la moto rodea los pasos a desnivel)
Los perfiles de moto y camión y las velocidades son supuestos de diseño; solo el del coche se evaluó en el CE5.
"""

from __future__ import annotations

import json

import folium
import pandas as pd
import streamlit as st
from pyproj import Transformer
from shapely.affinity import scale
from streamlit_folium import st_folium

from comun import datos, estilo, mapas
from comun import vehiculos as V
from comun.conduccion import vista_conduccion
from comun.estilo import html_svg, modo, paleta
from comun.ilustraciones import loader
from comun.textos import NOMBRE_NIVEL, fecha_corta, fecha_larga

R, cfg = datos.R, datos.cfg
ss = st.session_state
c = paleta()
NOCHE = modo() == "noche"

LUGARES = {
    "Polanco": (19.4330, -99.1950),
    "San Ángel": (19.3460, -99.1900),
    "Zócalo": (19.4326, -99.1332),
    "Ciudad Universitaria": (19.3320, -99.1870),
    "Tacubaya": (19.4030, -99.1870),
    "Coyoacán (centro)": (19.3500, -99.1620),
    "Lindavista": (19.4880, -99.1300),
    "Roma": (19.4180, -99.1600),
    "Aeropuerto (Terminal 1)": (19.4361, -99.0719),
    "Indios Verdes": (19.4955, -99.1196),
    "Santa Fe": (19.3590, -99.2610),
    "Iztapalapa (Cabeza de Juárez)": (19.3707, -99.0560),
    "Xochimilco (centro)": (19.2575, -99.1036),
}
SIN_LUGAR = "(punto marcado en el mapa)"
LAMBDAS = [0.0, 0.5, 1.0, 2.0, 4.0]
TEXTO_LAMBDA = {0.0: "nada", 0.5: "poco", 1.0: "lo justo", 2.0: "mucho", 4.0: "muchísimo"}
NOTA_LAMBDA = {0.0: "Siempre la ruta más corta.", 0.5: "Rodea solo lo más peligroso.",
               1.0: "λ = 1, el valor que cumple el CE5.", 2.0: "Rodea casi todo lo alto y crítico.",
               4.0: "Prefiere dar vueltas largas antes que arriesgarse."}
ACCIONES = {"origen": ":material/trip_origin: Origen", "destino": ":material/flag: Destino",
            "encharcamiento": ":material/water_drop: Encharcamiento", "bache": ":material/warning: Bache",
            "cierre": ":material/block: Cierre"}
PLURAL = {"encharcamiento": "encharcamientos", "bache": "baches", "cierre": "cierres"}
CLIMAS = {"real": "Como fue", "seco": "Seco", "lluvia": "Lluvia", "encharcamiento": "Inundado"}
CLASE_TXT = {"lluvia": "lluvia", "normal": "nublado", "soleado": "soleado"}
COLOR_EVENTO = {"encharcamiento": c["morado"], "bache": c["amarillo"], "cierre": c["texto"]}   # el rojo es del coche
ALTURA = {"medio": 35, "alto": 80, "critico": 140}
OPACIDAD = {"bajo": .05, "medio": .13, "alto": .22, "critico": .32}
GUION = {"coche": None, "moto": "1 9", "camion": "14 8"}      # trazo de cada vehículo en los mapas (no solo color)
ESTILO_LEYENDA = {"coche": "linea", "moto": "puntos", "camion": "rayas"}
ALTO_FILA = 670     # estado del viaje, vista de manejo y columna del mini mapa terminan a la misma altura
ALTO_MAPA = 385
_A_GRADOS = Transformer.from_crs(cfg.CRS_METROS, cfg.CRS_GEO, always_xy=True)


# ---------------------------------------------------------------- estado

def iniciar_estado() -> None:
    ss.setdefault("fecha", datos.FECHA_EJEMPLO)
    ss.setdefault("origen", LUGARES["Polanco"])
    ss.setdefault("destino", LUGARES["San Ángel"])
    ss.setdefault("lugar_origen", "Polanco")
    ss.setdefault("lugar_destino", "San Ángel")
    ss.setdefault("eventos", [])
    ss.setdefault("ultimo_clic", None)
    ss.setdefault("perfil", "coche")
    ss.setdefault("clima_sel", "real")
    ss.setdefault("lam", 1.0)
    ss.setdefault("accion", "origen")
    # Los widgets usan su propia llave (w_…) y se copian aquí: así la elección sobrevive al cambiar de página
    # (Streamlit borra el estado de los widgets que no se dibujan) y otras páginas pueden fijar la fecha.
    for w, k in (("w_fecha", "fecha"), ("w_origen", "lugar_origen"), ("w_destino", "lugar_destino"),
                 ("w_clima", "clima_sel"), ("w_lam", "lam"), ("w_accion", "accion")):
        ss[w] = ss[k]


def _copiar(w: str, k: str) -> None:
    if ss.get(w) is not None:
        ss[k] = ss[w]


def _elegir_lugar(w: str, k: str, punto: str) -> None:
    ss[k] = ss[w]
    if ss[w] in LUGARES:
        ss[punto] = LUGARES[ss[w]]


def _elegir_perfil(p: str) -> None:
    ss["perfil"] = p


def _elegir_accion() -> None:
    # las pills dejan quitar la selección; si eso pasa, se queda la herramienta anterior
    if ss.get("w_accion") is None:
        ss["w_accion"] = ss["accion"]
    ss["accion"] = ss["w_accion"]


def _quitar_ultimo() -> None:
    if ss["eventos"]:
        ss["eventos"].pop()


def _borrar_eventos() -> None:
    ss["eventos"] = []


def procesar_clic(salida: dict | None, accion: str) -> None:
    clic = (salida or {}).get("last_clicked")
    if not clic:
        return
    punto = (round(clic["lat"], 6), round(clic["lng"], 6))
    if punto == ss["ultimo_clic"]:
        return
    ss["ultimo_clic"] = punto
    if accion in ("origen", "destino"):
        ss[accion] = punto
        ss["lugar_" + accion] = SIN_LUGAR
    else:
        ss["eventos"].append((*punto, accion))
    st.rerun()


def resumen_eventos(eventos: tuple) -> str:
    cuenta = {t: sum(1 for *_, e in eventos if e == t) for t in PLURAL}
    partes = [f"{n} {PLURAL[t] if n > 1 else t}" for t, n in cuenta.items() if n]
    if not partes:
        return "Todavía no pones ningún evento."
    lista = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]
    return f"En el mapa: {lista}."


# ---------------------------------------------------------------- cálculo

@st.cache_data(show_spinner=False, max_entries=96)
def rutas(_red: R.Red, origen: tuple, destino: tuple, fecha: str, escenario: str, lam: float, eventos: tuple,
          perfil: str) -> dict:
    evs = [{"lat": la, "lon": lo, "tipo": t} for la, lo, t in eventos]
    return R.comparar(_red, origen, destino, fecha, escenario, lams=(lam,), eventos=evs, perfil=perfil, detalle=True)


@st.cache_data(show_spinner=False, max_entries=48)
def niveles_celdas(_red: R.Red, fecha: str, escenario: str):
    return datos.celdas().merge(R.niveles_del_dia(_red, fecha, escenario)[["celda_h3", "nivel"]], on="celda_h3")


def encharcamientos(red: R.Red, fecha: str) -> pd.DataFrame:
    a = R.encharcamientos_activos(red, fecha).copy()
    a["lon"], a["lat"] = _A_GRADOS.transform(a["x"].to_numpy(), a["y"].to_numpy()) if len(a) else ([], [])
    return a


def calcular_rutas(red: R.Red, fecha: str, escenario: str, lam: float, perfil: str) -> tuple[dict | None, str | None]:
    """Rutas con lo de la sesión. Si el último cambio no tiene ruta, regresa a lo último que sí la tuvo (con todo y
    selectores) y avisa; (None, error) solo si no hay a dónde regresar. Va antes de dibujar los selectores."""
    actual = (ss["origen"], ss["destino"], tuple(ss["eventos"]))
    try:
        fc = rutas(red, actual[0], actual[1], fecha, escenario, lam, actual[2], perfil)
    except ValueError as e:
        motivo = str(e).rstrip(".")
        motivo = motivo[:1].lower() + motivo[1:]
        previo = ss.get("ultimo_ok")
        if previo is None or previo == actual:
            return None, f"No se pudo calcular la ruta: {motivo}."
        ss["origen"], ss["destino"], eventos = previo
        ss["eventos"] = list(eventos)
        for k, p in (("lugar_origen", previo[0]), ("lugar_destino", previo[1])):
            ss[k] = next((n for n, q in LUGARES.items() if q == p), SIN_LUGAR)
            ss["w_" + k.split("_")[1]] = ss[k]
        fc, error = calcular_rutas(red, fecha, escenario, lam, perfil)
        return fc, error or f"No se pudo usar el último cambio ({motivo}). Se dejó la ruta anterior."
    ss["ultimo_ok"] = actual
    return fc, None


def clima_visual(clima_dia: dict | None, sel: str, escenario: str) -> str:
    if sel == "real":
        if escenario == "encharcamiento":
            return "tormenta"
        return (clima_dia or {}).get("clase", "normal")
    return {"seco": "soleado", "lluvia": "lluvia", "encharcamiento": "tormenta"}[sel]


# ---------------------------------------------------------------- piezas visuales

def css_pagina() -> str:
    reglas = []
    for p in V.NOMBRES:
        col = c["vehiculos"][p]
        off = V.lateral_url(p, c["texto"], c["sup2"], c["sup"], c["fondo"])
        on = V.lateral_url(p, c["texto"], col, c["sup"], c["fondo"])
        reglas.append(f'.st-key-veh_{p}_off button::before {{ background-image:url("{off}"); }}'
                      f'.st-key-veh_{p}_on button::before {{ background-image:url("{on}"); }}'
                      f'.st-key-veh_{p}_on button {{ border-color:{col} !important; box-shadow: 3px 3px 0 {c["amarillo"]}; }}')
    return f"""<style>
.st-key-tablero {{ background: var(--sup); border:1px solid var(--linea); border-radius:6px; padding: .8rem 1rem .4rem; }}
/* tabletas y laptops chicas: los cinco controles pasan a dos renglones para que nada quede cortado (el clima, con sus
   cuatro opciones, pide más ancho); en teléfonos Streamlit ya los apila */
@media (min-width: 641px) and (max-width: 1320px) {{
  .st-key-tablero [data-testid="stHorizontalBlock"]:has([data-testid="stHorizontalBlock"]) {{ flex-wrap: wrap !important;
      row-gap: .8rem !important; }}
  .st-key-tablero [data-testid="stHorizontalBlock"]:has([data-testid="stHorizontalBlock"]) > [data-testid="stColumn"] {{
      min-width: 14rem !important; }}
  .st-key-tablero [data-testid="stHorizontalBlock"]:has([data-testid="stHorizontalBlock"]) > [data-testid="stColumn"]:nth-child(4) {{
      min-width: 21rem !important; }}
}}
.etq {{ font-family: var(--mono); font-size:.68rem; letter-spacing:.1em; text-transform:uppercase; color: var(--texto2);
       margin-bottom:.25rem; }}
[class*="st-key-veh_"] button {{ width:100%; height:78px; position:relative; align-items:flex-end; padding-bottom:.25rem;
    background: var(--fondo) !important; border:1px solid var(--linea); color: var(--texto) !important; }}
[class*="st-key-veh_"] button::before {{ content:""; position:absolute; left:6%; right:6%; top:6px; height:44px;
    background-repeat:no-repeat; background-position:center; background-size:contain; }}
[class*="st-key-veh_"] button p {{ font-size:.66rem !important; letter-spacing:.03em !important; white-space:nowrap; }}
{"".join(reglas)}
.clima {{ display:flex; align-items:flex-start; gap:.65rem; color: var(--texto); margin-bottom:.55rem; }}
.clima svg {{ flex:none; margin-top:.1rem; }}
.clima b {{ display:block; font-family: var(--titulo); font-weight:400; font-size:1.15rem; letter-spacing:.03em;
           text-transform:uppercase; line-height:1.1; margin-bottom:.3rem; }}
.clima-datos {{ display:flex; flex-wrap:wrap; gap:.3rem 1.1rem; font-size:.78rem; color: var(--texto2); line-height:1.25; }}
.clima-datos em {{ font-style:normal; font-family: var(--mono); font-weight:600; color: var(--texto); margin-right:.2rem; }}
.nota-lam {{ font-size:.74rem; color: var(--texto2); line-height:1.3; margin-top:.1rem; }}
.st-key-herramienta {{ margin-bottom:.2rem; }}
.eventos-txt {{ font-size:.78rem; color: var(--texto2); line-height:1.3; }}
.st-key-botones_eventos button {{ padding-left:.4rem !important; padding-right:.4rem !important; }}
.st-key-botones_eventos button p {{ font-size:.72rem !important; letter-spacing:.04em !important; white-space:nowrap; }}
.estado {{ border-left: 5px solid var(--veh); background: var(--sup); border-radius: 0 6px 6px 0; padding:.7rem .9rem;
          min-height: {ALTO_FILA}px; box-sizing: border-box;
          border-top:1px solid var(--linea); border-right:1px solid var(--linea); border-bottom:1px solid var(--linea); }}
.estado .et {{ font-family: var(--titulo); font-size:1.25rem; letter-spacing:.03em; text-transform: uppercase;
              margin-bottom:.35rem; color: var(--texto); }}
.estado .fila {{ padding:.36rem 0; border-top:1px dashed var(--linea); }}
.estado .fila span {{ display:block; font-family: var(--mono); font-size:.66rem; letter-spacing:.09em;
                     text-transform: uppercase; color: var(--texto2); }}
.estado .fila b {{ font-family: var(--titulo); font-weight:400; font-size:1.65rem; line-height:1.05; color: var(--texto);
                  letter-spacing:.02em; }}
.estado .fila small {{ display:block; font-size:.74rem; color: var(--texto2); line-height:1.3; }}
.barra-riesgo {{ height:6px; border-radius:3px; background: var(--sup2); margin:.25rem 0 .15rem; overflow:hidden; }}
.barra-riesgo i {{ display:block; height:100%; border-radius:3px; background: var(--azul); }}
.perfil-cab {{ display:flex; flex-wrap:wrap; gap:.4rem 1.1rem; align-items:center; font-family: var(--mono);
              font-size:.74rem; color: var(--texto2); margin-bottom:.3rem; }}
.perfil-cab span {{ display:inline-flex; align-items:center; gap:.35rem; }}
.perfil-cab i {{ width:12px; height:12px; border-radius:2px; display:inline-block; }}
.perfil-svg svg {{ width:100%; height:auto; display:block; }}
.perfil-svg rect:hover {{ stroke: var(--texto); stroke-width: 1.5; }}
.tabla-veh {{ width:100%; border-collapse:collapse; font-size:.85rem; }}
.tabla-veh th {{ font-family: var(--mono); font-size:.64rem; letter-spacing:.08em; text-transform:uppercase;
                color: var(--texto2); text-align:right; font-weight:400; padding:.3rem .4rem; border-bottom:1px solid var(--linea); }}
.tabla-veh th:first-child, .tabla-veh td:first-child {{ text-align:left; }}
.tabla-veh td {{ padding:.45rem .4rem; text-align:right; border-bottom:1px dashed var(--linea); font-family: var(--mono);
                color: var(--texto); }}
.tabla-veh tr.yo td {{ background: var(--sup); font-weight:600; }}
.tabla-veh td:first-child {{ font-family: var(--sans, inherit); display:flex; align-items:center; gap:.5rem; }}
.frase {{ font-size:1.02rem; line-height:1.5; border-left: 4px solid var(--amarillo); padding:.2rem 0 .2rem .8rem;
         margin:.6rem 0 .8rem; color: var(--texto); }}
</style>"""


def icono_clima(clase: str) -> str:
    return estilo.icono_clima(clase, c["texto"], c["sup2"], c["amarillo"], c["azul"])


def html_estado(p: dict, base: dict, perfil: str, escenario: str) -> str:
    lluvioso = escenario in ("lluvia", "encharcamiento")
    pf = R.PERFILES[perfil]
    vel = pf["velocidad_kmh"] * (pf["factor_lluvia"] if lluvioso else 1)
    desvio = p.get("desvio_pct", 0.0)
    if p["metros_tunel"] > 0:
        tunel = f"{p['metros_tunel']:,.0f} m", "deprimidos o túneles en la ruta"
    elif p["tuneles_bloqueados"]:
        tunel = "0 m", "con lluvia la moto no baja a los pasos a desnivel"
    else:
        tunel = "0 m", "la ruta no usa pasos a desnivel"
    filas = [
        ("Distancia", f"{p['longitud_m'] / 1000:.1f} km",
         "igual que la más corta" if abs(desvio) < 0.05 else f"{desvio:+.1f}% contra la más corta"),
        ("Tiempo estimado", f"{p['minutos_estimados']:.0f} min",
         f"supuesto: {vel:.0f} km/h promedio{' con lluvia' if lluvioso else ''}"),
        ("Riesgo por metro", f"{p['exposicion']:.2f}",
         f'<div class="barra-riesgo"><i style="width:{100 * min(p["exposicion"], 1):.0f}%"></i></div>'
         "0 si todo fuera riesgo bajo, 1 si todo fuera crítico"),
        ("Riesgo evitado", f"{p.get('exposicion_evitada_pct', 0):.0f}%", "contra la ruta más corta del mismo vehículo"),
        ("Cerca de encharcamientos", f"{p['metros_cerca_inundacion'] / 1000:.1f} km",
         f"a {p['radio_knox_m']:.0f} m o menos (radio de Knox)"),
        ("Pasos a desnivel", *tunel),
        ("Calle bloqueada", "sí" if p["cruza_bloqueo"] else "no",
         "no había otra ruta" if p["cruza_bloqueo"] else f"{p['aristas_bloqueadas']:,} calles cerradas ese día"),
    ]
    cuerpo = "".join(f'<div class="fila"><span>{e}</span><b>{v}</b><small>{n}</small></div>' for e, v, n in filas)
    return (f'<div class="estado" style="--veh:{c["vehiculos"][perfil]}"><div class="et">Estado del viaje</div>'
            f'{cuerpo}</div>')


def html_perfil(tramos: list[dict]) -> str:
    total = sum(t["m"] for t in tramos) or 1.0
    W, x = 1000.0, 0.0
    rects, marcas = [], []
    for t in tramos:
        w = W * t["m"] / total
        col = c["niveles"].get(t["nivel"], c["linea"])
        km0, km1 = x / W * total / 1000, (x + w) / W * total / 1000
        titulo = "\n".join([f"Del km {km0:.1f} al {km1:.1f}", t["calle"] or "Calle sin nombre",
                            f"Riesgo {NOMBRE_NIVEL.get(t['nivel'], t['nivel'])}"]
                           + (["Paso a desnivel"] if t["tunel"] else [])
                           + (["Cerca de un encharcamiento"] if t["cerca_inundacion"] else []))
        rects.append(f'<rect x="{x:.2f}" y="22" width="{max(w, .6):.2f}" height="30" fill="{col}">'
                     f'<title>{titulo}</title></rect>')
        if t["tunel"]:
            marcas.append(f'<rect x="{x:.2f}" y="10" width="{max(w, 2):.2f}" height="7" fill="{c["amarillo"]}">'
                          f'<title>{titulo}</title></rect>')
        if t["cerca_inundacion"]:
            marcas.append(f'<rect x="{x:.2f}" y="57" width="{max(w, 1):.2f}" height="6" fill="{c["morado"]}">'
                          f'<title>{titulo}</title></rect>')
        x += w
    paso = 1 if total <= 8000 else 2 if total <= 20000 else 5
    ticks = "".join(
        f'<line x1="{W * k * 1000 / total:.1f}" y1="64" x2="{W * k * 1000 / total:.1f}" y2="69" stroke="{c["texto2"]}"/>'
        f'<text x="{W * k * 1000 / total:.1f}" y="82" text-anchor="{'start' if k == 0 else 'middle'}" font-size="11" fill="{c["texto2"]}" '
        f'font-family="IBM Plex Mono, monospace">{k} km</text>'
        for k in range(0, int(total / 1000) + 1, paso))
    return (f'<div class="perfil-svg"><svg viewBox="0 0 1000 86" preserveAspectRatio="none" role="img" '
            f'aria-label="Nivel de riesgo a lo largo de la ruta">{"".join(rects)}{"".join(marcas)}{ticks}</svg></div>')


def datos_vista(red, fc_principal: dict, celdas_niv, ench: pd.DataFrame, perfil: str, escenario: str,
                eventos: tuple) -> dict:
    corta, segura = fc_principal["features"][0], fc_principal["features"][-1]
    p, coords = segura["properties"], segura["geometry"]["coordinates"]
    tramos = p["tramos"]
    xs, ys = [q[0] for q in coords], [q[1] for q in coords]
    pad = 0.014
    cerca = celdas_niv.cx[min(xs) - pad:max(xs) + pad, min(ys) - pad:max(ys) + pad]
    cerca = cerca[cerca["nivel"].isin(OPACIDAD)]
    hex_feats, columnas = [], []
    for _, f in cerca.iterrows():
        col = c["niveles"][f["nivel"]]
        hex_feats.append({"type": "Feature", "properties": {"color": col, "opacidad": OPACIDAD[f["nivel"]] * (1.5 if NOCHE else 1)},
                          "geometry": f.geometry.__geo_interface__})
        if f["nivel"] in ALTURA:
            columnas.append({"type": "Feature", "properties": {"color": col, "altura": ALTURA[f["nivel"]]},
                             "geometry": scale(f.geometry, .2, .2, origin="centroid").__geo_interface__})
    marcas = []
    for k, t in enumerate(tramos):
        if not (t["tunel"] or t["bloqueado"]):
            continue
        fin = tramos[k + 1]["inicio"] if k + 1 < len(tramos) else len(coords) - 1
        marcas.append({"type": "Feature", "properties": {"color": c["rojo"] if t["bloqueado"] else c["amarillo"]},
                       "geometry": {"type": "LineString", "coordinates": coords[t["inicio"]:fin + 1]}})
    lluvioso = escenario in ("lluvia", "encharcamiento")
    if perfil == "moto":
        texto_tunel = "No había otra salida: la moto baja al deprimido aunque llueva." if lluvioso else \
            "Deprimido o túnel. Con lluvia, la moto lo evitaría: se inundan primero."
    else:
        texto_tunel = ("Deprimido o túnel: con lluvia la moto lo evita (se inundan primero); "
                       f"{'el camión' if perfil == 'camion' else 'el coche'} sí pasa.")
    aviso = ""
    if perfil == "moto" and lluvioso and p["tuneles_bloqueados"]:
        aviso = f"Con lluvia la moto no baja a los pasos a desnivel ({p['tuneles_bloqueados']} tramos en la ciudad)."
    elif perfil == "camion" and escenario == "encharcamiento":
        aviso = "El camión aguanta el agua: los encharcamientos no le cierran calles, solo suben el riesgo."
    elif escenario == "encharcamiento" and p["encharcamientos_activos"]:
        aviso = (f"{p['encharcamientos_activos']} encharcamientos reportados en las últimas {p['ventana_knox_h']:.0f} h: "
                 "las calles a 100 m se cierran y las de alrededor cuentan como críticas.")
    alc = dict(zip(celdas_niv["celda_h3"], celdas_niv["alcaldia"]))
    minutos = max(p["minutos_estimados"], 0.1)
    return {
        "ruta": coords, "corta": corta["geometry"]["coordinates"], "tramos": tramos,
        "hex": {"type": "FeatureCollection", "features": hex_feats},
        "columnas": {"type": "FeatureCollection", "features": columnas},
        "ench": {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [lo, la]}}
            for lo, la in zip(ench.get("lon", []), ench.get("lat", []))]},
        "eventos": {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"color": COLOR_EVENTO.get(t, c["texto"])},
             "geometry": {"type": "Point", "coordinates": [lo, la]}} for la, lo, t in eventos]},
        "marcas": {"type": "FeatureCollection", "features": marcas},
        "niveles": {**c["niveles"], "sin_dato": c["texto2"]}, "nombre_nivel": NOMBRE_NIVEL,
        "alcaldias": {t["celda"]: alc.get(t["celda"], "") for t in tramos if t["celda"]},
        "radio_knox": p["radio_knox_m"], "longitud": p["longitud_m"], "minutos": minutos,
        "vel_media": p["longitud_m"] / 1000 / (minutos / 60),
        "texto_tunel": texto_tunel, "aviso_inicio": aviso,
        "texto_llegada": f"{p['longitud_m'] / 1000:.1f} km en {p['minutos_estimados']:.0f} min, con "
                         f"{p.get('exposicion_evitada_pct', 0):.0f}% menos riesgo que la ruta más corta.",
        "c": {"veh": c["vehiculos"][perfil]},
    }


def frase_distribucion(seg: dict, escenario: str) -> str:
    if len(seg) < 3:
        return "No se pudo calcular la ruta de los tres vehículos para este viaje."
    pc, pm, pk = (seg[k]["properties"] for k in ("coche", "moto", "camion"))
    geos = {k: tuple(map(tuple, f["geometry"]["coordinates"])) for k, f in seg.items()}
    lluvioso = escenario in ("lluvia", "encharcamiento")
    con_tunel = [k for k in ("coche", "camion") if seg[k]["properties"]["metros_tunel"] > 0]
    if lluvioso and con_tunel and pm["metros_tunel"] == 0:
        tuneles = [t for t in seg[con_tunel[0]]["properties"]["tramos"] if t["tunel"]]
        calle = next((t["calle"] for t in tuneles if t["calle"]), "")
        quien = "el coche y el camión bajan" if len(con_tunel) == 2 else f"{'el coche' if con_tunel[0] == 'coche' else 'el camión'} baja"
        donde = f"el paso a desnivel de {calle}" if calle else "un paso a desnivel"
        dif = (pm["longitud_m"] - seg[con_tunel[0]]["properties"]["longitud_m"]) / 1000
        rodeo = f"la moto lo rodea ({dif:+.1f} km)" if abs(dif) >= 0.05 else "la moto lo rodea por otras calles, casi sin alargar el viaje"
        return (f"Con lluvia, {quien} por {donde} y {rodeo}: así el tráfico se reparte según lo que aguanta cada "
                "vehículo.")
    if len(set(geos.values())) == 1:
        if lluvioso:
            return "En este viaje los tres vehículos toman el mismo camino: no hay pasos a desnivel que la moto deba evitar."
        return ("Sin lluvia, los tres vehículos toman el mismo camino. Cambia el clima a «Lluvia» para ver cómo la moto "
                "rodea los pasos a desnivel y el camión se queda en las avenidas.")
    return (f"El camión se queda en avenidas ({pk['metros_residencial'] / 1000:.1f} km en calles de colonia contra "
            f"{pc['metros_residencial'] / 1000:.1f} km del coche) y la moto esquiva más las zonas inundables.")


def tabla_vehiculos(seg: dict, perfil: str) -> str:
    def muestra(p: str) -> str:
        g = GUION[p]
        return (f'<svg width="30" height="10"><line x1="3" y1="5" x2="27" y2="5" stroke="{c["vehiculos"][p]}" '
                f'stroke-width="4" stroke-linecap="round" {f"stroke-dasharray={chr(34)}{g}{chr(34)}" if g else ""}/></svg>')
    filas = "".join(
        f'<tr class="{"yo" if k == perfil else ""}"><td>{muestra(k)}{V.NOMBRES[k]}</td>'
        f'<td>{f["properties"]["longitud_m"] / 1000:.1f}</td><td>{f["properties"]["minutos_estimados"]:.0f}</td>'
        f'<td>{f["properties"]["exposicion"]:.2f}</td><td>{f["properties"]["metros_tunel"]:,.0f}</td>'
        f'<td>{f["properties"]["metros_residencial"] / 1000:.1f}</td></tr>'
        for k, f in seg.items())
    return ('<table class="tabla-veh"><tr><th>Vehículo</th><th>km</th><th>min</th><th>riesgo / m</th>'
            f'<th>m en desnivel</th><th>km en colonias</th></tr>{filas}</table>')


# ---------------------------------------------------------------- página

iniciar_estado()
st.html(css_pagina())
st.html('<div class="kicker">Estación 2</div>'
        '<div class="seccion">Súbete y maneja un día de 2023</div>')

if not datos.red_lista():
    espacio = st.empty()
    html_svg(loader(), espacio)
    datos.red_vial()
    espacio.empty()
red = datos.red_vial()

fecha_d = ss["fecha"]
fecha = fecha_d.isoformat()
clima_dia = datos.clima_del_dia(fecha_d)
escenario_real = (clima_dia or {}).get("escenario", "seco")
escenario = escenario_real if ss["clima_sel"] == "real" else ss["clima_sel"]
perfil, lam = ss["perfil"], float(ss["lam"])
fc, aviso = calcular_rutas(red, fecha, escenario, lam, perfil)   # antes de los selectores: puede regresarlos

with st.container(key="tablero"):
    t1, t2, t3, t4, t5 = st.columns([1.05, 1.0, 1.5, 2.0, .95], gap="medium")
    with t1:
        st.html('<div class="etq">De dónde a dónde</div>')
        st.selectbox("Origen", [SIN_LUGAR, *LUGARES], key="w_origen", on_change=_elegir_lugar,
                     args=("w_origen", "lugar_origen", "origen"), label_visibility="collapsed")
        st.selectbox("Destino", [SIN_LUGAR, *LUGARES], key="w_destino", on_change=_elegir_lugar,
                     args=("w_destino", "lugar_destino", "destino"), label_visibility="collapsed")
    with t2:
        st.html('<div class="etq">Día</div>')
        st.date_input("Día", key="w_fecha", min_value=datos.FECHA_MIN, max_value=datos.FECHA_MAX,
                      on_change=_copiar, args=("w_fecha", "fecha"), label_visibility="collapsed", format="DD/MM/YYYY")
        st.page_link("paginas/calendario.py", label="calendario", icon=":material/calendar_month:")
    with t3:
        st.html('<div class="etq">Vehículo</div>')
        for col, p in zip(st.columns(3, gap="small"), V.NOMBRES):
            with col, st.container(key=f"veh_{p}_{'on' if p == perfil else 'off'}"):
                st.button(V.NOMBRES[p], key=f"b_{p}", on_click=_elegir_perfil, args=(p,), width="stretch")
    with t4:
        st.html('<div class="etq">Clima de ese día</div>')
        if clima_dia:
            n_ench = clima_dia["encharcamientos"]
            html_svg(f'<div class="clima">{icono_clima(clima_dia["clase"])}<div><b>{CLASE_TXT[clima_dia["clase"]]}</b>'
                     f'<div class="clima-datos"><span><em>{clima_dia["lluvia_max_mm"]:.1f}</em>mm de lluvia</span>'
                     f'<span><em>{n_ench}</em>{"encharcamiento" if n_ench == 1 else "encharcamientos"}</span>'
                     f'<span><em>{clima_dia["temp_max"]:.0f}°</em>de máxima</span></div></div></div>')
        else:
            st.caption("Sin datos de clima: corre `python src/clima_2023.py`.")
        st.segmented_control("¿Y si…?", list(CLIMAS), format_func=CLIMAS.get, key="w_clima", on_change=_copiar,
                             args=("w_clima", "clima_sel"), label_visibility="collapsed")
    with t5:
        st.html('<div class="etq">¿Cuánto te importa el riesgo?</div>')
        st.select_slider("Riesgo", LAMBDAS, key="w_lam", format_func=TEXTO_LAMBDA.get, on_change=_copiar,
                         args=("w_lam", "lam"), label_visibility="collapsed",
                         help="λ: costo de cada calle = largo × (1 + λ × riesgo). λ = 1 es la menor que cumple el CE5.")
        st.html(f'<div class="nota-lam">{NOTA_LAMBDA[lam]}</div>')

if fc is None:
    st.error(aviso)
    st.stop()
if aviso:
    st.warning(aviso)

segura = fc["features"][-1]
p = segura["properties"]
eventos = tuple(ss["eventos"])
ench = encharcamientos(red, fecha) if escenario == "encharcamiento" else pd.DataFrame(columns=["lon", "lat"])
celdas_niv = niveles_celdas(red, fecha, escenario)
visual = clima_visual(clima_dia, ss["clima_sel"], escenario)
clima_txt = {"soleado": "soleado", "normal": "nublado", "lluvia": "lluvia", "tormenta": "tormenta"}[visual]

izq, centro, der = st.columns([.95, 2.75, 1.35], gap="small")
with izq:
    html_svg(html_estado(p, fc["features"][0]["properties"], perfil, escenario))
with centro:
    vista = datos_vista(red, fc, celdas_niv, ench, perfil, escenario, eventos)
    # los parámetros del viaje entran a la firma del componente: cualquier cambio (aunque la ruta salga igual, como
    # con otro λ) vuelve a empezar el recorrido desde la salida
    vista = {**vista, "viaje": [fecha, ss["clima_sel"], lam, perfil, str(ss["origen"]), str(ss["destino"]),
                                [list(map(str, e)) for e in eventos]]}
    ancho = {"coche": 150, "moto": 150, "camion": 176}[perfil]   # la moto es angosta dentro de su lienzo
    vista_conduccion(vista, c, modo(), visual,
                     V.trasera(perfil, c["vehiculos"][perfil], NOCHE, visual in ("lluvia", "tormenta")), ancho, clima_txt,
                     alto=ALTO_FILA)
with der:
    st.html('<div class="etq">Qué pones con cada clic</div>')
    with st.container(key="herramienta"):
        st.pills("Qué pones con cada clic", list(ACCIONES), format_func=ACCIONES.get, key="w_accion",
                 on_change=_elegir_accion, label_visibility="collapsed")
    accion = ss["accion"]
    st.caption("Cada clic pone uno. Origen y destino se mueven; lo demás se suma y la ruta lo rodea.")
    origen, destino = ss["origen"], ss["destino"]
    m = mapas.mapa_base(modo())
    mapas.capa_niveles(m, celdas_niv, c, opacidad=.8)
    for _, e in ench.iterrows():
        folium.CircleMarker((e["lat"], e["lon"]), radius=3, color=c["morado"], fill=True, fill_opacity=.9,
                            weight=1, tooltip="Encharcamiento reportado").add_to(m)
    folium.GeoJson(fc["features"][0], style_function=lambda f: {"color": c["corta"], "weight": 3, "opacity": .9,
                                                                 "dashArray": "6 6"}).add_to(m)
    # borde del color del fondo: la ruta se despega de los hexágonos (de noche el crítico también es amarillo)
    folium.GeoJson(segura, style_function=lambda f: {"color": c["fondo"], "weight": 9, "opacity": .95}).add_to(m)
    folium.GeoJson(segura, style_function=lambda f: {"color": c["vehiculos"][perfil], "weight": 5}).add_to(m)
    for la, lo, t in eventos:
        mapas.punto(m, (la, lo), COLOR_EVENTO[t], c["sup"], f"{t} simulado", radio=6)
    mapas.punto(m, origen, c["sup"], c["texto"], "Origen")
    mapas.punto(m, destino, c["texto"], c["amarillo"], "Destino")
    m.fit_bounds([[min(origen[0], destino[0]), min(origen[1], destino[1])],
                  [max(origen[0], destino[0]), max(origen[1], destino[1])]], padding=(20, 20))
    salida = st_folium(m, height=ALTO_MAPA, use_container_width=True, returned_objects=["last_clicked"], key="mini_mapa")
    procesar_clic(salida, accion)
    with st.container(key="botones_eventos"):
        b0, b1, b2 = st.columns([3.2, 1, 1], gap="small", vertical_alignment="center")
        b0.html(f'<div class="eventos-txt">{resumen_eventos(eventos)}</div>')
        b1.button("", icon=":material/undo:", key="deshacer", disabled=not eventos, width="stretch",
                  on_click=_quitar_ultimo, help="Deshacer: quita el último evento que pusiste")
        b2.button("", icon=":material/delete:", key="borrar_todo", disabled=not eventos, width="stretch",
                  on_click=_borrar_eventos, help="Borrar todo: quita todos los eventos simulados")

# ---------------- perfil de riesgo
km_nivel = "".join(f'<span><i style="background:{c["niveles"][k]}"></i>{NOMBRE_NIVEL[k]} '
                      f'{p["metros_por_nivel"].get(k, 0) / 1000:.1f} km</span>' for k in ("bajo", "medio", "alto", "critico"))
st.html('<hr class="regla"><div class="kicker">Perfil de riesgo del viaje</div>'
        f'<div class="perfil-cab">{km_nivel}<span><i style="background:{c["amarillo"]}"></i>paso a desnivel</span>'
        f'<span><i style="background:{c["morado"]}"></i>a {p["radio_knox_m"]:.0f} m o menos de un encharcamiento</span></div>')
html_svg(html_perfil(p["tramos"]))
st.caption("Como un perfil de elevación, pero con el riesgo: cada franja es un tramo de la ruta, de la salida (izquierda) "
           "a la llegada. Pasa el mouse para ver la calle.")

# ---------------- distribución del tráfico
st.html('<hr class="regla"><div class="kicker">Distribución del tráfico</div>'
        '<div class="seccion">El mismo viaje en coche, moto y camión</div>')
seg = {}
for k in V.NOMBRES:
    try:
        seg[k] = rutas(red, ss["origen"], ss["destino"], fecha, escenario, lam, eventos, k)["features"][-1]
    except ValueError:
        pass
d1, d2 = st.columns([1.5, 1], gap="large")
with d1:
    m2 = mapas.mapa_base(modo())
    for k, peso in (("camion", 10), ("coche", 6), ("moto", 4)):    # el más ancho abajo: se ven los tres al compartir calle
        if k in seg:
            folium.GeoJson(seg[k], tooltip=V.NOMBRES[k], style_function=lambda f, k=k, peso=peso: {
                "color": c["vehiculos"][k], "weight": peso, "opacity": .95, "lineCap": "round",
                **({"dashArray": GUION[k]} if GUION[k] else {})}).add_to(m2)
    mapas.punto(m2, ss["origen"], c["sup"], c["texto"], "Origen")
    mapas.punto(m2, ss["destino"], c["texto"], c["amarillo"], "Destino")
    mapas.leyenda(m2, [(c["vehiculos"][k], V.NOMBRES[k], ESTILO_LEYENDA[k]) for k in V.NOMBRES], c)
    m2.fit_bounds([[min(ss["origen"][0], ss["destino"][0]), min(ss["origen"][1], ss["destino"][1])],
                   [max(ss["origen"][0], ss["destino"][0]), max(ss["origen"][1], ss["destino"][1])]], padding=(30, 30))
    st_folium(m2, height=420, use_container_width=True, returned_objects=[], key="mapa_distribucion")
with d2:
    st.html(f'<div class="frase">{frase_distribucion(seg, escenario)}</div>')
    html_svg(tabla_vehiculos(seg, perfil))
    st.caption("Moto: con lluvia no baja a pasos a desnivel, el peligro de inundación del Atlas le pesa el doble y los "
               "baches la afectan desde 60 m. Camión: aguanta el agua (los encharcamientos no le cierran calles) y "
               "prefiere avenidas (×1.5 en calles de colonia). Son supuestos de diseño: solo el perfil del coche se "
               "evaluó en el CE5. Tiempos con 24, 28 y 18 km/h promedio, más lentos con lluvia.")

st.download_button("Descargar las rutas (GeoJSON)", json.dumps(fc, ensure_ascii=False),
                   file_name=f"ruta_{fecha}_{escenario}_{perfil}.geojson", mime="application/geo+json")
fuente = "por temporada (t19)" if "t19" in p["fuente_niveles"] else p["fuente_niveles"]
clima_fuente = (f"Clima real del {fecha_larga(fecha_d)}: {CLASE_TXT[clima_dia['clase']]}, escenario "
                f"«{escenario_real}» (Open-Meteo + encharcamientos). ") if clima_dia else ""
st.caption(f"{clima_fuente}Niveles {fuente}. Encharcamientos activos: {p['encharcamientos_activos']} (ventana de "
           f"{p['ventana_knox_h']:.0f} h de la prueba de Knox). Eventos simulados: {len(eventos)}. Mapas base: OpenFreeMap y "
           "© colaboradores de OpenStreetMap.")
