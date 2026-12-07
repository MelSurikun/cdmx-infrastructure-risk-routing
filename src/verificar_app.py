"""Verificacion de la app Tomber (t24) sin navegador, con streamlit.testing.v1.AppTest.

Abre app/app.py y recorre sus cinco paginas. En El recorrido prueba los climas, los tres vehiculos, lambda de 0 a 4,
otro origen y destino, otra fecha, un encharcamiento simulado y dos cambios sin ruta posible. Revisa que no haya
excepciones ni errores y que las cifras sean coherentes:
    1. la ruta segura nunca es mas corta que la ruta corta (desvio >= 0)
    2. con lambda = 0 la ruta segura es la corta (desvio 0)
    3. el 21 de agosto (inundado) la app ve los encharcamientos reportados del dia (> 0)
    4. un encharcamiento simulado se cuenta y se usa
    5. en el Calendario, el conteo de hexagonos por nivel y la tabla por alcaldia suman 1,809
    6. si un cambio no tiene ruta (el mismo lugar como origen y destino, o un destino fuera de la red vial), la app
       avisa, deja la ruta anterior y el selector de destino vuelve a su lugar; en los demas casos no hay avisos
    7. perfiles: con lluvia la moto no usa pasos a desnivel y el camion no tiene calles cerradas por encharcamientos
Ademas: Inicio y Calendario mandan a El recorrido con su fecha, El analisis y Quienes somos cargan, y el respaldo
app/app_clasica.py sigue corriendo.

Uso: python src/verificar_app.py     (de 3 a 5 minutos: la primera corrida arma la red vial)
"""

from __future__ import annotations

import re
import sys
import time
import warnings
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

warnings.filterwarnings("ignore")
APP = Path(__file__).resolve().parents[1] / "app"
FECHA_INUNDADA = date(2023, 8, 21)
fallas: list[str] = []
t0 = time.time()


def informe(ok: bool, caso: str, detalle: str = "") -> None:
    print(f"  {'ok   ' if ok else 'FALLA'} {caso}{': ' + detalle if detalle else ''} ({time.time() - t0:.0f} s)")
    if not ok:
        fallas.append(caso)


def textos(at: AppTest) -> str:
    """Todo el HTML y markdown de la pagina en una cadena (el estado del viaje y la ficha del dia van ahi)."""
    return " ".join(str(e.value) for e in [*at.markdown, *at.get("html")])


def sin_errores(at: AppTest) -> list[str]:
    return [str(e.value)[:300] for e in [*at.exception, *at.error]]


def estado(at: AppTest) -> dict[str, tuple[str, str]]:
    """Filas del estado del viaje: {etiqueta: (valor, nota)}."""
    filas = re.findall(r'<div class="fila"><span>([^<]+)</span><b>([^<]+)</b><small>(.*?)</small></div>', textos(at))
    return {e: (v, n) for e, v, n in filas}


def pie(at: AppTest) -> str:
    return " ".join(str(c.value) for c in at.caption)


def desvio(est: dict) -> float:
    nota = est["Distancia"][1]
    return 0.0 if nota.startswith("igual") else float(nota.split("%")[0])


def control(at: AppTest, llave: str):
    return next(w for w in at.get("button_group") if w.key == llave)


def revisar_ruta(at: AppTest, caso: str, lam: float, ench: bool = False, simulados: int = 0,
                 vuelve_a: str | None = None, extra=None) -> None:
    errores = sin_errores(at)
    avisos = [str(w.value) for w in at.warning]
    est = estado(at)
    if errores or "Distancia" not in est:
        informe(False, caso, f"errores {errores[:1]}")
        return
    d = desvio(est)
    ok = d >= 0 and (lam > 0 or d == 0)
    n_ench = int(re.search(r"Encharcamientos activos: (\d+)", pie(at)).group(1))
    ok &= n_ench > 0 if ench else True
    ok &= f"Eventos simulados: {simulados}." in pie(at)
    if vuelve_a:
        ok &= any("Se dejó la ruta anterior" in a for a in avisos)
        ok &= at.selectbox(key="w_destino").value == vuelve_a
    else:
        ok &= not [a for a in avisos if "ruta" in a.lower()]
    nota_extra = ""
    if extra:
        ok_extra, nota_extra = extra(est)
        ok &= ok_extra
    informe(ok, caso, f"{est['Distancia'][0]} ({est['Distancia'][1]}); riesgo evitado {est['Riesgo evitado'][0]}; "
                      f"cerca de encharcamientos {est['Cerca de encharcamientos'][0]}; encharcamientos activos {n_ench}"
                      + (f"; {nota_extra}" if nota_extra else ""))
    for a in avisos:
        print(f"        aviso: {a}")


def recorrido(at: AppTest) -> None:
    print("El recorrido (Polanco a San Ángel, 21 de agosto)")
    at.switch_page("paginas/recorrido.py").run()
    revisar_ruta(at, "como fue (inundado), coche, lambda 1", 1.0, ench=True)
    for lam in (0.0, 2.0, 4.0):
        at.select_slider(key="w_lam").set_value(lam).run()
        revisar_ruta(at, f"inundado, lambda {lam:g}" + (" (debe ser la ruta corta)" if lam == 0 else ""), lam,
                     ench=True)
    at.select_slider(key="w_lam").set_value(1.0).run()

    def tuneles(est):
        return True, f"pasos a desnivel {est['Pasos a desnivel'][0]}"

    def moto_sin_tuneles(est):
        return est["Pasos a desnivel"][0] == "0 m", f"pasos a desnivel {est['Pasos a desnivel'][0]}"

    def camion_sin_cierres(est):
        return est["Calle bloqueada"][1].startswith("0 calles"), f"calles cerradas: {est['Calle bloqueada'][1]}"

    for clima in ("seco", "lluvia", "encharcamiento"):
        control(at, "w_clima").set_value(clima).run()
        for perfil, extra in (("coche", tuneles),
                              ("moto", moto_sin_tuneles if clima != "seco" else tuneles),
                              ("camion", camion_sin_cierres if clima == "encharcamiento" else tuneles)):
            at.button(key=f"b_{perfil}").click().run()
            revisar_ruta(at, f"{clima}, {perfil}", 1.0, ench=clima == "encharcamiento", extra=extra)
    at.button(key="b_coche").click().run()
    control(at, "w_clima").set_value("seco").run()

    # un encharcamiento simulado justo sobre la ruta segura: se cuenta y la ruta lo rodea
    antes = estado(at)
    at.session_state["eventos"] = [(19.4020, -99.1900, "encharcamiento")]
    at.run()
    despues = estado(at)

    def cambia(est):
        return despues != antes, "la ruta cambió" if despues != antes else "la ruta no cambió"

    revisar_ruta(at, "seco, con un encharcamiento simulado", 1.0, simulados=1, extra=cambia)
    at.selectbox(key="w_origen").set_value("Aeropuerto (Terminal 1)").run()
    at.selectbox(key="w_destino").set_value("Santa Fe").run()
    revisar_ruta(at, "Aeropuerto a Santa Fe", 1.0, simulados=1)
    at.date_input(key="w_fecha").set_value(date(2023, 12, 5)).run()
    revisar_ruta(at, "5 de diciembre, Aeropuerto a Santa Fe", 1.0, simulados=1)
    # cambios sin ruta
    at.selectbox(key="w_destino").set_value("Aeropuerto (Terminal 1)").run()
    revisar_ruta(at, "mismo lugar en origen y destino: aviso y ruta anterior", 1.0, simulados=1, vuelve_a="Santa Fe")
    at.session_state["destino"] = (19.0414, -98.2063)          # como un clic en Puebla con Destino elegido
    at.session_state["lugar_destino"] = "(punto marcado en el mapa)"
    at.run()
    revisar_ruta(at, "destino fuera de la red vial: aviso y ruta anterior", 1.0, simulados=1, vuelve_a="Santa Fe")


def calendario() -> None:
    print("Calendario 2023")
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=900).run()
    at.switch_page("paginas/calendario.py").run()
    texto = textos(at)
    cuenta = re.search(r'class="datos-fila leyenda-niv">(.*?)</div>', texto)
    por_nivel = [int(n.replace(",", "")) for n in re.findall(r"<em>([\d,]+)</em>", cuenta.group(1))] if cuenta else []
    por_alcaldia = [int(m) for m in re.findall(r"\d+ de (\d+)", " ".join(re.findall(r'<table class="alc">.*?</table>', texto)))]
    errores = sin_errores(at)
    informe(not errores and "21 de agosto" in texto, "abre en el 21 de agosto", f"errores {errores[:1]}" if errores else "")
    informe(sum(por_nivel) == 1809, "hexágonos por nivel suman 1,809", f"{por_nivel} = {sum(por_nivel):,}")
    informe(sum(por_alcaldia) == 1809, "tabla por alcaldía suma 1,809",
            f"{len(por_alcaldia)} alcaldías, {sum(por_alcaldia):,} hexágonos")
    at.session_state["anio"] = {"selection": {"dia": [{"fecha_txt": "2023-11-03"}]}}   # clic en el año
    at.run()
    next(b for b in at.button if b.label == "Manejar este día").click().run()
    informe(not sin_errores(at) and at.session_state["fecha"] == date(2023, 11, 3),
            "clic en el 3 de noviembre y Manejar este día", f"fecha en El recorrido: {at.session_state['fecha']}")


def otras_paginas() -> None:
    print("Inicio, El análisis y Quiénes somos")
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=900).run()
    informe(not sin_errores(at), "Inicio")
    next(b for b in at.button if "Manejar" in b.label).click().run()
    informe(not sin_errores(at) and at.session_state["fecha"] == FECHA_INUNDADA and estado(at) != {},
            "Inicio: Manejar ese día", f"fecha {at.session_state['fecha']}")
    for pagina, nombre in (("paginas/analisis.py", "El análisis"), ("paginas/equipo.py", "Quiénes somos")):
        at.switch_page(pagina).run()
        informe(not sin_errores(at), nombre)
    at.session_state["modo"] = "noche"
    at.run()
    informe(not sin_errores(at), "Quiénes somos de noche")
    clasica = AppTest.from_file(str(APP / "app_clasica.py"), default_timeout=900).run()
    informe(not sin_errores(clasica), "respaldo app/app_clasica.py")


def main() -> None:
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=900).run()
    if sin_errores(at):
        print("La app no abre:", sin_errores(at)[:1])
        sys.exit(1)
    recorrido(at)
    calendario()
    otras_paginas()
    print(f"\n{'TODO OK' if not fallas else 'FALLAS: ' + ', '.join(fallas)} ({time.time() - t0:.0f} s)")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
