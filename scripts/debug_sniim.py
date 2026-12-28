from datetime import date, timedelta
from pathlib import Path
import re
from bs4 import BeautifulSoup
from precios_verduras.sources.sniim import SniimClient

c = SniimClient()
end = date.today()
start = end - timedelta(days=7)
soup = c.fetch_form()
form = soup.find("form")
action = form.get("action") or c.url
from urllib.parse import urljoin
post_url = urljoin(c.url, action)
data = {}
for inp in soup.select("input[type=hidden][name]"):
    data[inp["name"]] = inp.get("value", "")

def find_name(fragment):
    for tag in soup.find_all(["select", "input"]):
        name = tag.get("name")
        if name and fragment.lower() in name.lower():
            return name
    return None

prod_name = find_name("Producto")
mkt_name = find_name("Destino")
print('prod_name', prod_name, 'mkt_name', mkt_name)
prod_val = c._select_value(soup, prod_name, 'Aguacate Hass - Primera')
mkt_val = c._select_value(soup, mkt_name, 'DF: Central de Abasto de Iztapalapa DF')
print('prod_val', prod_val, 'mkt_val', mkt_val)
data[prod_name]=prod_val
data[mkt_name]=mkt_val
# dates
for frag, val in [("FechaIni", start.strftime("%d/%m/%Y")), ("FechaInicio", start.strftime("%d/%m/%Y")), ("FechaFin", end.strftime("%d/%m/%Y")), ("FechaFinal", end.strftime("%d/%m/%Y"))]:
    for key in list(data.keys()):
        if frag.lower() in key.lower():
            data[key]=val
    inp=soup.find('input', attrs={'name': re.compile(frag, re.I)})
    if inp and inp.get('name'):
        data[inp['name']]=val

btn = soup.find("input", attrs={"type": re.compile("submit|image", re.I), "name": re.compile("Consultar|Buscar|btnBuscar", re.I)})
if btn and btn.get('name'):
    name=btn['name']
    data[name]=btn.get('value','Consultar')
    if (btn.get('type') or '').lower()=='image':
        data[f"{name}.x"]='1'
        data[f"{name}.y"]='1'
print('post_url', post_url)
print('has viewstate', '__VIEWSTATE' in data)
print('btn used', btn.get('name') if btn else None)
# show keys containing fecha/btn/prod/dest
for k in sorted(data.keys()):
    if any(x in k.lower() for x in ['prod','dest','fecha','btn','event','viewstate']):
        v=data[k]
        print('FIELD', k, '=', str(v)[:60])

resp = c._post(post_url, data)
Path('data/raw_debug_sniim.html').parent.mkdir(parents=True, exist_ok=True)
Path('data/raw_debug_sniim.html').write_text(resp.text, encoding='utf-8')
print('status', resp.status_code, 'len', len(resp.text))
# check table
from precios_verduras.sources.sniim import parse_results_html
rows=parse_results_html(resp.text, source_url=post_url, default_market='DF: Central de Abasto de Iztapalapa DF', product_canon='aguacate')
print('parsed rows', len(rows))
# show tables
from bs4 import BeautifulSoup as BS
bs=BS(resp.text,'lxml')
for i,t in enumerate(bs.find_all('table')):
    hs=[th.get_text(' ',strip=True) for th in t.find_all('th')]
    if hs:
        print('table',i,'headers',hs[:8], 'trs', len(t.find_all('tr')))
