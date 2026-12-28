from datetime import date, timedelta
from precios_verduras.config import load_settings, load_markets
from precios_verduras.pipeline.storage import connect, upsert_observations
from precios_verduras.pipeline.aggregate import export_csv
from precios_verduras.sources.sniim import SniimClient
s=load_settings(); c=SniimClient()
end=date.today(); start=end-timedelta(days=30)
markets=load_markets()[:5]
items=[
 ('limon','Limón s/semilla - Primera'),
 ('limon','Limón c/semilla # 5 - Primera'),
 ('naranja','Naranja Valencia mediana - Primera'),
 ('naranja','Naranja Valencia grande - Primera'),
]
with connect(s.sqlite_path) as conn:
    for canon, term in items:
        for m in markets:
            market=m['name']
            try:
                rows=c.fetch_market_prices(product_term=term, market_name=market, start=start, end=end, product_canon=canon)
                n=upsert_observations(conn, rows)
                print('ok',canon,'|',term,'|',market,'| rows=',len(rows))
            except Exception as e:
                print('warn',canon,term,market,e)
    for p in ('day','week','month'):
        print('exported', export_csv(conn,p,s.processed_dir))
