"""Normalizadores canónicos de variedades y tipos de flor para S&OP."""
from __future__ import annotations

import difflib
import re
from datetime import date
from functools import lru_cache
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


@lru_cache(maxsize=16384)
def _normalizar_codigo_semana_cached(s: str, clamp_week: bool) -> str:
    """Núcleo PURO y memoizado (PERF-ENR-01): `s` ya es str(val).strip(). Se llama cientos de miles de
    veces para un puñado de códigos distintos; misma entrada -> misma salida."""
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


def normalizar_codigo_semana(val: object, clamp_week: bool = False) -> str:
    """Normaliza códigos de semana ('S2652', '2652', '202652.0') a 'YYYYWW' válido ISO."""
    if val is None:
        return ""
    return _normalizar_codigo_semana_cached(str(val).strip(), bool(clamp_week))


def normalizar_color(color: object) -> str:
    """Normaliza etiquetas de color (espacios y Title Case canónico, ej. 'Dark bronze' -> 'Dark Bronze')."""
    raw = _WHITESPACE_RE.sub(" ", _DECORATIVE_SYMBOLS_RE.sub("", str(color or ""))).strip()
    if not raw:
        return ""
    return raw.title()


def clasificar_cobertura_ibcs_meta(cob: float) -> dict:
    """Clasifica cobertura % con campos legacy e IBCS V2 ('semantic_role', 'ibcs_tier')."""
    val = float(cob or 0.0)
    if val < 90.0:
        return {
            "diagnostico": "Déficit (<90%)",
            "status": "critical",
            "color_hex": "#ef4444",
            "semantic_role": "deficit",
            "ibcs_tier": "danger",
        }
    if val < 95.0:
        return {
            "diagnostico": "Ajustado (90-94%)",
            "status": "warning",
            "color_hex": "#f59e0b",
            "semantic_role": "tight",
            "ibcs_tier": "warn",
        }
    if val <= 110.0:
        return {
            "diagnostico": "En Meta (95-110%)",
            "status": "optimal",
            "color_hex": "#10b981",
            "semantic_role": "target",
            "ibcs_tier": "ok",
        }
    return {
        "diagnostico": "Superávit (>110%)",
        "status": "optimal",
        "color_hex": "#3b82f6",
        "semantic_role": "surplus",
        "ibcs_tier": "ok",
    }


def resolver_semantic_role_especie(nombre: object, activa: bool = True) -> tuple[str, str]:
    """Retorna (semantic_role, ibcs_tier) canónico para catálogo de especies/cultivos."""
    if not activa:
        return "inactive", "neutral"
    low = str(nombre or "").strip().lower()
    if "inv" in low or "investig" in low:
        return "research", "inv"
    if "cushion" in low:
        return "species_secondary", "ok"
    if "novelty" in low:
        return "species_warn", "warn"
    return "species_primary", "ok"


def build_goal_line(
    line_id: str,
    label: str,
    value: float,
    unit: str,
    kind: str,
    scope: str,
) -> dict:
    """Construye un descriptor tipado de meta/referencia para consumo aditivo en V2."""
    is_count = str(unit or "").strip().lower() in ("camas", "tallos", "esquejes")
    return {
        "id": str(line_id),
        "label": str(label),
        "value": int(round(float(value))) if is_count else float(value),
        "unit": str(unit),
        "kind": str(kind),
        "scope": str(scope),
    }


def build_inv_policy(db=None, ocupacion_fisica: dict | None = None) -> dict:
    """Construye el bloque aditivo inv_policy reflejando la separación física/comercial/INV."""
    occ = ocupacion_fisica
    if occ is None and db is not None:
        from app.services.capacidad_service import obtener_capacidad_base
        occ = obtener_capacidad_base(db).get("ocupacion_fisica") or {}
    occ = occ or {}
    return {
        "beds_physical": int(round(float(occ.get("camas_fisicas_ocupadas") or 0.0))),
        "beds_commercial": int(round(float(occ.get("camas_comerciales_ocupadas") or 0.0))),
        "beds_inv": int(round(float(occ.get("camas_inv_ocupadas") or 0.0))),
        "included_in_supply_forecast": True,
        "excluded_from_commercial_cap": True,
    }


VALID_THEME_MODES = ("light", "dark")
VALID_PALETTES = ("salvia", "oliva", "botanica", "cluster-agro")
VALID_BRAND_PROFILES = ("terraplan", "regional_planning")
DEFAULT_THEME_MODE = "light"
DEFAULT_PALETTE = "salvia"
DEFAULT_BRAND_PROFILE = "terraplan"
CANONICAL_V2_VOCABULARY = {
    "semantic_role": ["deficit", "tight", "target", "surplus", "species_primary", "species_secondary", "species_warn", "research", "inactive"],
    "ibcs_tier": ["ok", "warn", "danger", "neutral", "inv"],
}


def normalizar_theme_mode(val: object) -> str:
    """Valida theme_mode ('light' | 'dark') con fallback seguro a 'light'."""
    s = str(val or "").strip().lower()
    return s if s in VALID_THEME_MODES else DEFAULT_THEME_MODE


def normalizar_palette(val: object) -> str:
    """Valida palette ('salvia' | 'oliva' | 'botanica' | 'cluster-agro') con fallback seguro a 'salvia'."""
    s = str(val or "").strip().lower()
    return s if s in VALID_PALETTES else DEFAULT_PALETTE


def normalizar_brand_profile(val: object) -> str:
    """Valida perfil de marca ('terraplan' | 'regional_planning') con fallback seguro."""
    s = str(val or "").strip().lower()
    if s in ("regional_planning", "cluster_regional", "cluster", "whitelabel"):
        return "regional_planning"
    return DEFAULT_BRAND_PROFILE


def obtener_perfil_whitelabel() -> dict:
    """Resuelve identidad white-label desde preferencias persistidas o variables de entorno."""
    import os

    prefs = obtener_preferencias_tema()
    profile = prefs.get("brand_profile", DEFAULT_BRAND_PROFILE)
    is_cluster = profile == "regional_planning"

    default_name = "Regional Planning" if is_cluster else ""
    default_title = "Regional Planning" if is_cluster else ""
    default_sub = "Planeación S&OP · Clúster 6 Fincas (Rosa, Clavel, Statice)" if is_cluster else ""
    default_mono = "RP" if is_cluster else ""
    default_palette = "cluster-agro" if is_cluster else ""

    cultivos_raw = os.environ.get("SOP_CLUSTER_CULTIVOS", "Rosa,Clavel,Statice,Gypsophila,Crisantemo")
    cultivos = [c.strip() for c in cultivos_raw.split(",") if c.strip()]
    try:
        num_fincas = max(1, int(os.environ.get("SOP_CLUSTER_FINCAS", "6")))
    except (ValueError, TypeError):
        num_fincas = 6

    palette_env = os.environ.get("SOP_BRAND_PALETTE", default_palette).strip().lower()
    return {
        "profile": profile,
        "white_label_active": is_cluster or any(
            bool(os.environ.get(k, "").strip())
            for k in ("SOP_BRAND_NAME", "SOP_APP_TITLE", "SOP_APP_SUBTITLE", "SOP_BRAND_MONOGRAM")
        ),
        "nombre_comercial": os.environ.get("SOP_BRAND_NAME", default_name).strip(),
        "app_title": os.environ.get("SOP_APP_TITLE", default_title).strip(),
        "app_subtitle": os.environ.get("SOP_APP_SUBTITLE", default_sub).strip(),
        "monogram": os.environ.get("SOP_BRAND_MONOGRAM", default_mono).strip(),
        "palette_override": normalizar_palette(palette_env) if palette_env in VALID_PALETTES else "",
        "disable_proprietary_logo": is_cluster,
        "cluster_fincas_total": num_fincas,
        "cluster_cultivos": cultivos,
    }


def _theme_prefs_path():
    from app.core.paths import get_data_dir
    return get_data_dir() / "theme_preferences.json"


def obtener_preferencias_tema() -> dict:
    """Lee preferencias de tema desde disco con fallback seguro a light/salvia/env."""
    import json
    import os
    p = _theme_prefs_path()
    raw = {}
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8")) or {}
        except Exception:
            raw = {}
    env_profile = os.environ.get("SOP_BRAND_PROFILE", DEFAULT_BRAND_PROFILE)
    raw_profile = raw.get("brand_profile") if "brand_profile" in raw else env_profile
    return {
        "theme_mode": normalizar_theme_mode(raw.get("theme_mode")),
        "palette": normalizar_palette(raw.get("palette")),
        "brand_profile": normalizar_brand_profile(raw_profile),
        "brand_accent_locked": True,
    }


def guardar_preferencias_tema(
    theme_mode: object = None,
    palette: object = None,
    brand_profile: object = None,
) -> dict:
    """Persiste atómicamente (.tmp + os.replace) preferencias de tema y perfil de marca."""
    import json
    import os
    curr = obtener_preferencias_tema()
    data = {
        "theme_mode": normalizar_theme_mode(theme_mode if theme_mode is not None else curr["theme_mode"]),
        "palette": normalizar_palette(palette if palette is not None else curr["palette"]),
        "brand_profile": normalizar_brand_profile(brand_profile if brand_profile is not None else curr["brand_profile"]),
        "brand_accent_locked": True,
    }
    p = _theme_prefs_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return data


def build_plan_meta(
    module: str,
    sede_id: str = "CH",
    semana_corte: str = "",
    horizonte_semanas: int = 52,
    taxonomy_keys: list[str] | None = None,
) -> dict:
    """Construye el bloque aditivo meta para planes operativos y exportaciones."""
    from datetime import datetime
    return {
        "schema_version": "2.1",
        "module": str(module),
        "sede_id": str(sede_id or "CH"),
        "semana_corte": str(semana_corte or ""),
        "horizonte_semanas": int(horizonte_semanas or 0),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "taxonomy_keys": list(taxonomy_keys or ["flor", "color", "variedad"]),
    }


def build_plan_header(
    module: str,
    db=None,
    sede_id: str = "CH",
    semana_corte: str = "",
    horizonte_semanas: int = 52,
    goal_lines: list[dict] | None = None,
    inv_policy: dict | None = None,
) -> dict:
    """Construye cabecera común aditiva (meta, inv_policy, goal_lines, vocabulary)."""
    meta = build_plan_meta(
        module=module,
        sede_id=sede_id,
        semana_corte=semana_corte,
        horizonte_semanas=horizonte_semanas,
    )
    inv = inv_policy if inv_policy is not None else build_inv_policy(db=db)
    return {
        "meta": meta,
        "inv_policy": inv,
        "goal_lines": list(goal_lines or []),
        "vocabulary": CANONICAL_V2_VOCABULARY,
    }


def append_xlsx_meta_sheet(writer, meta: dict, inv_policy: dict | None = None, sheet_name: str = "_meta") -> None:
    """Agrega hoja auxiliar _meta en exportaciones .xlsx sin alterar hojas principales."""
    import pandas as pd

    rows = [{"clave": str(k), "valor": ", ".join(map(str, v)) if isinstance(v, list) else str(v)} for k, v in (meta or {}).items()]
    if isinstance(inv_policy, dict):
        for k, v in inv_policy.items():
            rows.append({"clave": f"inv_policy.{k}", "valor": str(v)})
    pd.DataFrame(rows).to_excel(writer, index=False, sheet_name=sheet_name)
