"""
Diagnosticar por qué los EPS ABDEF no se capturan en page_20.json
"""
from zipfile import ZipFile
from lxml import etree
from pathlib import Path
import sys
sys.path.append('src/core')
from procesaCatalogo_Fase1 import parse_transform, parse_bounds

idml_path = Path('ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml')

print("=" * 80)
print("DIAGNÓSTICO: Por qué ABDEF no se captura en page_20.json")
print("=" * 80)

with ZipFile(idml_path) as z:
    # Listar spreads
    spread_files = sorted([f for f in z.namelist() if f.startswith('Spreads/Spread_') and f.endswith('.xml')])
    
    print(f"\nTotal spreads: {len(spread_files)}")
    
    # page_20.json corresponde a spread_index 9 según page_mapping_idml.json
    # pero eso es incorrecto según el usuario
    # Buscar qué spread tiene la página InDesign "21"
    
    print("\nBuscando página InDesign '21'...")
    
    target_spread = None
    target_page_elem = None
    target_spread_idx = None
    
    for spread_idx, spread_file in enumerate(spread_files):
        content = z.read(spread_file)
        root = etree.fromstring(content)
        pages = root.findall('.//Page')
        
        for page in pages:
            page_name = page.get('Name', '')
            if page_name == '21':
                target_spread = spread_file
                target_page_elem = page
                target_spread_idx = spread_idx
                print(f"✅ ENCONTRADA en {spread_file} (spread_index={spread_idx})")
                break
        
        if target_spread:
            break
    
    if not target_spread:
        print("❌ No se encontró página con Name='21'")
        exit(1)
    
    # Analizar este spread
    content = z.read(target_spread)
    root = etree.fromstring(content)
    
    print(f"\n🔍 Analizando {target_spread}")
    
    # Contar elementos
    rectangles = root.findall('.//Rectangle')
    print(f"  Total Rectangles: {len(rectangles)}")
    
    # Buscar Links
    all_links = root.findall('.//Link[@LinkResourceURI]')
    print(f"  Total Links: {len(all_links)}")
    
    # Filtrar ABDEF
    abdef_links = []
    for link in all_links:
        uri = link.get('LinkResourceURI', '')
        if 'ABDEF' in uri or ('_00_00_001.eps' in uri and uri.split('/')[-1][0].isalpha()):
            abdef_links.append(link)
    
    print(f"  Links ABDEF/plataforma: {len(abdef_links)}")
    
    # Filtrar módulos
    module_links = []
    for link in all_links:
        uri = link.get('LinkResourceURI', '')
        basename = uri.split('/')[-1]
        if basename[0].isdigit():
            module_links.append(link)
    
    print(f"  Links módulos: {len(module_links)}")
    
    # Ahora simular extract_graphics_for_page con página 21
    page = target_page_elem
    page_transform = page.get('ItemTransform', '1 0 0 1 0 0')
    page_x, page_y = parse_transform(page_transform)
    
    page_bounds_str = page.get('GeometricBounds', '0 0 0 0')
    page_bounds = parse_bounds(page_bounds_str)
    page_width = page_bounds[3] - page_bounds[1] if len(page_bounds) >= 4 else 595
    page_height = page_bounds[2] - page_bounds[0] if len(page_bounds) >= 2 else 842
    
    page_x_min = page_x
    page_x_max = page_x + page_width
    page_y_min = page_y
    page_y_max = page_y + page_height
    
    print(f"\n📄 Página InDesign '21':")
    print(f"  Transform: {page_transform}")
    print(f"  Position: ({page_x:.1f}, {page_y:.1f})")
    print(f"  Dimensions: {page_width:.1f} x {page_height:.1f}")
    print(f"  Área X: [{page_x_min:.1f}, {page_x_max:.1f}]")
    print(f"  Área Y: [{page_y_min:.1f}, {page_y_max:.1f}]")
    
    # Verificar cada Rectangle con Link
    margin = 50
    
    print(f"\n🔍 Filtrando Rectangles por área de página (margin={margin}):")
    
    abdef_in_page = 0
    module_in_page = 0
    abdef_out_page = 0
    module_out_page = 0
    
    for rect in rectangles:
        links = rect.findall('.//Link[@LinkResourceURI]')
        if not links:
            continue
        
        link = links[0]
        uri = link.get('LinkResourceURI', '')
        basename = uri.split('/')[-1]
        
        # Determinar tipo
        is_abdef = 'ABDEF' in basename or (basename[0].isalpha() and len(basename.split('_')[0]) <= 6)
        
        # Obtener posición del Rectangle
        item_transform = rect.get('ItemTransform', '1 0 0 1 0 0')
        elem_x, elem_y = parse_transform(item_transform)
        
        # Verificar si está dentro
        in_page = (page_x_min - margin <= elem_x <= page_x_max + margin and
                   page_y_min - margin <= elem_y <= page_y_max + margin)
        
        if is_abdef:
            if in_page:
                abdef_in_page += 1
                print(f"  ✅ {basename}: pos=({elem_x:.1f}, {elem_y:.1f}) DENTRO")
            else:
                abdef_out_page += 1
                print(f"  ❌ {basename}: pos=({elem_x:.1f}, {elem_y:.1f}) FUERA")
        else:
            if in_page:
                module_in_page += 1
            else:
                module_out_page += 1
    
    print(f"\n📊 RESUMEN:")
    print(f"  Módulos dentro: {module_in_page}")
    print(f"  Módulos fuera: {module_out_page}")
    print(f"  ABDEF dentro: {abdef_in_page}")
    print(f"  ABDEF fuera: {abdef_out_page}")
    
    print(f"\n{'='*80}")
    print("CONCLUSIÓN:")
    print(f"{'='*80}")
    
    if abdef_in_page > 0:
        print(f"✅ Hay {abdef_in_page} ABDEF que DEBERÍAN capturarse")
        print("El problema está en el código extract_graphics_for_page()")
    else:
        print(f"⚠️  NO hay ABDEF dentro del área de la página")
        print("El problema es el filtro de coordenadas o el cálculo de bounds")
