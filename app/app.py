"""S5 tarea 24 · App "Tomber": riesgo de fallas de infraestructura y ruteo adaptativo en la CDMX (2023).

Rediseño del 6 de diciembre de 2026: header de estaciones en vez de barra lateral y cinco páginas.
    Inicio          portada, cifras del proyecto y cómo funciona
    El recorrido    vista en tercera persona: ruta segura contra corta, vehículo, clima del día y mini mapa
    Calendario      2023 día por día: clima real, fallas y niveles de riesgo
    El análisis     la historia de los datos (EDA, Knox, modelos, clustering, evaluación del ruteo)
    Quiénes somos   el equipo y cómo se hizo
La versión anterior (pestañas y barra lateral) sigue en app/app_clasica.py como respaldo.

Uso: streamlit run app/app.py     (la red vial se carga en segundo plano; tarda cerca de un minuto la primera vez)
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Streamlit vuelve a correr este archivo y las páginas en cada cambio, pero no los módulos ya importados (comun/ y
# los de src/ que usa la app): si uno cambia con el servidor prendido, las páginas nuevas chocan con la versión vieja
# (ImportError, o TypeError como comparar() sin 'perfil'). Aquí se recargan todos, en orden de dependencias, en
# cuanto alguno cambia en disco.
COMUN = ["config", "ruteo", "comun.textos", "comun.estilo", "comun.datos", "comun.ilustraciones", "comun.vehiculos",
         "comun.mapas", "comun.conduccion"]


@st.cache_resource
def _fechas_comun() -> dict:
    return {}


def _recargar_comun() -> None:
    vistos = _fechas_comun()
    cargados = [sys.modules[n] for n in COMUN if n in sys.modules]
    fechas = {m.__name__: os.path.getmtime(m.__file__) for m in cargados}
    if any(vistos.get(n, t) != t for n, t in fechas.items()):
        for m in cargados:
            importlib.reload(m)
    vistos.update(fechas)


_recargar_comun()
from comun import datos  # noqa: E402
from comun.estilo import cabecera, css_global, pie  # noqa: E402

st.set_page_config(page_title="Tomber: riesgo de fallas en la CDMX", page_icon=":material/route:",
                   layout="wide", initial_sidebar_state="collapsed")
st.html(css_global())
datos.precargar_red()

PAGINAS = {
    "inicio": st.Page("paginas/inicio.py", title="Inicio", default=True),
    "recorrido": st.Page("paginas/recorrido.py", title="El recorrido", url_path="recorrido"),
    "calendario": st.Page("paginas/calendario.py", title="Calendario", url_path="calendario"),
    "analisis": st.Page("paginas/analisis.py", title="El análisis", url_path="analisis"),
    "equipo": st.Page("paginas/equipo.py", title="Quiénes somos", url_path="equipo"),
}
pagina = st.navigation(list(PAGINAS.values()), position="hidden")
actual = next(k for k, p in PAGINAS.items() if p.url_path == pagina.url_path)
cabecera(PAGINAS, actual)
pagina.run()
pie()
