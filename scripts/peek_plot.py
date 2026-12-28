import sqlite3, pandas as pd
c=sqlite3.connect('data/precios.sqlite')
df=pd.read_sql_query("select date,product_canon,price_min_per_kg_mxn,price_freq_per_kg_mxn,price_max_per_kg_mxn from observations where price_freq_per_kg_mxn is not null",c)
g=df.groupby(['product_canon','date']).agg(n=('price_freq_per_kg_mxn','size'),med=('price_freq_per_kg_mxn','median'),lo=('price_min_per_kg_mxn','min'),hi=('price_max_per_kg_mxn','max')).reset_index()
for p in ['jitomate','aguacate','limon','cebolla']:
    d=g[g.product_canon==p]
    print(p,'dias=',len(d),'med_min=',round(d.med.min(),2),'med_max=',round(d.med.max(),2),'banda_max=',round(d.hi.max(),2))
