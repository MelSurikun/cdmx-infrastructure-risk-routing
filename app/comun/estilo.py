"""Lenguaje visual de la app: luces de la CDMX (semáforo y noche) en dos modos, día y noche, y el header de estaciones.

Modos (botón en el header; se guarda en st.session_state["modo"])
    día      papel crema y tinta, como un cuaderno de campo con ilustraciones a línea
    noche    Reforma al anochecer: azul marino, ocaso en el horizonte y ventanas encendidas
Acentos (los mismos en los dos modos, más brillantes de noche): nunca un solo color, sino las luces de la calle
    amarillo   semáforo y ventanas encendidas: cifras, avisos, baches
    morado     jacarandas y encharcamientos (el tono de los encharcamientos en las figuras)
    azul       azul fuerte de las luces de la ciudad: botones, ruta segura, enlaces
    verde/rojo el resto del semáforo, solo para estados (sí/no, mejora/empeora)
Niveles de riesgo: de día, la rampa azul de src/estilo_graficas.py (COLOR_NIVEL), la misma de las figuras del reporte;
de noche, una rampa que brilla más con más riesgo (sobre un mapa oscuro la rampa del reporte no se lee).
Tipografía (se carga en .streamlit/config.toml): Anton en títulos, IBM Plex Sans en texto, IBM Plex Mono en cifras.
"""

from __future__ import annotations

from urllib.parse import quote

import streamlit as st

PALETAS = {
    "dia": {
        "fondo": "#F3EEE4", "sup": "#FBF8F2", "sup2": "#E9E2D4", "texto": "#1B1B1B", "texto2": "#5E5A52",
        "linea": "#CFC6B4", "amarillo": "#F5B800", "amarillo_txt": "#A87A00", "morado": "#7B3FE4",
        "azul": "#1D4ED8", "verde": "#16A34A", "rojo": "#E0263F", "asfalto": "#2B2D31",
        "niveles": {"bajo": "#84b9f3", "medio": "#338ced", "alto": "#1b64be", "critico": "#0e3d7e"},
        # coche rojo, moto amarillo oscuro, camión verde; validados con el skill de dataviz (todos los pares, daltonismo
        # incluido). De noche quedan en ΔE 6.8, válido porque cada vehículo tiene además su propio trazo en los mapas.
        "vehiculos": {"coche": "#D7263D", "moto": "#B88400", "camion": "#08876A"}, "corta": "#5E5A52",
        # magnitud en el calendario: un solo tono, de claro (poco) a oscuro (mucho)
        "secuencial": ["#E4ECF8", "#A9C6EE", "#5F95E0", "#2563C4", "#0E3D7E"],
    },
    "noche": {
        "fondo": "#0B1020", "sup": "#141B36", "sup2": "#1B2446", "texto": "#E9ECF5", "texto2": "#9AA3BF",
        "linea": "#2C3760", "amarillo": "#FFC21A", "amarillo_txt": "#FFC21A", "morado": "#A47BFF",
        "azul": "#4C7DFF", "verde": "#34D399", "rojo": "#FF4D5E", "asfalto": "#0E1328",
        "niveles": {"bajo": "#2B3F7A", "medio": "#3F6FE0", "alto": "#A47BFF", "critico": "#FFC21A"},
        "vehiculos": {"coche": "#FF5A70", "moto": "#C99300", "camion": "#1A9E7C"}, "corta": "#9AA3BF",
        # de noche al revés: lo oscuro se funde con el fondo (poco) y lo claro brilla (mucho)
        "secuencial": ["#22356E", "#2F55B8", "#4C7DFF", "#8FB0FF", "#D6E2FF"],
    },
}

# Estaciones del header: ícono propio dibujado a línea en un cuadro de 24 x 24
ICONOS = {
    "inicio": "M3 20h18M5 20V11l4-3 4 3v9M13 20V6l3-2 3 2v14M8 14h2M16 9h1M16 13h1",
    "recorrido": "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6M3.5 10.5L9 12M15 12l5.5-1.5M12 15v6",
    "calendario": "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5M8 14h2M12 14h2M16 14h0.5M8 17h2M12 17h2",
    "analisis": "M8 3l5 3v6l-5 3-5-3V6zM13 12l3 2v4M16 18l5-3M21 15v-4l-3-2M11 21l2-1",
    "equipo": "M8 9a2.5 2.5 0 1 0 0-5a2.5 2.5 0 1 0 0 5M16 9a2.5 2.5 0 1 0 0-5a2.5 2.5 0 1 0 0 5M3 19c0-4 2-6 5-6s5 2 5 6M11 19c0-4 2-6 5-6s5 2 5 6",
}


def modo() -> str:
    """'dia' o 'noche' (por omisión, día)."""
    return st.session_state.setdefault("modo", "dia")


def paleta() -> dict:
    return PALETAS[modo()]


def _icono_url(trazo: str, color: str) -> str:
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='{color}' "
           f"stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'><path d='{trazo}'/></svg>")
    return "data:image/svg+xml;utf8," + quote(svg)


def _css_noche(c: dict) -> str:
    """Streamlit arranca con el tema claro de config.toml; de noche se cambian sus superficies y widgets con CSS."""
    return f"""
[data-testid="stApp"] {{ background: {c['fondo']} !important; color: {c['texto']}; }}
[data-testid="stApp"] p, [data-testid="stApp"] li, [data-testid="stApp"] label, [data-testid="stApp"] span,
[data-testid="stWidgetLabel"] p, [data-testid="stMarkdownContainer"], h1, h2, h3, h4 {{ color: {c['texto']}; }}
[data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="input"] input, [data-baseweb="base-input"],
[data-testid="stDateInput"] input, textarea {{ background-color: {c['sup2']} !important; color: {c['texto']} !important;
    border-color: {c['linea']} !important; }}
[data-baseweb="popover"] ul, [data-baseweb="popover"] li, [data-baseweb="menu"], [data-baseweb="calendar"],
[data-baseweb="calendar"] * {{ background-color: {c['sup']} !important; color: {c['texto']} !important; }}
[data-testid="stExpander"] details, [data-testid="stVerticalBlockBorderWrapper"] {{ border-color: {c['linea']} !important; }}
div.stButton > button[kind="secondary"], [data-testid="stBaseButton-secondary"] {{ background: {c['sup2']};
    color: {c['texto']}; border-color: {c['linea']}; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ color: {c['texto2']} !important; }}
code {{ background: {c['sup2']} !important; color: {c['amarillo']} !important; }}
header[data-testid="stHeader"] button svg {{ fill: {c['texto']}; color: {c['texto']}; }}
[data-baseweb="tooltip"], [data-baseweb="tooltip"] div {{ background-color: {c['sup2']} !important; color: {c['texto']} !important; }}
/* controles de Streamlit 1.67 (react-aria): selector, fecha, control segmentado y sus listas */
[data-testid="stSelectbox"] div[role="group"], [data-testid="stDateInputField"] {{ background-color: {c['sup2']} !important;
    border-color: {c['linea']} !important; color: {c['texto']} !important; }}
[data-testid="stSelectbox"] input, [data-testid="stDateInputField"] * {{ color: {c['texto']} !important; }}
[role="listbox"], [role="option"], [role="dialog"], [role="grid"] {{ background-color: {c['sup']} !important; color: {c['texto']} !important; }}
[role="option"][aria-selected="true"], [role="option"]:hover {{ background-color: {c['sup2']} !important; }}
button[data-variant="segmented_control"], button[data-variant="pills"] {{ background-color: {c['sup2']} !important; border-color: {c['linea']} !important; }}
button[data-variant="segmented_control"] *, button[data-variant="pills"] * {{ color: {c['texto2']} !important; }}
button[data-variant="segmented_control"][aria-checked="true"], button[data-variant="pills"][aria-checked="true"] {{ background-color: {c['azul']}33 !important; border-color: {c['azul']} !important; }}
button[data-variant="segmented_control"][aria-checked="true"] *, button[data-variant="pills"][aria-checked="true"] * {{ color: {c['texto']} !important; }}"""


def css_global() -> str:
    c, m = paleta(), modo()
    noche = m == "noche"
    activo_icono = "#FFFFFF"
    iconos = "".join(
        f'.st-key-est_{k}_off a::before {{background-image:url("{_icono_url(t, c["texto"])}");}}'
        for k, t in ICONOS.items())
    brillo = (lambda col, a: f"0 0 18px {col}{a}") if noche else (lambda col, a: "none")
    return f"""<style>
:root {{ --fondo:{c['fondo']}; --sup:{c['sup']}; --sup2:{c['sup2']}; --texto:{c['texto']}; --texto2:{c['texto2']};
        --linea:{c['linea']}; --amarillo:{c['amarillo']}; --amarillo-txt:{c['amarillo_txt']}; --morado:{c['morado']};
        --azul:{c['azul']}; --verde:{c['verde']}; --rojo:{c['rojo']}; --asfalto:{c['asfalto']};
        --luces: {c['morado']};
        --mono:'IBM Plex Mono', ui-monospace, monospace; --titulo:'Anton', 'Impact', sans-serif; }}
header[data-testid="stHeader"] {{ background: transparent; height: 2.2rem; }}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {{ display:none; }}
.block-container {{ padding-top: 2.6rem !important; max-width: 1360px; }}  /* debajo de la barra de Streamlit */
h1, h2, h3 {{ letter-spacing: .01em; }}
.mono {{ font-family: var(--mono); }}

/* ---------- header de estaciones ---------- */
.st-key-cabecera {{ border-bottom: 1px solid var(--linea); padding-bottom: .35rem; margin-bottom: 1.2rem; }}
.marca {{ display:flex; align-items:center; gap:.7rem; height:100%; }}
.marca svg {{ flex: none; }}
.marca .nombre {{ font-family: var(--titulo); font-size: 1.85rem; line-height: 1; letter-spacing: .02em; color: var(--texto); }}
.marca .sub {{ font-family: var(--mono); font-size: .68rem; color: var(--texto2); letter-spacing: .08em;
              text-transform: uppercase; line-height: 1.25; }}
.st-key-estaciones {{ position: relative; }}
.st-key-estaciones::before {{ content:""; position:absolute; left:8%; right:8%; top:20px; height:5px; border-radius: 3px;
    background: var(--luces); box-shadow: {brillo(c['morado'], '88')}; }}
[class*="st-key-est_"] [data-testid="stPageLink"] {{ display:flex; justify-content:center; }}
[class*="st-key-est_"] a {{ display:flex !important; flex-direction:column; align-items:center; gap:.25rem;
                          background: transparent !important; padding: 0 !important; text-decoration:none; }}
[class*="st-key-est_"] a::before {{ content:""; width:42px; height:42px; border-radius:50%; box-sizing:border-box;
    border: 3px solid var(--texto); background-color: var(--fondo); background-repeat:no-repeat;
    background-position:center; background-size: 22px 22px; transition: transform .15s ease; }}
[class*="st-key-est_"] a:hover::before {{ transform: scale(1.08); border-color: var(--morado); }}
[class*="st-key-est_"] a p {{ font-family: var(--mono) !important; font-size: .74rem !important;
    text-transform: uppercase; letter-spacing: .06em; color: var(--texto2) !important; white-space: nowrap; }}
[class*="st-key-est_"][class*="_on"] a::before {{ border-color: transparent;
    box-shadow: 0 0 0 3px var(--fondo), 0 0 0 5px {c['morado']}55{(", " + brillo(c['morado'], 'aa')) if noche else ""}; }}
[class*="st-key-est_"][class*="_on"] a p {{ color: var(--texto) !important; font-weight: 600; }}
{iconos}
{"".join(f'[class*="st-key-est_"].st-key-est_{k}_on a::before {{ background: url("{_icono_url(t, activo_icono)}") center/22px 22px no-repeat, {c["morado"]}; }}' for k, t in ICONOS.items())}
@media (min-width: 641px) and (max-width: 1180px) {{   /* el botón de día o noche se queda solo con su ícono */
  .st-key-modo button [data-testid="stMarkdownContainer"] {{ display: none; }}
  .st-key-modo button {{ padding: .35rem .6rem !important; min-width: 0; }}
}}
@media (max-width: 640px) {{
  .st-key-estaciones [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: .2rem !important; }}
  .st-key-estaciones [data-testid="stColumn"] {{ min-width: 0 !important; }}
  .st-key-estaciones::before {{ top: 16px; left: 10%; right: 10%; }}
  [class*="st-key-est_"] a::before {{ width: 36px; height: 36px; background-size: 18px 18px !important; }}
  [class*="st-key-est_"] a p {{ font-size: .56rem !important; letter-spacing: .02em; white-space: normal; text-align: center;
      line-height: 1.15; }}
}}
.st-key-modo button {{ border-radius: 999px !important; font-family: var(--mono); font-size: .72rem; text-transform: uppercase;
    letter-spacing: .06em; white-space: nowrap; border: 1px solid var(--linea); background: var(--sup);
    color: var(--texto); }}

/* ---------- piezas comunes ---------- */
.kicker {{ font-family: var(--mono); font-size: .75rem; letter-spacing: .14em; text-transform: uppercase;
          color: var(--morado); margin-bottom: .2rem; }}
.titular {{ font-family: var(--titulo); font-size: clamp(2.6rem, 5.4vw, 4.6rem); line-height: .98; margin: .1rem 0 .6rem;
           color: var(--texto); }}
.titular em {{ font-style: normal; color: var(--texto);
              {'' if noche else f"text-decoration: underline {c['amarillo']}; text-decoration-thickness: .12em; "
                                f"text-underline-offset: .05em; text-decoration-skip-ink: none; "}}}
.titular em span {{ color: {c['amarillo'] if noche else c['morado']}; }}
.bajada {{ font-size: 1.12rem; max-width: 46rem; color: var(--texto); line-height: 1.55; }}
.regla {{ border: 0; border-top: 1px solid var(--linea); margin: 1.6rem 0 1rem; }}
.seccion {{ font-family: var(--titulo); font-size: 1.9rem; line-height: 1.05; margin: .2rem 0 .8rem; color: var(--texto); }}
.nota {{ font-family: var(--mono); font-size: .78rem; color: var(--texto2); }}
.pie {{ font-family: var(--mono); font-size: .72rem; color: var(--texto2); border-top: 1px dashed var(--linea);
       padding-top: .8rem; margin-top: 2.5rem; line-height: 1.6; }}
div.stButton > button {{ border-radius: 3px; font-family: var(--mono); text-transform: uppercase;
    letter-spacing: .06em; font-size: .8rem; }}
div.stButton > button[kind="primary"] {{ background: {c['azul']}; border-color: {c['azul']}; color: #fff;
    box-shadow: 4px 4px 0 {c['amarillo']}; }}
div.stButton > button[kind="primary"]:hover {{ background: {c['morado']}; border-color: {c['morado']}; }}
[data-testid="stPageLink"] a p {{ color: var(--texto); }}
{_css_noche(c) if noche else ""}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; transition: none !important; }} }}
</style>"""


def marca_svg() -> str:
    c = paleta()
    return (f'<svg width="44" height="44" viewBox="0 0 44 44" fill="none" stroke="{c["texto"]}" stroke-width="2.4" '
            f'stroke-linejoin="round">'
            f'<path d="M22 3l16.5 9.5v19L22 41 5.5 31.5v-19z"/>'
            f'<path d="M15 41c2-9 3-14 7-19s5-9 4-19" stroke="{c["morado"]}" stroke-width="3.4" stroke-linecap="round"/>'
            f'<circle cx="26.5" cy="17" r="2.4" fill="{c["amarillo"]}" stroke="none"/></svg>')


def _luminancia(h: str) -> float:
    canales = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in canales)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def texto_sobre(fondo: str) -> str:
    """Blanco o casi negro, el que contraste más sobre un fondo de color (contraste WCAG)."""
    l = _luminancia(fondo)
    return "#ffffff" if (1.05 / (l + .05)) >= ((l + .05) / (_luminancia("#15161a") + .05)) else "#15161a"


def mezcla(rampa: list[str], t: float) -> str:
    """Color en la posición t (0 a 1) de una rampa de colores, interpolando en RGB entre sus pasos."""
    t = min(max(float(t), 0.0), 1.0) * (len(rampa) - 1)
    i = min(int(t), len(rampa) - 2)
    a, b = rampa[i].lstrip("#"), rampa[i + 1].lstrip("#")
    f = t - i
    return "#" + "".join(f"{round(int(a[k:k + 2], 16) * (1 - f) + int(b[k:k + 2], 16) * f):02x}" for k in (0, 2, 4))


def icono_clima(clase: str, trazo: str, relleno: str, sol: str, gota: str, tam: int = 34) -> str:
    """Sol, nube o nube con lluvia, a línea (clase soleado, normal o lluvia del clima de 2023)."""
    if clase == "soleado":
        cuerpo = (f'<circle cx="16" cy="16" r="6" fill="{sol}"/>' + "".join(
            f'<line x1="16" y1="3" x2="16" y2="7" transform="rotate({a} 16 16)"/>' for a in range(0, 360, 45)))
    elif clase == "lluvia":
        cuerpo = (f'<path d="M9 19 Q3 19 4 14 Q5 10 10 11 Q12 5 18 6 Q24 6 25 12 Q29 12 29 16 Q29 19 25 19 Z" '
                  f'fill="{relleno}"/><path d="M11 23 L9 28 M17 23 L15 28 M23 23 L21 28" stroke="{gota}"/>')
    else:
        cuerpo = (f'<path d="M8 23 Q2 23 3 17 Q4 12 10 13 Q12 6 19 7 Q26 7 27 14 Q31 14 31 19 Q31 23 26 23 Z" '
                  f'fill="{relleno}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{tam}" height="{tam}" viewBox="0 0 32 32" fill="none" '
            f'stroke="{trazo}" stroke-width="1.6" stroke-linecap="round">{cuerpo}</svg>')


def html_svg(contenido: str, donde=st) -> None:
    """HTML con <svg> en línea. st.html los quita al limpiar el HTML; st.markdown con unsafe_allow_html los deja.
    Va en una sola línea dentro de un <div> para que Markdown lo tome como un bloque HTML y no lo toque."""
    donde.markdown("<div>" + " ".join(contenido.split()) + "</div>", unsafe_allow_html=True)


def _cambiar_modo() -> None:
    st.session_state["modo"] = "noche" if modo() == "dia" else "dia"


def cabecera(paginas: dict[str, st.Page], actual: str) -> None:
    """Marca, las páginas como estaciones de una línea y el botón de día o noche. Usa st.page_link: así cambiar de
    página no recarga el navegador ni borra la sesión (origen, destino, eventos marcados, modo)."""
    with st.container(key="cabecera"):
        izq, der, boton = st.columns([1.05, 2.4, .32], vertical_alignment="center")
        html_svg(f'<div class="marca">{marca_svg()}<div><div class="nombre">TOMBER</div>'
                 f'<div class="sub">riesgo de fallas en la CDMX, 2023</div></div></div>', izq)
        with der, st.container(key="estaciones"):
            cols = st.columns(len(paginas))
            for col, (clave, pagina) in zip(cols, paginas.items()):
                with col, st.container(key=f"est_{clave}_{'on' if clave == actual else 'off'}"):
                    st.page_link(pagina, label=pagina.title)
        with boton, st.container(key="modo"):
            noche = modo() == "noche"
            st.button("Día" if noche else "Noche", icon=":material/light_mode:" if noche else ":material/dark_mode:",
                      on_click=_cambiar_modo)


def pie() -> None:
    st.html('<div class="pie">Datos: Reportes de agua de SACMEX y solicitudes del *0311 (Portal de Datos Abiertos de la '
            'CDMX, 2023), Atlas de Riesgos de la CDMX, OpenStreetMap y Open-Meteo.<br>Minería de Datos, ESCOM-IPN, '
            'grupo 5AV1, equipo 3. Resultados agregados por zona: ningún dato identifica a una persona.</div>')
