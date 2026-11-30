"""Conexion a PostgreSQL (base cdmx_riesgo).

La contrasenia NUNCA se escribe en el codigo: se toma de la variable de entorno PGPASSWORD
(o de pgpass.conf). Antes de correr cualquier script, en PowerShell:
    $env:PGPASSWORD = '<contrasenia>'
Variables opcionales: PGHOST (localhost), PGPORT (5432), PGUSER (postgres), PGDATABASE (cdmx_riesgo).
"""

from __future__ import annotations

import io
import os
from pathlib import Path

import pandas as pd
import psycopg
from sqlalchemy import create_engine
from sqlalchemy.engine import URL


def _parametros() -> dict:
    return {
        "host": os.environ.get("PGHOST", "localhost"),
        "port": int(os.environ.get("PGPORT", "5432")),
        "user": os.environ.get("PGUSER", "postgres"),
        "dbname": os.environ.get("PGDATABASE", "cdmx_riesgo"),
        "password": os.environ.get("PGPASSWORD"),
    }


def conectar() -> psycopg.Connection:
    p = _parametros()
    return psycopg.connect(**{k: v for k, v in p.items() if v is not None})


def motor():
    p = _parametros()
    url = URL.create("postgresql+psycopg", username=p["user"], password=p["password"],
                     host=p["host"], port=p["port"], database=p["dbname"])
    return create_engine(url)


def leer(consulta: str, **kwargs) -> pd.DataFrame:
    """Ejecuta un SELECT y devuelve un DataFrame."""
    with motor().connect() as con:
        return pd.read_sql(consulta, con, **kwargs)


def ejecutar(sql: str) -> None:
    with conectar() as con:
        con.execute(sql)


def ejecutar_archivo(ruta: Path) -> None:
    """Corre un archivo .sql completo (sin metacomandos de psql como \\encoding)."""
    texto = Path(ruta).read_text(encoding="utf-8")
    texto = "\n".join(l for l in texto.splitlines() if not l.lstrip().startswith("\\"))
    ejecutar(texto)


def copiar(df: pd.DataFrame, tabla: str, vaciar: bool = True) -> None:
    """Carga un DataFrame a una tabla existente con COPY (rapido). Las columnas deben existir."""
    columnas = list(df.columns)
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False, na_rep="\\N")
    buffer.seek(0)
    with conectar() as con:
        if vaciar:
            con.execute(f"TRUNCATE {tabla}")
        with con.cursor().copy(
            f"COPY {tabla} ({', '.join(columnas)}) FROM STDIN WITH (FORMAT csv, NULL '\\N')"
        ) as cp:
            while bloque := buffer.read(1 << 20):
                cp.write(bloque)
