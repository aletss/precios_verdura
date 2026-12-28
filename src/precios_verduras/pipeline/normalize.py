from __future__ import annotations

import re
import unicodedata
from typing import Any

KG_RE = re.compile(r"(?P<num>\d+(?:[\.,]\d+)?)\s*kg", re.IGNORECASE)
G_RE = re.compile(r"(?P<num>\d+(?:[\.,]\d+)?)\s*g\b", re.IGNORECASE)


def norm_text(value: str | None) -> str | None:
    if value is None:
        return None
    v = unicodedata.normalize("NFKC", value).strip()
    v = re.sub(r"\s+", " ", v)
    return v or None


def slug(value: str) -> str:
    v = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    v = re.sub(r"[^a-zA-Z0-9]+", "_", v.lower()).strip("_")
    return v or "unknown"


def parse_price(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s in {"-", "NA", "N/D", "S/D"}:
        return None
    s = s.replace("$", "").replace(",", "").replace(" ", "")
    try:
        n = float(s)
    except ValueError:
        return None
    return n if n > 0 else None


def kg_per_unit(presentation: str | None) -> float | None:
    if not presentation:
        return None
    p = presentation.lower()
    if "kilogramo" in p or p.strip() == "kg":
        return 1.0
    m = KG_RE.search(p)
    if m:
        return float(m.group("num").replace(",", "."))
    m = G_RE.search(p)
    if m:
        return float(m.group("num").replace(",", ".")) / 1000.0
    return None


def compute_price_per_kg(
    price: float | None,
    presentation: str | None,
    *,
    price_is_per_kg: bool | None = None,
) -> float | None:
    """Return MXN/kg when derivable.

    SNIIM frutas/hortalizas reporta precios por presentación comercial; si la
    presentación trae peso en kg, se normaliza a MXN/kg.
    """
    if price is None:
        return None
    p = (presentation or "").lower()
    if price_is_per_kg is True:
        return price
    kgu = kg_per_unit(presentation)
    if kgu and kgu > 0:
        # SNIIM: precio por presentación comercial -> dividir por kg de la presentación
        return price / kgu
    if "kilogramo" in p or p.strip() == "kg":
        return price
    return None
