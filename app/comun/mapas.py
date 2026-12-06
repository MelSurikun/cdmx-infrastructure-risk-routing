"""Mapas de folium de la app (mini mapa del recorrido, distribución del tráfico y, en el bloque 4, los niveles del día).

Mapa base: mosaicos de OpenStreetMap en gris de día y oscurecidos de noche (con un filtro CSS en cada mosaico), para
que no compitan con los niveles y las rutas. (Los mosaicos de CARTO ya piden clave de API.) La leyenda lleva colores fijos del modo, para que se lea dentro del iframe del mapa.
"""

from __future__ import annotations

import folium
from branca.element import MacroElement
from jinja2 import Template

CENTRO = (19.40, -99.15)
# El filtro va en cada mosaico y no en su contenedor: Safari no lo aplica en el contenedor
FILTRO = {"dia": "grayscale(1) brightness(1.07) contrast(.82)",
          "noche": "grayscale(1) invert(1) brightness(.78) contrast(1.15) sepia(.25) hue-rotate(190deg)"}


class EscalaMetrica(MacroElement):
    """Barra de escala solo en m y km (la de folium agrega millas y pies)."""
    _template = Template("{% macro script(this, kwargs) %}"
                         "L.control.scale({imperial: false}).addTo({{ this._parent.get_name() }});"
                         "{% endmacro %}")


def mapa_base(modo: str, centro=CENTRO, zoom: int = 11) -> folium.Map:
    m = folium.Map(location=centro, zoom_start=zoom, tiles="OpenStreetMap", control_scale=False)
    EscalaMetrica().add_to(m)
    m.get_root().html.add_child(folium.Element(f"<style>.leaflet-tile {{filter: {FILTRO[modo]};}}</style>"))
    return m


def leyenda(m: folium.Map, filas: list[tuple[str, str, str]], paleta: dict) -> None:
    """filas: (color, texto, estilo) con estilo 'cuadro', 'linea', 'punteada', 'puntos' o 'rayas'."""
    def muestra(color: str, estilo: str) -> str:
        if estilo == "cuadro":
            return f'<span style="display:inline-block;width:12px;height:12px;background:{color};border-radius:2px"></span>'
        trazo = {"linea": "", "punteada": 'stroke-dasharray="3 4"', "puntos": 'stroke-dasharray="0.5 6"',
                 "rayas": 'stroke-dasharray="10 5"'}[estilo]
        return (f'<svg width="26" height="10"><line x1="2" y1="5" x2="24" y2="5" stroke="{color}" stroke-width="4" '
                f'stroke-linecap="round" {trazo}/></svg>')
    items = "".join(f'<div style="display:flex;align-items:center;gap:6px;margin:2px 0">{muestra(c, e)}{t}</div>'
                    for c, t, e in filas)
    html = (f'<div style="position:fixed;top:10px;right:10px;z-index:9999;background:{paleta["sup"]};'
            f'color:{paleta["texto"]};border:1px solid {paleta["linea"]};padding:6px 9px;border-radius:4px;'
            f'font:11px \'IBM Plex Mono\', monospace">{items}</div>')
    m.get_root().html.add_child(folium.Element(html))


def capa_niveles(m: folium.Map, celdas, paleta: dict, incluir_bajo: bool = False, opacidad: float = 1.0) -> None:
    """celdas: GeoDataFrame con celda_h3, alcaldia, nivel y geometry."""
    visibles = ["medio", "alto", "critico"] + (["bajo"] if incluir_bajo else [])
    g = celdas[celdas["nivel"].isin(visibles)].copy()
    if g.empty:
        return
    nombre = {"bajo": "bajo", "medio": "medio", "alto": "alto", "critico": "crítico"}
    g["nivel_txt"] = g["nivel"].map(nombre)
    alfa = {"bajo": .16, "medio": .26, "alto": .42, "critico": .58}
    folium.GeoJson(
        g[["celda_h3", "alcaldia", "nivel", "nivel_txt", "geometry"]].to_json(),
        style_function=lambda f: {"fillColor": paleta["niveles"][f["properties"]["nivel"]], "color": paleta["fondo"],
                                  "weight": 0.4, "fillOpacity": alfa[f["properties"]["nivel"]] * opacidad},
        tooltip=folium.GeoJsonTooltip(["alcaldia", "nivel_txt"], aliases=["Alcaldía", "Riesgo"]),
    ).add_to(m)


def punto(m: folium.Map, latlon, color: str, borde: str, texto: str, radio: int = 7) -> None:
    folium.CircleMarker(latlon, radius=radio, color=borde, weight=3, fill=True, fill_color=color, fill_opacity=1,
                        tooltip=texto).add_to(m)
