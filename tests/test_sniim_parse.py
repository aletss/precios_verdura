from datetime import date
from pathlib import Path

from precios_verduras.sources.sniim import parse_results_html


def test_parse_results_html_fixture():
    html = Path("tests/fixture_sniim.html").read_text(encoding="utf-8")
    rows = parse_results_html(
        html,
        source_url="https://example.test/sniim",
        default_market="DF: Central de Abasto de Iztapalapa DF",
        product_canon="jitomate",
    )
    assert len(rows) == 2
    r = rows[0]
    assert r.source == "sniim"
    assert r.date.isoformat() == "2026-04-15"
    assert r.product_canon == "jitomate"
    assert r.presentation_raw == "Kilogramo"
    assert r.origin_state == "Puebla"
    assert r.price_min_mxn == 33.33
    assert r.price_max_mxn == 43.33
    assert r.price_freq_mxn == 37.50
    assert r.price_per_kg_mxn == 37.50
    assert r.market == "DF: Central de Abasto de Iztapalapa DF"


def test_parse_all_products_single_day_no_fecha_column():
    html = """
    <table>
      <tr><td>Producto</td><td>Calidad</td><td>Presentación</td><td>Origen</td><td>Precio Mín</td><td>Precio Max</td><td>Precio Frec</td><td>Obs.</td></tr>
      <tr><td>Frutas</td></tr>
      <tr><td>Aguacate Hass</td><td>Primera</td><td>Caja de 9 kg.</td><td>Michoacán</td><td>290.00</td><td>340.00</td><td>310.00</td><td></td></tr>
    </table>
    """
    rows = parse_results_html(
        html,
        source_url="https://example.test/sniim",
        default_market="DF: Central de Abasto de Iztapalapa DF",
        default_date=date(2026, 12, 24),
    )
    assert len(rows) == 1
    r = rows[0]
    assert r.date == date(2026, 12, 24)
    assert r.product_raw == "Aguacate Hass"
    assert r.variety_quality == "Primera"
    assert r.price_freq_mxn == 310.0
    assert r.price_freq_per_kg_mxn == 310.0 / 9
