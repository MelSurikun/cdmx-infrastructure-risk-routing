"""Quiénes somos: el equipo, para qué sirve Tomber, cómo se juntaría con Waze y con otras piezas de la ciudad, cómo se
llevaría a otras ciudades, los sprints (con lo que hizo cada quien) y las fuentes de datos.

Lo que hizo cada quien sale del tablero de tareas (docs/plan_proyecto.md); lo de Waze, de su sección en el mismo
archivo y de normalizar_eventos en src/ruteo.py. Sin fotos: cada credencial lleva las iniciales (si el equipo quiere
fotos, se ponen en app/static/equipo/ y se cambia aquí).
"""

from __future__ import annotations

import streamlit as st

from comun.estilo import html_svg, paleta, texto_sobre
from comun.ilustraciones import skyline

REPO = "https://github.com/MelSurikun/cdmx-infrastructure-risk-routing"
c = paleta()

# (nombre, iniciales, rol, color de su credencial)
EQUIPO = [
    ("Juan De Dios Morales Martínez", "JM", "Reporte y acta", "amarillo"),
    ("Melanie Hernández López", "MH", "Datos, minería y app", "morado"),
    ("Santiago Alexey Corona Cubeiro", "SC", "Modelos y ruteo", "azul"),
]
COLOR_PERSONA = {"Juan": "amarillo", "Melanie": "morado", "Santiago": "azul", "Todos": "texto2"}

# (sprint, título, fase de CRISP-DM, [(quién, qué hizo)])
SPRINTS = [
    ("S1", "Bases y datos limpios", "Comprensión del negocio y de los datos",
     [("Melanie", "objetivo y problema de minería, repositorio y entorno, limpieza de las fuentes, capas geográficas, "
                  "malla H3 y grafo vial")]),
    ("S2", "Integración y exploración", "Comprensión de los datos",
     [("Melanie", "tabla de hechos, exploración en espacio y tiempo, calidad de datos, modelo estrella y sesgo de "
                  "reporte"),
      ("Santiago", "prueba de Knox")]),
    ("S3", "Dataset de modelado y caracterización", "Preparación de los datos",
     [("Melanie", "tabla de celda por día, variables, tipologías de zonas, reglas de asociación, cubos OLAP, "
                  "correlaciones y excepciones")]),
    ("S4", "Modelos de riesgo y niveles", "Modelado",
     [("Melanie", "línea base y regresión logística, calibración, niveles de riesgo y SHAP"),
      ("Santiago", "árbol, Random Forest y LightGBM, matriz de confusión y pipeline documentado")]),
    ("S5", "Ruteo, evaluación y app", "Evaluación y despliegue",
     [("Santiago", "ruteo adaptativo, evaluación del ruteo contra el placebo y diagramas de arquitectura"),
      ("Melanie", "evaluación final del modelo y esta app")]),
    ("S6", "Cierre y entrega", "Práctica 6",
     [("Juan", "reporte final, con una sección de cada quien, y acta constitutiva"),
      ("Melanie", "paquete de datos históricos y código"),
      ("Todos", "presentación, evidencias y video")]),
]

USOS = [
    ("Quien maneja", "Antes de salir, ve qué zonas de su camino están en alto o crítico y toma la ruta que las rodea."),
    ("SACMEX", "Sabe en qué hexágonos conviene destapar coladeras antes de que empiece a llover, no después del "
               "reporte."),
    ("Protección Civil", "En un día de tormenta tiene una lista corta de zonas que vigilar primero."),
]

OTRAS_PIEZAS = [
    ("Pronóstico de lluvia", "Hoy el clima sale del histórico de Open-Meteo. Con el pronóstico del Servicio "
     "Meteorológico Nacional, el escenario de lluvia se activaría solo la noche anterior."),
    ("Cámaras del C5", "Antes de cerrar calles en la ruta, una cámara cercana confirmaría si el encharcamiento "
     "sigue ahí."),
    ("*0311 y Locatel", "Al recibir un reporte, la operadora vería si esa zona ya estaba en alto o crítico, y lo "
     "atendería primero."),
    ("Transporte y reparto", "Metrobús, RTP o una flota de reparto planearían sus desvíos con el perfil de camión, "
     "que prefiere avenidas y aguanta más el agua."),
]

OTRAS_CIUDADES = [
    ("Reportes de fallas con fecha y lugar", "SACMEX y *0311",
     "Los sistemas 311 de Nueva York y Chicago publican los suyos como datos abiertos, con baches y calles inundadas"),
    ("Mapa de peligro de inundación", "Atlas de Riesgos de la CDMX",
     "Los atlas municipales de riesgo en México; en Estados Unidos, los mapas de zonas inundables de FEMA"),
    ("Calles", "OpenStreetMap", "El mismo: cubre todo el mundo"),
    ("Hexágonos", "H3, resolución 8", "Los mismos: la malla es global"),
    ("Clima", "Open-Meteo", "El mismo: tiene histórico y pronóstico de cualquier punto"),
]

FUENTES = [
    ("SACMEX", "Reportes de 2023: fugas, socavones, encharcamientos y otras fallas de drenaje",
     "Portal de Datos Abiertos de la CDMX"),
    ("*0311", "Solicitudes ciudadanas de 2023: baches, coladeras, desazolve y fugas", "Portal de Datos Abiertos de la CDMX"),
    ("Atlas de Riesgo", "Peligro de inundación por AGEB (SPCGIR 2019), para el escenario de lluvia",
     "Portal de Datos Abiertos de la CDMX"),
    ("Censo 2020 e IDS", "Población, internet e Índice de Desarrollo Social por AGEB", "INEGI y EVALÚA, en el mismo portal"),
    ("OpenStreetMap", "Red de calles para el ruteo y mapas base", "Colaboradores de OpenStreetMap"),
    ("Open-Meteo", "Lluvia, nubosidad y temperatura diarias de 2023 (solo para la app)", "Reanálisis histórico"),
]

st.html("""<style>
.credenciales { display:grid; grid-template-columns: repeat(auto-fit, minmax(16.5rem, 1fr)); gap: 1.3rem; margin-top:.4rem; }
.cred { background: var(--sup); border:1px solid var(--linea); border-radius: 10px; overflow:hidden; position:relative; }
.cred .banda { height: 46px; position:relative; }
.cred .banda span { position:absolute; right:12px; top:14px; font-family: var(--mono); font-size:.68rem; letter-spacing:.14em; }
.cred .ini { width:74px; height:74px; border-radius:50%; margin:-37px 0 0 18px; position:relative; border:4px solid var(--sup);
             background: var(--asfalto); color:#fff; display:flex; align-items:center; justify-content:center;
             font-family: var(--titulo); font-size:1.7rem; letter-spacing:.04em; }
.cred .cuerpo { padding: .6rem 1.2rem 1.1rem; }
.cred h3 { font-family: var(--titulo); font-weight:400; font-size:1.45rem; line-height:1.08; margin:0; padding:0; color: var(--texto); }
.cred .rol { font-family: var(--mono); font-size:.7rem; letter-spacing:.1em; text-transform:uppercase; color: var(--texto2);
             margin-top:.35rem; }
.materia { display:grid; grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr)); gap:.2rem 1.5rem; margin:1.2rem 0 .2rem;
           border-top:1px dashed var(--linea); border-bottom:1px dashed var(--linea); padding:.8rem 0; }
.materia div span, .etq { display:block; font-family: var(--mono); font-size:.66rem; letter-spacing:.1em; text-transform:uppercase;
                    color: var(--texto2); }
.materia div b { font-weight:500; font-size:1rem; color: var(--texto); }
.texto-largo { font-size:1.02rem; line-height:1.6; color: var(--texto); max-width: 50rem; margin: 0 0 .8rem; }
.usos { display:grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 1.4rem; margin: .6rem 0 .2rem; }
.usos div { border-top: 3px solid var(--texto); padding-top:.55rem; }
.usos b, .piezas b { display:block; font-family: var(--titulo); font-weight:400; font-size:1.2rem; color: var(--texto);
                     margin-bottom:.25rem; letter-spacing:.01em; }
.usos p, .piezas p { font-size:.92rem; line-height:1.5; color: var(--texto); margin:0; }
.dos { display:grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.4rem; margin: .6rem 0 1.4rem; }
.ficha-lado { background: var(--sup); border:1px solid var(--linea); border-radius: 8px; padding: 1rem 1.2rem 1.1rem; }
.ficha-lado h4 { font-family: var(--titulo); font-weight:400; font-size:1.5rem; margin:.15rem 0 .45rem; padding:0; color: var(--texto); }
.ficha-lado p { font-size:.95rem; line-height:1.55; color: var(--texto); margin:0 0 .5rem; }
.ficha-lado p.punto { font-size:.86rem; color: var(--texto2); margin:0; }
.ficha-lado.waze { border-top: 5px solid var(--azul); }
.ficha-lado.tomber { border-top: 5px solid var(--morado); }
.pasos-union { display:grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1.4rem; }
.pasos-union .num { font-family: var(--mono); font-weight:600; font-size:.8rem; color: var(--texto); width:30px; height:30px;
                    border-radius:50%; border:2px solid var(--texto); display:flex; align-items:center; justify-content:center;
                    margin-bottom:.5rem; }
.pasos-union b { display:block; font-family: var(--titulo); font-weight:400; font-size:1.2rem; color: var(--texto); margin-bottom:.25rem; }
.pasos-union p { font-size:.92rem; line-height:1.5; color: var(--texto); margin:0; }
.pasos-union code { font-size:.8rem; }
.piezas { display:grid; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); gap: 1.2rem 1.6rem; margin-top:.4rem; }
.piezas div { border-left: 3px solid var(--amarillo); padding-left: .8rem; }
@media (max-width: 900px) { .dos, .pasos-union { grid-template-columns: 1fr; } }
.tabla { width:100%; border-collapse:collapse; font-size:.9rem; }
.tabla, .tabla tr, .tabla th, .tabla td { border-left:none !important; border-right:none !important;
    border-top:none !important; background: transparent !important; }
.tabla th { font-family: var(--mono); font-size:.64rem; letter-spacing:.08em; text-transform:uppercase; color: var(--texto2);
            font-weight:400; text-align:left; padding:.35rem .5rem; border-bottom:1px solid var(--linea) !important; }
.tabla td { padding:.5rem .5rem; border-bottom:1px dashed var(--linea) !important; color: var(--texto); vertical-align:top; }
.tabla td:first-child { font-family: var(--titulo); font-size:1.08rem; }
.tabla td:last-child { color: var(--texto2); font-size:.86rem; }
.sprints { position:relative; margin-top:.6rem; }
.sprint:not(:last-child)::before { content:""; position:absolute; left:19px; top:24px; bottom:-24px; width:4px;
    background: var(--morado); }
.sprint { position:relative; display:grid; grid-template-columns: 42px minmax(0, 15rem) minmax(0, 1fr); gap: .4rem 1.3rem;
          align-items:start; padding: .2rem 0 1.1rem; }
.sprint .disco { position:relative; z-index:1; width:42px; height:42px; border-radius:50%; border:3px solid var(--texto); background: var(--fondo);
                 display:flex; align-items:center; justify-content:center; font-family: var(--mono); font-weight:600;
                 font-size:.82rem; color: var(--texto); box-sizing:border-box; }
.sprint h4 { font-family: var(--titulo); font-weight:400; font-size:1.2rem; line-height:1.1; margin:.35rem 0 .15rem; padding:0;
             color: var(--texto); }
.sprint .fase { font-family: var(--mono); font-size:.7rem; color: var(--texto2); line-height:1.35; }
.sprint ul { list-style:none; margin:.4rem 0 0; padding:0; }
.sprint li { font-size:.92rem; line-height:1.45; color: var(--texto); margin:0 0 .3rem; }
.sprint li b { font-weight:600; margin-right:.35rem; }
.sprint li i { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:.45rem; vertical-align:1px; }
@media (max-width: 900px) { .sprint { grid-template-columns: 42px minmax(0, 1fr); } .sprint ul { grid-column: 2; } }
</style>""")

st.html('<div class="kicker">Estación 5</div><div class="seccion">Quiénes somos</div>'
        '<div class="bajada">Somos el equipo 3 de Minería de Datos. Tomber nació de una pregunta sencilla: si la ciudad '
        'reporta cientos de fallas al día, ¿se puede saber por dónde conviene no pasar mañana?</div>')

tarjetas = "".join(
    f'<div class="cred"><div class="banda" style="background:{c[col]}">'
    f'<span style="color:{texto_sobre(c[col])}">EQUIPO 3</span></div><div class="ini">{ini}</div>'
    f'<div class="cuerpo"><h3>{nombre}</h3><div class="rol">{rol}</div></div></div>'
    for nombre, ini, rol, col in EQUIPO)
st.html(f'<div class="credenciales">{tarjetas}</div>')

st.html('<div class="materia">'
        '<div><span>Materia</span><b>Minería de Datos</b></div>'
        '<div><span>Profesor</span><b>Roberto Eswart Zagal Flores</b></div>'
        '<div><span>Grupo</span><b>5AV1, equipo 3</b></div>'
        '<div><span>Escuela</span><b>ESCOM, Instituto Politécnico Nacional</b></div>'
        '</div>')

# ---------- el proyecto ----------
st.html('<hr class="regla"><div class="kicker">El proyecto</div><div class="seccion">Para qué sirve Tomber</div>'
        '<p class="texto-largo">Tomber junta lo que la ciudad ya registra (fugas, baches, coladeras tapadas y '
        'encharcamientos) y lo vuelve un mapa de riesgo para los próximos tres días. Con ese mapa traza rutas que se '
        'alejan de las zonas donde es más probable que algo falle. No busca reemplazar a las apps de navegación: a ellas '
        'les falta lo que nosotros tenemos, la memoria de un año completo de fallas, y a nosotros nos falta lo que ellas '
        'tienen, saber qué está pasando en este momento.</p>'
        '<div class="usos">' + "".join(f'<div><b>{q}</b><p>{t}</p></div>' for q, t in USOS) + '</div>')

st.html('<hr class="regla"><div class="kicker">Con Waze</div><div class="seccion">Lo que sabe Waze y lo que sabe Tomber</div>'
        '<div class="dos">'
        '<div class="ficha-lado waze"><span class="etq">Waze</span><h4>Lo que está pasando</h4>'
        '<p>Miles de conductores avisan en el momento de un choque, un bache o una calle inundada, y Waze reacomoda el '
        'tráfico con eso.</p><p class="punto">Lo que no ve: lo que todavía no pasa.</p></div>'
        '<div class="ficha-lado tomber"><span class="etq">Tomber</span><h4>Lo que probablemente va a pasar</h4>'
        '<p>Aprende de un año de reportes de SACMEX y *0311 en qué hexágonos se rompen las cosas y con qué clima, y '
        'avisa antes de que alguien lo reporte.</p><p class="punto">Lo que no ve: el choque de hace cinco minutos.</p>'
        '</div></div>'
        '<div class="pasos-union">'
        '<div><div class="num">1</div><b>De Waze a Tomber</b><p>El ruteo ya lee alertas con el formato de Waze: una '
        'inundación, un bache o un cierre reportado ahí bloquea o encarece las calles cercanas igual que un reporte de '
        'SACMEX, con el radio de 500 m y la ventana de 24 horas que salieron de la prueba de Knox. Para recibirlas hace '
        'falta el convenio de Waze for Cities, del que la SEMOVI ya es socia.</p></div>'
        '<div><div class="num">2</div><b>De Tomber a Waze</b><p>Con el mismo convenio, las ciudades le mandan a Waze '
        'cierres y avisos. Las zonas en crítico de un día de lluvia podrían ir como avisos preventivos, para que Waze '
        'las tome en cuenta antes de que el primer coche se quede atorado.</p></div>'
        '<div><div class="num">3</div><b>Con el tiempo, el historial</b><p>Un año de alertas de Waze sería otra fuente de '
        'reportes, que no depende de quién llama al *0311, para volver a entrenar el modelo. Hoy no hay un conjunto '
        'abierto de Waze para la CDMX en 2023; por eso quedó como trabajo futuro.</p></div>'
        '</div>')

st.html('<hr class="regla"><div class="kicker">Con otras piezas de la ciudad</div>'
        '<div class="seccion">Lo que se podría conectar</div><div class="piezas">'
        + "".join(f'<div><b>{q}</b><p>{t}</p></div>' for q, t in OTRAS_PIEZAS) + '</div>')

st.html('<hr class="regla"><div class="kicker">Fuera de la CDMX</div><div class="seccion">¿Y en otra ciudad?</div>'
        '<p class="texto-largo">Casi todo Tomber se puede llevar a otro lado: la malla H3 cubre todo el planeta, las '
        'calles salen de OpenStreetMap y Open-Meteo tiene el clima de cualquier punto. Lo que cambia de una ciudad a '
        'otra son los reportes y el mapa de peligro.</p>'
        '<table class="tabla"><tr><th>Qué necesita</th><th>En la CDMX</th><th>En otra ciudad</th></tr>' + "".join(
            f'<tr><td>{q}</td><td>{a}</td><td>{o}</td></tr>' for q, a, o in OTRAS_CIUDADES) + '</table>'
        '<p class="texto-largo" style="margin-top:.9rem">Lo que no se copia es el modelo: se entrena de nuevo con los '
        'reportes de la ciudad, y el radio y la ventana de Knox se vuelven a medir, porque cada ciudad se inunda distinto. '
        'En México, Guadalajara y Monterrey tienen lluvias fuertes cada año; el primer paso ahí sería publicar sus '
        'reportes ciudadanos como datos abiertos, como ya lo hace la CDMX.</p>')

# ---------- cómo lo hicimos ----------
def _persona(quien: str) -> str:
    # solo el color de la credencial de quien la hizo (gris: todo el equipo), sin el nombre
    col = c[COLOR_PERSONA[quien]]
    return f'<i style="background:{col}"></i>'


st.html('<hr class="regla"><div class="kicker">Cómo lo hicimos</div><div class="seccion">Seis sprints, con CRISP-DM</div>'
        '<div class="sprints">' + "".join(
            f'<div class="sprint"><div class="disco">{n}</div><div><h4>{t}</h4><div class="fase">{fase}</div></div>'
            f'<ul>{"".join(f"<li>{_persona(q)}{que}</li>" for q, que in hechos)}</ul></div>'
            for n, t, fase, hechos in SPRINTS)
        + '</div>')

st.html('<hr class="regla"><div class="kicker">De dónde salen los datos</div><div class="seccion">Fuentes</div>'
        '<table class="tabla"><tr><th>Fuente</th><th>Qué usamos</th><th>Quién la publica</th></tr>' + "".join(
            f'<tr><td style="white-space:nowrap">{f}</td><td>{q}</td><td>{p}</td></tr>' for f, q, p in FUENTES)
        + '</table>')
st.caption("Las descargas, sus fechas y sus huellas SHA-256 están en docs/fuentes_datos.md. Todos los resultados están "
           "agregados por hexágono: ningún dato identifica a una persona.")
st.page_link(REPO, label="Ver el código en GitHub", icon=":material/code:")

html_svg(skyline(alto=300, animar=False))
