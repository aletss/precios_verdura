import time
from datetime import date
from precios_verduras.config import load_basket, load_markets
from precios_verduras.sources.sniim import SniimClient

basket=load_basket(); markets=load_markets()[:5]
terms=[(str(i['canonical']), str(t)) for i in basket for t in (i.get('terms') or [i['canonical']])]
d=date(2026,12,24)
c=SniimClient()
reqs=[]
orig=c.session.request
def wrapped(method, url, **kw):
    t=time.time(); r=orig(method,url,**kw)
    reqs.append((method,len(r.content),time.time()-t))
    return r
c.session.request=wrapped
t0=time.time(); ok=err=rows=0
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    for canon,term in terms:
        for m in markets:
            try:
                rs=c.fetch_market_prices(product_term=term, market_name=m['name'], start=d, end=d, product_canon=canon)
                rows+=len(rs); ok+=1
            except Exception:
                err+=1
elapsed=time.time()-t0
print('dia=',d,'elapsed=%.1fs ok=%d err=%d filas=%d requests=%d' % (elapsed,ok,err,rows,len(reqs)))
print('descarga=%.2f MB (gross HTML), avg_req=%.2fs' % (sum(x[1] for x in reqs)/1e6, elapsed/len(reqs)))
