"""Verificacion de la app (t24) sin navegador, con streamlit.testing.v1.AppTest.

Ejecuta app/app.py completo y recorre los casos de la demo: los tres escenarios, lambda de 0 a 2, otro origen y
destino, otra fecha, un encharcamiento simulado (el mismo efecto que marcarlo con un clic en el mapa) y dos cambios
sin ruta posible. En cada caso revisa que no haya excepciones ni errores y que las cifras de la ruta sean coherentes:
    1. la ruta segura nunca es mas corta que la ruta corta (desvio >= 0)
    2. con lambda = 0 la ruta segura es la corta (desvio 0)
    3. en el escenario de encharcamiento la app ve los encharcamientos reportados del dia (> 0 el 21 de agosto)
    4. con un encharcamiento simulado la app lo cuenta y lo usa
    5. las cuatro pestanas existen y el conteo de celdas por nivel suma 1,809
    6. si un cambio no tiene ruta (el mismo lugar como origen y destino, o un destino fuera de la red vial), la app
       avisa, deja la ruta anterior y el selector de destino vuelve a su lugar; en los demas casos no hay avisos

Uso: python src/verificar_app.py     (cerca de 2 minutos: la primera corrida arma la red vial)
"""

from __future__ import annotations

import sys
import time
import warnings
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

warnings.filterwarnings("ignore")
APP = Path(__file__).resolve().parents[1] / "app" / "app.py"
fallas: list[str] = []


def numero(txt: str) -> float:
    return float(txt.replace(",", "").replace("%", "").replace("km", "").replace("m", "").split()[0])


def revisar(at: AppTest, caso: str, t0: float, lam: float, esperar_ench: bool = False, simulados: int = 0,
            vuelve_a: str | None = None) -> None:
    excepciones = [e.value for e in at.exception] + [e.value for e in at.error]
    avisos = [w.value for w in at.warning]
    met = {m.label: (m.value, m.delta) for m in at.metric}
    largo, delta = met["Ruta segura"]
    desvio = numero(delta)
    pie = " ".join(c.value for c in at.caption)
    ok = not excepciones and desvio >= 0 and (lam > 0 or desvio == 0)
    if esperar_ench:
        ok &= "Encharcamientos activos en el escenario: 0 " not in pie
    ok &= f"Eventos simulados: {simulados}." in pie
    celdas = sum(numero(v) for k, (v, _) in met.items() if k.startswith("Celdas en"))
    ok &= celdas == 1809
    if vuelve_a:  # el cambio no tenia ruta: aviso, ruta anterior y el destino de vuelta en su selector
        ok &= any("Se dejó la ruta anterior" in a for a in avisos)
        ok &= at.selectbox(key="lugar_destino").value == vuelve_a
    else:
        ok &= not avisos
    print(f"  {'ok   ' if ok else 'FALLA'} {caso}: ruta segura {largo} ({delta}); riesgo evitado "
          f"{met['Riesgo evitado'][0]}; cerca de encharcamientos {met['Metros cerca de encharcamientos'][0]}; "
          f"cruza bloqueo {met['Cruza una calle bloqueada'][0]} ({time.time() - t0:.0f} s)")
    for e in excepciones:
        print(f"        error: {e}")
    for a in avisos:
        print(f"        aviso: {a}")
    if not ok:
        fallas.append(caso)


def main() -> None:
    t0 = time.time()
    at = AppTest.from_file(str(APP), default_timeout=600).run()
    revisar(at, "21 ago, seco, lambda 1, Zocalo a CU", t0, 1.0)
    at.sidebar.radio[0].set_value("encharcamiento").run()
    revisar(at, "encharcamiento, lambda 1", t0, 1.0, esperar_ench=True)
    at.sidebar.select_slider[0].set_value(2.0).run()
    revisar(at, "encharcamiento, lambda 2", t0, 2.0, esperar_ench=True)
    at.sidebar.radio[0].set_value("lluvia").run()
    revisar(at, "lluvia, lambda 2", t0, 2.0)
    at.sidebar.select_slider[0].set_value(0.0).run()
    revisar(at, "lluvia, lambda 0 (debe ser la ruta corta)", t0, 0.0)
    at.sidebar.select_slider[0].set_value(1.0).run()
    at.sidebar.radio[0].set_value("seco").run()
    at.session_state["eventos"] = [(19.3800, -99.1560, "encharcamiento")]
    at.run()
    revisar(at, "seco, lambda 1, con un encharcamiento simulado", t0, 1.0, simulados=1)
    at.selectbox(key="lugar_origen").set_value("Aeropuerto (Terminal 1)").run()
    at.selectbox(key="lugar_destino").set_value("Santa Fe").run()
    revisar(at, "Aeropuerto a Santa Fe", t0, 1.0, simulados=1)
    at.sidebar.date_input[0].set_value(date(2023, 12, 5)).run()
    revisar(at, "5 dic, Aeropuerto a Santa Fe", t0, 1.0, simulados=1)
    # Cambios sin ruta: antes el primero tumbaba la pagina y el segundo la dejaba sin mapa
    at.selectbox(key="lugar_destino").set_value("Aeropuerto (Terminal 1)").run()
    revisar(at, "mismo lugar en origen y destino: aviso y ruta anterior", t0, 1.0, simulados=1, vuelve_a="Santa Fe")
    at.session_state["destino"] = (19.0414, -98.2063)  # como un clic en Puebla con Destino marcado (procesar_clic)
    at.session_state["selector_a_limpiar"] = "lugar_destino"
    at.run()
    revisar(at, "destino fuera de la red vial: aviso y ruta anterior", t0, 1.0, simulados=1, vuelve_a="Santa Fe")
    pestanas = [t.label for t in at.tabs]
    ok = pestanas == ["Ruta segura", "Niveles del día", "Modelos y evaluación", "Tipologías de zona"]
    print(f"  {'ok   ' if ok else 'FALLA'} pestanas: {pestanas}")
    if not ok:
        fallas.append("pestanas")
    print(f"\n{'TODO OK' if not fallas else 'FALLAS: ' + ', '.join(fallas)} ({time.time() - t0:.0f} s)")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
