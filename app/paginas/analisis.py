"""El análisis: la historia de los datos en siete capítulos, del reporte a la ruta.

1 Qué se rompe        reportes por tipo de falla (hechos_evento.parquet)
2 Cuándo              promedio diario a lo largo del año y reportes por hora y día de la semana
3 Dónde               tipologías del clustering (t14) en el mapa y su perfil
4 Encharcamientos     prueba de Knox (t10) y reglas de asociación (t15)
5 El modelo           PR-AUC de los modelos (t17), tasa real por nivel (t19) e importancia SHAP (t23)
6 La ruta             frontera distancia contra fallas cerca de la ruta, contra el placebo (CE5, t22)
7 Lo que no sabemos   sesgo de reporte, hueco de abril, perfiles no evaluados
Todo se lee de data/processed/: ninguna cifra está escrita a mano.
"""

from __future__ import annotations

import json

import altair as alt
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from comun import datos, mapas
from comun.estilo import mezcla, modo, paleta
from comun.graficas import mostrar
from comun.textos import fecha_larga

cfg = datos.cfg
D = cfg.DIR_PROCESSED
c = paleta()
NOCHE = modo() == "noche"
# tipologías: validados con el skill de dataviz (todos los pares, daltonismo incluido) en los dos modos
COLOR_TIPO = {"crónica de fugas": c["azul"], "crónica inundable (drenaje y baches)": "#C99300" if NOCHE else "#B88400",
              "esporádica de baja intensidad": "#1A9E7C" if NOCHE else "#08876A"}
SIN_FALLAS = "sin fallas reportadas"
NOMBRE_VARIABLE = {
    "tasa_hist_celda": "Historia de fallas del hexágono", "pob": "Población", "dias_desde_ultima_falla":
    "Días desde la última falla", "pct_area_urbana": "Porcentaje de área urbana", "km_via": "Kilómetros de calle",
    "tasa_hist_vecinas": "Historia de los hexágonos vecinos", "densidad_pob": "Densidad de población",
    "dias_con_falla_30d": "Días con falla en el último mes", "dia_semana": "Día de la semana",
    "fallas_7d": "Fallas de la última semana"}
NOMBRE_MODELO = {"linea_base_tasa_celda": "Línea base (tasa de la celda)", "regresion_logistica": "Regresión logística",
                 "arbol_entropia": "Árbol de decisión", "random_forest": "Random Forest", "lightgbm": "LightGBM"}
DIAS = {"lun": "lunes", "mar": "martes", "mie": "miércoles", "jue": "jueves", "vie": "viernes", "sab": "sábado",
        "dom": "domingo"}
MESES_EXPR = "['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'][month(datum.value)]"
CAPITULOS = ["Qué se rompe", "Cuándo", "Dónde", "Después de un encharcamiento", "El modelo", "¿La ruta funciona?",
             "Lo que no sabemos"]


# ---------------------------------------------------------------- datos

@st.cache_data(show_spinner=False)
def leer_csv(nombre: str) -> pd.DataFrame:
    return pd.read_csv(D / nombre)


@st.cache_data(show_spinner=False)
def leer_json(nombre: str) -> dict:
    return json.loads((D / nombre).read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def familias() -> pd.DataFrame:
    h = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia"])
    n = h["familia"].value_counts()
    t = pd.DataFrame({"clave": list(datos.NOMBRE_FAMILIA)})
    t["tipo"] = t["clave"].map(datos.NOMBRE_FAMILIA)
    t["reportes"] = t["clave"].map(n).fillna(0).astype(int)
    return t


@st.cache_data(show_spinner=False)
def fuentes() -> dict:
    return pd.read_parquet(cfg.ARCH_HECHOS, columns=["fuente"])["fuente"].value_counts().to_dict()


@st.cache_data(show_spinner=False)
def tipologias():
    t = pd.read_parquet(D / "tipologias_celda.parquet", columns=["celda_h3", "tipologia"])
    return datos.celdas().merge(t, on="celda_h3", how="left").fillna({"tipologia": SIN_FALLAS})


# ---------------------------------------------------------------- piezas

def css() -> str:
    return f"""<style>
.indice {{ display:flex; flex-wrap:wrap; gap:.5rem 0; margin:.6rem 0 1.4rem; position:relative; }}
.indice a {{ display:flex; align-items:center; gap:.45rem; text-decoration:none; color: var(--texto); font-size:.86rem;
            padding:.3rem .9rem .3rem 0; }}
.indice a b {{ display:inline-flex; align-items:center; justify-content:center; width:28px; height:28px; border-radius:50%;
              border:2.5px solid var(--texto); font-family: var(--mono); font-size:.72rem; background: var(--fondo); }}
.indice a:hover b {{ border-color: var(--morado); color: var(--morado); }}
.cap {{ display:grid; grid-template-columns: 5.5rem 1fr; gap: 0 1.2rem; align-items:start; margin-top:.4rem;
       scroll-margin-top: 4rem; }}
.cap .n {{ font-family: var(--titulo); font-size: 4.2rem; line-height:.85; color: transparent;
          -webkit-text-stroke: 1.5px var(--texto2); }}
.cap h2 {{ font-family: var(--titulo); font-weight:400; font-size: 2.1rem; line-height:1.05; margin:0 0 .35rem;
          color: var(--texto); padding:0; }}
.cap .cifra {{ font-family: var(--mono); font-weight:600; font-size: 2.3rem; line-height:1; margin:.4rem 0 .3rem;
              color: var(--azul); }}
.cap .cifra small {{ font-family: inherit; font-weight:400; font-size:.95rem; color: var(--texto); margin-left:.5rem;
                    letter-spacing:0; }}
.cap p {{ font-size: 1.02rem; line-height:1.55; max-width: 52rem; color: var(--texto); margin:.2rem 0 .4rem; }}
.conclusion {{ border-left: 4px solid var(--amarillo); padding: .35rem 0 .35rem .9rem; margin: .5rem 0 .2rem;
              font-size: 1.02rem; line-height:1.5; color: var(--texto); max-width: 60rem; }}
.conclusion b {{ font-family: var(--mono); font-size:.7rem; letter-spacing:.12em; text-transform: uppercase;
                color: var(--texto2); display:block; margin-bottom:.15rem; font-weight:400; }}
.subt {{ font-family: var(--mono); font-size:.7rem; letter-spacing:.1em; text-transform:uppercase; color: var(--texto2);
        margin:.6rem 0 .1rem; }}
.tabla {{ width:100%; border-collapse:collapse; font-size:.86rem; }}
.tabla, .tabla tr, .tabla th, .tabla td {{ border-left:none !important; border-right:none !important; border-top:none !important;
    background: transparent !important; }}
.tabla th {{ font-family: var(--mono); font-size:.64rem; letter-spacing:.08em; text-transform:uppercase; color: var(--texto2);
            font-weight:400; text-align:right; padding:.35rem .4rem; border-bottom:1px solid var(--linea) !important; }}
.tabla td {{ padding:.45rem .4rem; text-align:right; border-bottom:1px dashed var(--linea) !important; color: var(--texto);
            font-family: var(--mono); vertical-align: top; }}
.tabla th:first-child, .tabla td:first-child {{ text-align:left; font-family: inherit; }}
.tabla td small {{ display:block; font-family: inherit; font-size:.74rem; color: var(--texto2); }}
.tabla .caja {{ display:inline-block; width:12px; height:12px; border-radius:2px; margin-right:.45rem; vertical-align:-1px; }}
@media (max-width: 640px) {{
  .cap {{ grid-template-columns: 1fr; }}
  .cap .n {{ font-size: 2.6rem; margin-bottom: .2rem; }}
  .cap .cifra {{ font-size: 1.9rem; }}
}}
.dudas {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(17rem, 1fr)); gap: 1rem; margin-top:.6rem; }}
.duda {{ background: var(--sup); border:1px solid var(--linea); border-top: 4px solid var(--morado); border-radius:6px;
        padding:.8rem 1rem; }}
.duda h4 {{ font-family: var(--titulo); font-weight:400; font-size:1.3rem; margin:0 0 .35rem; color: var(--texto); padding:0; }}
.duda p {{ font-size:.92rem; line-height:1.5; margin:0; color: var(--texto); }}
.duda .dato {{ font-family: var(--mono); font-weight:600; color: var(--azul); }}
</style>"""


def capitulo(n: int, cifra: str, nota: str, texto: str) -> None:
    st.html(f'<hr class="regla"><div class="cap" id="cap-{n}"><div class="n">{n:02d}</div><div>'
            f'<h2>{CAPITULOS[n - 1]}</h2><div class="cifra">{cifra}<small>{nota}</small></div><p>{texto}</p></div></div>')


def conclusion(texto: str) -> None:
    st.html(f'<div class="conclusion"><b>Lo que nos dice</b>{texto}</div>')


def subtitulo(texto: str) -> None:
    st.html(f'<div class="subt">{texto}</div>')


def barras_h(t: pd.DataFrame, x: str, y: str, titulo_x: str, color, tooltip: list, formato: str = ",.0f",
             alto_barra: int = 30, orden=None) -> alt.Chart:
    """Barras horizontales delgadas con la punta redondeada y el valor escrito al final (un solo color o por fila)."""
    base = alt.Chart(t).encode(y=alt.Y(f"{y}:N", sort=orden or "-x", title=None,
                                       axis=alt.Axis(ticks=False, domain=False, labelPadding=8)))
    color_enc = alt.Color(f"{color}:N", scale=None) if isinstance(color, str) and color in t else alt.value(color)
    barras = base.mark_bar(cornerRadiusEnd=4, size=alto_barra * .55).encode(
        x=alt.X(f"{x}:Q", title=titulo_x, axis=alt.Axis(format=formato, tickCount=5, grid=True)),
        color=color_enc, tooltip=tooltip)
    texto = base.mark_text(align="left", dx=6, fontSize=11).encode(x=f"{x}:Q", text=alt.Text(f"{x}:Q", format=formato))
    return (barras + texto).properties(height=alto_barra * len(t))


# ---------------------------------------------------------------- página

st.html(css())
st.html('<div class="kicker">Estación 4</div><div class="seccion">El análisis</div>'
        '<div class="bajada">De los reportes a la ruta, en siete preguntas. Cada número sale de las tablas que '
        'generó el proyecto; cada capítulo cierra con lo que aprendimos.</div>')
st.html('<div class="indice">' + "".join(f'<a href="#cap-{i}"><b>{i}</b>{t}</a>' for i, t in enumerate(CAPITULOS, 1))
        + '</div>')

# ---------------- 1. Qué se rompe
fam = familias()
fte = fuentes()
fallas = fam[fam["clave"] != "encharcamiento"]
total_fallas = int(fallas["reportes"].sum())
pct_fugas = 100 * fam.loc[fam["clave"] == "fuga", "reportes"].iloc[0] / total_fallas
capitulo(1, f"{pct_fugas:.0f}%", "de las fallas son fugas de agua",
         f"En 2023 SACMEX y el *0311 recibieron {sum(fte.values()):,} reportes ({fte.get('sacmex', 0):,} y "
         f"{fte.get('0311', 0):,}). De ellos, {total_fallas:,} son las fallas que estudiamos: fugas, baches, desazolve, "
         "coladeras y socavones. Los encharcamientos son pocos, pero son el detonante que más nos interesa.")
fam["Tipo"] = fam["tipo"]
fam["Reportes"] = fam["reportes"]
fam["color"] = [c["morado"] if k == "encharcamiento" else c["azul"] for k in fam["clave"]]
mostrar(barras_h(fam, "Reportes", "Tipo", "reportes en 2023", "color", ["Tipo", alt.Tooltip("Reportes:Q", format=",")]))
st.caption("Azul: fallas que el modelo predice. Morado: encharcamientos, que usamos como señal de lo que viene.")
conclusion("La ciudad reporta sobre todo agua que se escapa. Los encharcamientos son pocos, pero como se ve en el "
           "capítulo 4, anuncian otras fallas cerca: valen más como aviso que como conteo.")

# ---------------- 2. Cuándo
s = datos.serie_diaria().copy()
s["promedio"] = s["fallas"].rolling(7, center=True, min_periods=4).mean()
s["Día"] = [fecha_larga(f.date(), con_dia=True) for f in s["fecha"]]
hm = leer_csv("tableau/heatmap_hora_dia.csv")
por_dia = hm.groupby("dia")["eventos"].sum()
pico = hm.loc[hm["eventos"].idxmax()]
capitulo(2, f"{DIAS[pico['dia']]}, {int(pico['hora'])} h", "es la hora con más reportes del año",
         f"Los reportes siguen el horario de oficina: entre semana se reporta de día, y el domingo llega apenas "
         f"{100 * por_dia['dom'] / por_dia.max():.0f}% de lo que llega el {DIAS[por_dia.idxmax()]}. A lo largo del año, "
         "abril se hunde: del 12 al 30 casi no se capturaron reportes de SACMEX.")
g1, g2 = st.columns([1.35, 1], gap="large")
with g1:
    subtitulo("Fallas por día, promedio de 7 días")
    hueco = pd.DataFrame({"ini": [pd.Timestamp(datos.HUECO_ABRIL[0])], "fin": [pd.Timestamp(datos.HUECO_ABRIL[1])],
                          "txt": ["hueco de captura"]})
    banda = alt.Chart(hueco).mark_rect(color=c["morado"], opacity=.14).encode(x="ini:T", x2="fin:T")
    banda_txt = alt.Chart(hueco).mark_text(align="left", dx=4, dy=-4, baseline="bottom", fontSize=11,
                                           color=c["texto2"]).encode(x="ini:T", y=alt.value(14), text="txt:N")
    linea = alt.Chart(s.dropna(subset=["promedio"])).mark_line(strokeWidth=2, color=c["azul"]).encode(
        x=alt.X("fecha:T", title=None, axis=alt.Axis(tickCount=12, grid=False, labelExpr=MESES_EXPR)),
        y=alt.Y("promedio:Q", title="fallas por día", axis=alt.Axis(tickCount=5)))
    puntos = alt.Chart(s.dropna(subset=["promedio"])).mark_point(size=60, opacity=0).encode(
        x="fecha:T", y="promedio:Q",
        tooltip=[alt.Tooltip("Día:N"), alt.Tooltip("fallas:Q", title="Fallas ese día"),
                 alt.Tooltip("promedio:Q", title="Promedio de 7 días", format=".0f")])
    mostrar((banda + banda_txt + linea + puntos).properties(height=300))
with g2:
    subtitulo("Reportes por hora y día de la semana")
    hm["Día"] = hm["dia"].map(DIAS)
    tope = hm["eventos"].max()
    hm["color"] = [mezcla(c["secuencial"], v / tope) for v in hm["eventos"]]
    calor = alt.Chart(hm).mark_rect(cornerRadius=2, stroke=c["fondo"], strokeWidth=1).encode(
        x=alt.X("hora:O", title="hora del día", axis=alt.Axis(labelExpr="datum.value % 3 == 0 ? datum.value : ''",
                                                              labelAngle=0, ticks=False, domain=False)),
        y=alt.Y("Día:N", sort=list(DIAS.values()), title=None, axis=alt.Axis(ticks=False, domain=False)),
        color=alt.Color("color:N", scale=None),
        tooltip=["Día", alt.Tooltip("hora:O", title="Hora"), alt.Tooltip("eventos:Q", title="Reportes", format=",")])
    mostrar(calor.properties(height=300))
    st.caption("Más oscuro, más reportes" + (" (de noche, más claro)." if NOCHE else "."))
conclusion("Un reporte dice cuándo alguien avisó, no cuándo se rompió algo. Por eso el modelo predice a 72 horas y "
           "por día, no por hora, y por eso abril queda fuera del entrenamiento.")

# ---------------- 3. Dónde
perf = leer_csv("clustering_perfiles.csv")
res = leer_json("clustering_resumen.json")
cronicas = perf[perf["tipologia"].str.startswith("crónica")]
n_celdas = len(datos.celdas())
capitulo(3, f"{100 * cronicas['celdas'].sum() / n_celdas:.0f}%",
         f"de los hexágonos concentra {cronicas['pct_fallas'].sum():.0f}% de las fallas",
         f"Agrupamos los hexágonos con fallas con K-Means (k = {res['k']}) según cuánto fallan, qué se rompe y qué tan "
         f"inundables son. Salen dos zonas crónicas y una esporádica; {res['celdas_por_tipologia'][SIN_FALLAS]:,} "
         "hexágonos, sobre todo en el sur rural, no tuvieron fallas reportadas.")
m1, m2 = st.columns([1.25, 1], gap="large")
with m1:
    g = tipologias()
    m = mapas.mapa_base(modo())
    folium.GeoJson(
        g[["celda_h3", "alcaldia", "tipologia", "geometry"]].to_json(),
        style_function=lambda f: {"fillColor": COLOR_TIPO.get(f["properties"]["tipologia"], c["texto2"]),
                                  "color": c["fondo"], "weight": .4,
                                  "fillOpacity": .08 if f["properties"]["tipologia"] == SIN_FALLAS else .62},
        tooltip=folium.GeoJsonTooltip(["alcaldia", "tipologia"], aliases=["Alcaldía", "Tipo de zona"])).add_to(m)
    mapas.leyenda(m, [(col, t, "cuadro") for t, col in COLOR_TIPO.items()] + [(c["texto2"], SIN_FALLAS, "cuadro")], c)
    st_folium(m, height=470, use_container_width=True, returned_objects=[], key="mapa_tipologias")
with m2:
    filas = "".join(
        f'<tr><td><span class="caja" style="background:{COLOR_TIPO.get(r.tipologia, c["texto2"])}"></span>{r.tipologia}'
        f'<small>{r.alcaldias_principales}</small></td><td>{int(r.celdas):,}</td><td>{r.pct_fallas:.1f}%</td>'
        f'<td>{r.tasa_real_72h:.0f}%</td></tr>' for r in perf.itertuples())
    st.html('<table class="tabla"><tr><th>Tipo de zona</th><th>Hexágonos</th><th>De las fallas</th>'
            f'<th>Días con falla en 72 h</th></tr>{filas}</table>')
    st.caption(f"Silueta de {res['silueta']:.2f}: los grupos se separan, pero con fronteras difusas. DBSCAN no "
               "encontró grupos distintos (casi todo cae en uno), así que nos quedamos con K-Means.")
conclusion("Las fallas no están repartidas: se repiten en los mismos lugares. Las zonas inundables (drenaje y baches) "
           "son las que más fallan, y eso es lo que el modelo aprovecha.")

# ---------------- 4. Encharcamientos
kn = leer_json("knox_parametros.json")
ver = kn["veredicto_h1_500m_72h"]
capitulo(4, f"+{100 * (ver['recta_despues']['razon_oe'] - 1):.0f}%",
         "más fallas de lo esperado cerca de un encharcamiento, en los 3 días siguientes",
         "La prueba de Knox compara cuántas fallas aparecen cerca (en espacio y tiempo) de un encharcamiento contra lo "
         "que saldría si las fechas fueran al azar (999 permutaciones). Después del encharcamiento hay exceso; antes, "
         "no: no es solo que esas calles fallen siempre.")
k1, k2 = st.columns(2, gap="large")
with k1:
    subtitulo(f"A {ver['distancia_m']} m o menos y {ver['desfase_h']} h: observado entre esperado")
    filas_k = [("Antes del encharcamiento", ver["recta_antes"]), ("Después, en línea recta", ver["recta_despues"]),
               ("Después, por la calle", ver["red_despues"])]
    kt = pd.DataFrame([{"Momento": n, "Razón": v["razon_oe"], "inf": v["ic95"][0], "sup": v["ic95"][1],
                        "Lectura": "más de lo esperado" if v["robusto"] else "igual que el azar",
                        "Observado": v["observado"], "Esperado": round(v["esperado"])} for n, v in filas_k])
    esc = alt.Scale(domain=["más de lo esperado", "igual que el azar"], range=[c["azul"], c["texto2"]])
    base = alt.Chart(kt).encode(y=alt.Y("Momento:N", sort=None, title=None, axis=alt.Axis(ticks=False, domain=False)))
    ex_x = alt.Scale(domain=[.9, 1.25], zero=False, nice=False)
    ic = base.mark_rule(strokeWidth=2).encode(x=alt.X("inf:Q", scale=ex_x, title="observado / esperado (1 = azar)"),
                                              x2="sup:Q", color=alt.Color("Lectura:N", scale=esc, title=None))
    pt = base.mark_point(filled=True, size=110, stroke=c["fondo"], strokeWidth=2).encode(
        x=alt.X("Razón:Q", scale=ex_x), color=alt.Color("Lectura:N", scale=esc, title=None,
                                                         legend=alt.Legend(orient="top")),
        tooltip=["Momento", alt.Tooltip("Razón:Q", format=".3f"), alt.Tooltip("inf:Q", title="IC 95% desde", format=".3f"),
                 alt.Tooltip("sup:Q", title="IC 95% hasta", format=".3f"), "Observado", "Esperado"])
    uno = alt.Chart(pd.DataFrame({"x": [1]})).mark_rule(strokeDash=[4, 4], color=c["texto2"]).encode(
        x=alt.X("x:Q", scale=ex_x))
    mostrar((uno + ic + pt).properties(height=190))
with k2:
    ex = kn["exceso_local"]
    subtitulo(f"Exceso por distancia en {ex['desfase_h']} h, contra la banda de 1 a 2 km")
    et = pd.DataFrame({"Distancia": [f"{d:,} m" for d in ex["distancia_m"]], "Razón": ex["razon_relativa"],
                       "inf": ex["ic95_inf"], "sup": ex["ic95_sup"]})
    base = alt.Chart(et).encode(x=alt.X("Distancia:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, ticks=False)))
    ey = alt.Scale(domain=[.9, 1.85], zero=False, nice=False)
    ic = base.mark_rule(strokeWidth=2, color=c["azul"]).encode(
        y=alt.Y("inf:Q", title="razón (1 = igual que a 1 o 2 km)", scale=ey), y2="sup:Q")
    pt = base.mark_point(filled=True, size=110, color=c["azul"], stroke=c["fondo"], strokeWidth=2).encode(
        y=alt.Y("Razón:Q", scale=ey), tooltip=["Distancia", alt.Tooltip("Razón:Q", format=".2f"),
                              alt.Tooltip("inf:Q", title="IC 95% desde", format=".2f"),
                              alt.Tooltip("sup:Q", title="IC 95% hasta", format=".2f")])
    uno = alt.Chart(pd.DataFrame({"y": [1]})).mark_rule(strokeDash=[4, 4], color=c["texto2"]).encode(
        y=alt.Y("y:Q", scale=ey))
    mostrar((ic + pt + uno).properties(height=230))
ap = leer_csv("apriori_reglas.csv")
ap = ap[ap["antecedente"] == "encharcamiento"].sort_values("lift_controlado", ascending=False).head(3)
nombre_cons = {"otra_drenaje": "otras fallas de drenaje", **{k: v.lower() for k, v in datos.NOMBRE_FAMILIA.items()}}
reglas = "; ".join(f"{nombre_cons.get(r.consecuente, r.consecuente)}, {r.lift_controlado:.1f} veces"
                   for r in ap.itertuples())
st.caption(f"Reglas de asociación (Apriori, hexágono por semana): en la misma semana y hexágono que un encharcamiento "
           f"aparecen más de lo esperado {reglas} (lift controlado por la actividad del hexágono).")
conclusion(f"Un encharcamiento avisa de lo que viene. Por eso la ruta cierra las calles a 100 m de uno reportado y "
           f"cuenta como críticas las que están a {kn['radio_m']} m durante {kn['ventana_h']} horas.")

# ---------------- 5. El modelo
met = leer_csv("metricas_modelos.csv")
met = met[(met["conjunto"] == "prueba") & met["modelo"].isin(NOMBRE_MODELO)].copy()
met["Modelo"] = met["modelo"].map(NOMBRE_MODELO)
lgb = met.loc[met["modelo"] == "lightgbm"].iloc[0]
base_m = met.loc[met["modelo"] == "linea_base_tasa_celda"].iloc[0]
niv = leer_csv("niveles_tabla.csv")
niv = niv[niv["grupo"] == "total"].copy()
ac = niv[niv["nivel"].isin(["alto", "critico"])]
capitulo(5, f"{lgb['pr_auc']:.3f}", f"de PR-AUC con LightGBM, contra {base_m['pr_auc']:.3f} de la línea base",
         "Para cada hexágono y día predecimos si habrá al menos una falla en las 72 horas siguientes. Entrenamos con "
         "enero a julio y probamos con agosto a diciembre, días que el modelo nunca vio. La línea base es la tasa "
         f"histórica de cada hexágono: ganarle es difícil, porque las fallas se repiten. Los niveles alto y crítico "
         f"marcan {ac['pct_celdas_dia'].sum():.0f}% de los hexágonos al día y atrapan {ac['pct_fallas'].sum():.0f}% de "
         "las fallas.")
e1, e2, e3 = st.columns([1.1, .9, 1.1], gap="large")
with e1:
    subtitulo("PR-AUC en la prueba (agosto a diciembre)")
    met["color"] = [c["azul"] if m == "lightgbm" else c["texto2"] for m in met["modelo"]]
    orden = met.sort_values("pr_auc")["Modelo"].tolist()
    base = alt.Chart(met).encode(y=alt.Y("Modelo:N", sort=orden[::-1], title=None, axis=alt.Axis(ticks=False, domain=False)))
    pt = base.mark_point(filled=True, size=120, stroke=c["fondo"], strokeWidth=2).encode(
        x=alt.X("pr_auc:Q", title="PR-AUC", scale=alt.Scale(domain=[.68, .76]), axis=alt.Axis(format=".2f", tickCount=5)),
        color=alt.Color("color:N", scale=None),
        tooltip=["Modelo", alt.Tooltip("pr_auc:Q", title="PR-AUC", format=".3f"),
                 alt.Tooltip("roc_auc:Q", title="ROC-AUC", format=".3f"), alt.Tooltip("brier:Q", title="Brier", format=".3f")])
    tx = base.mark_text(align="left", dx=9, fontSize=11).encode(x="pr_auc:Q", text=alt.Text("pr_auc:Q", format=".3f"))
    mostrar((pt + tx).properties(height=190))
with e2:
    subtitulo("Hexágonos con falla en 72 h, por nivel")
    niv["Nivel"] = niv["nivel"].map({"bajo": "bajo", "medio": "medio", "alto": "alto", "critico": "crítico"})
    niv["Tasa"] = 100 * niv["tasa_real"]
    niv["color"] = niv["nivel"].map(c["niveles"])
    barras = alt.Chart(niv).mark_bar(cornerRadiusEnd=4, size=34).encode(
        x=alt.X("Nivel:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, ticks=False)),
        y=alt.Y("Tasa:Q", title="% con falla real", scale=alt.Scale(domain=[0, 100]), axis=alt.Axis(tickCount=5)),
        color=alt.Color("color:N", scale=None),
        tooltip=["Nivel", alt.Tooltip("Tasa:Q", title="% con falla", format=".1f"),
                 alt.Tooltip("pct_celdas_dia:Q", title="% de hexágonos al día", format=".1f"),
                 alt.Tooltip("pct_fallas:Q", title="% de las fallas", format=".1f")])
    tx = alt.Chart(niv).mark_text(dy=-8, fontSize=11).encode(x=alt.X("Nivel:N", sort=None), y="Tasa:Q",
                                                             text=alt.Text("Tasa:Q", format=".0f"))
    mostrar((barras + tx).properties(height=190))
with e3:
    subtitulo("Lo que más pesa en la predicción (SHAP)")
    sh = leer_csv("shap_importancia.csv").head(8).copy()
    sh["Variable"] = sh["variable"].map(NOMBRE_VARIABLE).fillna(sh["variable"])
    sh["Importancia"] = sh["pct_importancia"]
    sh["Grupo"] = sh["grupo"]
    mostrar(barras_h(sh, "Importancia", "Variable", "% de la importancia", c["azul"],
                     ["Variable", "Grupo", alt.Tooltip("Importancia:Q", format=".1f")], formato=".0f", alto_barra=24))
conclusion("Donde ya se rompió, se vuelve a romper: la historia del hexágono y su contexto (población, calles, área "
           "urbana) explican casi todo. El modelo sí ordena bien el riesgo: en crítico, más de 8 de cada 10 hexágonos "
           "tuvieron una falla real en los tres días siguientes.")

# ---------------- 6. La ruta
ev = leer_json("evaluacion_ruteo.json")
ce = {r["lambda"]: r for r in ev["ce5_por_lambda"]}
uno_l = ce[ev["lambda_principal"]]
capitulo(6, f"{100 * (1 - uno_l['promedio_propuesta'] / uno_l['promedio_placebo']):.0f}%",
         f"menos fallas cerca de la ruta que un desvío al azar, alargándola {uno_l['desvio_mediano_pct']:.1f}%",
         f"Probamos {ev['pares']} viajes en {ev['dias']} días de la prueba y contamos las fallas reales de los tres días "
         f"siguientes a {ev['radio_exposicion_m']:.0f} m o menos de cada ruta. La comparación justa no es contra la "
         "ruta más corta, sino contra un placebo: un desvío al azar del mismo largo. Si solo alargar el camino "
         "esquivara fallas, el placebo ganaría igual.")
fr = pd.DataFrame(ev["frontera"])
fr = fr[fr["lambda"].isin([0.0, .5, 1.0, 2.0, 4.0])]
prop = pd.DataFrame({"Ruta": "nuestra ruta", "lambda": fr["lambda"], "Desvío": fr["desvio_mediano"],
                     "Fallas": fr["fallas_100m"]})
plac = pd.DataFrame([{"Ruta": "desvío al azar (placebo)", "lambda": l, "Desvío": r["desvio_mediano_placebo_pct"],
                      "Fallas": r["promedio_placebo"]} for l, r in ce.items()])
plac = pd.concat([prop[prop["lambda"] == 0].assign(Ruta="desvío al azar (placebo)"), plac])
ft = pd.concat([prop, plac])
ft["λ"] = ft["lambda"].map(lambda v: f"λ = {v:g}")
r1, r2 = st.columns([1.4, 1], gap="large")
with r1:
    subtitulo("Fallas reales a 100 m de la ruta contra cuánto se alarga")
    esc = alt.Scale(domain=["nuestra ruta", "desvío al azar (placebo)"], range=[c["azul"], c["corta"]])
    base = alt.Chart(ft).encode(
        x=alt.X("Desvío:Q", title="desvío mediano contra la más corta (%)", axis=alt.Axis(tickCount=6)),
        y=alt.Y("Fallas:Q", title="fallas promedio a 100 m", scale=alt.Scale(zero=False), axis=alt.Axis(tickCount=5)),
        color=alt.Color("Ruta:N", scale=esc, title=None, legend=alt.Legend(orient="top", symbolType="stroke")))
    lineas = base.mark_line(strokeWidth=2).encode(strokeDash=alt.StrokeDash(
        "Ruta:N", scale=alt.Scale(domain=esc.domain, range=[[1, 0], [5, 4]]), legend=None), order="lambda:Q")
    pts = base.mark_point(filled=True, size=90, stroke=c["fondo"], strokeWidth=2).encode(
        tooltip=["Ruta", "λ", alt.Tooltip("Desvío:Q", format=".2f"), alt.Tooltip("Fallas:Q", format=".2f")])
    etq = alt.Chart(prop[prop["lambda"] > 0].assign(t=lambda d: d["lambda"].map(lambda v: f"λ = {v:g}"))).mark_text(
        align="left", dx=8, dy=-8, fontSize=11).encode(x="Desvío:Q", y="Fallas:Q", text="t:N")
    mostrar((lineas + pts + etq).properties(height=300))
with r2:
    filas = "".join(
        f'<tr><td>λ = {l:g}</td><td>{r["desvio_mediano_pct"]:.2f}%</td><td>{r["promedio_propuesta"]:.2f}</td>'
        f'<td>{r["promedio_placebo"]:.2f}</td><td>{"sí" if r["cumple"] else "no"}</td></tr>' for l, r in ce.items())
    st.html('<table class="tabla"><tr><th>λ</th><th>Desvío</th><th>Fallas, ruta</th><th>Fallas, placebo</th>'
            f'<th>Cumple CE5</th></tr>{filas}</table>')
    esq = ev["esquivan_encharcamientos_futuros_pct"]["a_100m"]
    st.caption(f"Ruta más corta: {uno_l['promedio_corta']:.2f} fallas en promedio. Wilcoxon pareado con ajuste de "
               f"Holm: p = {uno_l['wilcoxon_p_holm']:.3f} con λ = 1. Con encharcamientos futuros no ganamos: los "
               f"esquiva {esq['propuesta']:.0f}% de nuestras rutas y {esq['corta']:.0f}% de las más cortas.")
conclusion("Sí funciona, y barato: con λ = 1 la ruta casi no se alarga y pasa cerca de menos fallas que un desvío al "
           "azar. Es la λ más chica que cumple el criterio CE5, por eso es la que usa la app.")

# ---------------- 7. Lo que no sabemos
ses = leer_csv("sesgo_coeficientes.csv").set_index(["fuente", "termino"])
irr = ses.loc[("0311", "z_ids"), "irr"]
fn = leer_csv("falsos_negativos.csv").set_index("grupo")
fn_bajo = fn.loc["falso negativo en bajo"]
capitulo(7, "4", "límites que hay que tener en cuenta al leer todo lo anterior",
         "Un modelo con datos de reportes hereda lo que los reportes no ven. Esto es lo que sabemos que no sabemos.")
st.html(f"""<div class="dudas">
<div class="duda"><h4>Quién reporta</h4><p>Donde el Índice de Desarrollo Social es mayor se reporta más al *0311:
<span class="dato">{irr:.2f} veces</span> por cada desviación estándar. Una zona que reporta poco puede salir con riesgo
bajo aunque falle. El mapa de riesgo también es un mapa de quién avisa.</p></div>
<div class="duda"><h4>El hueco de abril</h4><p>Del 12 al 30 de abril casi no hay reportes de SACMEX. Lo sacamos del
entrenamiento; en el calendario esos días van marcados para no leerlos como días tranquilos.</p></div>
<div class="duda"><h4>Fallas que no vimos venir</h4><p>Solo <span class="dato">{fn_bajo['pct_celdas_dia_positivas']:.0f}%</span> de los
hexágonos con falla estaban en nivel bajo, y <span class="dato">{fn_bajo['pct_una_sola_falla']:.0f}%</span> de esos fue una
sola falla aislada. El modelo falla con lo esporádico, no con lo crónico.</p></div>
<div class="duda"><h4>Moto, camión y clima</h4><p>Solo el perfil del coche se evaluó en el CE5; los de moto y camión son
supuestos de diseño. El clima viene de un reanálisis (Open-Meteo) que suaviza las tormentas locales.</p></div>
</div>""")
conclusion("Tomber no dice dónde se va a romper algo con certeza: ordena las calles por riesgo con lo que la ciudad "
           "reporta. Úsalo como un aviso, no como un mapa de la verdad.")
