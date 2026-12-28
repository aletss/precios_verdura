import sqlite3, pandas as pd
c=sqlite3.connect('data/precios.sqlite')
print('antes', pd.read_sql_query("select count(*) n from observations where variety_quality is null",c).iloc[0]['n'])
c.execute("DELETE FROM observations WHERE variety_quality IS NULL")
c.commit()
d=pd.read_sql_query("""
select count(*) n_dup from (
  select source,date,product_canon,variety_quality,presentation_raw,origin_state,market,count(*) c
  from observations group by source,date,product_canon,variety_quality,presentation_raw,origin_state,market having c>1
)""",c)
print('duplicados llave natural:', d.iloc[0]['n_dup'])
print('total', pd.read_sql_query("select count(*) n_obs, min(date) min_d, max(date) max_d from observations",c).to_string(index=False))
