"""Textos en español que se repiten: fechas, nombres de niveles y de escenarios."""

from __future__ import annotations

from datetime import date

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
NOMBRE_NIVEL = {"bajo": "bajo", "medio": "medio", "alto": "alto", "critico": "crítico", "sin_dato": "sin dato"}


def fecha_larga(f: date, con_dia: bool = False) -> str:
    """21 de agosto de 2023 (o «lunes 21 de agosto de 2023»)."""
    txt = f"{f.day} de {MESES[f.month - 1]} de {f.year}"
    return f"{DIAS[f.weekday()]} {txt}" if con_dia else txt


def fecha_corta(f: date) -> str:
    """21 ago 2023"""
    return f"{f.day} {MESES[f.month - 1][:3]} {f.year}"
