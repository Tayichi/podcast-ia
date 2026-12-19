"""Fechas en español sin depender del locale del sistema."""
from __future__ import annotations

from datetime import date

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def fecha_larga(d: date) -> str:
    """'viernes, 19 de diciembre de 2026'"""
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_corta(d: date) -> str:
    """'19 dic 2026'"""
    return f"{d.day} {MESES[d.month - 1][:3]} {d.year}"
