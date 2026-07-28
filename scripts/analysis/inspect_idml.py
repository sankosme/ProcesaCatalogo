"""Script temporal para inspeccionar estructura IDML"""
from zipfile import ZipFile
from lxml import etree

idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

with ZipFile(idml_path) as z:
    # Listar TODOS los archivos
    all_files = z.namelist()
    print(f"Total archivos en IDML: {len(all_files)}\n")
    
    # Buscar archivos Spread
    spread_files = [f for f in all_files if 'Spread' in f and f.endswith('.xml')]
    print(f"Archivos con 'Spread': {len(spread_files)}")
    for f in spread_files[:5]:
        print(f"  {f}")
    print()
    
    # Listar Spreads (no MasterSpreads)
    spreads = sorted([f for f in all_files if f.startswith('Spreads/Spread_')])
    print(f"Total Spreads: {len(spreads)}\n")
    
    if spreads:
        # Inspeccionar primer spread
        first_spread = spreads[0]
        print(f"Inspeccionando: {first_spread}")
        
        content = z.read(first_spread)
        tree = etree.fromstring(content)
        
        # Contar elementos
        pages = tree.findall('.//Page')
        textframes = tree.findall('.//TextFrame')
        rectangles = tree.findall('.//Rectangle')
        
        print(f"  Páginas: {len(pages)}")
        print(f"  TextFrames: {len(textframes)}")
        print(f"  Rectangles: {len(rectangles)}")
        
        # Mostrar info de primer TextFrame si existe
        if textframes:
            tf = textframes[0]
            print(f"\n  Primer TextFrame:")
            print(f"    Self: {tf.get('Self', 'N/A')}")
            print(f"    ParentStory: {tf.get('ParentStory', 'N/A')}")
            print(f"    GeometricBounds: {tf.get('GeometricBounds', 'N/A')}")
            print(f"    ItemTransform: {tf.get('ItemTransform', 'N/A')}")
        
        # Mostrar info de primera página
        if pages:
            pg = pages[0]
            print(f"\n  Primera Página:")
            print(f"    Self: {pg.get('Self', 'N/A')}")
            print(f"    Name: {pg.get('Name', 'N/A')}")
            print(f"    GeometricBounds: {pg.get('GeometricBounds', 'N/A')}")
            
            # Ver si los TextFrames están dentro de Page o fuera
            textframes_in_page = pg.findall('.//TextFrame')
            print(f"    TextFrames dentro de <Page>: {len(textframes_in_page)}")
        
        # Segunda página
        if len(pages) > 1:
            pg2 = pages[1]
            print(f"\n  Segunda Página:")
            print(f"    Name: {pg2.get('Name', 'N/A')}")
            print(f"    GeometricBounds: {pg2.get('GeometricBounds', 'N/A')}")
        
        # Analizar distribución de TextFrames por coordenadas
        print(f"\n  Análisis de coordenadas de TextFrames:")
        for i, tf in enumerate(textframes[:5]):
            transform = tf.get('ItemTransform', '1 0 0 1 0 0')
            parts = transform.split()
            if len(parts) >= 6:
                x, y = float(parts[4]), float(parts[5])
                parent = tf.get('ParentStory', 'N/A')
                print(f"    TF {i}: x={x:.1f}, y={y:.1f}, Story={parent}")
        
        # Ver atributos de páginas para entender coordenadas
        print(f"\n  Atributos de páginas:")
        for i, pg in enumerate(pages):
            print(f"    Page {i} '{pg.get('Name')}':")
            print(f"      Self: {pg.get('Self')}")
            print(f"      GeometricBounds: {pg.get('GeometricBounds')}")
            # Buscar si hay ItemTransform o BindingLocation
            print(f"      ItemTransform: {pg.get('ItemTransform', 'N/A')}")
            print(f"      AppliedAlternateLayout: {pg.get('AppliedAlternateLayout', 'N/A')}")


