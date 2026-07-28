from zipfile import ZipFile
from lxml import etree

# Buscar todos los valores de Name en elementos <Page>
idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

with ZipFile(idml_path) as z:
    spread_files = [f for f in z.namelist() if f.startswith('Spreads/Spread_') and f.endswith('.xml')]
    
    print(f"Total spreads: {len(spread_files)}\n")
    print("Name de páginas en cada spread:")
    print("="*60)
    
    all_names = []
    
    for spread_file in spread_files:
        xml = etree.fromstring(z.read(spread_file))
        
        # Buscar elementos Page con cualquier tag que termine en 'Page'
        pages = [elem for elem in xml.iter() if elem.tag.endswith('Page')]
        
        names = [p.get('Name', '???') for p in pages if 'Spread' not in p.tag]
        if names:
            print(f"{spread_file:35} -> {names}")
            all_names.extend(names)
    
    print("\n" + "="*60)
    print(f"\nTodos los Name encontrados ({len(all_names)}):")
    print(sorted(all_names, key=lambda x: (len(x), x)))
