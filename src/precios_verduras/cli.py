from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from precios_verduras.config import ROOT, load_basket, load_markets, load_settings
from precios_verduras.pipeline.aggregate import export_csv
from precios_verduras.pipeline.publish import export_public_json
from precios_verduras.pipeline.storage import connect, max_observation_date, upsert_observations
from precios_verduras.sources.sniim import SniimClient, SniimConfig


def _sniim_client() -> SniimClient:
    s = load_settings()
    cfg = s.sniim
    return SniimClient(
        SniimConfig(
            base_url=cfg.get("base_url", SniimConfig.base_url),
            endpoint=cfg.get("endpoint", SniimConfig.endpoint),
            rate_limit_seconds=float(cfg.get("rate_limit_seconds", 1.0)),
            timeout_seconds=int(cfg.get("timeout_seconds", 30)),
            retries=int(cfg.get("retries", 3)),
            user_agent=str(cfg.get("user_agent", SniimConfig.user_agent)),
        )
    )


def cmd_daily(args: argparse.Namespace) -> int:
    settings = load_settings()
    end = date.today()
    if args.since_last:
        with connect(settings.sqlite_path) as conn:
            last = max_observation_date(conn, source=args.source)
        if last:
            start = date.fromisoformat(last)
            print(f"modo since-last: ultima fecha en DB={last} -> consultando desde {start.isoformat()} hasta {end.isoformat()}")
        else:
            start = end - timedelta(days=args.days)
            print(f"modo since-last: DB vacia -> usando ultimos {args.days} dias")
    else:
        start = end - timedelta(days=args.days)
    days = (end - start).days
    if not args.legacy and days <= 14:
        return _run_sniim_fast(start, end, settings.sqlite_path, limit_markets=args.limit_markets)
    return _run_sniim(start, end, settings.sqlite_path, limit_markets=args.limit_markets)


def cmd_backfill(args: argparse.Namespace) -> int:
    settings = load_settings()
    end = date.today()
    start = end - timedelta(days=args.days)
    return _run_sniim(start, end, settings.sqlite_path, limit_markets=args.limit_markets)


def _run_sniim_fast(start: date, end: date, db_path: Path, limit_markets: int | None = None) -> int:
    basket = load_basket()
    markets = load_markets()
    if limit_markets:
        markets = markets[:limit_markets]
    client = _sniim_client()
    total = 0
    client.prime_form()
    with connect(db_path) as conn:
        for m in markets:
            market_name = str(m.get("name") or "")
            if not market_name:
                continue
            try:
                rows = list(client.fetch_basket_fast(basket=basket, markets=[m], start=start, end=end))
                n = upsert_observations(conn, rows)
                total += n
                print(f"ok fast | {market_name} | rows={len(rows)} upserted~={n}")
            except Exception as exc:  # noqa: BLE001
                print(f"warn fast | {market_name} | {exc}")
    print(f"done total_changes={total} db={db_path}")
    return 0


def _run_sniim(start: date, end: date, db_path: Path, limit_markets: int | None = None) -> int:
    basket = load_basket()
    markets = load_markets()
    if limit_markets:
        markets = markets[:limit_markets]
    client = _sniim_client()
    total = 0
    with connect(db_path) as conn:
        for item in basket:
            canon = str(item.get("canonical") or "producto")
            for term in item.get("terms") or [canon]:
                for m in markets:
                    market_name = str(m.get("name") or "")
                    if not market_name:
                        continue
                    try:
                        rows = client.fetch_market_prices(
                            product_term=str(term),
                            market_name=market_name,
                            start=start,
                            end=end,
                            product_canon=canon,
                        )
                        n = upsert_observations(conn, rows)
                        total += n
                        print(f"ok {canon} | {term} | {market_name} | rows={len(rows)} upserted~={n}")
                    except Exception as exc:  # noqa: BLE001
                        print(f"warn {canon} | {term} | {market_name} | {exc}")
    print(f"done total_changes={total} db={db_path}")
    return 0


def cmd_aggregate(args: argparse.Namespace) -> int:
    settings = load_settings()
    with connect(settings.sqlite_path) as conn:
        out = export_csv(conn, args.period, settings.processed_dir)
    print(out)
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    # alias of aggregate for now
    return cmd_aggregate(args)


def cmd_publish(args: argparse.Namespace) -> int:
    settings = load_settings()
    markup = float(settings.raw.get("analysis", {}).get("public_price_markup", 1.35))
    out = Path(args.out) if args.out else (ROOT / "docs" / "data" / "resumen.json")
    if not out.is_absolute():
        out = (ROOT / out).resolve()
    with connect(settings.sqlite_path) as conn:
        written = export_public_json(conn, out, markup=markup, days=args.days)
    print(f"public JSON: {written} ({written.stat().st_size} bytes)")
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    client = _sniim_client()
    options = client.discover_options()
    # print a compact summary
    summary = {k: v[:5] for k, v in list(options.items())[:10]}
    print(json.dumps({"select_count": len(options), "sample": summary}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="precios-verduras")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("daily", help="Ingesta incremental (por defecto últimos 7 días)")
    d.add_argument("--source", default="sniim", choices=["sniim"])
    d.add_argument("--days", type=int, default=7)
    d.add_argument("--since-last", action="store_true", help="Consultar desde la última fecha guardada en la DB hasta hoy (rellena días faltantes)")
    d.add_argument("--limit-markets", type=int, default=None)
    d.add_argument("--legacy", action="store_true", help="Usar consulta por término/producto en vez de modo rápido")
    d.set_defaults(func=cmd_daily)

    b = sub.add_parser("backfill", help="Backfill histórico")
    b.add_argument("--source", default="sniim", choices=["sniim"])
    b.add_argument("--days", type=int, default=365)
    b.add_argument("--limit-markets", type=int, default=None)
    b.set_defaults(func=cmd_backfill)

    a = sub.add_parser("aggregate", help="Genera CSV agregado")
    a.add_argument("--period", choices=["day", "week", "month"], default="week")
    a.set_defaults(func=cmd_aggregate)

    e = sub.add_parser("export", help="Exporta CSV agregado (alias)")
    e.add_argument("--period", choices=["day", "week", "month"], default="week")
    e.set_defaults(func=cmd_export)

    pub = sub.add_parser("publish", help="Exporta JSON resumido para la pagina estatica")
    pub.add_argument("--out", default=None, help="Ruta de salida (defecto: docs/data/resumen.json)")
    pub.add_argument("--days", type=int, default=365)
    pub.set_defaults(func=cmd_publish)

    disc = sub.add_parser("discover-sniim", help="Muestra selects del formulario SNIIM (debug)")
    disc.set_defaults(func=cmd_discover)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
