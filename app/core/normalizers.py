"""Normalizadores canónicos de variedades y tipos de flor para S&OP."""
from __future__ import annotations

import difflib
import re
from datetime import date
from typing import Iterable

_DECORATIVE_SYMBOLS_RE = re.compile(r"[°º*®™†‡]+")
_WHITESPACE_RE = re.compile(r"\s+")

CANONICAL_FLOWER_TYPES: tuple[str, ...] = ("Daisy", "Cushion", "Novelty", "Cremon")

_FLOWER_ALIASES: dict[str, str] = {
    "daisies": "Daisy",
    "daisys": "Daisy",
    "cushions": "Cushion",
    "novelties": "Novelty",
    "noveltys": "Novelty",
    "cremones": "Cremon",
    "cremons": "Cremon",
}


def normalizar_nombre_variedad(nombre: object) -> str:
    """Normaliza un nombre de variedad removiendo símbolos decorativos (°/º/*) y espacios."""
    raw = str(nombre or "").strip()
    cleaned = _DECORATIVE_SYMBOLS_RE.sub("", raw)
    return _WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def _edit_distance_le_one(a: str, b: str) -> bool:
    """Retorna True si la distancia de edición entre `a` y `b` es <= 1."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        return sum(1 for ca, cb in zip(a, b) if ca != cb) == 1
    shorter, longer = (a, b) if la < lb else (b, a)
    i = j = diffs = 0
    while i < len(shorter) and j < len(longer):
        if shorter[i] != longer[j]:
            diffs += 1
            if diffs > 1:
                return False
            j += 1
        else:
            i += 1
            j += 1
    return True


def normalizar_tipo_flor(
    flor: object,
    canonicos: Iterable[str] = CANONICAL_FLOWER_TYPES,
) -> str:
    """Unifica tipos de flor con diferencias de mayúsculas, plurales o errores de 1 letra."""
    raw = _WHITESPACE_RE.sub(" ", _DECORATIVE_SYMBOLS_RE.sub("", str(flor or ""))).strip()
    if not raw:
        return "Desconocido"
    low = raw.lower()
    if low == "desconocido":
        return "Desconocido"
    if low in _FLOWER_ALIASES:
        return _FLOWER_ALIASES[low]

    canon_list = [str(c).strip() for c in canonicos if str(c).strip()]
    for c in canon_list:
        if c.lower() == low:
            return c

    if len(low) >= 4:
        for c in canon_list:
            if _edit_distance_le_one(low, c.lower()):
                return c
        matches = difflib.get_close_matches(low, [c.lower() for c in canon_list], n=1, cutoff=0.84)
        if matches:
            for c in canon_list:
                if c.lower() == matches[0]:
                    return c

    return raw.title() if raw.islower() or raw.isupper() else raw


def max_semanas_iso_anio(year: int) -> int:
    """Retorna 52 o 53 según la última semana ISO real del año."""
    return date(int(year), 12, 28).isocalendar()[1]


def normalizar_codigo_semana(val: object, clamp_week: bool = False) -> str:
    """Normaliza códigos de semana ('S2652', '2652', '202652.0') a 'YYYYWW' válido ISO."""
    if val is None:
        return ""
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "nat", "null"):
        return ""
    if s.endswith(".0"):
        s = s[:-2]
    s = s.replace("S", "").replace("s", "").strip()
    if len(s) == 4 and s.isdigit():
        s = f"20{s}"
    if len(s) != 6 or not s.isdigit():
        return ""
    year, week = int(s[:4]), int(s[4:])
    if year < 2000 or year > 2100 or week < 1:
        return ""
    max_w = max_semanas_iso_anio(year)
    if week > max_w:
        return f"{year}{max_w:02d}" if clamp_week else ""
    return f"{year}{week:02d}"


def normalizar_color(color: object) -> str:
    """Normaliza etiquetas de color (espacios y Title Case canónico, ej. 'Dark bronze' -> 'Dark Bronze')."""
    raw = _WHITESPACE_RE.sub(" ", _DECORATIVE_SYMBOLS_RE.sub("", str(color or ""))).strip()
    if not raw:
        return ""
    return raw.title()
