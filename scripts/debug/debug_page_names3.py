from zipfile import ZipFile
from lxml import etree

# Buscar los atributos Name en elementos <Page> del IDML
idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

with ZipFile(idml_path) as z:
    # Listar spreads disponibles
    spread_files = [f for f in z.namelist() if f.startswith('Spreads/Spread_') and f.endswith('.xml')]
    
    print(f"Total spreads: {len(spread_files)}")
    print(f"Primeros 5: {spread_files[:5]}")
    
    # Analizar el primer spread
    if spread_files:
        spread_file = spread_files[0]
        print(f"\n{'='*60}")
        print(f"Analizando {spread_file}:")
        print(f"{'='*60}")
        
        xml_content = z.read(spread_file)
        xml = etree.fromstring(xml_content)
        
        # Mostrar estructura básica
        print(f"\nRaíz: {xml.tag}")
        
        # Buscar todos los elementos con 'Page' en su nombre
        print(f"\nElementos con 'Page' en el nombre:")
        for elem in xml.iter():
            if 'Page' in elem.tag:
                print(f"\n  Tag: {elem.tag}")
                # Mostrar todos los atributos
                for attr, val in list(elem.attrib.items())[:10]:  # Max 10 atributos
                    print(f"    {attr}={val}")
                break  # Solo el primero
