"""Tema común de las gráficas de Altair: tipografías de la app, ejes discretos y colores del modo (día o noche).

mostrar(grafica) la dibuja con el tema y sin el tema de Streamlit (que cambiaría los colores).
Reglas que siguen todas (skill de dataviz): marcas delgadas, barras con la punta redondeada de 4 px, rejilla tenue,
tooltip en cada marca y texto siempre en los colores de texto (nunca en el color de la serie).
"""

from __future__ import annotations

import altair as alt
import streamlit as st

from comun.estilo import paleta

FUENTE, MONO = "IBM Plex Sans", "IBM Plex Mono"


def con_tema(grafica: alt.TopLevelMixin) -> alt.TopLevelMixin:
    c = paleta()
    return (grafica.configure(background="transparent", font=FUENTE, padding={"left": 4, "right": 12, "top": 8, "bottom": 4})
            .configure_view(stroke=None)
            .configure_axis(labelColor=c["texto2"], titleColor=c["texto2"], labelFont=MONO, titleFont=MONO,
                            labelFontSize=11, titleFontSize=11, titleFontWeight=400, gridColor=c["linea"],
                            gridOpacity=.55, domainColor=c["linea"], tickColor=c["linea"], labelLimit=260)
            .configure_legend(labelColor=c["texto"], titleColor=c["texto2"], labelFont=FUENTE, titleFont=MONO,
                              titleFontWeight=400, labelFontSize=12, orient="top", symbolStrokeWidth=2)
            .configure_text(font=MONO, color=c["texto"]))


def mostrar(grafica: alt.TopLevelMixin, key: str | None = None) -> None:
    st.altair_chart(con_tema(grafica), theme=None, width="stretch", key=key)
