"""S5 tarea 24 · App demo: niveles de riesgo por celda y ruta segura contra ruta corta en la CDMX.

Usa el contrato de src/ruteo.py (t21): cargar_red() una sola vez (st.cache_resource), niveles_del_dia(), comparar()
y encharcamientos_activos(). Los niveles salen de data/processed/predicciones.parquet (t19) y lambda = 1 es el valor
por omision porque es la menor que cumple el CE5 con la regla fijada de antemano (t22).

Pestanas
    Ruta segura         fecha, escenario y lambda; el clic en el mapa marca origen, destino o un evento simulado
                        (encharcamiento, bache o cierre) y la ruta se recalcula
    Niveles del dia     mapa de las 1,809 celdas H3 y conteo por nivel y alcaldia
    Modelos y evaluacion  metricas de t16 y t17, metricas en alto + critico (t34), calibracion (t18) y CE5 (t22)
    Tipologias          tipos de zona del clustering (t14), cuando exista data/processed/tipologias_celda.parquet

Uso: streamlit run app/app.py     (la primera carga tarda cerca de un minuto: arma la red vial)
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
import streamlit as st
from pyproj import Transformer
from streamlit_folium import st_folium

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
import config as cfg  # noqa: E402
import ruteo as R  # noqa: E402
from estilo_graficas import COLOR_FAMILIA, COLOR_NIVEL, SERIES  # noqa: E402

LAMBDAS = [0.0, 0.5, 1.0, 2.0, 4.0]
LAMBDA_POR_OMISION = 1.0
FECHA_MIN, FECHA_MAX, FECHA_EJEMPLO = date(2023, 2, 1), date(2023, 12, 28), date(2023, 8, 21)
CENTRO = (19.40, -99.15)
LUGARES = {
    "Zócalo": (19.4326, -99.1332),
    "Ciudad Universitaria": (19.3320, -99.1870),
    "Aeropuerto (Terminal 1)": (19.4361, -99.0719),
    "Indios Verdes": (19.4955, -99.1196),
    "Observatorio": (19.3985, -99.2003),
    "Santa Fe": (19.3590, -99.2610),
    "Iztapalapa (Cabeza de Juárez)": (19.3707, -99.0560),
    "Xochimilco (centro)": (19.2575, -99.1036),
}
NOMBRE_NIVEL = {"bajo": "bajo", "medio": "medio", "alto": "alto", "critico": "crítico", "sin_dato": "sin dato"}
COLOR_CORTA, COLOR_SEGURA = "#666666", SERIES[1]
COLOR_EVENTO = {"encharcamiento": COLOR_FAMILIA["encharcamiento"], "bache": COLOR_FAMILIA["bache"],
                "cierre": "#191919"}
_A_GRADOS = Transformer.from_crs(cfg.CRS_METROS, cfg.CRS_GEO, always_xy=True)

st.set_page_config(page_title="Ruteo con riesgo de fallas · CDMX", layout="wide")


# ---------------------------------------------------------------- datos (una vez por sesion del servidor)

@st.cache_resource(show_spinner="Cargando la red vial y los niveles de riesgo (cerca de un minuto la primera vez)...")
def red_vial() -> R.Red:
    return R.cargar_red()


@st.cache_data(show_spinner=False)
def celdas() -> gpd.GeoDataFrame:
    g = gpd.read_parquet(cfg.ARCH_CELDAS, columns=["celda_h3", "alcaldia", "geometry"]).to_crs(cfg.CRS_GEO)
    g["geometry"] = g.geometry.simplify(0.0001)
    return g


@st.cache_data(show_spinner=False)
def niveles(_red: R.Red, fecha: str, escenario: str) -> pd.DataFrame:
    n = R.niveles_del_dia(_red, fecha, escenario)
    return celdas()[["celda_h3", "alcaldia"]].merge(n, on="celda_h3", how="left")


@st.cache_data(show_spinner="Calculando rutas...")
def rutas(_red: R.Red, origen: tuple, destino: tuple, fecha: str, escenario: str, lam: float,
          eventos: tuple) -> dict:
    evs = [{"lat": la, "lon": lo, "tipo": t} for la, lo, t in eventos]
    return R.comparar(_red, origen, destino, fecha, escenario, lams=(lam,), eventos=evs)


def encharcamientos_reales(red: R.Red, fecha: str) -> pd.DataFrame:
    a = R.encharcamientos_activos(red, fecha).copy()
    if len(a):
        a["lon"], a["lat"] = _A_GRADOS.transform(a["x"].to_numpy(), a["y"].to_numpy())
    return a


def leer_csv(ruta: Path) -> pd.DataFrame | None:
    return pd.read_csv(ruta) if ruta.exists() else None


# ---------------------------------------------------------------- mapa

def capa_niveles(m: folium.Map, niv: pd.DataFrame, incluir_bajo: bool, nombre: str) -> None:
    g = celdas().merge(niv[["celda_h3", "nivel"]], on="celda_h3", how="left")
    visibles = ["medio", "alto", "critico"] + (["bajo"] if incluir_bajo else [])
    g = g[g["nivel"].isin(visibles)].copy()
    g["nivel_txt"] = g["nivel"].map(NOMBRE_NIVEL)
    folium.GeoJson(
        g[["celda_h3", "alcaldia", "nivel", "nivel_txt", "geometry"]].to_json(), name=nombre,
        style_function=lambda f: {"fillColor": COLOR_NIVEL.get(f["properties"]["nivel"], "#cccccc"),
                                  "color": "white", "weight": 0.3, "fillOpacity": 0.45},
        tooltip=folium.GeoJsonTooltip(["alcaldia", "nivel_txt", "celda_h3"], aliases=["Alcaldía", "Nivel", "Celda"]),
    ).add_to(m)


def leyenda(m: folium.Map, filas: list[tuple[str, str]]) -> None:
    items = "".join(f'<div><span style="display:inline-block;width:12px;height:12px;background:{c};'
                    f'margin-right:6px;border-radius:2px"></span>{t}</div>' for c, t in filas)
    html = (f'<div style="position:fixed;bottom:24px;left:24px;z-index:9999;background:white;padding:8px 10px;'
            f'border-radius:6px;font-size:12px;box-shadow:0 1px 4px rgba(0,0,0,.25)">{items}</div>')
    m.get_root().html.add_child(folium.Element(html))


def mapa_base() -> folium.Map:
    return folium.Map(location=CENTRO, zoom_start=11, tiles="OpenStreetMap", control_scale=True)


# ---------------------------------------------------------------- estado

def iniciar_estado() -> None:
    st.session_state.setdefault("origen", LUGARES["Zócalo"])
    st.session_state.setdefault("destino", LUGARES["Ciudad Universitaria"])
    st.session_state.setdefault("eventos", [])
    st.session_state.setdefault("ultimo_clic", None)


def procesar_clic(salida: dict | None, accion: str) -> None:
    clic = (salida or {}).get("last_clicked")
    if not clic:
        return
    punto = (round(clic["lat"], 6), round(clic["lng"], 6))
    if punto == st.session_state["ultimo_clic"]:
        return
    st.session_state["ultimo_clic"] = punto
    if accion == "Origen":
        st.session_state["origen"] = punto
    elif accion == "Destino":
        st.session_state["destino"] = punto
    else:
        st.session_state["eventos"].append((*punto, accion.lower()))
    st.rerun()


# ---------------------------------------------------------------- pestanas

def pestana_ruta(red: R.Red, fecha: str, escenario: str, lam: float) -> None:
    c1, c2, c3 = st.columns([1.2, 1.2, 1])
    with c1:
        o = st.selectbox("Origen rápido", ["(usar el del mapa)"] + list(LUGARES), key="lugar_origen")
        if o != "(usar el del mapa)":
            st.session_state["origen"] = LUGARES[o]
    with c2:
        d = st.selectbox("Destino rápido", ["(usar el del mapa)"] + list(LUGARES), key="lugar_destino")
        if d != "(usar el del mapa)":
            st.session_state["destino"] = LUGARES[d]
    with c3:
        accion = st.radio("El clic en el mapa marca", ["Origen", "Destino", "Encharcamiento", "Bache", "Cierre"],
                          horizontal=False, key="accion_clic")
    if accion in ("Origen", "Destino") and (o != "(usar el del mapa)" or d != "(usar el del mapa)"):
        st.caption("Para marcar el origen o el destino con un clic, deja el selector rápido en «(usar el del mapa)».")

    origen, destino = st.session_state["origen"], st.session_state["destino"]
    eventos = tuple(st.session_state["eventos"])
    try:
        fc = rutas(red, origen, destino, fecha, escenario, lam, eventos)
    except ValueError as e:
        st.error(f"No se pudo calcular la ruta: {e}")
        return
    corta = fc["features"][0]
    segura = fc["features"][-1]
    pc, ps = corta["properties"], segura["properties"]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Ruta segura", f"{ps['longitud_m'] / 1000:.1f} km", f"{ps['desvio_pct']:+.1f}% contra la corta",
              delta_color="inverse")
    m2.metric("Riesgo evitado", f"{ps['exposicion_evitada_pct']:.0f}%",
              help="Exposición del escenario (nivel + Atlas + cercanía a encharcamientos) por metro, contra la ruta "
                   "más corta.")
    m3.metric("Metros cerca de encharcamientos", f"{ps['metros_cerca_inundacion']:,.0f} m",
              f"{ps['metros_cerca_inundacion'] - pc['metros_cerca_inundacion']:+,.0f} m contra la corta",
              delta_color="inverse", help=f"A {ps['radio_knox_m']:.0f} m o menos (radio de la prueba de Knox).")
    m4.metric("Cruza una calle bloqueada", "sí" if ps["cruza_bloqueo"] else "no",
              f"la corta: {'sí' if pc['cruza_bloqueo'] else 'no'}", delta_color="off")

    m = mapa_base()
    capa_niveles(m, niveles(red, fecha, escenario), incluir_bajo=False, nombre="Niveles de riesgo")
    if escenario == "encharcamiento":
        for _, e in encharcamientos_reales(red, fecha).iterrows():
            folium.CircleMarker((e["lat"], e["lon"]), radius=4, color=COLOR_EVENTO["encharcamiento"], fill=True,
                                fill_opacity=0.9, tooltip=f"Encharcamiento reportado {e['fecha_hora']:%d/%m %H:%M}"
                                ).add_to(m)
    for la, lo, tipo in eventos:
        folium.Marker((la, lo), tooltip=f"{tipo} simulado",
                      icon=folium.Icon(color="purple" if tipo == "encharcamiento" else
                                       "orange" if tipo == "bache" else "black", icon="info-sign")).add_to(m)
        if tipo == "encharcamiento":
            folium.Circle((la, lo), radius=ps["radio_knox_m"], color=COLOR_EVENTO["encharcamiento"], weight=1,
                          dash_array="4", fill=False).add_to(m)
    folium.GeoJson(corta, name="Ruta más corta",
                   style_function=lambda f: {"color": COLOR_CORTA, "weight": 4, "dashArray": "6 6"}).add_to(m)
    folium.GeoJson(segura, name=f"Ruta segura (λ = {lam:g})",
                   style_function=lambda f: {"color": COLOR_SEGURA, "weight": 5}).add_to(m)
    folium.Marker(origen, tooltip="Origen", icon=folium.Icon(color="green", icon="play")).add_to(m)
    folium.Marker(destino, tooltip="Destino", icon=folium.Icon(color="red", icon="stop")).add_to(m)
    m.fit_bounds([[min(origen[0], destino[0]), min(origen[1], destino[1])],
                  [max(origen[0], destino[0]), max(origen[1], destino[1])]], padding=(30, 30))
    leyenda(m, [(COLOR_SEGURA, f"ruta segura (λ = {lam:g})"), (COLOR_CORTA, "ruta más corta"),
                (COLOR_NIVEL["medio"], "riesgo medio"), (COLOR_NIVEL["alto"], "riesgo alto"),
                (COLOR_NIVEL["critico"], "riesgo crítico")])
    salida = st_folium(m, height=560, use_container_width=True, returned_objects=["last_clicked"], key="mapa_ruta")
    procesar_clic(salida, accion)

    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("Borrar eventos simulados", disabled=not eventos):
            st.session_state["eventos"] = []
            st.rerun()
    with c2:
        st.download_button("Descargar las rutas (GeoJSON)", json.dumps(fc, ensure_ascii=False),
                           file_name=f"rutas_{fecha}_{escenario}.geojson", mime="application/geo+json")

    tabla = pd.DataFrame([{**{"ruta": "más corta" if f is corta else f"segura (λ = {lam:g})"},
                           **{f"km en {NOMBRE_NIVEL[k]}": v / 1000 for k, v in f["properties"]["metros_por_nivel"].items()}}
                          for f in ([corta, segura] if segura is not corta else [corta])]).round(2)
    st.dataframe(tabla, hide_index=True)
    st.caption(f"Niveles: {ps['fuente_niveles']}. Encharcamientos activos en el escenario: "
               f"{ps['encharcamientos_activos']} (ventana de {ps['ventana_knox_h']:.0f} h de la prueba de Knox). "
               f"Eventos simulados: {len(eventos)}. Las calles a 100 m o menos de un encharcamiento se bloquean y las "
               f"que están a {ps['radio_knox_m']:.0f} m o menos cuentan como críticas.")


def pestana_niveles(red: R.Red, fecha: str, escenario: str) -> None:
    niv = niveles(red, fecha, escenario)
    conteo = niv["nivel"].value_counts().reindex(["bajo", "medio", "alto", "critico"]).fillna(0).astype(int)
    cols = st.columns(4)
    for c, (nv, n) in zip(cols, conteo.items()):
        c.metric(f"Celdas en {NOMBRE_NIVEL[nv]}", f"{n:,}", f"{100 * n / max(conteo.sum(), 1):.0f}% de la malla",
                 delta_color="off")
    m = mapa_base()
    capa_niveles(m, niv, incluir_bajo=True, nombre="Niveles de riesgo")
    leyenda(m, [(COLOR_NIVEL[k], NOMBRE_NIVEL[k]) for k in ["bajo", "medio", "alto", "critico"]])
    st_folium(m, height=560, use_container_width=True, returned_objects=[], key="mapa_niveles")
    por_alc = (niv.assign(alto_critico=niv["nivel"].isin(["alto", "critico"]))
               .groupby("alcaldia").agg(celdas=("celda_h3", "size"), en_alto_o_critico=("alto_critico", "sum"))
               .assign(pct=lambda d: (100 * d["en_alto_o_critico"] / d["celdas"]).round(1))
               .sort_values("en_alto_o_critico", ascending=False))
    st.subheader("Celdas en alto o crítico por alcaldía")
    st.dataframe(por_alc.rename(columns={"pct": "% de sus celdas"}))
    st.caption("Nivel del día t: riesgo de una falla secundaria (bache, coladera, desazolve, fuga o socavón) en las 72 "
               "horas siguientes, con lo sabido al cierre de t. Cortes por temporada fijados en la validación (t19). "
               "Ojo con el sesgo de reporte: donde se reporta menos (por ejemplo Iztapalapa), el riesgo sale más bajo.")


def pestana_modelos() -> None:
    met = leer_csv(cfg.ARCH_METRICAS)
    if met is not None:
        st.subheader("Clasificación en la prueba (agosto a diciembre de 2023)")
        cols = [c for c in ["modelo", "pr_auc", "roc_auc", "brier", "recall_alto_critico", "pai_alto_critico"]
                if c in met.columns]
        st.dataframe(met.loc[met["conjunto"] == "prueba", cols].round(3), hide_index=True)
        st.caption("Métrica principal: PR-AUC (las clases están desbalanceadas). Línea base: la tasa histórica de la "
                   "celda. El mejor modelo es LightGBM.")
    umb = leer_csv(cfg.DIR_PROCESSED / "metricas_umbral.csv")
    if umb is not None:
        st.subheader("Matriz de confusión en alto + crítico (15% de las celdas-día)")
        st.dataframe(umb[umb["criterio"] == "top_15"].drop(columns=["criterio"]).round(3), hide_index=True)
    ev = cfg.DIR_PROCESSED / "evaluacion_ruteo.json"
    figs = [("niveles_1_tasa_real.png", "Niveles de riesgo (t19)"), ("calibracion_1_curva.png", "Calibración (t18)"),
            ("ruteo_2_ce5.png", "Ruteo contra placebo (CE5, t22)"), ("ruteo_3_frontera.png", "Distancia contra riesgo")]
    if ev.exists():
        st.subheader("Evaluación del ruteo (CE5)")
        st.write("Con λ = 1, fijada de antemano, la ruta propuesta pasa por menos fallas reales en los 3 días "
                 "siguientes que rutas con el mismo desvío y niveles barajados al azar. Detalle en "
                 "`notebooks/08_ruteo.ipynb`.")
    for (archivo, titulo), col in zip(figs, st.columns(2) * 2):
        ruta = RAIZ / "docs" / "figuras" / archivo
        if ruta.exists():
            col.image(str(ruta), caption=titulo, width="stretch")


def pestana_tipologias() -> None:
    if not cfg.ARCH_TIPOLOGIAS.exists():
        st.info("Los tipos de zona salen del clustering (t14, `notebooks/07_clustering.ipynb`). Esta pestaña se llena "
                "en cuanto exista `data/processed/tipologias_celda.parquet`.")
        return
    import clustering as CL  # aquí y no arriba: solo esta pestaña lo usa

    st.caption("K-Means con k = 3 sobre las celdas con fallas en 2023 (cubo C5, mezcla de fallas, encharcamientos y "
               "peligro del Atlas). Detalle en `notebooks/07_clustering.ipynb`.")
    t = pd.read_parquet(cfg.ARCH_TIPOLOGIAS)
    col = "tipologia" if "tipologia" in t.columns else [c for c in t.columns if c != "celda_h3"][0]
    g = celdas().merge(t[["celda_h3", col]], on="celda_h3", how="inner")
    tipos = [tp for tp in CL.COLORES if tp in set(g[col].astype(str))]
    tipos += sorted(set(g[col].astype(str)) - set(tipos))
    color = {tp: CL.COLORES.get(tp, SERIES[i % len(SERIES)]) for i, tp in enumerate(tipos)}
    g["tipo_txt"] = g[col].astype(str)
    m = mapa_base()
    folium.GeoJson(g[["celda_h3", "alcaldia", "tipo_txt", "geometry"]].to_json(),
                   style_function=lambda f: {"fillColor": color[f["properties"]["tipo_txt"]], "color": "white",
                                             "weight": 0.3, "fillOpacity": 0.6},
                   tooltip=folium.GeoJsonTooltip(["alcaldia", "tipo_txt"], aliases=["Alcaldía", "Tipo de zona"])
                   ).add_to(m)
    leyenda(m, [(color[tp], tp) for tp in tipos])
    st_folium(m, height=560, use_container_width=True, returned_objects=[], key="mapa_tipologias")
    if CL.ARCH_PERFILES.exists():
        p = pd.read_csv(CL.ARCH_PERFILES, encoding="utf-8").set_index("tipologia")
        p["pct_fuga"] *= 100
        p["pct_bache"] *= 100
        cols ={"celdas": "celdas", "pct_fallas": "% de las fallas", "fallas_km": "fallas por km de vía",
                "meses_con_falla": "meses con falla", "pct_fuga": "% fugas", "pct_bache": "% baches",
                "ench_km2": "encharcamientos por km²", "peligro_inundacion": "peligro del Atlas",
                "tasa_real_72h": "tasa real en la prueba (%)", "pct_alto_critico": "% de días en alto o crítico",
                "alcaldias_principales": "alcaldías principales"}
        st.dataframe(p[list(cols)].rename(columns=cols).rename_axis("tipo de zona").round(1), width="stretch")
    else:
        st.dataframe(g.groupby("tipo_txt").agg(celdas=("celda_h3", "size")).rename_axis("tipo de zona"))


# ---------------------------------------------------------------- pagina

def main() -> None:
    iniciar_estado()
    st.title("Ruteo con riesgo de fallas de infraestructura · CDMX 2023")
    st.caption("Proyecto integrador de Minería de Datos · ESCOM-IPN · Equipo 3. Reportes de SACMEX y *0311, malla H3, "
               "LightGBM y prueba de Knox.")
    with st.sidebar:
        st.header("Escenario")
        f = st.date_input("Día t", value=FECHA_EJEMPLO, min_value=FECHA_MIN, max_value=FECHA_MAX,
                          help="Niveles con lo sabido al cierre de este día; la ruta es para después.")
        escenario = st.radio("Escenario", list(R.ESCENARIOS), index=0,
                             format_func={"seco": "día seco", "lluvia": "día de lluvia",
                                          "encharcamiento": "encharcamientos recientes"}.get)
        lam = st.select_slider("λ (cuánto pesa el riesgo contra la distancia)", options=LAMBDAS,
                               value=LAMBDA_POR_OMISION,
                               help="0 = la ruta más corta. λ = 1 es la menor que cumple el CE5 (t22).")
        st.divider()
        st.markdown("**Cómo se calcula**  \ncosto de cada calle = largo × (1 + λ × riesgo). En lluvia se suma el "
                    "peligro del Atlas; con encharcamientos, las calles cercanas cuentan como críticas.")
    red = red_vial()
    fecha = f.isoformat()
    t1, t2, t3, t4 = st.tabs(["Ruta segura", "Niveles del día", "Modelos y evaluación", "Tipologías de zona"])
    with t1:
        pestana_ruta(red, fecha, escenario, lam)
    with t2:
        pestana_niveles(red, fecha, escenario)
    with t3:
        pestana_modelos()
    with t4:
        pestana_tipologias()


main()
