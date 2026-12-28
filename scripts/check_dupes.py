import sqlite3, pandas as pd
c=sqlite3.connect('data/precios.sqlite')
print(pd.read_sql_query("select count(*) n_obs, min(date) min_d, max(date) max_d, count(distinct product_canon) productos, count(distinct market) mercados, count(distinct variety_quality) variedades from observations",c).to_string(index=False))
d=pd.read_sql_query("""
select count(*) n_dup from (
  select source,date,product_canon,variety_quality,presentation_raw,origin_state,market,count(*) c
  from observations group by source,date,product_canon,variety_quality,presentation_raw,origin_state,market having c>1
)""",c)
print('duplicados llave natural:', d.iloc[0]['n_dup'])
print(pd.read_sql_query("select distinct variety_quality from observations where product_canon='limon'",c).to_string(index=False))
