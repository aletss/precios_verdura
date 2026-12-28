import time, sqlite3
from datetime import date, timedelta
from precios_verduras.config import load_basket, load_markets
from precios_verduras.sources.sniim import SniimClient

basket=load_basket(); markets=load_markets()[:5]
terms=[(str(i['canonical']), str(t)) for i in basket for t in (i.get('terms') or [i['canonical']])]
print('productos=',len(basket),'terminos=',len(terms),'mercados=',len(markets),'combinaciones=',len(terms)*len(markets))

c=SniimClient()
# instrument session to count requests and bytes
reqs=[]
orig=c.session.request
def wrapped(method, url, **kw):
    t=time.time(); r=orig(method,url,**kw)
    reqs.append((method,url,len(r.content),time.time()-t))
    return r
c.session.request=wrapped

start=date.today()-timedelta(days=1); end=date.today()
t0=time.time()
ok=0; err=0; rows=0
with __import__('contextlib').redirect_stdout(__import__('io').StringIO()):
    for canon,term in terms:
        for m in markets:
            try:
                rs=c.fetch_market_prices(product_term=term, market_name=m['name'], start=start, end=end, product_canon=canon)
                rows+=len(rs); ok+=1
            except Exception:
                err+=1
elapsed=time.time()-t0
print('elapsed=%.1fs ok=%d err=%d rows=%d requests=%d' % (elapsed,ok,err,rows,len(reqs)))
tot=sum(x[2] for x in reqs)
print('bytes_descargados=%.2f MB  avg_resp=%.1f KB  avg_req=%.2fs' % (tot/1e6, tot/len(reqs)/1e3, elapsed/len(reqs)))
print('GETs=%d POSTs=%d' % (sum(1 for x in reqs if x[0]=='GET'), sum(1 for x in reqs if x[0]=='POST')))
