import re

t =open('salida_pdf_json/page_016.json', encoding='utf-8').read()
ids = ['1243','1242','1241','1240','1239','1238']

for i, id_mod in enumerate(ids):
    inicio = t.find(id_mod)
    fin = t.find(ids[i+1]) if i+1<len(ids) else len(t)
    bloque = t[inicio:fin]
    anchos = set(m.group(1) for m in re.finditer(r'BP\s+(\d+)\s+\d+', bloque))
    print(f'{id_mod}: {len(anchos)} refs: {sorted(anchos, key=int)}')
