"""S2 tarea 9 · Libro de Tableau del EDA espacio-temporal y de los cubos OLAP, con los datos finales.

Qué hace
    1. Prepara en data/processed/tableau/ (git lo ignora) los archivos del libro que no son un cubo tal cual:
         libro_serie_diaria.csv   eventos por día y familia de 2023 con su promedio móvil centrado de 7 días (la
                                  misma cuenta que la vista 1 de notebooks/01_eda.ipynb, en formato largo)
         libro_celdas.geojson     los hexágonos de la malla H3 con el cubo C5 (fallas del año, meses con falla y
                                  tipo de cronicidad), los atributos de la celda (alcaldía, km de vía, población,
                                  estrato IDS, nivel del Atlas), la clase de color del mapa y el lugar por fallas
         libro_c4_calidad.csv     el cubo C4 al nivel fuente x tipo de canal, en formato largo (una fila por tipo
                                  de ubicación), para apilar las barras sin campos de medida múltiples
       Los cubos C1, C3, C6, C7 y C8 entran tal como los exporta src/lattice_olap.py en data/processed/olap/.
    2. Arma docs/tableau/eda_fallas_cdmx.twbx: el libro (.twb) y una copia de esos archivos en Data/, así que abre
       en cualquier computadora con Tableau 2026.2 (Desktop o la edición gratuita) sin ajustar rutas.
    3. Comprueba el paquete: XML bien formado, cada fuente apunta a un archivo que viene adentro, cada hoja de los
       tableros existe, cada campo de estantes, marcas, leyendas y paletas está declarado donde Tableau lo busca,
       las zonas de cada tablero caben sin encimarse, los mapas traen el mapa base sin nombres de estado, y las
       cifras del notebook 01 y de docs/analisis_cubos.md salen iguales desde los datos empaquetados (así se
       confirma que el libro tiene los datos finales de la corrida oficial).

Contenido: las seis vistas que pide la tarjeta de Tableau (notebook 01) y cuatro cubos (como en el notebook 03)
    Tablero 1 Tendencias   1 Serie diaria por familia, 4 Encharcamientos por mes, 2 Heatmap hora y día (cubo C6)
    Tablero 2 Mapa         3 Mapa de fallas por celda y 5 Top 20 celdas (cubo C5), 6 Fallas y peligro del Atlas (C7)
    Tablero 3 Cubos OLAP   C1 alcaldías por km de vía, C3 fallas tras un encharcamiento, C4 calidad de ubicación
                           por canal, C8 días para concluir una solicitud *0311
    El segundo renglón del título de cada hoja (el hallazgo, con cifras) se calcula aquí con los mismos datos que se
    empaquetan.

Uso
    python src/tableau_libro.py               # datos, libro y comprobación (unos segundos)
    python src/tableau_libro.py --verificar   # solo la comprobación del .twbx que ya existe

Requiere las salidas de python src/actualizar_cubos.py: hechos_evento.parquet, celdas_h3.parquet y olap/. Volver a
correr el script sobrescribe el .twbx, así que los cambios hechos a mano en Tableau se pierden.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import uuid
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry.polygon import orient

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from estilo_graficas import COLOR_FAMILIA, PASOS_AZUL, SERIES, TEXTO, TEXTO_SECUNDARIO  # noqa: E402

DIR_TABLEAU = cfg.DIR_PROCESSED / "tableau"
ARCH_SERIE = DIR_TABLEAU / "libro_serie_diaria.csv"
ARCH_CELDAS_GEO = DIR_TABLEAU / "libro_celdas.geojson"
ARCH_C4 = DIR_TABLEAU / "libro_c4_calidad.csv"
SALIDA = cfg.RAIZ / "docs" / "tableau" / "eda_fallas_cdmx.twbx"
NOMBRE_TWB = "eda_fallas_cdmx.twb"
VERSION_TABLEAU = "2026.2.2 (20262.26.0819.2015)"  # la de las dos computadoras del equipo con Tableau
# Cambios de formato que usa el libro, como los declara Tableau al guardar: zonas con type-v2, orden con computed-sort
# e identificadores simple-id en hojas, tableros y ventanas. Sin declararlos, Tableau lee el libro como formato 18.1
# base y esas tres cosas no pasan la validación del esquema.
FUNCIONES_FORMATO = ["SetMembershipControl", "SheetIdentifierTracking", "SortTagCleanup",
                     "WindowsPersistSimpleIdentifiers"]
FECHA_ZIP = (2026, 12, 6, 0, 0, 0)  # fecha fija dentro del ZIP: mismos datos, mismo archivo byte a byte
CUBOS = {
    "c1": "cubo_c1_fallas_alcaldia_mes.csv",
    "c3": "cubo_c3_desfase_encharcamiento.csv",
    "c4": "cubo_c4_canal_calidad.csv",
    "c5": "cubo_c5_cronicidad_celda.csv",
    "c6": "cubo_c6_hora_dia.csv",
    "c7": "cubo_c7_peligro_familia.csv",
    "c8": "cubo_c8_atencion.csv",
}
FAMILIAS = ["fuga", "bache", "desazolve", "coladera", "encharcamiento", "socavon"]  # las seis del notebook 01
DIAS = {1: "lunes", 2: "martes", 3: "miércoles", 4: "jueves", 5: "viernes", 6: "sábado", 7: "domingo"}
GRIS_CLARO = "#ededed"
GRIS = "#c8c8c8"
MORADO_CLARO = "#cdc3f7"
USER_NS = "http://www.tableausoftware.com/xml/user"
ET.register_namespace("user", USER_NS)

# Tamaño fijo de los tableros: cabe completo en modo presentación en una laptop de 1440 x 900 o más
ANCHO, ALTO = 1200, 800


# ---------------------------------------------------------------------------------------------------------------
# 1. Datos del libro
# ---------------------------------------------------------------------------------------------------------------

def leer_cubo(clave: str) -> pd.DataFrame:
    return pd.read_csv(cfg.DIR_OLAP / CUBOS[clave])


def datos_serie(hechos: pd.DataFrame) -> pd.DataFrame:
    """Vista 1 del notebook 01 en formato largo: eventos por día y familia y su promedio móvil centrado de 7 días."""
    diaria = (hechos[hechos.familia.isin(FAMILIAS)].groupby(["fecha", "familia"]).size()
              .unstack(fill_value=0).reindex(pd.date_range("2023-01-01", "2023-12-31"), fill_value=0))
    media = diaria.rolling(7, center=True).mean()
    largo = [t.rename_axis(index="fecha", columns=None).reset_index().melt(id_vars="fecha", var_name="familia",
                                                                            value_name=col)
             for t, col in [(diaria, "eventos"), (media, "promedio_7d")]]
    s = largo[0].merge(largo[1], on=["fecha", "familia"], validate="1:1")
    s["eventos"] = s.eventos.astype(int)
    s["promedio_7d"] = s.promedio_7d.round(3)
    s["temporada"] = np.where(s.fecha.dt.month.isin(cfg.MESES_LLUVIA), "lluvias", "secas")
    s = s.sort_values(["familia", "fecha"]).reset_index(drop=True)
    s["fecha"] = s.fecha.dt.strftime("%Y-%m-%d")
    return s[["fecha", "familia", "eventos", "promedio_7d", "temporada"]]


def clases_mapa(fallas: pd.Series) -> tuple[pd.Series, dict[int, str]]:
    """Clases de color del mapa con los cortes del mapa interactivo del notebook 01 (percentiles 50, 75, 90 y 97).

    La clase 1 son las celdas sin fallas reportadas; las demás van de un corte (exclusivo) al siguiente (inclusivo).
    """
    cortes = sorted({int(np.floor(v)) for v in fallas.quantile([0.5, 0.75, 0.9, 0.97])} - {0})
    bordes = [0, *cortes, int(fallas.max())]
    clase = pd.Series(1, index=fallas.index)
    etiquetas = {1: "Sin fallas"}
    for i, (a, b) in enumerate(zip(bordes[:-1], bordes[1:]), start=2):
        clase[(fallas > a) & (fallas <= b)] = i
        etiquetas[i] = f"{a + 1:,} a {b:,}"
    return clase, etiquetas


def datos_celdas(celdas, c5: pd.DataFrame) -> tuple[pd.DataFrame, dict[int, str]]:
    """Malla H3 con el cubo C5: una fila por celda, en el orden de celdas_h3 (como el notebook 01)."""
    m = celdas.merge(c5[["celda_h3", "fallas_anio", "meses_con_falla", "coef_variacion", "tipo"]], on="celda_h3",
                     how="left", validate="1:1")
    m["fallas"] = m.fallas_anio.fillna(0).astype(int)
    m["fallas_por_km_via"] = (m.fallas / m.km_via.replace(0, np.nan)).round(2)
    m["clase_fallas"], etiquetas = clases_mapa(m.fallas)
    # Lugar por número de fallas; los empates se resuelven por el orden de la malla, igual que nlargest del notebook
    m["rango"] = m.fallas.rank(method="first", ascending=False).astype(int)
    m["top20"] = np.where(m.rango <= 20, "sí", "no")
    m["etiqueta_top"] = [f"{r:02d} · {a}" if r <= 20 else None for r, a in zip(m.rango, m.alcaldia)]
    m["nivel_atlas"] = m.peligro_inundacion.round().astype("Int64")
    m["meses_con_falla"] = m.meses_con_falla.fillna(0).astype(int)
    m["coef_variacion"] = m.coef_variacion.round(2)
    m["km_via"] = m.km_via.round(2)
    m["pob"] = m.pob.round().astype(int)
    m["area_km2"] = m.area_km2.round(3)
    return m, etiquetas


PROPIEDADES_CELDA = ["celda_h3", "alcaldia", "fallas", "fallas_por_km_via", "clase_fallas", "rango", "top20",
                     "etiqueta_top", "meses_con_falla", "coef_variacion", "tipo", "km_via", "pob", "estrato_ids",
                     "nivel_atlas", "area_km2"]


def _valor_json(v):
    if v is None or v is pd.NA or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    return v


def escribir_geojson(m, ruta: Path) -> None:
    """GeoJSON en WGS84 con el anillo exterior en sentido antihorario (RFC 7946) y 6 decimales (unos 10 cm)."""
    rasgos = []
    for fila, geom in zip(m[PROPIEDADES_CELDA].itertuples(index=False), m.geometry):
        anillo = [[round(x, 6), round(y, 6)] for x, y in orient(geom, sign=1.0).exterior.coords]
        rasgos.append({"type": "Feature",
                       "properties": {k: _valor_json(v) for k, v in zip(PROPIEDADES_CELDA, fila)},
                       "geometry": {"type": "Polygon", "coordinates": [anillo]}})
    texto = json.dumps({"type": "FeatureCollection", "features": rasgos}, ensure_ascii=False, separators=(",", ":"))
    ruta.write_text(texto, encoding="utf-8")


def datos_c4(c4: pd.DataFrame) -> pd.DataFrame:
    """Cubo C4 al nivel fuente x tipo de canal (nivel_agregacion 7), una fila por tipo de ubicación.

    El porcentaje queda como proporción (57.6 -> 0.576) para que Tableau lo muestre con su formato de porcentaje.
    """
    t = c4[c4.nivel_agregacion == 7]
    filas = []
    for _, r in t.iterrows():
        for orden, col in enumerate(["pct_con_coordenada", "pct_solo_cp", "pct_sin_celda"], start=1):
            filas.append({"fuente": r.fuente, "tipo_canal": r.tipo_canal, "eventos": int(r.eventos),
                          "ubicacion": orden, "pct": round(float(r[col]) / 100, 4)})
    return pd.DataFrame(filas).sort_values(["fuente", "tipo_canal", "ubicacion"]).reset_index(drop=True)


def preparar_datos() -> dict:
    """Escribe los archivos del libro y devuelve las tablas y cifras que usan los títulos."""
    import geopandas as gpd

    DIR_TABLEAU.mkdir(parents=True, exist_ok=True)
    hechos = pd.read_parquet(cfg.ARCH_HECHOS)
    hechos["fecha"] = pd.to_datetime(hechos["fecha"])
    celdas = gpd.read_parquet(cfg.ARCH_CELDAS)
    cubos = {k: leer_cubo(k) for k in CUBOS}

    serie = datos_serie(hechos)
    serie.to_csv(ARCH_SERIE, index=False, lineterminator="\n")
    malla, etiquetas = datos_celdas(celdas, cubos["c5"])
    escribir_geojson(malla, ARCH_CELDAS_GEO)
    c4 = datos_c4(cubos["c4"])
    c4.to_csv(ARCH_C4, index=False, lineterminator="\n")

    # Composición por nivel de ubicación de las fallas del top 20 (solo sale de los eventos, no de un cubo)
    ub = hechos[hechos.celda_h3.notna()]
    top = malla.nlargest(20, "fallas")
    assert set(top.celda_h3) == set(malla.loc[malla.rango <= 20, "celda_h3"]), "el top 20 no coincide con nlargest"
    nivel2_top = (ub[ub.celda_h3.isin(top.celda_h3) & ub.familia.isin(cfg.FAMILIAS_OBJETIVO)]
                  .nivel_ubicacion.eq(2).mean())
    return {"serie": serie, "malla": malla, "etiquetas": etiquetas, "c4": c4, "cubos": cubos,
            "eventos_total": len(hechos), "nivel2_top": float(nivel2_top)}


# ---------------------------------------------------------------------------------------------------------------
# 2. Cifras (para los títulos y para la comprobación)
# ---------------------------------------------------------------------------------------------------------------

def cifras(serie: pd.DataFrame, malla: pd.DataFrame, cubos: dict, c4: pd.DataFrame) -> dict:
    s = serie.assign(mes=pd.to_datetime(serie.fecha).dt.month)
    por_dia = s.groupby(["familia", "temporada"]).eventos.mean().unstack()
    ench = s[s.familia == "encharcamiento"].groupby("mes").eventos.sum()
    c6 = cubos["c6"][cubos["c6"].familia.isin(cfg.FAMILIAS_OBJETIVO)]
    fin_semana = c6[c6.dia_semana.isin([6, 7])].eventos.sum() / c6.eventos.sum()
    f = malla.fallas.sort_values(ascending=False)
    concentracion = f.head(int(len(f) * 0.1)).sum() / f.sum()
    cronicas = malla[malla.meses_con_falla >= 10]
    top = malla[malla.rango <= 20]
    c7 = cubos["c7"].pivot(index="nivel_peligro_inundacion", columns="familia", values="eventos_por_km2")
    c1 = cubos["c1"]
    rk = (c1[(c1.nivel_agregacion == 7) & ~c1.alcaldia.isin(["TOTAL", "sin dato"])]
          .sort_values("eventos_por_km", ascending=False).reset_index(drop=True))
    c3 = cubos["c3"].dropna(subset=["dias_tipo"])
    t3 = c3.pivot_table(index=c3.familia.fillna("TOTAL"), columns="dias_tipo",
                        values="fallas_promedio_3d_siguientes")
    razon = (t3["3 mas de 20"] / t3["0 sin encharcamientos"]).round(2)
    q4 = c4[(c4.fuente == "0311")].pivot(index="tipo_canal", columns="ubicacion", values="pct")
    c8 = cubos["c8"]
    t8 = c8[(c8.familia == "TOTAL") & (c8.alcaldia != "TOTAL")]
    total8 = c8[(c8.familia == "TOTAL") & (c8.alcaldia == "TOTAL")].iloc[0]
    con_alcaldia = t8[t8.alcaldia != "sin dato"]
    rapida, lenta = con_alcaldia.nsmallest(1, "mediana_dias").iloc[0], con_alcaldia.nlargest(1, "mediana_dias").iloc[0]
    menos_concluidas = con_alcaldia.nsmallest(1, "pct_concluidas").iloc[0]
    return {
        "por_dia": por_dia,
        "ench_mes": ench,
        "pct_ench_lluvias": ench.loc[cfg.MESES_LLUVIA].sum() / ench.sum(),
        "ench_total": int(ench.sum()),
        "fin_semana": float(fin_semana),
        "eventos_heatmap": int(c6.eventos.sum()),
        "concentracion": float(concentracion),
        "cronicas": len(cronicas),
        "pct_cronicas": float(cronicas.fallas.sum() / malla.fallas.sum()),
        "celdas": len(malla),
        "celdas_sin_fallas": int((malla.fallas == 0).sum()),
        "fallas_celda_total": int(malla.fallas.sum()),
        "top_alcaldias": top.alcaldia.value_counts(),
        "c7": c7,
        "c1_rank": rk,
        "c3_razon": razon,
        "c4": q4,
        "c8_total": total8,
        "c8_rapida": rapida,
        "c8_lenta": lenta,
        "c8_menos_concluidas": menos_concluidas,
    }


# ---------------------------------------------------------------------------------------------------------------
# 3. Piezas del XML de Tableau
# ---------------------------------------------------------------------------------------------------------------

def _id(prefijo: str, semilla: str) -> str:
    """Identificador estable con la forma de los de Tableau (prefijo + 28 caracteres en base 36)."""
    n = int.from_bytes(hashlib.sha1(semilla.encode("utf-8")).digest(), "big")
    letras = "0123456789abcdefghijklmnopqrstuvwxyz"
    s = ""
    for _ in range(28):
        n, r = divmod(n, 36)
        s += letras[r]
    return f"{prefijo}.{s}"


def _uuid(semilla: str) -> str:
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "eda_fallas_cdmx/" + semilla)).upper() + "}"


def el(etiqueta: str, attrs: dict | None = None, *hijos, texto: str | None = None) -> ET.Element:
    e = ET.Element(etiqueta, {k: str(v) for k, v in (attrs or {}).items() if v is not None})
    for h in hijos:
        if h is not None:
            e.append(h)
    if texto is not None:
        e.text = texto
    return e


def sub(padre: ET.Element, etiqueta: str, attrs: dict | None = None, texto: str | None = None) -> ET.Element:
    e = el(etiqueta, attrs, texto=texto)
    padre.append(e)
    return e


def u(nombre: str) -> str:
    """Atributo del espacio de nombres user: de Tableau."""
    return f"{{{USER_NS}}}{nombre}"


PREFIJO = {"None": "none", "Sum": "sum", "Avg": "avg", "Day-Trunc": "tdy", "Month": "mn", "Collect": "clct",
           "User": "usr", "Min": "min", "Max": "max", "Attribute": "attr"}
CLASE = {"nk": "nominal", "ok": "ordinal", "qk": "quantitative"}


@dataclass(frozen=True)
class Inst:
    """Instancia de un campo en una hoja: columna, derivación (None, Sum, Avg, ...) y clave (nk, ok, qk)."""
    columna: str
    derivacion: str = "None"
    clave: str = "nk"

    @property
    def nombre(self) -> str:
        return f"[{PREFIJO[self.derivacion]}:{self.columna}:{self.clave}]"


@dataclass
class Campo:
    nombre: str
    tipo: str                      # string, integer, real, date, spatial
    rol: str                       # dimension, measure
    clase: str                     # nominal, ordinal, quantitative
    titulo: str | None = None
    formato: str | None = None     # default-format de Tableau, p. ej. n#,##0
    alias: dict | None = None      # valor -> texto que se muestra
    formula: str | None = None     # campo calculado
    en_archivo: bool = True


@dataclass
class Fuente:
    clave: str
    titulo: str
    carpeta: str                   # carpeta dentro de Data/ del paquete
    archivo: str
    origen: Path                   # archivo local que se empaqueta
    campos: list[Campo]
    conexion: str = "textscan"     # textscan (CSV) u ogrdirect (archivo espacial)
    colores: dict = field(default_factory=dict)  # instancia discreta -> {valor: color}

    @property
    def id(self) -> str:
        return _id("federated", "fuente/" + self.clave)

    @property
    def id_conexion(self) -> str:
        return _id(self.conexion, "conexion/" + self.clave)

    def campo(self, nombre: str) -> Campo:
        return next(c for c in self.campos if c.nombre == nombre)

    def ref(self, i: Inst | str) -> str:
        return f"[{self.id}].{i.nombre if isinstance(i, Inst) else i}"


def _literal(v) -> str:
    return f'"{v}"' if isinstance(v, str) else str(v)


def campo_xml(c: Campo, en_dependencias: bool = False) -> ET.Element:
    attrs = {"caption": c.titulo, "datatype": c.tipo, "default-format": c.formato, "name": f"[{c.nombre}]",
             "role": c.rol, "type": c.clase}
    e = el("column", attrs)
    if c.formula:
        sub(e, "calculation", {"class": "tableau", "formula": c.formula})
    if c.alias and not en_dependencias:
        a = sub(e, "aliases")
        for k, v in c.alias.items():
            sub(a, "alias", {"key": _literal(k), "value": v})
    return e


def fuente_xml(f: Fuente) -> ET.Element:
    ds = el("datasource", {"caption": f.titulo, "inline": "true", "name": f.id, "version": "18.1"})
    con = sub(ds, "connection", {"class": "federated"})
    nc = sub(sub(con, "named-connections"), "named-connection",
             {"caption": Path(f.archivo).stem, "name": f.id_conexion})
    directorio = f"Data/{f.carpeta}"
    if f.conexion == "textscan":
        sub(nc, "connection", {"class": "textscan", "directory": directorio, "filename": f.archivo, "password": "",
                               "server": ""})
        rel = sub(con, "relation", {"connection": f.id_conexion, "name": f.archivo,
                                    "table": f"[{f.archivo.replace('.', '#')}]", "type": "table"})
        cols = sub(rel, "columns", {"character-set": "UTF-8", "header": "yes", "locale": "en_US", "separator": ","})
    else:
        sub(nc, "connection", {"class": "ogrdirect", "directory": directorio, "filename": f.archivo, "password": "",
                               "server": "", "tablename": ""})
        rel = sub(con, "relation", {"connection": f.id_conexion, "name": f.archivo, "table": f"[{f.archivo}]",
                                    "type": "table"})
        cols = sub(rel, "columns")
    for i, c in enumerate(c for c in f.campos if c.en_archivo):
        sub(cols, "column", {"datatype": c.tipo, "name": c.nombre, "ordinal": i})
    sub(ds, "aliases", {"enabled": "yes"})
    for c in f.campos:
        if c.tipo != "spatial":
            ds.append(campo_xml(c))
    # La paleta propia de un campo se guarda en la fuente sobre una instancia del campo; si esa instancia no está
    # declarada aquí, Tableau ignora la paleta y pinta con sus colores por defecto
    for inst in sorted(f.colores, key=lambda i: i.nombre):
        sub(ds, "column-instance", {"column": f"[{inst.columna}]", "derivation": inst.derivacion,
                                    "name": inst.nombre, "pivot": "key", "type": CLASE[inst.clave]})
    sub(ds, "layout", {"dim-ordering": "alphabetic", "dim-percentage": "0.5", "measure-ordering": "alphabetic",
                       "measure-percentage": "0.4", "show-structure": "true"})
    if f.colores:
        regla = sub(sub(ds, "style"), "style-rule", {"element": "mark"})
        for inst, mapa in f.colores.items():
            enc = sub(regla, "encoding", {"attr": "color", "field": inst.nombre, "type": "palette"})
            for valor, color in mapa.items():
                sub(sub(enc, "map", {"to": color}), "bucket", texto=_literal(valor))
    return ds


@dataclass
class Hoja:
    nombre: str
    fuente: Fuente
    titulo: str
    hallazgo: str
    filas: str
    columnas: str
    marca: str
    instancias: list[Inst]                                   # todas las que usa la hoja (estantes, marcas, filtros)
    codificaciones: list[tuple[str, str]] = field(default_factory=list)   # (color|text|tooltip|lod|geometry, ref)
    filtros: list[tuple[Inst, list]] = field(default_factory=list)        # (instancia, valores que se incluyen)
    orden: tuple[Inst, str, Inst] | None = None                            # (dimensión, ASC|DESC, medida)
    reglas: list[ET.Element] = field(default_factory=list)                 # style-rule de la tabla
    formato_marca: list[tuple[str, str]] = field(default_factory=list)     # format de la marca
    leyenda: Inst | None = None                                            # tarjeta de color en la hoja sola


NIVELES_ETIQUETA = ("1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th")


def regla(elemento: str, *hijos: ET.Element) -> ET.Element:
    return el("style-rule", {"element": elemento}, *hijos)


def fmt(attr: str, valor: str, **extra) -> ET.Element:
    attrs = {"attr": attr}
    attrs.update({k.replace("_", "-"): v for k, v in extra.items()})
    attrs["value"] = valor
    return el("format", attrs)


def eje_independiente(ref: str) -> ET.Element:
    return el("encoding", {"attr": "space", "class": "0", "field": ref, "field-type": "quantitative",
                           "range-type": "independent", "scope": "rows", "type": "space"})


def titulo_eje(ref: str, alcance: str, texto: str = "") -> ET.Element:
    return el("format", {"attr": "title", "class": "0", "field": ref, "scope": alcance, "value": texto})


def formato_texto(ref: str, formato: str) -> ET.Element:
    """Formato de los números de un eje o de las fechas de un encabezado (como Formato > Ejes en Tableau)."""
    return regla("label", fmt("text-format", formato, field=ref))


def horizontal(ref: str) -> ET.Element:
    """Encabezados en horizontal (Tableau los gira si alguna vez no cupieron)."""
    return regla("label", fmt("text-orientation", "0", field=ref))


def ancho_encabezado(ref: str, px: int) -> ET.Element:
    return regla("header", fmt("width", str(px), field=ref))


def sin_nombre_de_campo(alcance: str) -> ET.Element:
    """Oculta el nombre del campo arriba de los encabezados de filas o columnas."""
    return regla("worksheet", fmt("display-field-labels", "false", scope=alcance))


def titulo_leyenda(ref: str, texto: str) -> ET.Element:
    """Título de la leyenda de color en lugar del nombre del campo agregado (SUMA(...), AGR(...))."""
    return regla("legend-title-text", fmt("color", texto, field=ref))


def sin_etiquetas_de_estado() -> ET.Element:
    """Apaga en el mapa base los nombres de estado: el de la ciudad sale como «Distrito Federal» y se asoma entre
    las celdas. El contorno punteado de la ciudad se queda."""
    return regla("map-layer", *(fmt("enabled", "false", id=f"admin-1-label-{n}-tier") for n in NIVELES_ETIQUETA))


def sin_aviso_de_nulos() -> ET.Element:
    """Oculta el indicador «N nulos» (p. ej. los extremos del promedio móvil centrado, que no existen)."""
    return regla("table", fmt("show-null-value-warning", "false"))


def rampa(ref: str, colores: list[str]) -> ET.Element:
    enc = el("encoding", {"attr": "color", "field": ref, "type": "custom-interpolated"})
    pal = sub(enc, "color-palette", {"custom": "true", "name": "", "type": "ordered-sequential"})
    for c in colores:
        sub(pal, "color", texto=c)
    return enc


def hoja_xml(h: Hoja) -> ET.Element:
    f = h.fuente
    ws = el("worksheet", {"name": h.nombre})
    ft = sub(sub(sub(ws, "layout-options"), "title"), "formatted-text")
    sub(ft, "run", {"bold": "true", "fontcolor": TEXTO, "fontsize": "11"}, h.titulo)
    if h.hallazgo:
        sub(ft, "run", {"fontcolor": TEXTO_SECUNDARIO, "fontsize": "9"}, "\n" + h.hallazgo)
    tabla = sub(ws, "table")
    vista = sub(tabla, "view")
    sub(sub(vista, "datasources"), "datasource", {"caption": f.titulo, "name": f.id})
    if "[Latitude (generated)]" in h.filas:
        # Sin el mapa base declarado en la hoja, Tableau dibuja los polígonos como una dispersión con ejes
        sub(sub(vista, "mapsources"), "mapsource", {"name": "Tableau"})
    dep = sub(vista, "datasource-dependencies", {"datasource": f.id})
    usadas = {i.columna for i in h.instancias}
    for c in sorted((c for c in f.campos if c.nombre in usadas), key=lambda c: c.nombre):
        if c.tipo == "spatial":
            sub(dep, "column", {"datatype": "spatial", "name": f"[{c.nombre}]", "role": "measure", "type": "nominal"})
        else:
            dep.append(campo_xml(c, en_dependencias=True))
    for i in sorted(set(h.instancias), key=lambda i: i.nombre):
        sub(dep, "column-instance", {"column": f"[{i.columna}]", "derivation": i.derivacion, "name": i.nombre,
                                     "pivot": "key", "type": CLASE[i.clave]})
    if h.orden:
        dim, sentido, medida = h.orden
        sub(vista, "computed-sort", {"column": f.ref(dim), "direction": sentido, "using": f.ref(medida)})
    for inst, valores in h.filtros:
        fil = sub(vista, "filter", {"class": "categorical", "column": f.ref(inst)})
        marcas = {u("ui-domain"): "database", u("ui-enumeration"): "inclusive", u("ui-marker"): "enumerate"}
        if len(valores) == 1:
            sub(fil, "groupfilter", {"function": "member", "level": inst.nombre, "member": _literal(valores[0]),
                                     **marcas})
        else:
            uni = sub(fil, "groupfilter", {"function": "union", **marcas})
            for v in valores:
                sub(uni, "groupfilter", {"function": "member", "level": inst.nombre, "member": _literal(v)})
    if h.filtros:
        rebanadas = sub(vista, "slices")
        for inst, _ in h.filtros:
            sub(rebanadas, "column", texto=f.ref(inst))
    sub(vista, "aggregation", {"value": "true"})
    estilo = sub(tabla, "style")
    por_elemento: dict[str, ET.Element] = {}
    for r in h.reglas:
        if r.get("element") in por_elemento:
            por_elemento[r.get("element")].extend(list(r))
        else:
            por_elemento[r.get("element")] = r
    for r in por_elemento.values():
        r[:] = sorted(r, key=lambda e: e.tag != "encoding")
        estilo.append(r)
    pane = sub(sub(tabla, "panes"), "pane", {"selection-relaxation-option": "selection-relaxation-allow"})
    sub(sub(pane, "view"), "breakdown", {"value": "auto"})
    sub(pane, "mark", {"class": h.marca})
    if h.codificaciones:
        cod = sub(pane, "encodings")
        for tipo, ref in h.codificaciones:
            sub(cod, tipo, {"column": ref})
    if h.formato_marca:
        rm = sub(sub(pane, "style"), "style-rule", {"element": "mark"})
        for attr, valor in h.formato_marca:
            sub(rm, "format", {"attr": attr, "value": valor})
    sub(tabla, "rows", texto=h.filas)
    sub(tabla, "cols", texto=h.columnas)
    sub(ws, "simple-id", {"uuid": _uuid("hoja/" + h.nombre)})
    return ws


@dataclass
class Zona:
    tipo: str                      # hoja, texto, leyenda
    x: int
    y: int
    w: int
    h: int
    hoja: str | None = None
    corridas: list[tuple[str, dict]] = field(default_factory=list)   # texto: (texto, atributos de run)
    param: str | None = None       # leyenda: referencia completa del campo
    vertical: bool = False         # leyenda: un renglón por elemento (si no, en horizontal)
    fondo: str | None = None       # color de fondo de la zona (la leyenda que va encima del mapa)


@dataclass
class Tablero:
    nombre: str
    zonas: list[Zona]


def _u(valor: int, total: int) -> int:
    return round(valor * 100000 / total)


def tablero_xml(t: Tablero) -> ET.Element:
    d = el("dashboard", {"name": t.nombre})
    sub(sub(d, "style"), "style-rule", {"element": "table"}).append(fmt("background-color", "#ffffff"))
    sub(d, "size", {"maxheight": ALTO, "maxwidth": ANCHO, "minheight": ALTO, "minwidth": ANCHO,
                    "sizing-mode": "fixed"})
    zonas = sub(d, "zones")
    # Raíz en mosaico vacía (como la deja Tableau) y encima las zonas flotantes con posición fija
    raiz = sub(zonas, "zone", {"h": 100000, "id": 1, "type-v2": "layout-basic", "w": 100000, "x": 0, "y": 0})
    flujo = sub(raiz, "zone", {"h": 100000, "id": 2, "param": "horz", "type-v2": "layout-flow", "w": 100000,
                               "x": 0, "y": 0})
    sub(flujo, "zone", {"h": 100000, "id": 3, "type-v2": "layout-basic", "w": 100000, "x": 0, "y": 0})
    for n, z in enumerate(t.zonas, start=4):
        pos = {"h": _u(z.h, ALTO), "id": n, "w": _u(z.w, ANCHO), "x": _u(z.x, ANCHO), "y": _u(z.y, ALTO)}
        if z.tipo == "hoja":
            e = sub(zonas, "zone", {**pos, "name": z.hoja})
        elif z.tipo == "leyenda":
            e = sub(zonas, "zone", {**pos, "leg-item-layout": None if z.vertical else "horz", "name": z.hoja,
                                    "pane-specification-id": 0, "param": z.param, "type-v2": "color"})
        else:
            e = sub(zonas, "zone", {"forceUpdate": "true", **pos, "type-v2": "text"})
            ft = sub(e, "formatted-text")
            for texto, attrs in z.corridas:
                sub(ft, "run", attrs, texto)
        zs = sub(e, "zone-style")
        for a, v in [("border-color", "#000000"), ("border-style", "none"), ("border-width", "0"),
                     ("margin", "4"), ("background-color", z.fondo)]:
            if v is not None:
                sub(zs, "format", {"attr": a, "value": v})
    sub(d, "simple-id", {"uuid": _uuid("tablero/" + t.nombre)})
    return d


def ventanas_xml(tableros: list[Tablero], hojas: list[Hoja]) -> ET.Element:
    v = el("windows", {"source-height": "30"})
    for n, t in enumerate(tableros):
        w = sub(v, "window", {"class": "dashboard", "maximized": "true" if n == 0 else None, "name": t.nombre})
        vps = sub(w, "viewpoints")
        for z in t.zonas:
            if z.tipo == "hoja":
                sub(sub(vps, "viewpoint", {"name": z.hoja}), "zoom", {"type": "entire-view"})
        sub(w, "active", {"id": "-1"})
        sub(w, "simple-id", {"uuid": _uuid("ventana/" + t.nombre)})
    for h in hojas:
        w = sub(v, "window", {"class": "worksheet", "name": h.nombre})
        cartas = sub(w, "cards")
        izq = sub(sub(cartas, "edge", {"name": "left"}), "strip", {"size": "160"})
        for c in ["pages", "filters", "marks"]:
            sub(izq, "card", {"type": c})
        arriba = sub(cartas, "edge", {"name": "top"})
        for c, tam in [("columns", "2147483647"), ("rows", "2147483647"), ("title", "31")]:
            sub(sub(arriba, "strip", {"size": tam}), "card", {"type": c})
        if h.leyenda is not None:
            der = sub(sub(cartas, "edge", {"name": "right"}), "strip", {"size": "160"})
            sub(der, "card", {"pane-specification-id": "0", "param": h.fuente.ref(h.leyenda), "type": "color"})
        sub(sub(w, "viewpoint"), "zoom", {"type": "entire-view"})
        sub(w, "simple-id", {"uuid": _uuid("ventana/" + h.nombre)})
    return v


# ---------------------------------------------------------------------------------------------------------------
# 4. Fuentes, hojas y tableros del libro
# ---------------------------------------------------------------------------------------------------------------

def _colores_familia(familias) -> dict:
    return {f: COLOR_FAMILIA[f] for f in familias}


def construir(d: dict, k: dict) -> tuple[list[Fuente], list[Hoja], list[Tablero]]:
    cub = d["cubos"]
    NUM, DEC1, DEC2 = "n#,##0", "n#,##0.0", "n#,##0.00"
    ENTERO = "n#,##0;-#,##0"   # números del eje sin decimales
    MES_CORTO = "iLLL"         # mes abreviado en los encabezados (ene, feb, ...)
    ALIAS_FAMILIA = {"socavon": "socavón", "otra_drenaje": "otras de drenaje"}
    fam_c3 = sorted(cub["c3"].familia.dropna().unique())
    top_alc = list(k["top_alcaldias"].index)

    serie = Fuente("serie", "Serie diaria por familia (hechos_evento)", "tableau", ARCH_SERIE.name, ARCH_SERIE, [
        Campo("fecha", "date", "dimension", "ordinal", "Fecha"),
        Campo("familia", "string", "dimension", "nominal", "Familia", alias=ALIAS_FAMILIA),
        Campo("eventos", "integer", "measure", "quantitative", "Eventos del día", NUM),
        Campo("promedio_7d", "real", "measure", "quantitative", "Eventos por día (promedio móvil de 7 días)", DEC1),
        Campo("temporada", "string", "dimension", "nominal", "Temporada"),
    ], colores={Inst("familia"): _colores_familia(FAMILIAS),
                Inst("temporada"): {"lluvias": COLOR_FAMILIA["encharcamiento"], "secas": MORADO_CLARO}})

    celdas = Fuente("celdas", "Malla H3 y cubo C5 (cronicidad por celda)", "tableau", ARCH_CELDAS_GEO.name,
                    ARCH_CELDAS_GEO, [
        Campo("celda_h3", "string", "dimension", "nominal", "Celda H3"),
        Campo("alcaldia", "string", "dimension", "nominal", "Alcaldía"),
        Campo("fallas", "integer", "measure", "quantitative", "Fallas secundarias en 2023", NUM),
        Campo("fallas_por_km_via", "real", "measure", "quantitative", "Fallas por km de vía", DEC1),
        Campo("clase_fallas", "integer", "dimension", "ordinal", "Fallas por celda",
              alias=d["etiquetas"]),
        Campo("rango", "integer", "dimension", "ordinal", "Lugar por número de fallas"),
        Campo("top20", "string", "dimension", "nominal", "Entre las 20 con más fallas"),
        Campo("etiqueta_top", "string", "dimension", "nominal", "Lugar y alcaldía"),
        Campo("meses_con_falla", "integer", "measure", "quantitative", "Meses con falla (C5)", NUM),
        Campo("coef_variacion", "real", "measure", "quantitative", "Coeficiente de variación mensual (C5)", DEC2),
        Campo("tipo", "string", "dimension", "nominal", "Cronicidad (C5)",
              alias={"cronica": "crónica", "esporadica": "esporádica"}),
        Campo("km_via", "real", "measure", "quantitative", "Km de vía", DEC1),
        Campo("pob", "integer", "measure", "quantitative", "Población", NUM),
        Campo("estrato_ids", "string", "dimension", "nominal", "Estrato del IDS"),
        Campo("nivel_atlas", "integer", "dimension", "ordinal", "Nivel de peligro del Atlas"),
        Campo("area_km2", "real", "measure", "quantitative", "Área (km²)", DEC2),
        Campo("Geometry", "spatial", "measure", "nominal"),
    ], conexion="ogrdirect", colores={
        Inst("clase_fallas", "None", "ok"): {i: c for i, c in zip(
            sorted(d["etiquetas"]), [GRIS_CLARO, PASOS_AZUL[0], PASOS_AZUL[2], PASOS_AZUL[4], PASOS_AZUL[5],
                                     PASOS_AZUL[6], PASOS_AZUL[6]])},
        Inst("alcaldia"): {a: SERIES[i % len(SERIES)] for i, a in enumerate(top_alc)}})

    c1 = Fuente("c1", "Cubo C1 · fallas por alcaldía y mes", "olap", CUBOS["c1"], cfg.DIR_OLAP / CUBOS["c1"], [
        Campo("alcaldia", "string", "dimension", "nominal", "Alcaldía"),
        Campo("temporada", "string", "dimension", "nominal", "Temporada"),
        Campo("mes", "real", "dimension", "ordinal", "Mes"),
        Campo("familia", "string", "dimension", "nominal", "Familia"),
        Campo("eventos", "integer", "measure", "quantitative", "Eventos", NUM),
        Campo("eventos_por_km", "real", "measure", "quantitative", "Eventos por km de vía", DEC1),
        Campo("nivel_agregacion", "integer", "dimension", "ordinal", "Nivel de agregación (cuboide)"),
    ])

    c3 = Fuente("c3", "Cubo C3 · desfase tras un encharcamiento", "olap", CUBOS["c3"], cfg.DIR_OLAP / CUBOS["c3"], [
        Campo("dias_tipo", "string", "dimension", "nominal", "Encharcamientos en el día",
              alias={"0 sin encharcamientos": "0", "1 de 1 a 5": "1 a 5", "2 de 6 a 20": "6 a 20",
                     "3 mas de 20": "más de 20"}),
        Campo("familia", "string", "dimension", "nominal", "Familia", alias=ALIAS_FAMILIA),
        Campo("dias", "integer", "measure", "quantitative", "Días en la categoría", NUM),
        Campo("fallas_promedio_3d_siguientes", "real", "measure", "quantitative",
              "Fallas promedio en los 3 días siguientes", DEC1),
        Campo("Calculation_razon_c3", "real", "measure", "quantitative",
              "Fallas en t+1 a t+3 (1 = días sin encharcamientos)", DEC2, en_archivo=False,
              formula=("SUM([fallas_promedio_3d_siguientes]) / MIN({FIXED [familia] : "
                       "SUM(IF [dias_tipo] = \"0 sin encharcamientos\" THEN [fallas_promedio_3d_siguientes] END)})")),
    ], colores={Inst("familia"): _colores_familia(fam_c3)})

    c4 = Fuente("c4", "Cubo C4 · calidad de ubicación por canal", "tableau", ARCH_C4.name, ARCH_C4, [
        Campo("fuente", "string", "dimension", "nominal", "Fuente"),
        Campo("tipo_canal", "string", "dimension", "nominal", "Tipo de canal", alias={"telefonico": "telefónico"}),
        Campo("eventos", "integer", "measure", "quantitative", "Solicitudes del canal", NUM),
        Campo("ubicacion", "integer", "dimension", "ordinal", "Ubicación",
              alias={1: "con coordenada", 2: "código postal", 3: "sin celda"}),
        Campo("pct", "real", "measure", "quantitative", "Parte de las solicitudes", "p0.0%"),
    ], colores={Inst("ubicacion", "None", "ok"): {1: SERIES[0], 2: SERIES[1], 3: GRIS}})

    c6 = Fuente("c6", "Cubo C6 · hora y día de la semana", "olap", CUBOS["c6"], cfg.DIR_OLAP / CUBOS["c6"], [
        Campo("fuente", "string", "dimension", "nominal", "Fuente"),
        Campo("familia", "string", "dimension", "nominal", "Familia"),
        Campo("dia_semana", "integer", "dimension", "ordinal", "Día de la semana", alias=DIAS),
        Campo("nombre_dia", "string", "dimension", "nominal", "Nombre del día"),
        Campo("hora", "integer", "dimension", "ordinal", "Hora del reporte"),
        Campo("franja", "string", "dimension", "nominal", "Franja"),
        Campo("eventos", "integer", "measure", "quantitative", "Eventos", NUM),
    ])

    c7 = Fuente("c7", "Cubo C7 · peligro del Atlas y familia", "olap", CUBOS["c7"], cfg.DIR_OLAP / CUBOS["c7"], [
        Campo("nivel_peligro_inundacion", "integer", "dimension", "ordinal", "Nivel de peligro del Atlas"),
        Campo("familia", "string", "dimension", "nominal", "Familia", alias=ALIAS_FAMILIA),
        Campo("celdas", "integer", "measure", "quantitative", "Celdas", NUM),
        Campo("km2", "real", "measure", "quantitative", "Km²", DEC1),
        Campo("eventos", "integer", "measure", "quantitative", "Eventos", NUM),
        Campo("eventos_por_km2", "real", "measure", "quantitative", "Eventos por km²", DEC1),
        Campo("eventos_por_km_via", "real", "measure", "quantitative", "Eventos por km de vía", DEC2),
    ], colores={Inst("familia"): _colores_familia(FAMILIAS)})

    c8 = Fuente("c8", "Cubo C8 · atención de solicitudes *0311", "olap", CUBOS["c8"], cfg.DIR_OLAP / CUBOS["c8"], [
        Campo("alcaldia", "string", "dimension", "nominal", "Alcaldía"),
        Campo("familia", "string", "dimension", "nominal", "Familia"),
        Campo("solicitudes", "integer", "measure", "quantitative", "Solicitudes", NUM),
        Campo("pct_concluidas", "real", "measure", "quantitative", "% concluidas (0 a 100)", DEC1),
        Campo("mediana_dias", "real", "measure", "quantitative", "Mediana de días para concluir", NUM),
        Campo("p90_dias", "real", "measure", "quantitative", "Percentil 90 de días", NUM),
        Campo("Calculation_concluidas", "real", "measure", "quantitative", "Solicitudes concluidas", "p0.0%",
              en_archivo=False, formula="[pct_concluidas] / 100"),
    ])
    fuentes = [serie, celdas, c1, c3, c4, c6, c7, c8]

    # --- Hojas -------------------------------------------------------------------------------------------------
    pd_ = k["por_dia"]
    hojas = []

    i_fam, i_prom, i_dia = Inst("familia"), Inst("promedio_7d", "Avg", "qk"), Inst("fecha", "Day-Trunc", "qk")
    i_ev = Inst("eventos", "Sum", "qk")
    hojas.append(Hoja(
        "1 Serie diaria por familia", serie, "Eventos por día y familia, 2023 (promedio móvil de 7 días)",
        f"En lluvias (junio a septiembre) los encharcamientos pasan de {pd_.loc['encharcamiento', 'secas']:.1f} a "
        f"{pd_.loc['encharcamiento', 'lluvias']:.1f} por día, los socavones de {pd_.loc['socavon', 'secas']:.1f} a "
        f"{pd_.loc['socavon', 'lluvias']:.1f} y el desazolve de {pd_.loc['desazolve', 'secas']:.1f} a "
        f"{pd_.loc['desazolve', 'lluvias']:.1f}; las coladeras casi no cambian",
        f"({serie.ref(i_fam)} / {serie.ref(i_prom)})", serie.ref(i_dia), "Line",
        [i_fam, i_prom, i_dia, i_ev],
        [("color", serie.ref(i_fam)), ("tooltip", serie.ref(i_ev))],
        reglas=[regla("axis", eje_independiente(serie.ref(i_prom)), titulo_eje(serie.ref(i_prom), "rows"),
                      titulo_eje(serie.ref(i_dia), "cols")),
                formato_texto(serie.ref(i_prom), ENTERO), ancho_encabezado(serie.ref(i_fam), 110),
                sin_aviso_de_nulos()],
        leyenda=i_fam))

    i_dsem, i_hora, i_fam6 = Inst("dia_semana", "None", "ok"), Inst("hora", "None", "ok"), Inst("familia")
    hojas.append(Hoja(
        "2 Heatmap hora y día", c6, "Fallas secundarias por hora y día de la semana (cubo C6)",
        f"Solo el {k['fin_semana']:.1%} se reporta en sábado o domingo (28.6% si fuera parejo): es el horario de "
        "reporte, no el de la falla",
        c6.ref(i_dsem), c6.ref(i_hora), "Square",
        [i_dsem, i_hora, i_fam6, i_ev],
        [("color", c6.ref(i_ev))],
        filtros=[(i_fam6, list(cfg.FAMILIAS_OBJETIVO))],
        reglas=[regla("mark", rampa(c6.ref(i_ev), PASOS_AZUL)),
                regla("axis", titulo_eje(c6.ref(i_hora), "cols", "Hora del reporte")),
                sin_nombre_de_campo("rows"), ancho_encabezado(c6.ref(i_dsem), 72),
                titulo_leyenda(c6.ref(i_ev), "Fallas secundarias")],
        leyenda=i_ev))

    i_clase, i_geo, i_celda = Inst("clase_fallas", "None", "ok"), Inst("Geometry", "Collect", "nk"), Inst("celda_h3")
    i_alc, i_fallas, i_fkm = Inst("alcaldia"), Inst("fallas", "Sum", "qk"), Inst("fallas_por_km_via", "Sum", "qk")
    # En la descripción emergente Tableau pone las dimensiones como ATTR(); con [none:...] la hoja queda inválida
    i_alc_t, i_celda_t = Inst("alcaldia", "Attribute"), Inst("celda_h3", "Attribute")
    i_tipo, i_atlas = Inst("tipo", "Attribute"), Inst("nivel_atlas", "Attribute", "ok")
    hojas.append(Hoja(
        "3 Mapa de fallas por celda", celdas, "Fallas secundarias por celda H3, 2023 (cubo C5)",
        f"{k['cronicas']:,} celdas crónicas (con falla en 10 o más meses) reúnen el {k['pct_cronicas']:.1%} de las "
        f"fallas, y el 10% de las celdas con más fallas, el {k['concentracion']:.1%}",
        celdas.ref("[Latitude (generated)]"), celdas.ref("[Longitude (generated)]"), "Automatic",
        [i_clase, i_geo, i_celda, i_alc_t, i_fallas, i_fkm, i_tipo, i_atlas],
        [("color", celdas.ref(i_clase)), ("lod", celdas.ref(i_geo)), ("lod", celdas.ref(i_celda)),
         ("tooltip", celdas.ref(i_alc_t)), ("tooltip", celdas.ref(i_fallas)), ("tooltip", celdas.ref(i_fkm)),
         ("tooltip", celdas.ref(i_tipo)), ("tooltip", celdas.ref(i_atlas)), ("geometry", celdas.ref(i_geo))],
        reglas=[sin_etiquetas_de_estado()], leyenda=i_clase))

    i_mes, i_temp = Inst("fecha", "Month", "ok"), Inst("temporada")
    hojas.append(Hoja(
        "4 Encharcamientos por mes", serie, "Encharcamientos reportados a SACMEX por mes, 2023",
        f"Junio a septiembre concentran el {k['pct_ench_lluvias']:.1%} de los {k['ench_total']:,} encharcamientos "
        "del año",
        serie.ref(i_ev), serie.ref(i_mes), "Bar",
        [i_ev, i_mes, i_temp, i_fam],
        [("color", serie.ref(i_temp)), ("text", serie.ref(i_ev))],
        filtros=[(i_fam, ["encharcamiento"])],
        reglas=[regla("axis", titulo_eje(serie.ref(i_ev), "rows", "Reportes")),
                formato_texto(serie.ref(i_mes), MES_CORTO), horizontal(serie.ref(i_mes)),
                sin_nombre_de_campo("cols")],
        formato_marca=[("mark-labels-show", "true"), ("mark-labels-cull", "true")],
        leyenda=i_temp))

    i_etq, i_top = Inst("etiqueta_top"), Inst("top20")
    principal = top_alc[0]
    hojas.append(Hoja(
        "5 Top 20 celdas", celdas, "Las 20 celdas H3 con más fallas secundarias, 2023",
        f"{k['top_alcaldias'].iloc[0]} de las 20 están en {principal}; en las 20, el {d['nivel2_top']:.1%} de las "
        "fallas viene del nivel 2 de ubicación (código postal)",
        celdas.ref(i_etq), celdas.ref(i_fallas), "Bar",
        [i_etq, i_celda_t, i_fallas, i_alc, i_top, i_fkm, i_tipo],
        [("color", celdas.ref(i_alc)), ("text", celdas.ref(i_fallas)), ("tooltip", celdas.ref(i_celda_t)),
         ("tooltip", celdas.ref(i_fkm)), ("tooltip", celdas.ref(i_tipo))],
        filtros=[(i_top, ["sí"])],
        reglas=[regla("axis", titulo_eje(celdas.ref(i_fallas), "cols", "Fallas"))],
        formato_marca=[("mark-labels-show", "true"), ("mark-labels-cull", "true")],
        leyenda=i_alc))

    i_niv, i_km2 = Inst("nivel_peligro_inundacion", "None", "ok"), Inst("eventos_por_km2", "Sum", "qk")
    c7t = k["c7"]
    hojas.append(Hoja(
        "6 Fallas y peligro del Atlas", c7, "Eventos por km² según el peligro de inundación del Atlas (cubo C7)",
        f"Del nivel 1 (muy bajo) al 5 (muy alto) el desazolve pasa de {c7t.loc[1, 'desazolve']:.1f} a "
        f"{c7t.loc[5, 'desazolve']:.1f} "
        f"eventos por km² y las coladeras de {c7t.loc[1, 'coladera']:.1f} a {c7t.loc[5, 'coladera']:.1f}; las fugas "
        "no siguen el patrón",
        f"({c7.ref(i_fam)} / {c7.ref(i_km2)})", c7.ref(i_niv), "Bar",
        [i_fam, i_km2, i_niv],
        [("color", c7.ref(i_fam)), ("text", c7.ref(i_km2))],
        reglas=[regla("axis", eje_independiente(c7.ref(i_km2)), titulo_eje(c7.ref(i_km2), "rows")),
                ancho_encabezado(c7.ref(i_fam), 110)],
        formato_marca=[("mark-labels-show", "true"), ("mark-labels-cull", "true")]))

    rk = k["c1_rank"]
    lugar_izt = int(rk.index[rk.alcaldia == "Iztapalapa"][0]) + 1
    i_kmv, i_nivel = Inst("eventos_por_km", "Sum", "qk"), Inst("nivel_agregacion", "None", "ok")
    hojas.append(Hoja(
        "C1 Alcaldías por km de vía", c1, "C1 · Eventos por km de vía por alcaldía, 2023",
        f"{rk.alcaldia[0]} ({rk.eventos_por_km[0]:.1f}), {rk.alcaldia[1]} ({rk.eventos_por_km[1]:.1f}) y "
        f"{rk.alcaldia[2]} ({rk.eventos_por_km[2]:.1f}) encabezan; Iztapalapa queda en el lugar {lugar_izt}",
        c1.ref(i_alc), c1.ref(i_kmv), "Bar",
        [i_alc, i_kmv, i_nivel],
        [("text", c1.ref(i_kmv))],
        filtros=[(i_nivel, [7]), (i_alc, sorted(rk.alcaldia))],
        orden=(i_alc, "DESC", i_kmv),
        reglas=[regla("axis", titulo_eje(c1.ref(i_kmv), "cols", "Encharcamientos y fallas secundarias por km"))],
        formato_marca=[("mark-labels-show", "true"), ("mark-color", SERIES[0])]))

    rz = k["c3_razon"]
    i_dt, i_rz = Inst("dias_tipo"), Inst("Calculation_razon_c3", "User", "qk")
    hojas.append(Hoja(
        "C3 Fallas tras un encharcamiento", c3,
        "C3 · Fallas en los 3 días siguientes según los encharcamientos del día",
        f"Tras días con más de 20 encharcamientos hay {rz['TOTAL']:.2f} veces más fallas; desazolve "
        f"{rz['desazolve']:.2f} y otras de drenaje {rz['otra_drenaje']:.2f} (1 = días sin encharcamientos)",
        c3.ref(i_fam), c3.ref(i_dt), "Square",
        [i_rz, i_fam, i_dt],
        [("color", c3.ref(i_rz)), ("text", c3.ref(i_rz))],
        # Sin el filtro de dias_tipo saldrían los subtotales por familia del cubo como una columna «Nulo»
        filtros=[(i_fam, fam_c3), (i_dt, sorted(cub["c3"].dias_tipo.dropna().unique()))],
        # Rampa sin los dos azules más oscuros: la etiqueta negra se sigue leyendo en la celda más alta
        reglas=[regla("mark", rampa(c3.ref(i_rz), PASOS_AZUL[:4])), ancho_encabezado(c3.ref(i_fam), 110),
                titulo_leyenda(c3.ref(i_rz), "Veces más fallas")],
        formato_marca=[("mark-labels-show", "true")],
        leyenda=i_rz))

    q4 = k["c4"]
    i_canal, i_ubi, i_pct, i_ev4 = (Inst("tipo_canal"), Inst("ubicacion", "None", "ok"), Inst("pct", "Sum", "qk"),
                                    Inst("eventos", "Sum", "qk"))
    i_fte = Inst("fuente")
    hojas.append(Hoja(
        "C4 Calidad por canal", c4, "C4 · Calidad de ubicación del *0311 según el tipo de canal",
        f"Solo el canal digital trae coordenada ({q4.loc['digital', 1]:.1%}); el telefónico y el institucional "
        f"nunca y la interoperabilidad casi nunca ({q4.loc['interoperabilidad', 1]:.1%})",
        c4.ref(i_canal), c4.ref(i_pct), "Bar",
        [i_canal, i_pct, i_ubi, i_fte, i_ev4],
        [("color", c4.ref(i_ubi)), ("text", c4.ref(i_pct)), ("tooltip", c4.ref(i_ev4))],
        filtros=[(i_fte, ["0311"])],
        orden=(i_canal, "DESC", i_ev4),
        reglas=[regla("axis", titulo_eje(c4.ref(i_pct), "cols", "Parte de las solicitudes *0311 del canal"))],
        formato_marca=[("mark-labels-show", "true"), ("mark-labels-cull", "true")],
        leyenda=i_ubi))

    t8, r8, l8, m8 = k["c8_total"], k["c8_rapida"], k["c8_lenta"], k["c8_menos_concluidas"]
    i_med, i_sol = Inst("mediana_dias", "Sum", "qk"), Inst("solicitudes", "Sum", "qk")
    i_pc, i_p90 = Inst("Calculation_concluidas", "Sum", "qk"), Inst("p90_dias", "Sum", "qk")
    alcaldias_c8 = sorted(cub["c8"].loc[(cub["c8"].familia == "TOTAL") & (cub["c8"].alcaldia != "TOTAL"), "alcaldia"])
    hojas.append(Hoja(
        "C8 Días para concluir", c8, "C8 · Mediana de días para concluir una solicitud *0311 (4 temas)",
        f"Mediana general de {t8.mediana_dias:.0f} días y {t8.pct_concluidas:.1f}% concluidas; {r8.alcaldia} "
        f"{r8.mediana_dias:.0f} días, {l8.alcaldia} {l8.mediana_dias:.0f}; {m8.alcaldia} solo "
        f"{m8.pct_concluidas:.1f}% concluidas",
        c8.ref(i_alc), c8.ref(i_med), "Bar",
        [i_alc, i_med, i_fam, i_sol, i_pc, i_p90],
        [("text", c8.ref(i_med)), ("tooltip", c8.ref(i_sol)), ("tooltip", c8.ref(i_pc)), ("tooltip", c8.ref(i_p90))],
        filtros=[(i_fam, ["TOTAL"]), (i_alc, alcaldias_c8)],
        orden=(i_alc, "DESC", i_med),
        reglas=[regla("axis", titulo_eje(c8.ref(i_med), "cols", "Mediana de días"))],
        formato_marca=[("mark-labels-show", "true"), ("mark-color", SERIES[0])]))

    # --- Tableros ----------------------------------------------------------------------------------------------
    def encabezado(titulo: str, subtitulo: str) -> Zona:
        return Zona("texto", 16, 8, ANCHO - 32, 54, corridas=[
            (titulo, {"bold": "true", "fontcolor": TEXTO, "fontsize": "15"}),
            ("\n" + subtitulo, {"fontcolor": TEXTO_SECUNDARIO, "fontsize": "10"})])

    pie = Zona("texto", 16, ALTO - 28, ANCHO - 32, 24, corridas=[(
        "Fuentes: Reportes de agua (SACMEX) y Solicitudes *0311 (ADIP / Locatel) de 2023, Portal de Datos Abiertos "
        "de la CDMX. Libro generado con src/tableau_libro.py desde los cubos de data/processed/olap/ y hechos_evento.",
        {"fontcolor": TEXTO_SECUNDARIO, "fontsize": "8"})])
    tableros = [
        Tablero("Tablero 1 Tendencias", [
            encabezado("Fallas de infraestructura urbana en la CDMX, 2023 · Tendencias en el tiempo",
                       f"{d['eventos_total']:,} reportes de SACMEX y del *0311 integrados en hechos_evento; la "
                       "temporada de lluvias va de junio a septiembre"),
            Zona("hoja", 16, 66, 600, 702, "1 Serie diaria por familia"),
            Zona("hoja", 624, 66, 560, 330, "4 Encharcamientos por mes"),
            Zona("hoja", 624, 404, 560, 364, "2 Heatmap hora y día"),
            pie]),
        Tablero("Tablero 2 Mapa", [
            encabezado("¿Dónde se concentran las fallas? · Malla H3 de resolución 8",
                       f"{k['celdas']:,} celdas de 0.85 km²; fallas secundarias = bache, coladera, desazolve, fuga y "
                       "socavón ubicados por coordenada o código postal (el mismo filtro del cubo C5 y de la "
                       "tabla de modelado)"),
            # La CDMX es más alta que ancha: el mapa va en una columna angosta y las dos gráficas a todo lo alto.
            # La leyenda (seis clases) va encima del mapa, en el hueco al noreste de la ciudad (Estado de México)
            Zona("hoja", 16, 66, 440, 702, "3 Mapa de fallas por celda"),
            Zona("leyenda", 344, 144, 106, 150, "3 Mapa de fallas por celda", param=celdas.ref(i_clase),
                 vertical=True, fondo="#ffffff"),
            Zona("hoja", 464, 66, 360, 702, "5 Top 20 celdas"),
            Zona("hoja", 832, 66, 352, 702, "6 Fallas y peligro del Atlas"),
            pie]),
        Tablero("Tablero 3 Cubos OLAP", [
            encabezado("Cubos OLAP: cuatro preguntas de negocio",
                       "Vistas materializadas dw.mv_c1, dw.mv_c3, dw.mv_c4 y dw.mv_c8 (sql/09_cubos_olap.sql) "
                       "exportadas a CSV por src/lattice_olap.py; hallazgos en docs/analisis_cubos.md"),
            # C1 y C8 tienen 16 y 17 barras: van arriba con más alto
            Zona("hoja", 16, 66, 580, 410, "C1 Alcaldías por km de vía"),
            Zona("hoja", 604, 66, 580, 410, "C8 Días para concluir"),
            Zona("hoja", 16, 484, 580, 250, "C4 Calidad por canal"),
            Zona("leyenda", 16, 736, 580, 32, "C4 Calidad por canal", param=c4.ref(i_ubi)),
            Zona("hoja", 604, 484, 580, 284, "C3 Fallas tras un encharcamiento"),
            pie]),
    ]
    return fuentes, hojas, tableros


def libro_xml(fuentes: list[Fuente], hojas: list[Hoja], tableros: list[Tablero]) -> str:
    raiz = el("workbook", {"locale": "es_MX", "original-version": "18.1", "source-build": VERSION_TABLEAU,
                           "source-platform": "mac", "version": "18.1"})
    manifiesto = sub(raiz, "document-format-change-manifest")
    for f in FUNCIONES_FORMATO:
        sub(manifiesto, f)
    dss = sub(raiz, "datasources")
    for f in fuentes:
        dss.append(fuente_xml(f))
    sub(sub(raiz, "mapsources"), "mapsource", {"name": "Tableau"})
    ws = sub(raiz, "worksheets")
    for h in hojas:
        ws.append(hoja_xml(h))
    tb = sub(raiz, "dashboards")
    for t in tableros:
        tb.append(tablero_xml(t))
    raiz.append(ventanas_xml(tableros, hojas))
    ET.indent(raiz, space="  ")
    cuerpo = ET.tostring(raiz, encoding="unicode")
    return "<?xml version='1.0' encoding='utf-8' ?>\n\n" + cuerpo + "\n"


def empaquetar(twb: str, fuentes: list[Fuente]) -> None:
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    temporal = SALIDA.with_suffix(".tmp")

    def poner(z: zipfile.ZipFile, nombre: str, datos: bytes) -> None:
        info = zipfile.ZipInfo(nombre, date_time=FECHA_ZIP)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        z.writestr(info, datos)

    with zipfile.ZipFile(temporal, "w") as z:
        poner(z, NOMBRE_TWB, twb.encode("utf-8"))
        for f in fuentes:
            poner(z, f"Data/{f.carpeta}/{f.archivo}", f.origen.read_bytes())
    temporal.replace(SALIDA)


# ---------------------------------------------------------------------------------------------------------------
# 5. Comprobación
# ---------------------------------------------------------------------------------------------------------------

# Cifras de la corrida oficial: salidas guardadas de notebooks/01_eda.ipynb y docs/analisis_cubos.md
OFICIAL = {
    "por_dia": {"bache": (62.2, 90.3), "coladera": (42.1, 43.1), "desazolve": (59.5, 93.5),
                "encharcamiento": (1.0, 11.0), "fuga": (177.0, 220.7), "socavon": (1.1, 3.0)},
    "fin_semana": 0.132, "concentracion": 0.488, "pct_ench_lluvias": 0.845, "nivel2_top": 0.589,
    "cronicas": 765, "pct_cronicas": 0.975,
    "top_alcaldias": {"Coyoacán": 10, "Gustavo A. Madero": 5, "Iztacalco": 2, "Cuauhtémoc": 2, "Xochimilco": 1},
    "atlas": {"bache": [16.0, 23.6, 27.1, 20.1, 39.4], "coladera": [6.5, 8.4, 14.3, 12.8, 27.3],
              "desazolve": [8.9, 16.4, 24.0, 24.0, 48.6], "encharcamiento": [1.0, 1.8, 1.1, 2.2, 2.2],
              "fuga": [50.3, 91.9, 84.5, 79.9, 88.1], "socavon": [0.3, 0.7, 0.5, 0.6, 1.2]},
    "c1": [("Coyoacán", 21.4), ("Cuauhtémoc", 15.3), ("Gustavo A. Madero", 13.7)], "c1_lugar_iztapalapa": 15,
    "c3": {"TOTAL": 1.48, "desazolve": 1.95, "otra_drenaje": 2.29},
    "c4": {"digital": 57.6, "telefonico": 0.0, "institucional": 0.0, "interoperabilidad": 3.3},
    "c8": {"mediana": 16, "pct_concluidas": 63.6, "La Magdalena Contreras": 4, "Tláhuac": 46, "Iztacalco": 37.1},
    "eventos_total": 223353, "celdas": 1809, "fallas_celda_total": 134188, "eventos_heatmap": 138034,
}


REF = re.compile(r"\[(federated\.[0-9a-z]+)\]\.(\[[^\]]+\])")
GENERADOS = {"[Latitude (generated)]", "[Longitude (generated)]"}  # Tableau los crea para el campo espacial


def referencias_rotas(raiz: ET.Element) -> list[str]:
    """Campos que una hoja, un tablero, una ventana o una fórmula usan sin que existan donde Tableau los busca."""
    problemas = []
    fuentes = {}
    for ds in raiz.find("datasources"):
        cols = {c.get("name") for c in ds.findall("column")}
        cols |= {f"[{c.get('name')}]" for c in ds.iter("column") if c.get("ordinal") is not None}
        fuentes[ds.get("name")] = cols
        for c in ds.findall("column"):
            calc = c.find("calculation")
            for campo in re.findall(r"\[[^\]]+\]", calc.get("formula") if calc is not None else ""):
                if campo not in cols:
                    problemas.append(f"la fórmula de {c.get('name')} usa {campo}, que no existe")
        instancias_fuente = {ci.get("name") for ci in ds.findall("column-instance")}
        for ci in ds.findall("column-instance"):
            if ci.get("column") not in cols:
                problemas.append(f"{ds.get('caption')}: {ci.get('name')} sale de {ci.get('column')}, que no existe")
        for enc in ds.iter("encoding"):
            columna = "[" + enc.get("field").strip("[]").split(":")[1] + "]"
            if columna not in cols:
                problemas.append(f"la paleta de {ds.get('caption')} usa {enc.get('field')}, que no existe")
            if enc.get("field") not in instancias_fuente:
                problemas.append(f"la paleta de {ds.get('caption')} sobre {enc.get('field')} no tiene su "
                                 "column-instance en la fuente (Tableau la ignora)")
    instancias = {}
    for ws in raiz.iter("worksheet"):
        dep = ws.find(".//datasource-dependencies")
        ds_id, nombre = dep.get("datasource"), ws.get("name")
        inst = {ci.get("name") for ci in dep.findall("column-instance")}
        instancias[nombre] = (ds_id, inst)
        for ci in dep.findall("column-instance"):
            if ci.get("column") not in fuentes[ds_id] | {"[Geometry]"}:
                problemas.append(f"{nombre}: {ci.get('name')} sale de {ci.get('column')}, que no está en la fuente")
            if ci.get("column") not in {c.get("name") for c in dep.findall("column")}:
                problemas.append(f"{nombre}: falta declarar {ci.get('column')} en las dependencias")
        for d, r in REF.findall(ET.tostring(ws, encoding="unicode")):
            if d != ds_id or (r not in inst and r not in GENERADOS):
                problemas.append(f"{nombre}: usa {r} sin declararlo")
        for tip in ws.iter("tooltip"):
            if "].[none:" in tip.get("column", ""):
                problemas.append(f"{nombre}: la dimensión {tip.get('column')} va en la descripción emergente sin "
                                 "ATTR() (Tableau marca el campo como inválido y no dibuja la hoja)")
    for d in raiz.iter("dashboard"):
        for z in d.iter("zone"):
            if z.get("param", "").startswith("[federated."):
                ds_id, inst = instancias[z.get("name")]
                (fd, r), = REF.findall(z.get("param"))
                if fd != ds_id or r not in inst:
                    problemas.append(f"{d.get('name')}: la leyenda de «{z.get('name')}» apunta a {r}")
    for w in raiz.find("windows"):
        for card in w.iter("card"):
            if card.get("param"):
                ds_id, inst = instancias[w.get("name")]
                (fd, r), = REF.findall(card.get("param"))
                if fd != ds_id or r not in inst:
                    problemas.append(f"ventana {w.get('name')}: la tarjeta apunta a {r}")
    return problemas


def _leer_paquete() -> tuple[ET.Element, dict[str, bytes]]:
    with zipfile.ZipFile(SALIDA) as z:
        contenido = {n: z.read(n) for n in z.namelist()}
    return ET.fromstring(contenido[NOMBRE_TWB]), contenido


def verificar(eventos_total: int | None = None, nivel2_top: float | None = None) -> bool:
    import geopandas as gpd

    fallas: list[str] = []

    def revisar(cond: bool, texto: str) -> None:
        print(f"   {'ok   ' if cond else 'FALLA'} {texto}")
        if not cond:
            fallas.append(texto)

    print(f"\nComprobación de {SALIDA.relative_to(cfg.RAIZ)}")
    raiz, cont = _leer_paquete()
    print("1. Estructura del libro")
    conexiones = [c for c in raiz.iter("connection") if c.get("class") in ("textscan", "ogrdirect")]
    for c in conexiones:
        ruta = f"{c.get('directory')}/{c.get('filename')}"
        revisar(ruta in cont, f"la fuente {c.get('filename')} viene en el paquete ({ruta})")
    hojas = {w.get("name") for w in raiz.iter("worksheet")}
    tableros = {d.get("name") for d in raiz.iter("dashboard")}
    for d in raiz.iter("dashboard"):
        en_tablero = list(dict.fromkeys(z.get("name") for z in d.iter("zone") if z.get("name")))
        faltan = [n for n in en_tablero if n not in hojas]
        revisar(not faltan, f"{d.get('name')}: sus {len(en_tablero)} hojas existen" + (f" (faltan {faltan})"
                                                                                         if faltan else ""))
    ventanas = {w.get("name") for w in raiz.find("windows")}
    revisar(ventanas == hojas | tableros, f"una ventana por hoja y por tablero ({len(hojas)} hojas, "
                                          f"{len(tableros)} tableros)")
    ids = {d.get("name") for d in raiz.find("datasources")}
    usadas = {d.get("datasource") for d in raiz.iter("datasource-dependencies")}
    revisar(usadas <= ids, "cada hoja usa una fuente que existe")
    rotas = referencias_rotas(raiz)
    revisar(not rotas, "cada campo de estantes, marcas, filtros, leyendas, tarjetas y fórmulas existe donde Tableau "
                       "lo busca" + "".join(f"\n            {p}" for p in rotas))
    for d in raiz.iter("dashboard"):
        tam = d.find("size")
        cajas = [(z.get("name") or "texto", z.get("type-v2") == "color",
                  *(round(int(z.get(a)) * total / 100000) for a, total in
                    [("x", ANCHO), ("y", ALTO), ("w", ANCHO), ("h", ALTO)]))
                 for z in d.iter("zone") if int(z.get("id")) >= 4]
        fuera = [n for n, _, x, y, w, h in cajas if x < 0 or y < 0 or x + w > ANCHO or y + h > ALTO]

        def dentro(a, b) -> bool:  # la leyenda a va completa encima de su propia hoja b
            return (a[1] and not b[1] and a[0] == b[0] and a[2] >= b[2] and a[3] >= b[3]
                    and a[2] + a[4] <= b[2] + b[4] and a[3] + a[5] <= b[3] + b[5])
        encimadas = [(a[0], b[0]) for i, a in enumerate(cajas) for b in cajas[i + 1:]
                     if min(a[2] + a[4], b[2] + b[4]) > max(a[2], b[2])
                     and min(a[3] + a[5], b[3] + b[5]) > max(a[3], b[3]) and not dentro(a, b) and not dentro(b, a)]
        revisar(tam.get("maxwidth") == str(ANCHO) and tam.get("maxheight") == str(ALTO) and not fuera
                and not encimadas,
                f"{d.get('name')}: {ANCHO} x {ALTO}, sus {len(cajas)} zonas caben y no se enciman"
                + (f" (fuera: {fuera}; encimadas: {encimadas})" if fuera or encimadas else ""))
    mapas = [w for w in raiz.iter("worksheet") if "[Latitude (generated)]" in (w.find("table/rows").text or "")]
    revisar(all(w.find("table/view/mapsources/mapsource") is not None for w in mapas),
            f"las hojas de mapa declaran el mapa base de Tableau ({', '.join(w.get('name') for w in mapas)})")
    revisar(all(len(w.findall("table/style/style-rule[@element='map-layer']/format[@value='false']"))
                == len(NIVELES_ETIQUETA) for w in mapas),
            "las hojas de mapa ocultan los nombres de estado del mapa base («Distrito Federal»)")
    manifiesto = raiz.find("document-format-change-manifest")
    revisar(manifiesto is not None and [h.tag for h in manifiesto] == FUNCIONES_FORMATO,
            f"el manifiesto declara {', '.join(FUNCIONES_FORMATO)}")

    print("2. Cifras desde los datos empaquetados contra la corrida oficial (notebook 01 y analisis_cubos.md)")
    leer = lambda nombre: pd.read_csv(io.BytesIO(cont[nombre]))  # noqa: E731
    serie = leer(f"Data/tableau/{ARCH_SERIE.name}")
    c4 = leer(f"Data/tableau/{ARCH_C4.name}")
    cubos = {k: leer(f"Data/olap/{v}") for k, v in CUBOS.items() if k not in ("c4", "c5")}  # C4 y C5 van aparte
    malla = gpd.read_file(io.BytesIO(cont[f"Data/tableau/{ARCH_CELDAS_GEO.name}"]))
    k = cifras(serie, malla, cubos, c4)
    o = OFICIAL
    revisar(len(serie) == 365 * len(FAMILIAS), f"serie diaria: {len(serie):,} filas (365 días x 6 familias)")
    revisar(int(serie.eventos.sum()) == int(cubos["c1"].query("nivel_agregacion == 15").eventos.iloc[0]),
            f"serie diaria: {int(serie.eventos.sum()):,} eventos, igual al total del cubo C1")
    for fam, (secas, lluvias) in o["por_dia"].items():
        s, ll = k["por_dia"].loc[fam, "secas"], k["por_dia"].loc[fam, "lluvias"]
        revisar(round(s, 1) == secas and round(ll, 1) == lluvias,
                f"{fam}: {s:.1f} por día en secas y {ll:.1f} en lluvias (oficial {secas} y {lluvias})")
    revisar(round(k["fin_semana"], 3) == o["fin_semana"],
            f"heatmap (C6): {k['fin_semana']:.1%} en fin de semana (oficial {o['fin_semana']:.1%})")
    revisar(k["eventos_heatmap"] == o["eventos_heatmap"], f"heatmap (C6): {k['eventos_heatmap']:,} fallas secundarias")
    revisar(k["celdas"] == o["celdas"] and k["fallas_celda_total"] == o["fallas_celda_total"],
            f"mapa (C5): {k['celdas']:,} celdas y {k['fallas_celda_total']:,} fallas")
    revisar(round(k["concentracion"], 3) == o["concentracion"],
            f"mapa (C5): el 10% de las celdas reúne el {k['concentracion']:.1%} (oficial {o['concentracion']:.1%})")
    revisar(k["cronicas"] == o["cronicas"] and round(k["pct_cronicas"], 3) == o["pct_cronicas"],
            f"mapa (C5): {k['cronicas']} celdas crónicas con el {k['pct_cronicas']:.1%} de las fallas "
            f"(oficial {o['cronicas']} y {o['pct_cronicas']:.1%})")
    revisar(round(k["pct_ench_lluvias"], 3) == o["pct_ench_lluvias"],
            f"encharcamientos: {k['pct_ench_lluvias']:.1%} de junio a septiembre (oficial {o['pct_ench_lluvias']:.1%})")
    revisar(k["top_alcaldias"].to_dict() == o["top_alcaldias"], f"top 20: {k['top_alcaldias'].to_dict()}")
    atlas_ok = all(list(k["c7"][fam].round(1)) == v for fam, v in o["atlas"].items())
    revisar(atlas_ok, "Atlas (C7): las 30 cifras de eventos por km² iguales al notebook 01")
    rk = k["c1_rank"]
    revisar([(a, round(v, 1)) for a, v in zip(rk.alcaldia[:3], rk.eventos_por_km[:3])] == o["c1"]
            and int(rk.index[rk.alcaldia == "Iztapalapa"][0]) + 1 == o["c1_lugar_iztapalapa"],
            "C1: Coyoacán 21.4, Cuauhtémoc 15.3 y Gustavo A. Madero 13.7 por km; Iztapalapa en el lugar 15")
    revisar(all(round(k["c3_razon"][f], 2) == v for f, v in o["c3"].items()),
            f"C3: {', '.join(f'{f} {k['c3_razon'][f]:.2f}' for f in o['c3'])}")
    revisar(all(round(k["c4"].loc[c, 1] * 100, 1) == v for c, v in o["c4"].items()),
            f"C4: con coordenada {', '.join(f'{c} {k['c4'].loc[c, 1]:.1%}' for c in o['c4'])}")
    c8 = cubos["c8"]
    t8 = c8[c8.familia == "TOTAL"].set_index("alcaldia")
    revisar(round(k["c8_total"].mediana_dias) == o["c8"]["mediana"]
            and round(k["c8_total"].pct_concluidas, 1) == o["c8"]["pct_concluidas"]
            and t8.loc["La Magdalena Contreras", "mediana_dias"] == o["c8"]["La Magdalena Contreras"]
            and t8.loc["Tláhuac", "mediana_dias"] == o["c8"]["Tláhuac"]
            and t8.loc["Iztacalco", "pct_concluidas"] == o["c8"]["Iztacalco"],
            "C8: mediana 16 días, 63.6% concluidas; Magdalena Contreras 4, Tláhuac 46, Iztacalco 37.1%")
    if eventos_total is not None:
        revisar(eventos_total == o["eventos_total"], f"hechos_evento: {eventos_total:,} eventos")
    if nivel2_top is not None:
        revisar(round(nivel2_top, 3) == o["nivel2_top"],
                f"top 20: {nivel2_top:.1%} de sus fallas del nivel 2 (oficial {o['nivel2_top']:.1%})")
    print("TODO OK" if not fallas else f"HAY {len(fallas)} DIFERENCIAS")
    return not fallas


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--verificar", action="store_true", help="solo comprobar el .twbx que ya existe")
    a = ap.parse_args()
    if a.verificar:
        sys.exit(0 if verificar() else 1)
    d = preparar_datos()
    k = cifras(d["serie"], d["malla"], d["cubos"], d["c4"])
    fuentes, hojas, tableros = construir(d, k)
    twb = libro_xml(fuentes, hojas, tableros)
    ET.fromstring(twb.encode("utf-8"))  # XML bien formado antes de empaquetar
    empaquetar(twb, fuentes)
    print(f"Datos del libro en {DIR_TABLEAU.relative_to(cfg.RAIZ)}:")
    for f in fuentes:
        print(f"   Data/{f.carpeta}/{f.archivo:<38} {f.origen.stat().st_size / 1e3:8.1f} kB   {f.titulo}")
    print(f"Libro: {len(hojas)} hojas y {len(tableros)} tableros; "
          f"{SALIDA.relative_to(cfg.RAIZ)} ({SALIDA.stat().st_size / 1e3:,.1f} kB)")
    ok = verificar(d["eventos_total"], d["nivel2_top"])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
