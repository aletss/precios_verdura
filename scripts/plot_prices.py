from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from precios_verduras.config import load_settings


COLORS = {"jitomate": "#c0392b", "aguacate": "#27ae60", "limon": "#d4ac0d", "cebolla": "#8e44ad"}
PUBLIC_COLOR = "#e67e22"


def load_series(db: Path, product: str) -> pd.DataFrame:
    conn = sqlite3.connect(str(db))
    try:
        df = pd.read_sql_query(
            """
            SELECT date, price_min_per_kg_mxn, price_freq_per_kg_mxn, price_max_per_kg_mxn
            FROM observations
            WHERE product_canon = ? AND price_freq_per_kg_mxn IS NOT NULL
            """,
            conn,
            params=(product,),
        )
    finally:
        conn.close()
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    daily = (
        df.groupby("date")
        .agg(
            mediana=("price_freq_per_kg_mxn", "median"),
            p05=("price_freq_per_kg_mxn", lambda s: s.quantile(0.05)),
            p25=("price_freq_per_kg_mxn", lambda s: s.quantile(0.25)),
            p75=("price_freq_per_kg_mxn", lambda s: s.quantile(0.75)),
            p95=("price_freq_per_kg_mxn", lambda s: s.quantile(0.95)),
            n=("price_freq_per_kg_mxn", "size"),
        )
        .sort_index()
    )
    return daily


def plot_product(daily: pd.DataFrame, product: str, out_dir: Path, markup: float) -> Path:
    color = COLORS.get(product, "#2980b9")
    publico = daily["mediana"] * markup
    fig, ax = plt.subplots(figsize=(14, 5.5))

    ax.fill_between(
        daily.index, daily["p05"] * markup, daily["p95"] * markup,
        color=PUBLIC_COLOR, alpha=0.10, linewidth=0, label="Estimación al público p05–p95 ($/kg)",
    )
    ax.fill_between(
        daily.index, daily["p05"], daily["p95"],
        color=color, alpha=0.15, linewidth=0, label="Rango mayoreo p05–p95 ($/kg)",
    )
    ax.fill_between(
        daily.index, daily["p25"], daily["p75"],
        color=color, alpha=0.30, linewidth=0, label="Rango intercuartílico (p25–p75)",
    )
    ax.plot(daily.index, daily["mediana"], color=color, linewidth=2, label="Mediana mayoreo ($/kg)")
    ax.plot(
        daily.index, publico, color=PUBLIC_COLOR, linewidth=2.2,
        label=f"Precio sugerido al público (~×{markup:.2f}, $/kg)",
    )

    ax.set_title(f"Distribución diaria de precio por kilo: {product}", fontsize=14, weight="bold")
    ax.set_xlabel("Día")
    ax.set_ylabel("Precio (MXN / kg)")
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.grid(alpha=0.25)
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper left", frameon=True)
    fig.autofmt_xdate()
    fig.tight_layout()

    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"precio_kg_{product}.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Gráficas de línea con sombra (distribución diaria MXN/kg)")
    p.add_argument("--db", default="data/precios.sqlite")
    p.add_argument("--out", default="data/processed/graficas")
    p.add_argument("--products", nargs="+", default=["jitomate", "aguacate"])
    default_markup = float(load_settings().raw.get("analysis", {}).get("public_price_markup", 1.5))
    p.add_argument("--markup", type=float, default=default_markup, help="Factor mayoreo -> precio sugerido al público")
    args = p.parse_args()

    out_dir = Path(args.out)
    for product in args.products:
        daily = load_series(Path(args.db), product)
        if daily.empty:
            print(f"{product}: sin datos")
            continue
        out = plot_product(daily, product, out_dir, args.markup)
        print(f"{product}: {len(daily)} días -> {out} (markup={args.markup:.2f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
