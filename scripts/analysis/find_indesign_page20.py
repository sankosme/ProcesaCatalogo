"""
Encontrar qué número de página JSON corresponde a la página 20 de InDesign.
"""
from zipfile import ZipFile
from lxml import etree

idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

print("Buscando página 20 de InDesign...")
print

()

global_page_num = 0

with ZipFile(idml_path) as z:
    spreads = sorted([f for f in z.namelist() if f.startswith('Spreads/Spread_') and f.endswith('.xml')])
    
    for spread_idx, spread_file in enumerate(spreads):
        content = z.read(spread_file)
        tree = etree.fromstring(content)
        pages = tree.findall('.//Page')
        
        for page_idx, page in enumerate(pages):
            global_page_num += 1
            page_name = page.get('Name', '')
            
            if page_name == '20':
                print(f"✅ ENCONTRADA!")
                print(f"   InDesign Page Name: {page_name}")
                print(f"   JSON page number: page_{global_page_num}.json")
                print(f"   Spread: {spread_file}")
                print(f"   Spread index: {spread_idx}")
                print(f"   Page index in spread: {page_idx}")
                exit(0)

print("❌ No se encontró página con Name='20'")
