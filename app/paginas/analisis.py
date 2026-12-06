"""Página en construcción (bloques 3 a 5 del rediseño)."""

import streamlit as st

from comun import datos
from comun.estilo import html_svg
from comun.ilustraciones import loader

st.html('<div class="kicker">En obra</div><div class="seccion">Esta estación se está construyendo</div>')
st.write("Mientras tanto, la versión anterior sigue completa en `streamlit run app/app_clasica.py`.")
if "analisis" == "recorrido" and not datos.red_lista():
    espacio = st.empty()
    html_svg(loader(), espacio)
    datos.red_vial()
    espacio.empty()
    st.success("Red vial lista.")
