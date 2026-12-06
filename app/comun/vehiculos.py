"""Coche, moto y camión dibujados a mano en SVG.

lateral(perfil, trazo, relleno)    de lado, a línea, para las tarjetas de selección (cuadro de 120 x 56)
trasera(perfil, color, noche, mojado)   desde atrás, para la vista en tercera persona (cuadro de 220 x 150): calaveras
                                   que brillan de noche y reflejo en el pavimento cuando llueve
El camión es de caja seca con doble llanta (no una pipa).
"""

from __future__ import annotations

from urllib.parse import quote

NOMBRES = {"coche": "Coche", "moto": "Moto", "camion": "Camión"}
ICONOS_MATERIAL = {"coche": ":material/directions_car:", "moto": ":material/two_wheeler:",
                   "camion": ":material/local_shipping:"}

_LATERAL = {
    "coche": (
        '<path d="M7 40 L10 30 Q12 25 19 24 L34 22 L46 13 Q49 11 53 11 L80 11 Q85 11 88 14 L98 23 L108 25 '
        'Q114 26 114 32 L114 40 Z" fill="{relleno}"/>'
        '<path d="M38 23 L48 15 H64 V23 Z M68 23 V15 H82 L91 23 Z" fill="{vidrio}" stroke-width="1.6"/>'
        '<path d="M8 33 H14 M106 31 H113" stroke-width="2.4"/>'
        '<circle cx="31" cy="41" r="8" fill="{fondo}"/><circle cx="31" cy="41" r="3"/>'
        '<circle cx="92" cy="41" r="8" fill="{fondo}"/><circle cx="92" cy="41" r="3"/>'),
    "moto": (
        '<circle cx="25" cy="39" r="12" fill="{fondo}"/><circle cx="25" cy="39" r="4"/>'
        '<circle cx="94" cy="39" r="12" fill="{fondo}"/><circle cx="94" cy="39" r="4"/>'
        '<path d="M25 39 L44 25 H70 L94 39 M44 25 L54 39 H70 L74 27" />'
        '<path d="M46 24 Q50 15 62 16 Q72 17 74 24 Z" fill="{relleno}"/>'
        '<path d="M34 22 H52" stroke-width="3.2"/>'
        '<path d="M74 24 L80 12 L88 10 M80 12 L76 9" />'
        '<path d="M90 27 Q98 25 104 30" />'),
    "camion": (
        '<rect x="38" y="5" width="77" height="32" rx="2" fill="{relleno}"/>'
        '<path d="M48 12 V30 M62 12 V30 M76 12 V30 M90 12 V30 M104 12 V30" stroke-width="1" opacity=".55"/>'
        '<path d="M5 41 V22 Q5 15 12 15 H26 L34 25 V41 Z" fill="{relleno}"/>'
        '<path d="M12 18 H24 L29 25 H12 Z" fill="{vidrio}" stroke-width="1.4"/>'
        '<path d="M34 37 H115 M5 37 H34" stroke-width="2.2"/>'
        '<circle cx="18" cy="43" r="6" fill="{fondo}"/><circle cx="56" cy="43" r="6" fill="{fondo}"/>'
        '<circle cx="70" cy="43" r="6" fill="{fondo}"/><circle cx="96" cy="43" r="6" fill="{fondo}"/>'
        '<circle cx="108" cy="43" r="6" fill="{fondo}"/>'),
}


def lateral(perfil: str, trazo: str, relleno: str, fondo: str, vidrio: str) -> str:
    cuerpo = _LATERAL[perfil].format(relleno=relleno, fondo=fondo, vidrio=vidrio)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 56" fill="none" stroke="{trazo}" '
            f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round">{cuerpo}</svg>')


def lateral_url(perfil: str, trazo: str, relleno: str, fondo: str, vidrio: str) -> str:
    return "data:image/svg+xml;utf8," + quote(lateral(perfil, trazo, relleno, fondo, vidrio))


def _oscurecer(hex_color: str, f: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c * f))) for c in (r, g, b)))


def trasera(perfil: str, color: str, noche: bool, mojado: bool) -> str:
    """Vista trasera. Las calaveras rojas brillan de noche; con lluvia se reflejan en el pavimento mojado."""
    oscuro, muy_oscuro = _oscurecer(color, .72), _oscurecer(color, .5)
    brillo = 'filter="url(#brillo)"' if noche else ""
    rojo = "#FF3045" if noche else "#E0263F"
    defs = ('<defs><filter id="brillo" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="4" '
            'result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            '<filter id="difuso"><feGaussianBlur stdDeviation="5"/></filter>'
            '<linearGradient id="vidrio" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5b6f95"/>'
            '<stop offset="1" stop-color="#1a2338"/></linearGradient></defs>')
    if perfil == "coche":
        luces = [(22, 72, 40, 12), (158, 72, 40, 12)]
        cuerpo = (
            '<ellipse cx="110" cy="141" rx="98" ry="8" fill="#000" opacity=".35"/>'
            '<rect x="22" y="106" width="32" height="34" rx="7" fill="#15161a"/>'
            '<rect x="166" y="106" width="32" height="34" rx="7" fill="#15161a"/>'
            f'<path d="M50 64 L66 22 Q69 15 77 15 H143 Q151 15 154 22 L170 64 Z" fill="{oscuro}"/>'
            '<path d="M60 60 L73 25 H147 L160 60 Z" fill="url(#vidrio)"/>'
            '<path d="M78 29 L70 52" stroke="#ffffff" stroke-opacity=".25" stroke-width="4" stroke-linecap="round"/>'
            f'<rect x="14" y="60" width="192" height="58" rx="14" fill="{color}"/>'
            f'<rect x="14" y="60" width="192" height="8" rx="4" fill="{oscuro}" opacity=".6"/>'
            f'<rect x="18" y="108" width="184" height="12" rx="6" fill="{muy_oscuro}"/>'
            '<rect x="88" y="88" width="44" height="16" rx="2" fill="#F5B800" stroke="#1b1b1b" stroke-width="1.2"/>'
            '<text x="110" y="100" text-anchor="middle" font-family="IBM Plex Mono, monospace" font-size="9" '
            'font-weight="600" fill="#1b1b1b">RF 2023</text>')
    elif perfil == "moto":
        luces = [(98, 84, 24, 8)]
        cuerpo = (
            '<ellipse cx="110" cy="141" rx="44" ry="7" fill="#000" opacity=".35"/>'
            '<rect x="97" y="96" width="26" height="45" rx="12" fill="#15161a"/>'
            f'<path d="M92 98 Q92 80 110 78 Q128 80 128 98 L124 102 H96 Z" fill="{color}"/>'
            '<rect x="96" y="100" width="28" height="12" rx="2" fill="#F5B800" stroke="#1b1b1b" stroke-width="1"/>'
            '<text x="110" y="109" text-anchor="middle" font-family="IBM Plex Mono, monospace" font-size="7" '
            'font-weight="600" fill="#1b1b1b">RF23</text>'
            '<path d="M72 82 Q74 48 110 44 Q146 48 148 82 Z" fill="#2B2D31"/>'
            f'<path d="M106 46 H114 L116 82 H104 Z" fill="{color}" opacity=".9"/>'
            '<path d="M76 66 L56 72 M144 66 L164 72" stroke="#2B2D31" stroke-width="9" stroke-linecap="round"/>'
            '<circle cx="50" cy="66" r="6" fill="#9AA3BF" stroke="#2B2D31" stroke-width="2"/>'
            '<circle cx="170" cy="66" r="6" fill="#9AA3BF" stroke="#2B2D31" stroke-width="2"/>'
            f'<circle cx="110" cy="30" r="19" fill="{color}"/>'
            f'<path d="M92 30 Q110 20 128 30" stroke="{muy_oscuro}" stroke-width="4" fill="none"/>'
            '<path d="M101 16 Q106 13 112 13" stroke="#ffffff" stroke-opacity=".5" stroke-width="3" fill="none" '
            'stroke-linecap="round"/>')
    else:  # camión de caja seca
        luces = [(22, 98, 16, 12), (182, 98, 16, 12)]
        caja = "#E9E2D4" if not noche else "#B9BFCF"
        cuerpo = (
            '<ellipse cx="110" cy="142" rx="106" ry="7" fill="#000" opacity=".4"/>'
            f'<rect x="16" y="4" width="188" height="112" rx="3" fill="{caja}" stroke="#2B2D31" stroke-width="2"/>'
            '<path d="M110 8 V112" stroke="#2B2D31" stroke-width="2"/>'
            '<path d="M20 30 H200 M20 58 H200" stroke="#2B2D31" stroke-opacity=".25" stroke-width="1.5"/>'
            '<path d="M92 40 V76 M128 40 V76" stroke="#2B2D31" stroke-width="3" stroke-linecap="round"/>'
            f'<rect x="16" y="82" width="188" height="10" fill="{color}"/>'
            '<path d="M18 112 H202" stroke="#E0263F" stroke-width="5" stroke-dasharray="12 10"/>'
            '<circle cx="40" cy="10" r="3" fill="#FFB020"/><circle cx="75" cy="10" r="3" fill="#FFB020"/>'
            '<circle cx="145" cy="10" r="3" fill="#FFB020"/><circle cx="180" cy="10" r="3" fill="#FFB020"/>'
            '<rect x="20" y="116" width="22" height="26" rx="4" fill="#15161a"/>'
            '<rect x="44" y="116" width="22" height="26" rx="4" fill="#15161a"/>'
            '<rect x="154" y="116" width="22" height="26" rx="4" fill="#15161a"/>'
            '<rect x="178" y="116" width="22" height="26" rx="4" fill="#15161a"/>'
            '<rect x="70" y="118" width="80" height="6" rx="2" fill="#2B2D31"/>'
            '<rect x="88" y="124" width="44" height="14" rx="2" fill="#F5B800" stroke="#1b1b1b" stroke-width="1"/>'
            '<text x="110" y="134" text-anchor="middle" font-family="IBM Plex Mono, monospace" font-size="8" '
            'font-weight="600" fill="#1b1b1b">RF 2023</text>')
    # cada calavera lleva su carcasa oscura: así se distingue aunque el coche sea rojo
    calaveras = "".join(f'<rect x="{x - 3}" y="{y - 3}" width="{w + 6}" height="{h + 6}" rx="5" fill="#15161a"/>'
                        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{rojo}" {brillo}/>'
                        for x, y, w, h in luces)
    reflejo = ""
    if mojado:
        reflejo = "".join(f'<rect x="{x}" y="{146}" width="{w}" height="22" rx="4" fill="{rojo}" opacity=".45" '
                          f'filter="url(#difuso)"/>' for x, y, w, h in luces)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 175" overflow="visible">{defs}{reflejo}'
            f'{cuerpo}{calaveras}</svg>')
