"""Vista de manejo en tercera persona (página «El recorrido»): un componente de Streamlit con MapLibre.

MapLibre GL (por CDN) con el mapa base de OpenFreeMap (claro de día, oscuro de noche), inclinado y siguiendo la ruta con el
rumbo de cada tramo. Encima:
    columnas de riesgo    un prisma en el centro de cada hexágono H3 cercano, más alto y más intenso con más riesgo
    ruta                  la del vehículo (su color) y la más corta (gris punteada); pasos a desnivel y calles
                          bloqueadas marcados sobre la ruta
    encharcamientos       los activos (ventana de Knox) con un pulso y su radio de Knox en el piso
    clima                 lluvia (gotas en un canvas), tormenta (más gotas y relámpagos), soleado (resplandor) o
                          normal (nubes); de noche, cielo oscuro
    vehículo              dibujo trasero fijo en la posición del vehículo (desde arriba, una flecha)
    tablero               velocidad simulada (por tipo de vía y clima), celda y nivel actuales, calle, distancia y
                          tiempo restantes, avisos al entrar a riesgo alto o crítico, a un paso a desnivel o cerca de
                          un encharcamiento
Controles: reproducir o pausar, ×10 / ×30 / ×60, tercera persona o desde arriba y una barra para saltar a otro punto.
Sin internet (MapLibre y el mapa base vienen de CDN) muestra un aviso en lugar del mapa.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import streamlit.components.v1 as components

from comun.estilo import texto_sobre

# Componente propio (app/componentes/conduccion/index.html), servido por Streamlit desde su URL: un iframe con
# srcdoc (st.iframe, components.html) queda con origen nulo y ahí MapLibre nunca pide las teselas del mapa.
_componente = components.declare_component(
    "conduccion", path=str(Path(__file__).resolve().parents[1] / "componentes" / "conduccion"))
# OpenFreeMap: estilos vectoriales de OpenStreetMap gratuitos y sin clave (los de CARTO ya piden una)
ESTILOS = {"dia": "https://tiles.openfreemap.org/styles/positron",
           "noche": "https://tiles.openfreemap.org/styles/fiord"}   # azul marino (el estilo dark no dibuja el mapa base)

_CUERPO = r"""<style>
:root { --fondo:__FONDO__; --sup:__SUP__; --texto:__TEXTO__; --texto2:__TEXTO2__; --linea:__LINEA__;
        --amarillo:__AMARILLO__; --morado:__MORADO__; --azul:__AZUL__; --rojo:__ROJO__; --veh:__VEH__; --veh-txt:__VEH_TXT__; }
* { box-sizing: border-box; }
html, body { margin:0; height:100%; background: var(--fondo); font-family: 'IBM Plex Sans', sans-serif; overflow:hidden; }
#escena { position:relative; width:100%; height:100%; border-radius: 6px; overflow:hidden; border:1px solid var(--linea); }
#mapa { position:absolute; inset:0; }
.capa { position:absolute; inset:0; pointer-events:none; }
#tinte { background: __TINTE__; }
#cielo { height: 26%; bottom:auto; background: __CIELO__; mix-blend-mode: __MEZCLA__; }
#lluvia { width:100%; height:100%; }
#destello { background:#fff; opacity:0; }
.tormenta #destello { animation: rayo 9s infinite; }
@keyframes rayo { 0%,91%,100% {opacity:0} 92% {opacity:.55} 93% {opacity:.05} 94.5% {opacity:.4} 96% {opacity:0} }
#sol { position:absolute; right:-60px; top:-90px; width:300px; height:300px; pointer-events:none;
}
#sol::before { content:""; position:absolute; left:95px; top:95px; width:110px; height:110px; border-radius:50%;
       background:#FFD65A; opacity:.9; }
#sol svg { position:absolute; inset:0; animation: gira 40s linear infinite; opacity:.55; }
@keyframes gira { to { transform: rotate(360deg); } }
.nube { position:absolute; top: 4%; opacity:.85; animation: viaja linear infinite; }
@keyframes viaja { from { transform: translateX(-260px); } to { transform: translateX(110vw); } }
#vehiculo { display:none; position:absolute; left:0; top:0; width: __ANCHO_VEH__px; pointer-events:none; will-change: transform;
            filter: drop-shadow(0 6px 8px rgba(0,0,0,.25)); }
#vehiculo svg { width:100%; height:auto; animation: rebota .9s ease-in-out infinite; transform-origin: 50% 100%; }
.pausa #vehiculo svg { animation: none; }
@keyframes rebota { 0%,100% { transform: translateY(0) } 50% { transform: translateY(-1.5px) } }
#flecha { position:absolute; left:0; top:0; width:34px; height:34px; margin:-17px 0 0 -17px; display:none; pointer-events:none; }
.hud { position:absolute; background: color-mix(in srgb, var(--sup) 88%, transparent); color: var(--texto);
       border:1px solid var(--linea); border-radius:6px; padding:.55rem .7rem; backdrop-filter: blur(6px);
       font-family:'IBM Plex Mono', monospace; font-size:11px; letter-spacing:.03em; }
#velo { left:12px; top:12px; display:flex; gap:.7rem; align-items:center; }
#velo .num { font-family:'Anton', sans-serif; font-size:40px; line-height:.9; letter-spacing:.01em; min-width:2ch; text-align:right; }
#velo .u { color: var(--texto2); text-transform:uppercase; font-size:10px; }
#velo .celda { border-left:1px solid var(--linea); padding-left:.7rem; line-height:1.55; max-width: 210px; }
.chip { display:inline-flex; align-items:center; gap:.35rem; font-weight:600; text-transform:uppercase; }
.chip i { width:11px; height:11px; border-radius:2px; display:inline-block; }
.calle { color: var(--texto2); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:200px; }
#resta { right:12px; top:12px; text-align:right; line-height:1.5; }
#resta b { font-family:'Anton', sans-serif; font-weight:400; font-size:22px; letter-spacing:.02em; }
#resta .clima-hud { color: var(--texto2); text-transform:uppercase; font-size:10px; letter-spacing:.08em; }
#aviso { position:absolute; left:50%; top:76px; transform: translate(-50%, -8px); opacity:0; transition: all .35s ease;
         background: var(--sup); color: var(--texto); border-left:5px solid var(--amarillo); border-radius:4px;
         padding:.5rem .8rem; font-size:13px; max-width: 78%; box-shadow: 0 6px 20px rgba(0,0,0,.22); pointer-events:none; }
#aviso.ver { opacity:1; transform: translate(-50%, 0); }
#aviso small { display:block; font-family:'IBM Plex Mono', monospace; font-size:10px; color: var(--texto2);
               text-transform:uppercase; letter-spacing:.08em; margin-bottom:.1rem; }
#controles { position:absolute; left:12px; right:12px; bottom:12px; display:flex; gap:.4rem; align-items:center;
             background: color-mix(in srgb, var(--sup) 90%, transparent); border:1px solid var(--linea);
             border-radius:6px; padding:.35rem .5rem; backdrop-filter: blur(6px); }
#controles button { font-family:'IBM Plex Mono', monospace; font-size:11px; text-transform:uppercase; letter-spacing:.05em;
                    background:transparent; color: var(--texto); border:1px solid var(--linea); border-radius:3px;
                    padding:.3rem .55rem; cursor:pointer; }
#controles button.on { background: var(--veh); border-color: var(--veh); color: var(--veh-txt); }
#controles button:focus-visible { outline: 2px solid var(--amarillo); outline-offset: 1px; }
#avance { flex:1; accent-color: var(--veh); }
#km { font-family:'IBM Plex Mono', monospace; font-size:11px; color: var(--texto2); min-width: 9ch; text-align:right; }
#sin-red { position:absolute; inset:0; display:none; align-items:center; justify-content:center; text-align:center;
           padding:2rem; color: var(--texto); font-family:'IBM Plex Mono', monospace; font-size:13px; line-height:1.6; }
#llegada { position:absolute; inset:0; display:none; align-items:center; justify-content:center; pointer-events:none; }
#llegada div { background: var(--sup); color: var(--texto); border:1px solid var(--linea); border-radius:6px;
               padding:1rem 1.3rem; text-align:center; box-shadow: 0 10px 30px rgba(0,0,0,.25); }
#llegada b { font-family:'Anton', sans-serif; font-weight:400; font-size:28px; display:block; letter-spacing:.02em; }
.maplibregl-ctrl-attrib { font-size:9px; }
.maplibregl-ctrl-bottom-right { bottom: 52px; }   /* la atribución, arriba de la barra de controles */
#cargando { position:absolute; inset:0; display:flex; align-items:center; justify-content:center; pointer-events:none;
            background: color-mix(in srgb, var(--fondo) 55%, transparent); }
#cargando div { background: var(--sup); color: var(--texto); border:1px solid var(--linea); border-radius:6px;
                padding:.6rem 1rem; font-family:'IBM Plex Mono', monospace; font-size:12px; letter-spacing:.05em;
                display:flex; align-items:center; gap:.6rem; box-shadow: 0 6px 20px rgba(0,0,0,.18); }
#cargando i { width:14px; height:14px; border-radius:50%; border:2px solid var(--linea); border-top-color: var(--veh);
              animation: gira .8s linear infinite; }
/* teléfonos: el tablero se encoge y la barra de controles baja la barra de avance a su propia línea */
@media (max-width: 560px) {
  .hud { padding:.4rem .5rem; font-size:10px; }
  #velo { left:8px; top:8px; gap:.45rem; }
  #velo .num { font-size:28px; }
  #velo .celda { padding-left:.45rem; max-width: 128px; }
  .calle { max-width: 120px; }
  #resta { right:8px; top:8px; }
  #resta b { font-size:17px; }
  #aviso { top: 70px; max-width: 92%; font-size:12px; }
  #controles { left:8px; right:8px; bottom:8px; flex-wrap: wrap; gap:.3rem; }
  #controles button { padding:.3rem .45rem; }
  #avance { flex: 1 1 100%; order: 9; }
  #km { order: 8; margin-left:auto; min-width: 0; }
  .maplibregl-ctrl-bottom-right { bottom: 84px; }
}
@media (max-width: 380px) { #velo .celda { max-width: 104px; } .calle { max-width: 98px; } #vista { font-size:10px !important; } }
@media (prefers-reduced-motion: reduce) { *, *::before { animation: none !important; transition: none !important; } }
</style>
<div id="escena" class="__CLASE_CLIMA__">
  <div id="mapa"></div>
  <div class="capa" id="tinte"></div>
  <div class="capa" id="cielo"></div>
  __SOL__
  __NUBES__
  <canvas class="capa" id="lluvia"></canvas>
  <div class="capa" id="destello"></div>
  <div id="vehiculo">__VEHICULO__</div>
  <svg id="flecha" viewBox="0 0 34 34"><circle cx="17" cy="17" r="15" fill="__VEH__" stroke="#fff" stroke-width="3"/>
    <path d="M17 7 L24 24 L17 20 L10 24 Z" fill="#fff"/></svg>
  <div class="hud" id="velo"><div><div class="num" id="vel">0</div><div class="u">km/h</div></div>
    <div class="celda"><span class="chip" id="nivel"><i></i><span></span></span><div class="calle" id="calle"></div>
    <div class="calle" id="extra"></div></div></div>
  <div class="hud" id="resta"><div><b id="falta-km">0.0</b> km</div><div>faltan <span id="falta-min">0</span> min</div>
    <div class="clima-hud">__CLIMA_TXT__</div></div>
  <div id="aviso"><small id="aviso-t"></small><span id="aviso-m"></span></div>
  <div id="llegada"><div><b>Llegaste</b><span id="llegada-t"></span></div></div>
  <div id="controles">
    <button id="play" aria-label="Reproducir o pausar">❚❚</button>
    <button data-x="10">×10</button><button data-x="30" class="on">×30</button><button data-x="60">×60</button>
    <button id="vista">Desde arriba</button>
    <input id="avance" type="range" min="0" max="1000" value="0" aria-label="Punto del recorrido">
    <span id="km">0.0 km</span>
  </div>
  <div id="cargando"><div><i></i>Cargando el mapa del recorrido…</div></div>
  <div id="sin-red">La vista de manejo necesita internet:<br>MapLibre y el mapa base de OpenFreeMap se cargan en línea.<br>
    El mini mapa y el resto de la página siguen funcionando.</div>
</div>
"""

_SOL = ('<div id="sol"><svg viewBox="0 0 300 300"><g stroke="rgba(255,200,60,.6)" stroke-width="3" '
        'stroke-linecap="round">' + "".join(
            f'<line x1="150" y1="40" x2="150" y2="8" transform="rotate({a} 150 150)"/>' for a in range(0, 360, 20))
        + '</g></svg></div>')


def _nubes(color: str, n: int) -> str:
    forma = ('<svg width="{w}" viewBox="0 0 120 50"><path d="M20 42 Q4 42 6 30 Q8 20 22 22 Q26 8 44 10 Q56 0 70 10 '
             'Q86 6 92 20 Q112 18 114 32 Q116 42 100 42 Z" fill="{c}"/></svg>')
    return "".join(f'<div class="nube" style="top:{3 + 5 * (i % 3)}%; animation-duration:{70 + 25 * i}s; '
                   f'animation-delay:-{17 * i + 5}s">{forma.format(w=110 + 30 * (i % 2), c=color)}</div>'
                   for i in range(n))


def vista_conduccion(datos: dict, paleta: dict, modo: str, clima_visual: str, vehiculo_svg: str, ancho_vehiculo: int,
                     clima_txt: str, alto: int = 600, key: str = "vista_manejo") -> None:
    """Dibuja la vista de manejo. datos: ruta, corta, tramos, hex, columnas, ench, eventos, marcas, niveles, etc."""
    noche = modo == "noche"
    c = paleta
    lluvioso = clima_visual in ("lluvia", "tormenta")
    datos = {**datos, "estilo": ESTILOS[modo], "gotas": {"lluvia": 260, "tormenta": 520}.get(clima_visual, 0)}
    datos["c"] = {**datos.get("c", {}), "morado": c["morado"], "amarillo": c["amarillo"], "rojo": c["rojo"],
                  "texto": c["texto"], "texto2": c["texto2"], "corta": c["corta"],
                  "borde": "#0B1020" if noche else "#FFFFFF",
                  "edificio": "#222b4d" if noche else ("#d9d4ca" if not lluvioso else "#c9ccd2"),
                  "gota": "rgba(190,205,255,.45)" if noche else "rgba(55,75,115,.38)"}
    if noche:
        cielo_sky = {"sky-color": "#0B1020", "horizon-color": "#0B1020", "fog-color": "#141B36",
                     "sky-horizon-blend": .6, "horizon-fog-blend": .5, "fog-ground-blend": .6}
        cielo_css = "transparent"
        tinte = "rgba(20,10,60,.10)" if not lluvioso else "rgba(30,40,80,.28)"
    elif lluvioso:
        cielo_sky = {"sky-color": "#9aa4b5", "horizon-color": "#9aa4b5", "fog-color": "#c9cdd4",
                     "sky-horizon-blend": .7, "horizon-fog-blend": .6, "fog-ground-blend": .5}
        cielo_css = "transparent"
        tinte = "rgba(70,85,110,.16)" if clima_visual == "lluvia" else "rgba(50,62,85,.26)"
    elif clima_visual == "soleado":
        cielo_sky = {"sky-color": "#8cc4ff", "horizon-color": "#8cc4ff", "fog-color": "#f6efe0",
                     "sky-horizon-blend": .5, "horizon-fog-blend": .5, "fog-ground-blend": .6}
        cielo_css = "transparent"
        tinte = "rgba(255,200,80,.06)"
    else:
        cielo_sky = {"sky-color": "#b8c7d9", "horizon-color": "#b8c7d9", "fog-color": "#eceae4",
                     "sky-horizon-blend": .5, "horizon-fog-blend": .5, "fog-ground-blend": .6}
        cielo_css = "transparent"
        tinte = "transparent"
    datos["cielo"] = cielo_sky
    sol = _SOL if (clima_visual == "soleado" and not noche) else ""
    nubes = ""
    if clima_visual == "normal":
        nubes = _nubes("rgba(255,255,255,.85)" if not noche else "rgba(90,100,140,.55)", 4)
    elif lluvioso:
        nubes = _nubes("rgba(120,128,142,.75)" if not noche else "rgba(40,48,80,.8)", 5)
    reemplazos = {
        "__FONDO__": c["fondo"], "__SUP__": c["sup"], "__TEXTO__": c["texto"],
        "__TEXTO2__": c["texto2"], "__LINEA__": c["linea"], "__AMARILLO__": c["amarillo"], "__MORADO__": c["morado"],
        "__AZUL__": c["azul"], "__ROJO__": c["rojo"], "__VEH__": datos["c"]["veh"], "__VEH_TXT__": texto_sobre(datos["c"]["veh"]), "__TINTE__": tinte,
        "__CIELO__": cielo_css, "__MEZCLA__": "normal", "__CLASE_CLIMA__": clima_visual, "__SOL__": sol,
        "__NUBES__": nubes, "__VEHICULO__": vehiculo_svg, "__ANCHO_VEH__": str(ancho_vehiculo),
        "__CLIMA_TXT__": clima_txt,
    }
    cuerpo = _CUERPO
    for k, v in reemplazos.items():
        cuerpo = cuerpo.replace(k, v)
    # la firma cambia solo si cambia el viaje: así el componente no rearma el mapa en cada corrida de la página
    firma = hashlib.sha1(json.dumps([cuerpo, datos], sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    _componente(cuerpo=cuerpo, datos=datos, alto=alto, firma=firma, key=key, default=None)
