"""Calendario 2023: el año día por día, con el riesgo, las fallas reportadas y el clima.

El año        un cuadro por día (semanas en columnas); el color es el dato elegido: % de hexágonos en alto o crítico,
              fallas reportadas o lluvia. Clic en un cuadro para elegir el día.
El mes        el mes del día elegido en grande, con el clima de cada día; ‹ › cambia de mes.
El día        clima, celdas por nivel (suman 1,809), fallas por familia contra la mediana del año, y "Manejar este
              día" (lo lleva a El recorrido con esa fecha).
Abajo         mapa de niveles del día y celdas en alto o crítico por alcaldía (lo de la pestaña "Niveles del día" de la
              app clásica).
Los niveles existen del 1 de febrero al 28 de diciembre; del 12 al 30 de abril casi no hubo captura de SACMEX.
"""

from __future__ import annotations

import calendar
from datetime import date
from urllib.parse import quote

import altair as alt
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from comun import datos, mapas
from comun.estilo import html_svg, icono_clima, mezcla, modo, paleta, texto_sobre
from comun.textos import DIAS, MESES, NOMBRE_NIVEL, fecha_larga

ss = st.session_state
c = paleta()
NOCHE = modo() == "noche"
NIVELES = ["bajo", "medio", "alto", "critico"]
FAMILIAS = ["fuga", "bache", "desazolve", "coladera", "socavon", "encharcamiento"]
CLASE_TXT = {"lluvia": "lluvia", "normal": "nublado", "soleado": "soleado"}
METRICAS = {
    "riesgo": ("Riesgo del día", "pct_alto_critico", "% de hexágonos en riesgo alto o crítico"),
    "fallas": ("Fallas reportadas", "fallas", "fallas reportadas (fugas, baches, desazolve, coladeras y socavones)"),
    "lluvia": ("Lluvia", "lluvia_max_mm", "mm de lluvia (el mayor de 4 puntos de la ciudad)"),
}
LUNES_0 = pd.Timestamp("2022-12-26")   # lunes de la semana del 1 de enero de 2023: la semana 0 del calendario


# ---------------------------------------------------------------- estado

def iniciar_estado() -> None:
    ss.setdefault("fecha", datos.FECHA_EJEMPLO)
    ss.setdefault("metrica_cal", "riesgo")
    # si El recorrido cambió la fecha desde la última visita, el calendario abre en ese día
    if ss.get("cal_visto") != ss["fecha"]:
        ss["cal_visto"] = ss["fecha"]
        ss["fecha_cal"] = ss["fecha"]
        ss["mes_cal"] = ss["fecha"].month
    ss["w_metrica"] = ss["metrica_cal"]


def _elegir_dia(d: date) -> None:
    ss["fecha_cal"], ss["mes_cal"] = d, d.month


def _mover_mes(paso: int) -> None:
    ss["mes_cal"] = min(12, max(1, ss["mes_cal"] + paso))


def _elegir_metrica() -> None:
    if ss.get("w_metrica") is None:          # el control deja quitar la selección: se queda la anterior
        ss["w_metrica"] = ss["metrica_cal"]
    ss["metrica_cal"] = ss["w_metrica"]


def leer_seleccion_anual() -> None:
    """El clic en el año llega en ss["anio"] al inicio del siguiente rerun: se lee antes de dibujar (así el día
    marcado y el mes ya son los nuevos). Solo cuenta si cambió desde el último clic."""
    sel = (ss.get("anio") or {}).get("selection", {}).get("dia") or []
    valor = sel[0].get("fecha_txt") if sel else None
    if valor and valor != ss.get("anio_visto"):
        ss["anio_visto"] = valor
        _elegir_dia(date.fromisoformat(valor))


# ---------------------------------------------------------------- colores

def escala(t: pd.DataFrame, columna: str) -> tuple[float, list]:
    """Tope de la escala (percentil 97, para que un día extremo no apague a los demás) y el color de cada día
    (None si el día no tiene dato)."""
    tope = float(t[columna].quantile(.97)) or 1.0
    return tope, [None if pd.isna(v) else mezcla(c["secuencial"], v / tope) for v in t[columna]]


def formato(metrica: str, v) -> str:
    if pd.isna(v):
        return "sin dato"
    return {"riesgo": f"{v:.1f}% en alto o crítico", "fallas": f"{v:,.0f} fallas", "lluvia": f"{v:.1f} mm"}[metrica]


def motivo_sin_dato(d: date, metrica: str) -> str:
    if metrica != "riesgo":
        return ""
    if d.month == 1:
        return "Enero no tiene niveles: el modelo lo usa solo para aprender."
    if d > datos.FECHA_MAX:
        return "Sin niveles: para calificar un día hacen falta las 72 horas siguientes, y 2023 se acaba."
    return ""


# ---------------------------------------------------------------- piezas

def css_pagina(t: pd.DataFrame, colores: list, metrica: str) -> str:
    reglas = []
    for (_, fila), col in zip(t.iterrows(), colores):
        d = fila["fecha"].date()
        if d.month != ss["mes_cal"]:
            continue
        k = f".st-key-dia_{d:%m%d} button"
        if col is None:
            reglas.append(f"{k} {{ background: transparent !important; border:1px solid var(--linea) !important; "
                          f"color: var(--texto2) !important; }} {k} p {{ color: var(--texto2) !important; }}")
            tinta = c["texto2"]
        else:
            tinta = texto_sobre(col)
            reglas.append(f"{k} {{ background:{col} !important; color:{tinta} !important; border-color:{col} !important; }}"
                          f"{k} p {{ color:{tinta} !important; }}")
        if fila["hueco"]:
            reglas.append(f"{k} {{ border:2px dashed {c['morado']} !important; }}")
        if d == ss["fecha_cal"]:
            reglas.append(f"{k} {{ box-shadow: 0 0 0 3px var(--fondo), 0 0 0 6px {c['amarillo']} !important; }}")
        if isinstance(fila.get("clase"), str):
            svg = icono_clima(fila["clase"], tinta, "none", c["amarillo"], tinta, tam=22)
            reglas.append(f'{k}::after {{ background-image:url("data:image/svg+xml;utf8,{quote(svg)}"); }}')
    return f"""<style>
.bajada {{ margin-bottom: .6rem; }}
.st-key-metrica {{ margin-bottom: .2rem; }}
.leyenda-cal {{ display:flex; flex-wrap:wrap; align-items:center; gap:.5rem 1.4rem; font-size:.78rem; color: var(--texto2);
               margin: .1rem 0 .4rem; }}
.leyenda-cal .rampa {{ display:flex; align-items:center; gap:.5rem; }}
.leyenda-cal .rampa i {{ display:block; width:28px; height:10px; border-radius:2px; }}
.leyenda-cal .rampa .pasos {{ display:flex; gap:2px; }}
.caja {{ display:inline-block; width:13px; height:13px; border-radius:3px; vertical-align:-2px; margin-right:.35rem; }}
.mes-cab {{ font-family: var(--titulo); font-size: 1.7rem; text-align:center; line-height: 1.15; color: var(--texto);
           text-transform: capitalize; }}
.dia-sem {{ font-family: var(--mono); font-size:.68rem; text-transform: uppercase; letter-spacing:.1em; color: var(--texto2);
           text-align:center; }}
[class*="st-key-dia_"] button {{ width:100%; height:60px; position:relative; justify-content:flex-start; align-items:flex-end;
    padding:.25rem .45rem !important; border-radius:5px; }}
[class*="st-key-dia_"] button p {{ font-family: var(--mono); font-size: .95rem !important; font-weight:600; }}
[class*="st-key-dia_"] button::after {{ content:""; position:absolute; top:5px; right:5px; width:22px; height:22px;
    background-repeat:no-repeat; background-size:contain; }}
[class*="st-key-dia_"] button:hover {{ filter: brightness(1.08); }}
{"".join(reglas)}
@media (max-width: 640px) {{
  [data-testid="stHorizontalBlock"]:has([class*="st-key-dia_"], .dia-sem, .mes-cab):not(:has([data-testid="stHorizontalBlock"])) {{
      flex-wrap: nowrap !important; gap: 4px !important; }}
  [data-testid="stHorizontalBlock"]:has([class*="st-key-dia_"], .dia-sem, .mes-cab):not(:has([data-testid="stHorizontalBlock"]))
      > [data-testid="stColumn"] {{ min-width: 0 !important; }}
  [class*="st-key-dia_"] button {{ height: 46px; min-height: 0; padding: .15rem .25rem !important; }}
  [class*="st-key-dia_"] button p {{ font-size: .78rem !important; }}
  [class*="st-key-dia_"] button::after {{ top: 3px; right: 3px; width: 14px; height: 14px; }}
  .dia-sem {{ font-size: .56rem; letter-spacing: 0; }}
  .mes-cab {{ font-size: 1.35rem; }}
}}
.ficha {{ background: var(--sup); border:1px solid var(--linea); border-top: 5px solid var(--amarillo); border-radius:6px;
         padding: .9rem 1.1rem 1rem; }}
.ficha .cuando {{ font-family: var(--titulo); font-size: 2.1rem; line-height: 1.02; color: var(--texto); }}
.ficha .conjunto {{ font-size: .8rem; color: var(--texto2); margin: .25rem 0 .7rem; line-height:1.35; }}
.ficha .bloque {{ border-top: 1px dashed var(--linea); padding: .6rem 0 .2rem; }}
.ficha .etq {{ font-family: var(--mono); font-size:.66rem; letter-spacing:.1em; text-transform:uppercase; color: var(--texto2);
              margin-bottom:.35rem; }}
.ficha .clima {{ display:flex; gap:.7rem; align-items:flex-start; }}
.ficha .clima b {{ display:block; font-family: var(--titulo); font-weight:400; font-size:1.2rem; text-transform:uppercase;
                  letter-spacing:.03em; line-height:1.1; margin-bottom:.25rem; color: var(--texto); }}
.datos-fila {{ display:flex; flex-wrap:wrap; gap:.25rem 1.1rem; font-size:.8rem; color: var(--texto2); }}
.datos-fila em {{ font-style:normal; font-family: var(--mono); font-weight:600; color: var(--texto); margin-right:.2rem; }}
.grande {{ font-family: var(--titulo); font-size: 2.2rem; line-height:1; color: var(--texto); }}
.grande small {{ font-family: var(--mono); font-size:.75rem; color: var(--texto2); margin-left:.4rem; }}
.barra-niv {{ display:flex; gap:2px; height:14px; margin:.45rem 0 .35rem; }}
.barra-niv i {{ display:block; height:100%; }}
.barra-niv i:first-child {{ border-radius:3px 0 0 3px; }} .barra-niv i:last-child {{ border-radius:0 3px 3px 0; }}
.fallas {{ width:100%; border-collapse:collapse; font-size:.84rem; }}
.fallas, .fallas tr, .fallas td, .alc, .alc tr, .alc th, .alc td {{ border-left:none !important; border-right:none !important;
    border-top:none !important; background: transparent !important; }}
.fallas td {{ padding:.22rem 0; color: var(--texto); border-bottom:1px dashed var(--linea) !important; }}
.fallas td.n {{ text-align:right; font-family: var(--mono); font-weight:600; }}
.fallas td.m {{ text-align:right; font-family: var(--mono); font-size:.74rem; color: var(--texto2); padding-left:.8rem; }}
.alc {{ width:100%; border-collapse:collapse; font-size:.84rem; }}
.alc th {{ font-family: var(--mono); font-size:.64rem; letter-spacing:.08em; text-transform:uppercase; color: var(--texto2);
          font-weight:400; text-align:right; padding:.3rem .3rem; border-bottom:1px solid var(--linea) !important; }}
.alc th:first-child, .alc td:first-child {{ text-align:left; }}
.alc td {{ padding:.32rem .3rem; border-bottom:1px dashed var(--linea) !important; text-align:right; font-family: var(--mono); white-space:nowrap;
          color: var(--texto); }}
.alc td:first-child {{ font-family: inherit; }}
.alc td.barra {{ width:28%; }}
.alc td:first-child {{ white-space:normal; }}
.alc td.barra i {{ display:block; height:8px; border-radius:2px; background: {c['niveles']['alto']}; }}
</style>"""


def grafica_anual(t: pd.DataFrame, colores: list, metrica: str) -> alt.LayerChart:
    _, columna, _ = METRICAS[metrica]
    d = pd.DataFrame({
        "fecha_txt": t["fecha"].dt.strftime("%Y-%m-%d"),
        "semana": (t["fecha"] - LUNES_0).dt.days // 7,
        "dia": t["fecha"].dt.weekday,
        "relleno": [col or "transparent" for col in colores],
        "borde": [c["morado"] if h else (c["linea"] if col is None else c["fondo"]) for h, col in zip(t["hueco"], colores)],
        "Día": [fecha_larga(f.date(), con_dia=True) for f in t["fecha"]],
        "Dato": [formato(metrica, v) or "" for v in t[columna]],
        "Clima": t["clase"].map(CLASE_TXT).fillna("sin dato") if "clase" in t else "sin dato",
        "Nota": ["casi sin captura de reportes (hueco de abril)" if h else motivo_sin_dato(f.date(), metrica)
                 for h, f in zip(t["hueco"], t["fecha"])],
    })
    inicio_mes = {int((pd.Timestamp(2023, m, 1) - LUNES_0).days // 7) + (pd.Timestamp(2023, m, 1).weekday() > 3): MESES[m - 1][:3]
                  for m in range(1, 13)}
    etiqueta_mes = " : ".join(f"datum.value == {s} ? '{n}'" for s, n in inicio_mes.items()) + " : ''"
    etiqueta_dia = "datum.value == 0 ? 'lun' : datum.value == 2 ? 'mié' : datum.value == 4 ? 'vie' : ''"
    sel = alt.selection_point(name="dia", fields=["fecha_txt"], on="click", clear=False)
    x = alt.X("semana:O", scale=alt.Scale(paddingInner=.14),
              axis=alt.Axis(title=None, orient="top", labelExpr=etiqueta_mes, ticks=False, domain=False, labelAngle=0,
                            labelAlign="left", labelPadding=6))
    y = alt.Y("dia:O", scale=alt.Scale(paddingInner=.14),
              axis=alt.Axis(title=None, labelExpr=etiqueta_dia, ticks=False, domain=False, labelPadding=6))
    base = alt.Chart(d).encode(x=x, y=y)
    cuadros = base.mark_rect(cornerRadius=3, strokeWidth=1.4, cursor="pointer").encode(
        fill=alt.Fill("relleno:N", scale=None), stroke=alt.Stroke("borde:N", scale=None),
        tooltip=["Día", "Dato", "Clima", "Nota"]).add_params(sel)
    marcado = base.transform_filter(alt.datum.fecha_txt == ss["fecha_cal"].isoformat()).mark_rect(
        cornerRadius=3, fill="transparent", stroke=c["amarillo"], strokeWidth=3)
    return (alt.layer(cuadros, marcado).properties(height=7 * 21, width="container")
            .configure(background="transparent", font="IBM Plex Sans")
            .configure_view(stroke=None)
            .configure_axis(labelColor=c["texto2"], labelFont="IBM Plex Mono", labelFontSize=11, grid=False))


def ficha_dia(f: pd.Series, mediana: pd.Series) -> str:
    d = f["fecha"].date()
    if f["conjunto"] == "prueba":
        conjunto = "Día de prueba (agosto a diciembre): el modelo no lo vio al entrenar."
    elif f["conjunto"] == "validacion":
        conjunto = "Día de validación (febrero a julio): con estos días se fijaron los cortes de los niveles."
    else:
        conjunto = motivo_sin_dato(d, "riesgo")
    if f["hueco"]:
        conjunto += " Ojo: del 12 al 30 de abril casi no se capturaron reportes de SACMEX, así que pocas fallas aquí " \
                    "es falta de captura, no calles sanas."
    partes = [f'<div class="etq">Día elegido</div><div class="cuando">{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}</div>'
              f'<div class="conjunto">{conjunto}</div>']
    if isinstance(f.get("clase"), str):
        partes.append(
            f'<div class="bloque"><div class="etq">Clima</div><div class="clima">'
            f'{icono_clima(f["clase"], c["texto"], c["sup2"], c["amarillo"], c["azul"])}<div><b>{CLASE_TXT[f["clase"]]}</b>'
            f'<div class="datos-fila"><span><em>{f["lluvia_max_mm"]:.1f}</em>mm de lluvia</span>'
            f'<span><em>{f["horas_lluvia"]:.0f}</em>horas con lluvia</span>'
            f'<span><em>{f["temp_max"]:.0f}°</em>de máxima</span><span><em>{f["temp_min"]:.0f}°</em>de mínima</span>'
            f'</div></div></div></div>')
    if not pd.isna(f["pct_alto_critico"]):
        total = int(f["celdas"])
        barra = "".join(f'<i style="width:{100 * f[k] / total:.2f}%;background:{c["niveles"][k]}" '
                        f'title="{NOMBRE_NIVEL[k]}: {int(f[k]):,} hexágonos"></i>' for k in NIVELES if f[k] > 0)
        cuenta = "".join(f'<span><span class="caja" style="background:{c["niveles"][k]}"></span>'
                         f'<em>{int(f[k]):,}</em>{NOMBRE_NIVEL[k]}</span>' for k in NIVELES)
        partes.append(
            f'<div class="bloque"><div class="etq">Riesgo de falla en las siguientes 72 horas</div>'
            f'<div class="grande">{f["pct_alto_critico"]:.1f}%<small>de los {total:,} hexágonos en alto o crítico</small></div>'
            f'<div class="barra-niv">{barra}</div><div class="datos-fila leyenda-niv">{cuenta}</div></div>')
    filas = "".join(
        f'<tr><td>{datos.NOMBRE_FAMILIA[k]}</td><td class="n">{int(f[k]):,}</td>'
        f'<td class="m">mediana del año {mediana[k]:,.0f}</td></tr>' for k in FAMILIAS if not pd.isna(f.get(k)))
    partes.append(f'<div class="bloque"><div class="etq">Reportes de ese día</div><table class="fallas">{filas}</table></div>')
    return f'<div class="ficha">{"".join(partes)}</div>'


def tabla_alcaldias(niv: pd.DataFrame) -> str:
    por = (niv.assign(ac=niv["nivel"].isin(["alto", "critico"])).groupby("alcaldia")
           .agg(celdas=("celda_h3", "size"), ac=("ac", "sum")).assign(pct=lambda x: 100 * x["ac"] / x["celdas"])
           .sort_values(["pct", "ac"], ascending=False))
    filas = "".join(f'<tr><td>{a}</td><td class="barra"><i style="width:{r.pct:.1f}%"></i></td><td>{r.pct:.0f}%</td>'
                    f'<td>{int(r.ac):,} de {int(r.celdas):,}</td></tr>' for a, r in por.iterrows())
    return ('<table class="alc"><tr><th>Alcaldía</th><th></th><th>% en alto o crítico</th><th>Hexágonos</th></tr>'
            f'{filas}</table>')


# ---------------------------------------------------------------- página

iniciar_estado()
leer_seleccion_anual()
t = datos.calendario_2023()
metrica = ss["metrica_cal"]
nombre_m, columna, unidad = METRICAS[metrica]
tope, colores = escala(t, columna)
st.html(css_pagina(t, colores, metrica))

st.html('<div class="kicker">Estación 3</div><div class="seccion">Calendario 2023</div>'
        '<div class="bajada">Cada cuadro es un día. Elige uno para ver cómo llovió, qué se reportó y qué tan '
        'riesgosa estaba la ciudad, y después maneja ese día.</div>')

with st.container(key="metrica"):
    st.segmented_control("Color de cada día", list(METRICAS), format_func=lambda k: METRICAS[k][0], key="w_metrica",
                         on_change=_elegir_metrica, label_visibility="collapsed")
fmt_tope = {"riesgo": f"{tope:.0f}%", "fallas": f"{tope:,.0f}", "lluvia": f"{tope:.1f} mm"}[metrica]
pasos = "".join(f'<i style="background:{col}"></i>' for col in c["secuencial"])
st.html(f'<div class="leyenda-cal"><span class="rampa">0<span class="pasos">{pasos}</span>{fmt_tope} o más</span><span>{unidad}</span>'
        f'<span><span class="caja" style="border:1.5px dashed {c["morado"]}"></span>hueco de captura de abril</span>'
        + (f'<span><span class="caja" style="border:1px solid {c["linea"]}"></span>sin niveles (enero y del 29 al 31 '
           'de diciembre)</span>' if metrica == "riesgo" else "") + '</div>')
st.altair_chart(grafica_anual(t, colores, metrica), on_select="rerun", selection_mode="dia", key="anio",
                width="stretch")

st.html('<hr class="regla">')
fecha_cal = ss["fecha_cal"]
fila = t.loc[t["fecha"] == pd.Timestamp(fecha_cal)].iloc[0]
mediana = t.loc[~t["hueco"], FAMILIAS].median()
izq, der = st.columns([1.35, 1], gap="large")
with izq:
    mes = ss["mes_cal"]
    n1, n2, n3 = st.columns([1, 4, 1], vertical_alignment="center")
    n1.button("‹", key="mes_prev", on_click=_mover_mes, args=(-1,), disabled=mes == 1, width="stretch",
              help="Mes anterior")
    n2.html(f'<div class="mes-cab">{MESES[mes - 1]} 2023</div>')
    n3.button("›", key="mes_next", on_click=_mover_mes, args=(1,), disabled=mes == 12, width="stretch",
              help="Mes siguiente")
    for col, nombre in zip(st.columns(7, gap="small"), DIAS):
        col.html(f'<div class="dia-sem">{nombre[:3]}</div>')
    for semana in calendar.Calendar(firstweekday=0).monthdayscalendar(2023, mes):
        for col, n in zip(st.columns(7, gap="small"), semana):
            if n:
                d = date(2023, mes, n)
                with col, st.container(key=f"dia_{d:%m%d}"):
                    f = t.loc[t["fecha"] == pd.Timestamp(d)].iloc[0]
                    st.button(str(n), key=f"b_{d:%m%d}", on_click=_elegir_dia, args=(d,), width="stretch",
                              help=f"{fecha_larga(d, con_dia=True)}: {formato(metrica, f[columna])}")
    st.caption("El símbolo de cada día es su clima real (Open-Meteo): sol, nube o lluvia.")
with der:
    html_svg(ficha_dia(fila, mediana))
    con_niveles = not pd.isna(fila["pct_alto_critico"])
    if st.button("Manejar este día", type="primary", icon=":material/directions_car:", disabled=not con_niveles,
                 width="stretch", help=None if con_niveles else motivo_sin_dato(fecha_cal, "riesgo")):
        ss["fecha"] = fecha_cal
        ss["cal_visto"] = fecha_cal
        st.switch_page("paginas/recorrido.py")

if con_niveles:
    st.html('<hr class="regla"><div class="kicker">Mapa del día</div>'
            f'<div class="seccion">Dónde estaba el riesgo el {fecha_larga(fecha_cal)}</div>')
    niv = datos.niveles_de(fecha_cal.isoformat())
    m1, m2 = st.columns([1.5, 1], gap="large")
    with m1:
        m = mapas.mapa_base(modo())
        mapas.capa_niveles(m, niv, c, incluir_bajo=True)
        mapas.leyenda(m, [(c["niveles"][k], NOMBRE_NIVEL[k], "cuadro") for k in NIVELES], c)
        st_folium(m, height=520, use_container_width=True, returned_objects=[], key="mapa_dia")
    with m2:
        html_svg(tabla_alcaldias(niv))
    st.caption("Nivel del día: riesgo de una falla secundaria (bache, coladera, desazolve, fuga o socavón) en las 72 "
               "horas siguientes, con lo sabido al cierre del día. Los cortes de cada nivel se fijaron por temporada "
               "(t19). Ojo con el sesgo de reporte: donde se reporta menos, el riesgo sale más bajo.")
