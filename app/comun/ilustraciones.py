"""Ilustraciones hechas en código (SVG): el skyline de la CDMX (de día y de noche) y el loader de la primera carga.

El skyline es propio (no copia de imágenes de banco): el Popocatépetl y el Iztaccíhuatl al fondo, el Ángel, el
Monumento a la Revolución, Bellas Artes, la Torre Latinoamericana, la Estela de Luz y torres de Reforma, con tinacos,
papel picado y jacarandas. En la calle, lo que estudia el proyecto: un bache, una coladera y un encharcamiento, con
notas de campo, y estelas de luces. La geometría es una sola; los colores los pone el CSS de cada modo:
    día     dibujo a tinta sobre papel con acentos de luces (ventanas amarillas, jacarandas moradas, Estela azul)
    noche   cielo de ocaso, ventanas que se encienden una por una, focos de aviación y estelas que brillan
Primero se dibujan los trazos (stroke-dashoffset), luego se encienden las ventanas y al final corren las estelas;
todo con CSS, sin JavaScript.
"""

from __future__ import annotations

import random

from .estilo import modo, paleta

SUELO = 280
_rng = random.Random(23)


def _p(d: str, extra: str = "") -> str:
    return f'<path d="{d}" pathLength="1" {extra}/>'


def _cuerpo(x0, y0, x1, y1) -> str:
    return _p(f"M{x0} {y0}H{x1}V{y1}H{x0}Z", 'class="cuerpo"')


def _luz(x, y, w, h, prob=0.5) -> str:
    """Una ventana: encendida (con retraso al azar, para que la ciudad se vaya prendiendo) o apagada."""
    if _rng.random() < prob:
        return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{h}" class="luz" '
                f'style="animation-delay:{2.4 + _rng.random() * 3.2:.2f}s"/>')
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{h}" class="apagada"/>'


def _ventanas(x0, x1, y0, y1, cols, filas, w=7, h=11, prob=0.5) -> str:
    paso_x, paso_y = (x1 - x0) / cols, (y1 - y0) / filas
    return "".join(_luz(x0 + paso_x * (i + .5) - w / 2, y0 + paso_y * (j + .5) - h / 2, w, h, prob)
                   for i in range(cols) for j in range(filas))


def _pisos(x0, x1, y0, y1, alto=5, sep=9, prob=0.6) -> str:
    """Torres de vidrio: franjas de pisos encendidos, como Reforma de noche."""
    out, y = [], y0 + 4
    while y + alto < y1:
        if _rng.random() < prob:
            ini = x0 + 2 + _rng.random() * (x1 - x0) * 0.3
            fin = x1 - 2 - _rng.random() * (x1 - x0) * 0.3
            out.append(_luz(ini, y, round(fin - ini, 1), alto, prob=1.0))
        y += sep
    return "".join(out)


def _tinaco(x, y) -> str:
    return _p(f"M{x} {y}V{y - 9}M{x + 10} {y}V{y - 9}M{x} {y - 9}Q{x + 5} {y - 12} {x + 10} {y - 9}"
              f"M{x - 1} {y}H{x + 11}")


def _foco(x, y, retraso) -> str:
    return f'<circle cx="{x}" cy="{y}" r="2.2" class="foco" style="animation-delay:{retraso}s"/>'


def _jacaranda(x, r=18) -> str:
    y = SUELO
    copa = (f"M{x - r} {y - 30}Q{x - r - 6} {y - 48} {x - r / 2} {y - 52}Q{x - r / 3} {y - 66} {x} {y - 64}"
            f"Q{x + r / 2} {y - 70} {x + r * .7} {y - 56}Q{x + r + 8} {y - 50} {x + r} {y - 34}"
            f"Q{x + r / 2} {y - 24} {x} {y - 28}Q{x - r / 2} {y - 22} {x - r} {y - 30}Z")
    return _p(f"M{x} {y}V{y - 28}M{x} {y - 40}L{x - 6} {y - 30}M{x} {y - 38}L{x + 7} {y - 30}") + \
        _p(copa, 'class="copa"')


def _fondo(c: dict) -> str:
    estrellas = "".join(
        f'<circle cx="{_rng.uniform(10, 1190):.0f}" cy="{_rng.uniform(8, 120):.0f}" r="{_rng.choice([0.7, 1, 1.3])}" '
        f'class="estrella" style="animation-delay:{_rng.uniform(0, 4):.1f}s"/>' for _ in range(38))
    return f"""
<defs>
  <linearGradient id="cielo" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{c['fondo']}" stop-opacity="0"/>
    <stop offset=".35" stop-color="#16204A"/><stop offset=".62" stop-color="#2B2A66"/>
    <stop offset=".78" stop-color="#5A3E96"/><stop offset=".9" stop-color="#8E5FC9"/>
    <stop offset="1" stop-color="#E0A83C"/>
  </linearGradient>
  <linearGradient id="calle_noche" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#151B3A"/><stop offset="1" stop-color="{c['fondo']}"/>
  </linearGradient>
  <linearGradient id="desvanece" x1="0" x2="1">
    <stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".12" stop-color="#fff"/>
    <stop offset=".88" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>
  </linearGradient>
  <mask id="bordes" maskUnits="userSpaceOnUse" x="-40" y="0" width="1280" height="362">
    <rect x="-40" y="0" width="1280" height="362" fill="url(#desvanece)"/>
  </mask>
  <filter id="brillo" x="-50%" y="-50%" width="200%" height="200%">
    <feGaussianBlur stdDeviation="2.4" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="halo" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="9"/></filter>
  <linearGradient id="faro" x1="0" x2="1"><stop offset="0" stop-color="#FFF3D6"/>
    <stop offset="1" stop-color="#FFF3D6" stop-opacity="0"/></linearGradient>
</defs>
<rect x="-40" y="0" width="1280" height="{SUELO}" fill="url(#cielo)" class="cielo" mask="url(#bordes)"/>
<g class="estrellas">{estrellas}</g>
<g class="volcanes">
  <path class="volc1" d="M330 {SUELO}L420 214Q440 206 452 212L470 205Q486 200 500 210L540 236L600 {SUELO}Z"/>
  <path class="volc2" d="M600 {SUELO}L700 196Q712 186 724 196L840 {SUELO}Z"/>
  <path class="nieve" d="M694 201Q712 184 730 201L722 205L712 199L702 205Z"/>
  <path class="nube" d="M640 150q14 -22 38 -14q16 -16 36 -4q24 -6 30 14q16 4 10 16h-120q-8 -8 6 -12z"/>
</g>"""


def _edificios(c: dict) -> list[tuple[float, str]]:
    g = []
    g.append((0.0, "".join([  # Ángel de la Independencia
        '<ellipse cx="110" cy="270" rx="46" ry="12" class="halo halo-azul"/>',
        _cuerpo(80, 262, 140, SUELO), _cuerpo(88, 250, 132, 262), _cuerpo(96, 225, 124, 250),
        _p("M104 225V92M116 225V92M104 200H116M104 150H116M104 112H116"), _cuerpo(100, 84, 120, 92),
        '<g class="angel">' + _p("M110 84V62M110 68Q96 58 92 72M110 68Q124 58 128 72M110 66L119 52")
        + _p("M110 53a3 3 0 1 0 0.1 0") + _p("M119 48a3 3 0 1 0 0.1 0") + "</g>",
    ])))
    p0, pc, p1 = (215, 204), (243, 226), (270, 196)

    def bez(t):
        return ((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * pc[0] + t ** 2 * p1[0],
                (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * pc[1] + t ** 2 * p1[1])
    colores = [c["amarillo"], c["morado"], c["azul"], c["verde"], c["rojo"]]
    banderas = "".join(f'<path d="M{x - 3.5:.1f} {y:.1f}h7v7l-3.5 -2.5l-3.5 2.5z" fill="{col}" class="bandera"/>'
                       for (x, y), col in zip((bez(t) for t in (0.14, 0.32, 0.5, 0.68, 0.86)), colores))
    g.append((0.5, "".join([  # casonas con papel picado
        _cuerpo(150, 200, 215, SUELO), _p("M147 205H218"), _ventanas(150, 215, 210, 262, 3, 2, prob=.6),
        _p("M175 280V262Q182.5 254 190 262V280"),
        _cuerpo(215, 222, 270, SUELO), _p("M215 222V216H225V222M237 222V216H247V222M259 222V216H270V222"),
        _ventanas(215, 270, 230, 275, 2, 2, prob=.5), _tinaco(250, 216),
        _cuerpo(270, 190, 330, SUELO), _p("M276 236H324M276 242H324"), _ventanas(270, 330, 198, 232, 3, 1, prob=.6),
        _ventanas(270, 330, 246, 276, 3, 1, prob=.6), _tinaco(282, 190), _tinaco(306, 190),
        _p(f"M{p0[0]} {p0[1]}Q{pc[0]} {pc[1]} {p1[0]} {p1[1]}"), banderas,
    ])))
    g.append((0.9, "".join([  # Monumento a la Revolución
        '<ellipse cx="395" cy="200" rx="60" ry="70" class="halo halo-amarillo"/>',
        _p("M350 280V175H365V280M425 280V175H440V280M365 280V215Q395 185 425 215V280", 'class="cuerpo"'),
        _cuerpo(345, 160, 445, 175), _p("M360 160Q360 112 395 106Q430 112 430 160Z", 'class="cuerpo"'),
        _p("M395 106V160"), _cuerpo(389, 92, 401, 106), _p("M395 88a4 4 0 1 0 0.1 0"),
        _p("M350 160V150M440 160V150M347 150h6M437 150h6"),
    ])))
    g.append((1.3, "".join([  # Bellas Artes
        '<ellipse cx="590" cy="230" rx="100" ry="40" class="halo halo-amarillo"/>',
        _cuerpo(500, 205, 680, SUELO), _p("M500 212H680"),
        _p("".join(f"M{x} 218V270" for x in range(520, 662, 12))),
        _p("M500 205V195H535V205M645 205V195H680V205M505 195Q517 178 530 195M650 195Q662 178 675 195"),
        _cuerpo(555, 185, 625, 205), _p("M555 185Q555 128 590 122Q625 128 625 185Z", 'class="cuerpo cupula"'),
        _p("M590 122V185M572 129Q566 158 568 185M608 129Q614 158 612 185"),
        _cuerpo(584, 108, 596, 122), _p("M590 108V96M590 100Q583 95 580 99M590 100Q597 95 600 99"),
        _p("M575 280V252Q590 238 605 252V280"), _luz(579, 258, 22, 22, prob=1.0),
    ])))
    g.append((1.7, "".join([  # Torre Latinoamericana
        _cuerpo(735, 70, 785, SUELO), _pisos(735, 785, 70, 276, alto=6, sep=10, prob=.5),
        _p("M748 70V280M760 70V280M772 70V280"),
        _cuerpo(740, 56, 780, 70), _cuerpo(746, 43, 774, 56), _cuerpo(752, 31, 768, 43), _p("M760 31V6M756 16H764"),
        _foco(760, 5, 0.0),
    ])))
    g.append((2.0, "".join([  # edificios con tinacos
        _cuerpo(795, 196, 845, SUELO), _ventanas(795, 845, 204, 272, 3, 3, prob=.5),
        _tinaco(803, 196), _tinaco(826, 196),
        _cuerpo(850, 226, 905, SUELO), _ventanas(850, 905, 234, 276, 3, 2, prob=.5), _tinaco(880, 226),
        _p("M862 226V214H872V226"),
    ])))
    g.append((2.3, "".join([  # Estela de Luz y torres de Reforma
        _p("M930 280L926 58H954L950 280Z", 'class="cuerpo estela"'),
        _p("M990 280V100L1040 84V280", 'class="cuerpo"'), _pisos(990, 1040, 100, 278, prob=.6), _foco(1040, 82, 0.7),
        _cuerpo(1050, 130, 1092, SUELO), _pisos(1050, 1092, 130, 278, alto=5, sep=8, prob=.55),
        _p("M1071 130V112M1066 118H1076"), _foco(1071, 110, 1.4),
        _cuerpo(1102, 172, 1168, SUELO), _ventanas(1102, 1168, 180, 274, 4, 4, prob=.45),
        _tinaco(1112, 172), _tinaco(1146, 172),
        _cuerpo(1172, 236, 1200, SUELO), _ventanas(1172, 1200, 244, 272, 1, 2),
    ])))
    g.append((2.6, "".join(_jacaranda(x, r) for x, r in [(300, 20), (470, 18), (705, 22), (915, 16), (1095, 19)])))
    return g


def _calle() -> str:
    return f"""
<rect x="-40" y="{SUELO}" width="1280" height="56" class="asfalto" mask="url(#bordes)"/>
<g class="calle" style="--d:3.1s">
  {_p(f"M0 {SUELO}H1200M0 {SUELO + 6}H1200M0 334H1200")}
  <path d="M0 309H1200" pathLength="1" class="raya"/>
  {_p("M500 322q8 -7 20 -6q15 1 19 6q-6 5 -19 5q-13 0 -20 -5zM509 319l6 3l-2 4M528 318l-4 5l5 2", 'class="bache"')}
  {_p("M292 316h20v8h-20zM296 316v8M300 316v8M304 316v8M308 316v8", 'class="coladera"')}
  <ellipse cx="866" cy="322" rx="40" ry="8" class="halo halo-morado"/>
  {_p("M836 322q14 -7 30 -6q22 1 28 6q-10 5 -30 5q-20 0 -28 -5zM848 320q12 -3 26 0M856 323q8 -1 14 0",
      'class="charco"')}
</g>
<g class="estelas" mask="url(#bordes)">
  <path d="M-60 297H1260" class="estela e-amarillo"/>
  <path d="M-60 302H1260" class="estela e-morado"/>
  <path d="M1260 317H-60" class="estela e-azul"/>
</g>
<g class="notas" style="--d:3.6s">
  {_p("M520 327V348H545")}<text x="549" y="352">bache</text>
  {_p("M302 324V348H277")}<text x="214" y="352">coladera</text>
  {_p("M880 327V348H905")}<text x="909" y="352" class="txt-morado">encharcamiento</text>
</g>
<g class="coche"><g class="rueda-coche">
  <path d="M18 318l70 -6v14z" fill="url(#faro)" class="haz"/>
  <path d="M-26 326v-9l5 -8h22l7 8h8v9z" class="carroceria"/>
  <path d="M-17 310l3 -6h14l5 6" class="vidrio"/>
  <circle cx="-15" cy="327" r="4.2" class="llanta"/><circle cx="10" cy="327" r="4.2" class="llanta"/>
  <circle cx="16" cy="319" r="2" class="faro"/>
</g></g>"""


def _css(c: dict, noche: bool, alto: int, animar: bool) -> str:
    """Colores de cada modo. La geometría no cambia."""
    if noche:
        colores = f"""
.skyline path {{ stroke:#5B6A9E; }}
.skyline .cuerpo {{ fill:#0F1533; }}
.skyline .apagada {{ fill:#1A2348; }}
.skyline .luz {{ fill:{c['amarillo']}; filter:url(#brillo); }}
.skyline .cupula {{ fill:#2c2547; stroke:{c['amarillo']}; }}
.skyline .estela {{ fill:#1a2550; stroke:{c['azul']}; }}
.skyline .copa {{ fill:#4b3796; stroke:{c['morado']}; }}
.skyline .angel path {{ stroke:{c['amarillo']}; stroke-width:2; filter:url(#brillo); }}
.skyline .halo {{ filter:url(#halo); }}
.skyline .halo-azul {{ fill:{c['azul']}; fill-opacity:.5; }}
.skyline .halo-amarillo {{ fill:{c['amarillo']}; fill-opacity:.12; }}
.skyline .halo-morado {{ fill:{c['morado']}; fill-opacity:.4; }}
.skyline .volc1 {{ fill:#26244F; }} .skyline .volc2 {{ fill:#2C2856; }}
.skyline .nieve {{ fill:#B9B2D8; opacity:.55; }} .skyline .nube {{ fill:#3B3470; opacity:.7; }}
.skyline .asfalto {{ fill:url(#calle_noche); }}
.skyline .estelas {{ filter:url(#brillo); }}
.skyline .foco {{ fill:{c['rojo']}; filter:url(#brillo); animation: parpadea 1.8s steps(1) infinite; }}
.skyline .estrella {{ fill:{c['texto']}; opacity:.7; animation: titila 3.5s ease-in-out infinite; }}
.skyline .haz {{ opacity:.55; }}
.skyline .faro {{ fill:#FFF3D6; filter:url(#brillo); }}"""
    else:
        colores = f"""
.skyline path {{ stroke:{c['texto']}; }}
.skyline .cielo, .skyline .estrellas, .skyline .halo, .skyline .haz, .skyline .foco {{ display:none; }}
.skyline .cuerpo {{ fill:{c['fondo']}; }}
.skyline .apagada {{ fill:none; stroke:{c['texto']}; stroke-width:1.2; }}
.skyline .luz {{ fill:{c['amarillo']}; stroke:{c['texto']}; stroke-width:1.2; }}
.skyline .cupula {{ fill:{c['amarillo']}33; }}
.skyline .estela {{ fill:{c['azul']}22; stroke:{c['azul']}; stroke-width:2; }}
.skyline .copa {{ fill:{c['morado']}33; stroke:{c['morado']}; }}
.skyline .angel path {{ stroke:{c['amarillo_txt']}; stroke-width:2; }}
.skyline .volc1, .skyline .volc2 {{ fill:{c['azul']}14; }} .skyline .nieve {{ fill:#fff; }}
.skyline .nube {{ fill:none; stroke:{c['texto2']}; stroke-width:1; opacity:.6; }}
.skyline .asfalto {{ fill:none; }}
.skyline .faro {{ fill:{c['amarillo']}; }}"""
    anim = """
.skyline.anim .g path, .skyline.anim .calle path:not(.raya), .skyline.anim .notas path {
   stroke-dasharray:1; stroke-dashoffset:1; animation: trazo 2.2s cubic-bezier(.6,.1,.3,1) forwards, relleno 1s ease forwards;
   animation-delay: var(--d), calc(var(--d) + 1.2s); }
.skyline.anim .cuerpo, .skyline.anim .copa, .skyline.anim .bache, .skyline.anim .charco { fill-opacity:0; }
.skyline.anim .luz { opacity:0; animation: aparece .5s steps(2) forwards; }
.skyline.anim .halo, .skyline.anim .angel { opacity:0; animation: aparece 1.6s ease 2.2s forwards; }
.skyline.anim .bandera { opacity:0; animation: aparece .6s ease 1.8s forwards; }
.skyline.anim .raya, .skyline.anim text { opacity:0; animation: aparece .8s ease 3.4s forwards; }
.skyline.anim .volcanes { opacity:0; animation: aparece 2.4s ease .3s forwards; }
.skyline.anim .estelas { opacity:0; animation: aparece 1s ease 3.8s forwards; }
.skyline.anim .coche { opacity:0; animation: aparece .4s ease 4.2s forwards; }
@keyframes trazo { to { stroke-dashoffset:0; } }
@keyframes relleno { to { fill-opacity:1; } }
@keyframes aparece { to { opacity:1; } }""" if animar else ""
    return f"""<style>
.skyline {{ width:100%; height:auto; max-height:{alto}px; display:block; overflow:visible; margin:.4rem 0 1.2rem; }}
.skyline path {{ fill:none; stroke-width:1.5; stroke-linecap:round; stroke-linejoin:round; }}
.skyline .raya {{ stroke-dasharray: .012 .012; stroke:{c['amarillo']}; stroke-width:2.2; }}
.skyline .bache {{ fill:{c['texto'] if not noche else '#05070f'}; stroke:{c['amarillo']}; stroke-width:2; }}
.skyline .coladera {{ stroke:{c['texto2']}; }}
.skyline .charco {{ fill:{c['morado']}55; stroke:{c['morado']}; stroke-width:2; }}
.skyline text {{ font: 500 11px 'IBM Plex Mono', monospace; fill:{c['texto2']}; letter-spacing:.04em; }}
.skyline .txt-morado {{ fill:{c['morado']}; }}
.skyline .notas path {{ stroke:{c['texto2']}; stroke-width:1; }}
.skyline .estela {{ stroke-width:2.2; fill:none; stroke-linecap:round; stroke-dasharray: 90 60 40 120;
   animation: fluye 2.6s linear infinite; }}
.skyline .e-amarillo {{ stroke:{c['amarillo']}; opacity:.9; }}
.skyline .e-morado {{ stroke:{c['morado']}; opacity:.7; animation-duration: 3.4s; }}
.skyline .e-azul {{ stroke:{c['azul']}; opacity:.8; animation-duration: 2.1s; }}
.skyline .carroceria {{ fill:{c['azul']}; stroke:{c['texto']}; stroke-width:1.4; }}
.skyline .vidrio {{ fill:{c['amarillo']}88; stroke:{c['texto']}; stroke-width:1.4; }}
.skyline .llanta {{ fill:{c['fondo']}; stroke:{c['texto']}; stroke-width:1.6; }}
.skyline .rueda-coche {{ animation: maneja 16s linear 4.2s infinite; }}
{colores}
@keyframes fluye {{ to {{ stroke-dashoffset: -310; }} }}
@keyframes parpadea {{ 0% {{ opacity:1; }} 50% {{ opacity:.15; }} }}
@keyframes titila {{ 0%,100% {{ opacity:.25; }} 50% {{ opacity:.9; }} }}
@keyframes maneja {{
   0% {{ transform: translate(-40px,0); }} 41.5% {{ transform: translate(490px,0); }}
   43% {{ transform: translate(510px,-9px) rotate(-4deg); }} 44.5% {{ transform: translate(530px,0); }}
   100% {{ transform: translate(1250px,0); }} }}
{anim}
</style>"""


def skyline(alto: int = 420, animar: bool = True) -> str:
    """SVG del skyline del modo actual (ancho completo)."""
    c, noche = paleta(), modo() == "noche"
    _rng.seed(23)  # el mismo dibujo (las mismas ventanas encendidas) en cada carga
    fondo = _fondo(c)
    grupos = "".join(f'<g class="g" style="--d:{d}s">{trazos}</g>' for d, trazos in _edificios(c))
    return (_css(c, noche, alto, animar)
            + f'<svg class="skyline{" anim" if animar else ""}" viewBox="0 0 1200 362" '
              f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Skyline de la Ciudad de México '
              f'{"de noche" if noche else "dibujado a línea"}, con un bache, una coladera y un encharcamiento en la '
              f'calle">{fondo}{grupos}{_calle()}</svg>')


def loader(titulo: str = "Armando la red vial de la CDMX") -> str:
    """Pantalla de la primera carga (≈1 min): un coche brinca un bache sobre un arco de luces y unas frases rotan
    abajo. Inspirado en el loader del archivo de ideas, hecho solo con CSS."""
    c = paleta()
    frases = ["leyendo 140 mil calles de OpenStreetMap…", "midiendo 1,809 hexágonos…",
              "ubicando 1,582 encharcamientos…", "cruzando el Atlas de Riesgos…", "tapando baches (en el mapa)…"]
    spans = "".join(f'<span style="animation-delay:{i * 3}s">{f}</span>' for i, f in enumerate(frases))
    total = 3 * len(frases)
    return f"""
<style>
.cargando {{ display:flex; flex-direction:column; align-items:center; justify-content:center; padding:4rem 1rem 5rem;
            background: radial-gradient(ellipse 60% 70% at 50% 100%, rgba(123,63,228,.25), transparent 70%), #10163a;
            border-radius:6px; color:#E9ECF5; }}
.cargando h3 {{ font-family:'Anton',sans-serif; font-weight:400; font-size:2rem; margin:.4rem 0 1rem; color:#E9ECF5; }}
.cargando svg {{ overflow:visible; }}
.cargando .arco {{ fill:none; stroke:url(#arco_luces); stroke-width:7; stroke-linecap:round; stroke-dasharray:1;
                  stroke-dashoffset:1; filter: drop-shadow(0 0 6px {c['morado']}) drop-shadow(0 0 14px {c['azul']}88);
                  animation: arco 1.6s cubic-bezier(.5,0,.5,1) infinite; }}
.cargando .hoyo {{ fill:none; stroke:#9AA3BF; stroke-width:1.3; }}
.cargando .auto {{ offset-path: path("M55.5 98.5c0-35.3 31.3-64 70-64s70 28.7 70 64"); offset-rotate:auto;
                  animation: brinca 1.6s cubic-bezier(.5,0,.5,1) infinite; }}
.cargando .frases {{ position:relative; height:1.4rem; width:100%; text-align:center; font-family:'IBM Plex Mono',
                    monospace; font-size:.85rem; color:#9AA3BF; }}
.cargando .frases span {{ position:absolute; left:0; right:0; opacity:0; animation: frase {total}s linear infinite; }}
@keyframes arco {{ 0% {{ stroke-dashoffset:1; }} 50% {{ stroke-dashoffset:0; }} 100% {{ stroke-dashoffset:-1; }} }}
@keyframes brinca {{ 0% {{ offset-distance:0%; }} 100% {{ offset-distance:100%; }} }}
@keyframes frase {{ 0% {{ opacity:0; }} 3% {{ opacity:1; }} 17% {{ opacity:1; }} 20% {{ opacity:0; }} 100% {{ opacity:0; }} }}
</style>
<div class="cargando">
  <svg width="250" height="150" viewBox="0 10 250 120">
    <defs><linearGradient id="arco_luces" x1="0" x2="1"><stop offset="0" stop-color="{c['amarillo']}"/>
      <stop offset=".5" stop-color="{c['morado']}"/><stop offset="1" stop-color="{c['azul']}"/></linearGradient></defs>
    <path class="arco" pathLength="1" d="M55.5 98.5c0-35.3 31.3-64 70-64s70 28.7 70 64"/>
    <ellipse class="hoyo" cx="55.2" cy="104" rx="21.7" ry="5.5"/>
    <ellipse class="hoyo" cx="195.2" cy="104" rx="21.7" ry="5.5"/>
    <g class="auto"><path d="M-12 4v-6l4 -5h12l5 5h4v6z" fill="{c['amarillo']}" stroke="#E9ECF5" stroke-width="1.3"/>
      <circle cx="-6" cy="5" r="2.6" fill="#E9ECF5"/><circle cx="7" cy="5" r="2.6" fill="#E9ECF5"/></g>
  </svg>
  <h3>{titulo}</h3>
  <div class="frases">{spans}</div>
  <div class="nota" style="margin-top:1.2rem;color:#9AA3BF">solo la primera vez, tarda cerca de un minuto</div>
</div>"""
