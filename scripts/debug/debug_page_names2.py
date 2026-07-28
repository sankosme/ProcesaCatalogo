from zipfile import ZipFile
from lxml import etree

# Buscar los atributos Name en elementos <Page> del IDML
idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

with ZipFile(idml_path) as z:
    # Revisar el primer spread completo
    spread_file = 'Spreads/Spread_ue6.xml'
    
    print(f"Analizando {spread_file}:")
    xml_content = z.read(spread_file)
    xml = etree.fromstring(xml_content)
    
    # Mostrar estructura básica
    print(f"\nRaíz: {xml.tag}")
    print(f"\nAtributos del spread:")
    for attr, val in xml.attrib.items():
        print(f"  {attr}={val}")
    
    # Buscar elementos Page sin namespace
    print(f"\nBuscando elementos Page (sin NS):")
    pages_no_ns = xml.findall('.//Page')
    print(f"  Encontrados: {len(pages_no_ns)}")
    
    # Buscar todos los elementos que contengan 'Page' en su nombre
    print(f"\nBuscando todos los elementos con 'Page' en el nombre:")
    for elem in xml.iter():
        if 'Page' in elem.tag:
            print(f"  Tag: {elem.tag}")
            for attr, val in elem.attrib.items():
                if 'Name' in attr or 'name' in attr:
                    print(f"    {attr}={val}")
