"""S5 tarea 36 · Ficha de infraestructura de la computadora donde corre el proyecto (sección 11 de la Práctica 6).

Junta lo que pide la sección 11 sin escribirlo a mano: hardware (CPU, núcleos, memoria, disco), sistema operativo,
versiones de Python, PostgreSQL, Java y Spark, si están instalados DBeaver, Metabase y Tableau, las librerías de
requirements.txt con la versión instalada, el tamaño de la base cdmx_riesgo por esquema y el de data/.

Cada integrante la corre en su computadora y así quedan documentados los dos sistemas en que se probó el proyecto
(Windows y macOS). No modifica nada: solo lee.

Salidas:
    docs/infraestructura/ficha_<equipo>.md     tabla para el reporte
    docs/infraestructura/ficha_<equipo>.json   lo mismo, para leerlo desde otro script

Uso (con el entorno activado y, si se quiere el tamaño de la base, con PGPASSWORD definido):
    python src/ficha_infraestructura.py --equipo santiago
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

DIR_SALIDA = cfg.RAIZ / "docs" / "infraestructura"
NO_DISPONIBLE = "no disponible"


def _correr(comando: list[str], timeout: int = 20, con_error: bool = False) -> str:
    """Salida de un comando; cadena vacía si no existe o falla. Solo stdout, salvo con_error (java -version
    escribe en stderr): así un mensaje de error de PowerShell no termina en la ficha como si fuera un dato."""
    try:
        r = subprocess.run(comando, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0 and not con_error:
            return ""
        return (r.stdout + (r.stderr if con_error else "")).strip()
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return ""


def _relativa(ruta: Path) -> str:
    try:
        return ruta.relative_to(cfg.RAIZ).as_posix()
    except ValueError:
        return ruta.name


def _tam_carpeta(ruta: Path) -> tuple[int, int]:
    total, archivos = 0, 0
    for p in ruta.rglob("*"):
        if p.is_file():
            total += p.stat().st_size
            archivos += 1
    return total, archivos


# ---------------------------------------------------------------- hardware y sistema

def hardware() -> dict:
    sistema = platform.system()
    cpu, fisicos, detalle, memoria = NO_DISPONIBLE, None, "", None
    if sistema == "Darwin":
        cpu = _correr(["sysctl", "-n", "machdep.cpu.brand_string"]) or NO_DISPONIBLE
        fisicos = _correr(["sysctl", "-n", "hw.physicalcpu"])
        rendimiento = _correr(["sysctl", "-n", "hw.perflevel0.physicalcpu"])
        eficiencia = _correr(["sysctl", "-n", "hw.perflevel1.physicalcpu"])
        if rendimiento.isdigit() and eficiencia.isdigit():
            detalle = f"{rendimiento} de rendimiento y {eficiencia} de eficiencia"
        memoria = _correr(["sysctl", "-n", "hw.memsize"])
        modelo = re.search(r"Model Name:\s*(.+)", _correr(["system_profiler", "SPHardwareDataType"], timeout=40))
        equipo = modelo.group(1).strip() if modelo else ""
        so = f"macOS {platform.mac_ver()[0]}"
    elif sistema == "Windows":
        try:
            import winreg
            clave = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            cpu = winreg.QueryValueEx(clave, "ProcessorNameString")[0].strip()
        except OSError:
            pass
        fisicos = _correr(["powershell", "-NoProfile", "-Command",
                           "(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum"])
        try:
            import ctypes

            class Memoria(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = Memoria()
            m.dwLength = ctypes.sizeof(Memoria)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            memoria = str(m.ullTotalPhys)
        except (AttributeError, OSError):
            pass
        equipo = _correr(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_ComputerSystem).Model"])
        so = f"Windows {platform.release()} (versión {platform.version()})"
    else:   # Linux (también dentro de un contenedor)
        info = Path("/proc/cpuinfo").read_text() if Path("/proc/cpuinfo").exists() else ""
        m = re.search(r"model name\s*:\s*(.+)", info) or re.search(r"Model name:\s*(.+)", _correr(["lscpu"]))
        cpu = m.group(1).strip() if m and m.group(1).strip() not in ("", "-") else \
            f"{platform.machine()} (el sistema no reporta el modelo)"
        # núcleos físicos: pares (physical id, core id) distintos; en ARM /proc/cpuinfo no los trae
        bloques = [dict(re.findall(r"^([^\t:]+?)\s*:\s*(.*)$", b, re.M)) for b in info.split("\n\n") if b.strip()]
        pares = {(b.get("physical id"), b["core id"]) for b in bloques if "core id" in b}
        fisicos = str(len(pares)) if pares else None
        mem = Path("/proc/meminfo").read_text() if Path("/proc/meminfo").exists() else ""
        m = re.search(r"MemTotal:\s*(\d+) kB", mem)
        memoria = str(int(m.group(1)) * 1024) if m else None
        producto = Path("/sys/devices/virtual/dmi/id/product_name")
        equipo = producto.read_text().strip() if producto.exists() else ""
        try:
            so = f"{platform.freedesktop_os_release().get('PRETTY_NAME', 'Linux')}, kernel {platform.release()}"
        except OSError:
            so = platform.platform()
        if Path("/.dockerenv").exists():
            so += " (contenedor Docker)"
            equipo = equipo or "contenedor Docker"
    disco = shutil.disk_usage(cfg.RAIZ)
    return {
        "equipo": equipo or NO_DISPONIBLE,
        "cpu": cpu,
        "nucleos_fisicos": int(fisicos) if str(fisicos or "").isdigit() else None,
        "nucleos_detalle": detalle,
        "nucleos_logicos": os.cpu_count(),
        "memoria_gb": round(int(memoria) / 1024 ** 3, 1) if str(memoria or "").isdigit() else None,
        "disco_total_gb": round(disco.total / 1024 ** 3, 1),
        "disco_libre_gb": round(disco.free / 1024 ** 3, 1),
        "sistema_operativo": so,
        "arquitectura": platform.machine(),
    }


# ---------------------------------------------------------------- software

PROGRAMAS_WINDOWS = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")]


def _buscar(patrones: list[str]) -> list[Path]:
    """Rutas que existen para cada patrón (el * puede ir en cualquier parte); la versión más alta primero."""
    encontradas = []
    for patron in patrones:
        encontradas += [Path(r) for r in sorted(glob.glob(patron), reverse=True)]
    return encontradas


def _version_psql() -> str:
    """psql no siempre queda en el PATH (en macOS el instalador lo deja en /Library/PostgreSQL/<versión>/bin)."""
    candidatos = [shutil.which("psql")] if shutil.which("psql") else []
    candidatos += _buscar(["/Library/PostgreSQL/*/bin/psql", "/opt/homebrew/opt/postgresql@*/bin/psql",
                           "/usr/local/opt/postgresql@*/bin/psql",
                           "/Applications/Postgres.app/Contents/Versions/*/bin/psql"]
                          + [str(Path(a) / "PostgreSQL" / "*" / "bin" / "psql.exe") for a in PROGRAMAS_WINDOWS if a])
    for psql in candidatos:
        m = re.search(r"(\d+(\.\d+)+)", _correr([str(psql), "--version"]))
        if m:
            return m.group(1)
    return NO_DISPONIBLE


def _version_java() -> str:
    """Primero JAVA_HOME (es la que usa Spark), luego las rutas de Homebrew y de los instaladores de Windows."""
    candidatos = []
    if os.environ.get("JAVA_HOME"):
        candidatos.append(Path(os.environ["JAVA_HOME"]) / "bin" / "java")
    candidatos += _buscar(["/opt/homebrew/opt/openjdk@21/bin/java", "/opt/homebrew/opt/openjdk@17/bin/java",
                           "/opt/homebrew/opt/openjdk/bin/java", "/usr/local/opt/openjdk@21/bin/java"]
                          + [str(Path(a) / d / "*" / "bin" / "java.exe") for a in PROGRAMAS_WINDOWS if a
                             for d in ("Java", "Eclipse Adoptium", "Microsoft")])
    if shutil.which("java"):
        candidatos.append(shutil.which("java"))   # en macOS /usr/bin/java existe aunque no haya Java instalado
    for java in candidatos:
        m = re.search(r'version "([^"]+)"', _correr([str(java), "-version"], con_error=True))
        if m:
            return m.group(1)
    return NO_DISPONIBLE


def _instalado(rutas_mac: list[str], carpeta_windows: str) -> str:
    sistema = platform.system()
    if sistema == "Darwin":
        rutas = _buscar(rutas_mac)
    elif sistema == "Windows":
        rutas = _buscar([str(Path(a) / carpeta_windows) for a in PROGRAMAS_WINDOWS if a])
    else:
        rutas = []
    return f"instalado ({rutas[0].stem})" if rutas else "no instalado"


def software() -> dict:
    def version(paquete):
        try:
            return metadata.version(paquete)
        except metadata.PackageNotFoundError:
            return NO_DISPONIBLE

    git = re.search(r"(\d+(\.\d+)+)", _correr(["git", "--version"]))
    return {
        "python": platform.python_version(),
        "python_ejecutable": _relativa(Path(sys.executable)),   # sin la carpeta personal del usuario
        "en_entorno_virtual": sys.prefix != sys.base_prefix,
        "psql_cliente": _version_psql(),
        "java": _version_java(),
        "pyspark": version("pyspark"),
        "jupyter": version("jupyterlab") if version("jupyterlab") != NO_DISPONIBLE else version("notebook"),
        "ipykernel": version("ipykernel"),
        "streamlit": version("streamlit"),
        "git": git.group(1) if git else NO_DISPONIBLE,
        "pgadmin": _instalado(["/Applications/pgAdmin*.app"], "pgAdmin 4"),
        "dbeaver": _instalado(["/Applications/DBeaver*.app"], "DBeaver"),
        "metabase": _instalado(["/Applications/Metabase*.app"], "Metabase"),
        "tableau": _instalado(["/Applications/Tableau*.app"], "Tableau"),
    }


def librerias() -> list[dict]:
    filas = []
    for linea in (cfg.RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([A-Za-z0-9_.\-]+)(\[[^\]]+\])?==([^\s#]+)", linea)
        if not m:
            continue
        paquete, requerida = m.group(1), m.group(3)
        try:
            instalada = metadata.version(paquete)
        except metadata.PackageNotFoundError:
            instalada = None
        filas.append({"libreria": paquete, "requerida": requerida, "instalada": instalada or "falta",
                      "coincide": instalada == requerida})
    return filas


# ---------------------------------------------------------------- base de datos y datos

def base_de_datos() -> dict:
    try:
        import bd
        version = bd.leer("SHOW server_version")["server_version"].iloc[0]
        compilacion = bd.leer("SELECT version() AS v")["v"].iloc[0]
        total = bd.leer("SELECT pg_database_size(current_database()) AS b")["b"].iloc[0]
        esquemas = bd.leer("""
            SELECT n.nspname AS esquema,
                   COUNT(*) FILTER (WHERE c.relkind = 'r') AS tablas,
                   COUNT(*) FILTER (WHERE c.relkind = 'v') AS vistas,
                   COUNT(*) FILTER (WHERE c.relkind = 'm') AS vistas_materializadas,
                   SUM(pg_total_relation_size(c.oid)) AS bytes
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname IN ('raw', 'stg', 'geo', 'dw') AND c.relkind IN ('r', 'v', 'm')
            GROUP BY 1 ORDER BY 1""")
        conteos = bd.leer("""
            SELECT tabla, filas FROM (
                SELECT 1 AS orden, 'raw.reportes_agua' AS tabla, COUNT(*) AS filas FROM raw.reportes_agua
                UNION ALL SELECT 2, 'raw.solicitudes_0311', COUNT(*) FROM raw.solicitudes_0311
                UNION ALL SELECT 3, 'stg.hechos_evento', COUNT(*) FROM stg.hechos_evento
                UNION ALL SELECT 4, 'geo.celdas_h3', COUNT(*) FROM geo.celdas_h3
                UNION ALL SELECT 5, 'dw.hechos_evento', COUNT(*) FROM dw.hechos_evento) t
            ORDER BY orden""")
        return {"disponible": True, "version": version, "compilacion": compilacion, "tamano_gb": round(total / 1024 ** 3, 2),
                "esquemas": esquemas.to_dict("records"), "conteos": conteos.to_dict("records"),
                "puerto": os.environ.get("PGPORT", "5432")}
    except Exception as e:  # noqa: BLE001 (sin base o sin contraseña la ficha sale igual, sin esta parte)
        return {"disponible": False, "motivo": str(e).splitlines()[0][:160].replace("|", "/")}


def datos() -> list[dict]:
    filas = []
    for carpeta in (cfg.DIR_RAW, cfg.DIR_PROCESSED):
        if carpeta.exists():
            total, n = _tam_carpeta(carpeta)
            filas.append({"carpeta": str(carpeta.relative_to(cfg.RAIZ)), "tamano_mb": round(total / 1024 ** 2),
                          "archivos": n})
    return filas


# ---------------------------------------------------------------- salida

def a_markdown(f: dict) -> str:
    h, s = f["hardware"], f["software"]
    partes = []
    if h["nucleos_fisicos"]:
        partes.append(f"{h['nucleos_fisicos']} físicos" + (f" ({h['nucleos_detalle']})" if h["nucleos_detalle"] else ""))
    partes.append(f"{h['nucleos_logicos']} lógicos")
    nucleos = ", ".join(partes)
    l = [f"# Ficha de infraestructura · {f['equipo']}", "",
         f"Generada con `python src/ficha_infraestructura.py --equipo {f['equipo']}` el {f['fecha']}. Solo lee: no "
         "cambia nada del proyecto.", "", "## Hardware y sistema operativo", "", "| Componente | Valor |", "| --- | --- |",
         f"| Equipo | {h['equipo']} |", f"| CPU | {h['cpu']} |", f"| Núcleos | {nucleos} |",
         f"| Memoria | {h['memoria_gb']} GB |" if h["memoria_gb"] else f"| Memoria | {NO_DISPONIBLE} |",
         f"| Almacenamiento | {h['disco_total_gb']} GB en el disco del repositorio ({h['disco_libre_gb']} GB libres) |",
         f"| Sistema operativo | {h['sistema_operativo']} ({h['arquitectura']}) |", "",
         "## Software", "", "| Pieza | Versión o estado | Para qué se usa |", "| --- | --- | --- |",
         f"| Python | {s['python']}{' en entorno virtual' if s['en_entorno_virtual'] else ''} | ETL en Python, "
         "variables, modelos, Knox, ruteo y notebooks |"]
    b = f["base"]
    if b["disponible"]:
        l.append(f"| PostgreSQL (servidor) | {b['version']} | base cdmx_riesgo, puerto {b['puerto']} |")
    else:
        l.append(f"| PostgreSQL (servidor) | {NO_DISPONIBLE} ({b['motivo']}) | base cdmx_riesgo |")
    l += [f"| psql (cliente) | {s['psql_cliente']} | corre sql/01 a sql/09 |",
          f"| Java | {s['java']} | solo para Spark |",
          f"| Spark (pyspark, modo local) | {s['pyspark']} | equivalencia del pipeline con Spark ML (t35) |",
          f"| JupyterLab · ipykernel | {s['jupyter']} · {s['ipykernel']} | notebooks 01 a 08 |",
          f"| Streamlit | {s['streamlit']} | app demo (t24) |",
          f"| Git | {s['git']} | control de versiones (GitHub) |",
          f"| pgAdmin 4 | {s['pgadmin']} | revisar tablas y planes de consulta a mano (opcional) |",
          f"| DBeaver | {s['dbeaver']} | cliente SQL (opcional; las consultas del proyecto corren con psql) |",
          f"| Metabase | {s['metabase']} | no se usa: el tablero del proyecto es la app de Streamlit |",
          f"| Tableau Desktop | {s['tableau']} | exploración de los cubos (CSV de data/processed/olap/) |", ""]
    if b["disponible"]:
        l += ["## Base cdmx_riesgo", "", f"Tamaño total: {b['tamano_gb']} GB.", "",
              "| Esquema | Tablas | Vistas | Vistas materializadas | Tamaño |", "| --- | --- | --- | --- | --- |"]
        for e in b["esquemas"]:
            l.append(f"| {e['esquema']} | {e['tablas']} | {e['vistas']} | {e['vistas_materializadas']} | "
                     f"{e['bytes'] / 1024 ** 2:,.0f} MB |")
        l += ["", "| Tabla | Filas |", "| --- | --- |"]
        l += [f"| {c['tabla']} | {c['filas']:,} |" for c in b["conteos"]]
        l.append("")
    l += ["## Datos en disco", "", "| Carpeta | Tamaño | Archivos |", "| --- | --- | --- |"]
    l += [f"| {d['carpeta']} | {d['tamano_mb']:,} MB | {d['archivos']:,} |" for d in f["datos"]]
    lib = f["librerias"]
    distintas = [x for x in lib if not x["coincide"]]
    l += ["", "## Librerías de requirements.txt", "",
          f"{len(lib) - len(distintas)} de {len(lib)} con la versión exacta de requirements.txt."
          + (" Distintas o faltantes: " + ", ".join(f"{x['libreria']} ({x['instalada']})" for x in distintas) + "."
             if distintas else ""), "", "| Librería | Versión |", "| --- | --- |"]
    l += [f"| {x['libreria']} | {x['instalada']} |" for x in lib]
    return "\n".join(l) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--equipo", default="equipo", help="nombre corto para el archivo (por ejemplo santiago)")
    args = ap.parse_args()
    nombre = re.sub(r"[^a-z0-9_]", "_", args.equipo.lower())
    ficha = {"equipo": nombre, "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "hardware": hardware(),
             "software": software(), "base": base_de_datos(), "datos": datos(), "librerias": librerias()}
    DIR_SALIDA.mkdir(parents=True, exist_ok=True)
    md = DIR_SALIDA / f"ficha_{nombre}.md"
    md.write_text(a_markdown(ficha), encoding="utf-8")
    (DIR_SALIDA / f"ficha_{nombre}.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2, default=str),
                                                     encoding="utf-8")
    print(md.read_text(encoding="utf-8"))
    print(f"Guardado {md.relative_to(cfg.RAIZ)} y ficha_{nombre}.json")


if __name__ == "__main__":
    main()
