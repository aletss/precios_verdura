from datetime import date, timedelta
from precios_verduras.config import load_settings
from precios_verduras.pipeline.storage import connect, upsert_observations
from precios_verduras.pipeline.aggregate import export_csv
from precios_verduras.sources.sniim import SniimClient

s=load_settings()
c=SniimClient()
end=date.today(); start=end-timedelta(days=14)
market='DF: Central de Abasto de Iztapalapa DF'
items=[('aguacate','Aguacate Hass - Primera'),('jitomate','Tomate Saladette - Primera'),('cebolla','Cebolla Bola - Primera'),('limon','Limón sin semilla - Primera'),('platano','Plátano Tabasco - Primera')]
total=0
with connect(s.sqlite_path) as conn:
    for canon, term in items:
        try:
            rows=c.fetch_market_prices(product_term=term, market_name=market, start=start, end=end, product_canon=canon)
            n=upsert_observations(conn, rows)
            total+=len(rows)
            print(canon, 'rows=',len(rows), 'upserted=',n)
        except Exception as e:
            print('err', canon, e)
    for p in ('day','week','month'):
        out=export_csv(conn,p,s.processed_dir)
        print('exported', out)
print('total_rows=',total)
