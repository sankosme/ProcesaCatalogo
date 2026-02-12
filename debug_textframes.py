"""Script de debug para analizar asignación de TextFrames a páginas"""
from zipfile import ZipFile
from lxml import etree

idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

try:
    with ZipFile(idml_path) as z:
        spreads = sorted([f for f in z.namelist() if f.startswith('Spreads/Spread_')])
        
        print(f"Spreads encontrados: {len(spreads)}")
        
        if not spreads:
            print("ERROR: No se encontraron spreads")
            exit(1)
        
        # Analizar primer spread
        first_spread = spreads[0]
        print(f"Analizando: {first_spread}\n")
        
        content = z.read(first_spread)
        tree = etree.fromstring(content)
        
        pages = tree.findall('.//Page')
        textframes = tree.findall('.//TextFrame')
        
        print(f"Total páginas: {len(pages)}")
        print(f"Total TextFrames: {len(textframes)}\n")
        
        # Analizar cada página
        for i, page in enumerate(pages):
            page_name = page.get('Name')
            page_transform = page.get('ItemTransform', '1 0 0 1 0 0')
            page_bounds = page.get('GeometricBounds', '0 0 0 0')
            
            # Parsear transform
            parts = page_transform.split()
            page_x = float(parts[4]) if len(parts) >= 5 else 0
            page_y = float(parts[5]) if len(parts) >= 6 else 0
            
            # Parsear bounds
            bounds_parts = [float(x) for x in page_bounds.split()]
            page_width = bounds_parts[3] - bounds_parts[1] if len(bounds_parts) >= 4 else 595
            page_height = bounds_parts[2] - bounds_parts[0] if len(bounds_parts) >= 2 else 842
            
            page_x_min = page_x
            page_x_max = page_x + page_width
            page_y_min = page_y
            page_y_max = page_y + page_height
            
            print(f"--- Página {i} (nombre '{page_name}') ---")
            print(f"  Transform: {page_transform}")
            print(f"  Posición: x={page_x:.1f}, y={page_y:.1f}")
            print(f"  Dimensiones: {page_width:.1f} x {page_height:.1f}")
            print(f"  Rango X: [{page_x_min:.1f}, {page_x_max:.1f}]")
            print(f"  Rango Y: [{page_y_min:.1f}, {page_y_max:.1f}]")
            
            # Contar TextFrames que caen en esta página
            count = 0
            margin = 50
            for tf in textframes:
                tf_transform = tf.get('ItemTransform', '1 0 0 1 0 0')
                tf_parts = tf_transform.split()
                tf_x = float(tf_parts[4]) if len(tf_parts) >= 5 else 0
                tf_y = float(tf_parts[5]) if len(tf_parts) >= 6 else 0
                
                if (page_x_min - margin <= tf_x <= page_x_max + margin and
                    page_y_min - margin <= tf_y <= page_y_max + margin):
                    count += 1
                    if count <= 3:  # Mostrar primeros 3
                        parent_story = tf.get('ParentStory', 'N/A')
                        print(f"    TF: x={tf_x:.1f}, y={tf_y:.1f}, Story={parent_story}")
            
            print(f"  Total TFs en página: {count}")
            print()

except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()

