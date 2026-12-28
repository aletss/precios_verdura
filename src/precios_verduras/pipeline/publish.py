from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

PRODUCT_NAMES = {
    "aguacate": "🥑 Aguacate",
    "calabacita": "🥒 Calabacita",
    "cebolla": "🧅 Cebolla",
    "champinon": "🍄 Champiñón",
    "chile_jalapeno": "🌶️ Chile jalapeño",
    "chile_morron": "🫑 Chile morrón",
    "chile_serrano": "🌶️ Chile serrano",
    "cilantro": "🌿 Cilantro",
    "col": "🥬 Col",
    "coliflor": "🥦 Coliflor",
    "durazno": "🍑 Durazno",
    "espinaca": "🥬 Espinaca",
    "jitomate": "🍅 Jitomate",
    "lechuga": "🥬 Lechuga",
    "limon": "🍋 Limón",
    "mandarina": "🍊 Mandarina",
    "mango": "🥭 Mango",
    "manzana": "🍎 Manzana",
    "melon": "🍈 Melón",
    "naranja": "🍊 Naranja",
    "nopal": "🌵 Nopal",
    "papa": "🥔 Papa",
    "papaya": "🍈 Papaya",
    "pepino": "🥒 Pepino",
    "pera": "🍐 Pera",
    "platano": "🍌 Plátano",
    "zanahoria": "🥕 Zanahoria",
    "chayote": "🥔 Chayote",
    "ajo": "🧄 Ajo",
    "guayaba": "🍈 Guayaba",
    "camote": "🍠 Camote",
    "tomate_verde": "🟢 Tomate verde",
    "pina": "🍍 Piña",
    "sandia": "🍉 Sandía",
    "fresa": "🍓 Fresa",
    "jicama": "🥔 Jícama",
    "brocoli": "🥦 Brócoli",
    "toronja": "🍊 Toronja",
}

QUANTILES = {"p05": 0.05, "p25": 0.25, "p75": 0.75, "p95": 0.95}


def _round_or_none(value: float | None) -> float | None:
    if value is None or pd.isna(value):
        return None
    return round(float(value), 1)


def build_public_payload(
    conn: sqlite3.Connection,
    markup: float,
    days: int = 365,
    now: datetime | None = None,
) -> dict[str, Any]:
    df = pd.read_sql_query(
        """
        SELECT date, product_canon, price_freq_per_kg_mxn
        FROM observations
        WHERE price_freq_per_kg_mxn IS NOT NULL
        """,
        conn,
    )
    if df.empty:
        return {
            "updated_at": (now or datetime.now()).isoformat(timespec="seconds"),
            "last_date": None,
            "markup": markup,
            "dates": [],
            "products": [],
        }

    last = pd.to_datetime(df["date"]).max()
    cutoff = (last - timedelta(days=days - 1)).date().isoformat()
    df = df[df["date"] >= cutoff]
    if df.empty:
        return {
            "updated_at": (now or datetime.now()).isoformat(timespec="seconds"),
            "last_date": last.date().isoformat(),
            "markup": markup,
            "dates": [],
            "products": [],
        }

    dates = sorted(df["date"].unique().tolist())
    date_idx = {d: i for i, d in enumerate(dates)}

    grouped = df.groupby(["date", "product_canon"])["price_freq_per_kg_mxn"]
    agg = grouped.agg(
        med="median",
        p05=lambda s: s.quantile(QUANTILES["p05"]),
        p25=lambda s: s.quantile(QUANTILES["p25"]),
        p75=lambda s: s.quantile(QUANTILES["p75"]),
        p95=lambda s: s.quantile(QUANTILES["p95"]),
    ).reset_index()

    products: list[dict[str, Any]] = []
    for canon in sorted(agg["product_canon"].unique()):
        sub = agg[agg["product_canon"] == canon]
        series: dict[str, list[float | None]] = {
            "med": [None] * len(dates),
            "p05": [None] * len(dates),
            "p25": [None] * len(dates),
            "p75": [None] * len(dates),
            "p95": [None] * len(dates),
        }
        for _, row in sub.iterrows():
            i = date_idx[row["date"]]
            for key in series:
                series[key][i] = _round_or_none(row[key])
        products.append(
            {
                "id": canon,
                "name": PRODUCT_NAMES.get(canon, canon.replace("_", " ").title()),
                **series,
            }
        )

    return {
        "updated_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "last_date": dates[-1],
        "min_date": dates[0],
        "markup": markup,
        "dates": dates,
        "products": products,
    }


def export_public_json(
    conn: sqlite3.Connection,
    out_path: Path,
    markup: float = 1.35,
    days: int = 365,
    now: datetime | None = None,
) -> Path:
    payload = build_public_payload(conn, markup=markup, days=days, now=now)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out_path
