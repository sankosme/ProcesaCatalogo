from zipfile import ZipFile
from lxml import etree

# Buscar los atributos Name en elementos <Page> del IDML
idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

with ZipFile(idml_path) as z:
    # Revisar varios spreads
    spread_files = [f for f in z.namelist() if f.startswith('Spreads/Spread_') and f.endswith('.xml')]
    
    for spread_file in spread_files[:3]:  # Solo primeros 3
        print(f"\n{spread_file}:")
        xml = etree.fromstring(z.read(spread_file))
        
        # Buscar elementos Page
        ns = {'idPkg': 'http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging',
              'aid': 'http://ns.adobe.com/AdobeInDesign/4.0/'}
        
        pages = xml.findall('.//aid:Page', ns)
        
        for i, page in enumerate(pages):
            name = page.get('Name', '???')
            print(f"  Page {i}: Name='{name}'")
