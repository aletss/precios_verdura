from precios_verduras.pipeline.normalize import compute_price_per_kg, kg_per_unit, parse_price, slug


def test_parse_price():
    assert parse_price("$33.33") == 33.33
    assert parse_price("1,200.50") == 1200.50
    assert parse_price("-") is None
    assert parse_price(None) is None


def test_kg_per_unit():
    assert kg_per_unit("Kilogramo") == 1.0
    assert kg_per_unit("Caja de 13 kg") == 13.0
    assert kg_per_unit("Bolsa 500 g") == 0.5
    assert kg_per_unit("Manojo") is None


def test_compute_price_per_kg():
    assert compute_price_per_kg(37.5, "Kilogramo") == 37.5
    assert compute_price_per_kg(25.0, "Caja de 13 kg", price_is_per_kg=False) == 25.0 / 13.0
    assert compute_price_per_kg(25.0, "Manojo") is None


def test_slug():
    assert slug("Tomate Saladette") == "tomate_saladette"
