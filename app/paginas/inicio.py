"""Inicio: portada con el skyline que se dibuja solo, cifras del proyecto, cómo funciona y el día más difícil."""

from __future__ import annotations

import streamlit as st

from comun import datos
from comun.estilo import html_svg, modo, paleta
from comun.ilustraciones import skyline
from comun.textos import NOMBRE_NIVEL, fecha_larga

c = datos.cifras_inicio()
sombra = "0 0 18px currentColor" if modo() == "noche" else "none"
leyenda_niveles = "".join(f'<span style="background:{col}"></span>{NOMBRE_NIVEL[k]} '
                          for k, col in paleta()["niveles"].items())

st.html(f"""
<style>
.hero {{ display:grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 2.5rem; align-items:end; }}
.hero .lado {{ font-family: var(--mono); font-size:.8rem; color: var(--texto2); border-left: 2px solid var(--morado);
              padding-left: 1rem; line-height:1.65; }}
.hero .lado b {{ color: var(--texto); }}
@media (max-width: 900px) {{ .hero {{ grid-template-columns: 1fr; }} }}
.cifras .fila {{ display:grid; grid-template-columns: 15rem 1fr; gap: 1.5rem; align-items: baseline;
                border-top: 1px dashed var(--linea); padding: .9rem 0; }}
.cifras .num {{ font-family: var(--mono); font-weight: 600; font-size: 2.6rem; letter-spacing: -.02em; line-height:1;
               text-shadow: {sombra}; }}
.cifras .fila:nth-child(1) .num {{ color: var(--amarillo-txt); }}
.cifras .fila:nth-child(2) .num {{ color: var(--morado); }}
.cifras .fila:nth-child(3) .num {{ color: var(--azul); }}
.cifras .fila:nth-child(4) .num {{ color: var(--texto); }}
.cifras .txt {{ font-size: 1.02rem; max-width: 44rem; line-height: 1.5; color: var(--texto); }}
.cifras .txt small {{ display:block; font-family: var(--mono); font-size:.74rem; color: var(--texto2); margin-top:.3rem; }}
.niveles-mini span {{ display:inline-block; width: 13px; height: 13px; margin-right: 3px; vertical-align: -2px; outline: 1px solid var(--linea); }}
.calle-pasos {{ margin-top: .4rem; }}
.calle-pasos .asfalto {{ position:relative; height: 46px; background: #2B2D31; border-radius: 3px; }}
.calle-pasos .asfalto::before {{ content:""; position:absolute; left:2%; right:2%; top: 21px; height: 0;
    border-top: 4px dashed var(--amarillo); }}
.calle-pasos .paradas {{ display:grid; grid-template-columns: repeat(3, 1fr); position:relative; margin-top:-46px; }}
.calle-pasos .parada {{ display:flex; flex-direction:column; align-items:center; text-align:center; padding: 0 1.2rem; }}
.calle-pasos .disco {{ width: 46px; height: 46px; border-radius: 50%; border: 4px solid #2B2D31; color: #fff;
    display:flex; align-items:center; justify-content:center; font-family: var(--mono); font-weight:600; position:relative; z-index:1; }}
.calle-pasos .parada:nth-child(1) .disco {{ background: var(--amarillo); color: #1B1B1B; }}
.calle-pasos .parada:nth-child(2) .disco {{ background: var(--morado); }}
.calle-pasos .parada:nth-child(3) .disco {{ background: var(--azul); }}
.calle-pasos h4 {{ font-family: var(--titulo); font-weight:400; font-size: 1.45rem; margin: .7rem 0 .3rem; color: var(--texto); }}
.calle-pasos p {{ font-size: .95rem; line-height: 1.45; margin:0; color: var(--texto); }}
.calle-pasos code {{ font-family: var(--mono); background: var(--sup2); color: var(--texto); padding: 0 .25rem; font-size: .85rem; }}
@media (max-width: 640px) {{
  .cifras .fila {{ grid-template-columns: 1fr; gap: .35rem; }}
  .cifras .num {{ font-size: 2.2rem; }}
  .calle-pasos .parada {{ padding: 0 .25rem; }}
  .calle-pasos h4 {{ font-size: 1.1rem; }}
  .calle-pasos p {{ font-size: .82rem; }}
  .calle-pasos code {{ font-size: .72rem; overflow-wrap: anywhere; }}
}}
.recorte {{ border: 1.5px solid var(--texto); background: var(--sup); padding: 1.3rem 1.5rem; position: relative;
           box-shadow: 6px 6px 0 var(--azul), 12px 12px 0 var(--morado); }}
.recorte .fecha {{ font-family: var(--titulo); font-size: 2.6rem; line-height: 1; color: var(--texto); }}
.recorte .dato {{ font-family: var(--mono); font-size: .9rem; margin-top: .6rem; line-height: 1.7; color: var(--texto); }}
.recorte .dato b {{ font-size: 1.15rem; }}
.recorte .dato .d1 {{ color: var(--morado); }} .recorte .dato .d2 {{ color: var(--amarillo-txt); }}
.recorte .sello {{ position:absolute; top: -14px; right: 18px; background: var(--amarillo); color: #1B1B1B;
                  border: 1.5px solid #1B1B1B; font-family: var(--mono); font-size: .7rem; padding: .15rem .5rem;
                  letter-spacing: .08em; text-transform: uppercase; transform: rotate(2deg); }}
</style>
<div class="hero">
  <div>
    <div class="kicker">Minería de datos en la CDMX, 2023</div>
    <div class="titular">¿Qué se está rompiendo <em><span>en tu camino</span></em>?</div>
    <div class="bajada">Fugas, baches, coladeras tapadas y encharcamientos: la ciudad reporta cientos al día. Con los
      reportes de 2023 calculamos, para cada hexágono de la ciudad, el riesgo de que algo falle en los próximos tres
      días, y lo usamos para trazar rutas que lo esquivan.</div>
  </div>
  <div class="lado"><b>Cómo leer esta app</b><br>
    El recorrido: maneja una ruta y mira el riesgo pasar.<br>
    Calendario: elige un día de 2023: clima, fallas y niveles.<br>
    El análisis: cómo llegamos a cada número.<br>
    Quiénes somos: el equipo y las fuentes.</div>
</div>
""")
html_svg(skyline())

b1, b2, b3, _ = st.columns([1.1, 1.1, 1.1, 2.2])
b1.page_link("paginas/recorrido.py", label="Manejar una ruta", icon=":material/arrow_forward:")
b2.page_link("paginas/calendario.py", label="Ver el calendario 2023", icon=":material/arrow_forward:")
b3.page_link("paginas/analisis.py", label="Leer el análisis", icon=":material/arrow_forward:")

st.html('<hr class="regla"><div class="kicker">Lo que encontramos</div><div class="seccion">2023, en cuatro cifras</div>')
st.html(f"""
<div class="cifras">
  <div class="fila"><div class="num">{c['fallas']:,}</div><div class="txt"><b>fallas de agua y de calle</b> reportadas a
    SACMEX y al *0311: fugas, baches, desazolve, coladeras y socavones.
    <small>de {c['reportes']:,} reportes en total, ya limpios y ubicados</small></div></div>
  <div class="fila"><div class="num">{c['encharcamientos']:,}</div><div class="txt">
    <b>encharcamientos.</b> A 500 m o menos de uno, en las 24 horas siguientes aparecen cerca de 15% más fallas que a
    1 o 2 km de distancia.<small>prueba de Knox con permutaciones; por eso la ruta se aleja de ellos</small></div></div>
  <div class="fila"><div class="num">{c['celdas']:,}</div><div class="txt"><b>hexágonos</b> de unos 0.7 km² cubren la
    ciudad. Cada día cada uno recibe un nivel:
    <span class="niveles-mini">{leyenda_niveles}</span>
    <small>malla H3, resolución 8</small></div></div>
  <div class="fila"><div class="num">{c['pr_auc']:.3f}</div><div class="txt"><b>PR-AUC del modelo</b> (LightGBM) al
    predecir si habrá una falla en las próximas 72 horas, en días que nunca vio (agosto a diciembre).
    <small>la métrica principal, porque los días con falla son minoría</small></div></div>
</div>""")

st.html("""<hr class="regla"><div class="kicker">Del reporte a la ruta</div><div class="seccion">Cómo funciona</div>
<div class="calle-pasos">
  <div class="asfalto"></div>
  <div class="paradas">
    <div class="parada"><div class="disco">1</div><h4>Los reportes</h4>
      <p>Cada reporte de SACMEX y del *0311 se limpia, se ubica en su hexágono y se cuenta por día y por tipo de falla.</p></div>
    <div class="parada"><div class="disco">2</div><h4>El riesgo</h4>
      <p>Un LightGBM estima la probabilidad de una falla en las 72 horas siguientes y la corta en cuatro niveles por
      temporada (seca y lluvias).</p></div>
    <div class="parada"><div class="disco">3</div><h4>La ruta</h4>
      <p>Cada calle cuesta <code>largo × (1 + λ × riesgo)</code>. Con lluvia pesa el Atlas de Riesgos; cerca de un
      encharcamiento la calle cuenta como crítica.</p></div>
  </div>
</div>""")

st.html('<hr class="regla">')
izq, der = st.columns([1.25, 1], gap="large", vertical_alignment="center")
with izq:
    st.html(f"""<div class="recorte"><div class="sello">el día más difícil</div>
      <div class="fecha">{fecha_larga(c['peor_dia'])}</div>
      <div class="dato"><b class="d1">{c['peor_dia_ench']}</b> encharcamientos reportados<br>
      <b class="d2">{c['peor_dia_fallas']:,}</b> fallas de agua y de calle</div></div>""")
with der:
    st.markdown("El día con más encharcamientos del periodo con niveles de riesgo. ¿Por dónde te hubiera mandado "
                "la ruta segura?")
    if st.button("Manejar ese día", type="primary", icon=":material/directions_car:"):
        st.session_state["fecha"] = c["peor_dia"]
        st.switch_page("paginas/recorrido.py")
