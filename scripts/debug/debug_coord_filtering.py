"""
Script para analizar por qué los EPS de plataforma no se extraen.
Compara lo que encuentra el inspector vs lo que el extractor procesa.
"""
from zipfile import ZipFile
from lxml import etree
import sys
sys.path.append('src/core')
from procesaCatalogo_Fase1 import parse_transform, parse_bounds

idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'


def extract_basename(uri):
    """Extrae basename del LinkResourceURI."""
    return uri.split('/')[-1]


# Enfocarnos en Spread_u15ab52.xml que contiene la página global 20
# (spread_index=9, page_index=1 según page_mapping_idml.json)
target_spread = 'Spreads/Spread_u15ab52.xml'
target_page_index = 1  # Segunda página del spread

print("=" * 80)
print(f"ANÁLISIS DETALLADO: {target_spread}")
print("=" * 80)

with ZipFile(idml_path) as z:
    content = z.read(target_spread)
    tree = etree.fromstring(content)
    
    # Obtener información de las páginas
    pages = tree.findall('.//Page')
    print(f"\nPáginas en spread: {len(pages)}\n")
    
    for i, page in enumerate(pages):
        page_name = page.get('Name', f'page_{i}')
        page_transform = page.get('ItemTransform', '1 0 0 1 0 0')
        page_bounds = page.get('GeometricBounds', '0 0 0 0')
        
        page_x, page_y = parse_transform(page_transform)
        bounds = parse_bounds(page_bounds)
        page_width = bounds[3] - bounds[1] if len(bounds) >= 4 else 595
        page_height = bounds[2] - bounds[0] if len(bounds) >= 2 else 842
        
        page_x_min = page_x
        page_x_max = page_x + page_width
        page_y_min = page_y
        page_y_max = page_y + page_height
        
        print(f"Página {page_name}:")
        print(f"  Transform: {page_transform}")
        print(f"  Position: ({page_x}, {page_y})")
        print(f"  Bounds: {page_bounds}")
        print(f"  Dimensions: {page_width} x {page_height}")
        print(f"  Area: X=[{page_x_min}, {page_x_max}], Y=[{page_y_min}, {page_y_max}]")
        print()
    
    # Obtener todos los Rectangles con Links
    rectangles = tree.findall('.//Rectangle')
    print(f"Total Rectangles en spread: {len(rectangles)}\n")
    
    # Analizar cada Rectangle que tenga Links
    module_in_target = []
    platform_in_target = []
    module_outside_target = []
    platform_outside_target = []
    
    margin = 50
    
    # Página objetivo es page_index 1 (segunda página del spread)
    if len(pages) <= target_page_index:
        print(f"ERROR: El spread solo tiene {len(pages)} páginas, no se puede acceder a index {target_page_index}")
        sys.exit(1)
    
    target_page = pages[target_page_index]
    page_name = target_page.get('Name', f'page_{target_page_index}')
    page_transform = target_page.get('ItemTransform', '1 0 0 1 0 0')
    page_bounds = target_page.get('GeometricBounds', '0 0 0 0')
    page_x, page_y = parse_transform(page_transform)
    bounds = parse_bounds(page_bounds)
    page_width = bounds[3] - bounds[1] if len(bounds) >= 4 else 595
    page_height = bounds[2] - bounds[0] if len(bounds) >= 2 else 842
    page_x_min = page_x
    page_x_max = page_x + page_width
    page_y_min = page_y
    page_y_max = page_y + page_height
    
    print(f"Filtro para página {page_name} (page_index={target_page_index}):")
    print(f"  X: [{page_x_min - margin}, {page_x_max + margin}]")
    print(f"  Y: [{page_y_min - margin}, {page_y_max + margin}]")
    print()
    
    for rect in rectangles:
        links = rect.findall('.//Link')
        if not links:
            continue
        
        item_transform = rect.get('ItemTransform', '1 0 0 1 0 0')
        elem_x, elem_y = parse_transform(item_transform)
        rect_bounds = rect.get('GeometricBounds', '0 0 0 0')
        
        for link in links:
            uri = link.get('LinkResourceURI', '')
            if not uri:
                continue
            
            basename = extract_basename(uri)
            
            # Determinar tipo
            is_module = basename.split('_')[0].isdigit()
            is_platform = basename[0].isalpha() and len(basename.split('_')[0]) <= 6
            
            # Verificar si está en página objetivo
            in_page = (page_x_min - margin <= elem_x <= page_x_max + margin and
                      page_y_min - margin <= elem_y <= page_y_max + margin)
            
            info = {
                'basename': basename,
                'x': elem_x,
                'y': elem_y,
                'transform': item_transform,
                'rect_bounds': rect_bounds,
                'in_page': in_page
            }
            
            if is_module and in_page:
                module_in_target.append(info)
            elif is_module and not in_page:
                module_outside_target.append(info)
            elif is_platform and in_page:
                platform_in_target.append(info)
            elif is_platform and not in_page:
                platform_outside_target.append(info)
    
    print("=" * 80)
    print("RESULTADOS DE FILTRADO")
    print("=" * 80)
    
    print(f"\n✅ MÓDULOS DENTRO DE PÁGINA {page_name}: {len(module_in_target)}")
    for info in module_in_target:
        print(f"  - {info['basename']:30} pos=({info['x']:.1f}, {info['y']:.1f})")
    
    print(f"\n❌ MÓDULOS FUERA DE PÁGINA {page_name}: {len(module_outside_target)}")
    for info in module_outside_target[:3]:
        print(f"  - {info['basename']:30} pos=({info['x']:.1f}, {info['y']:.1f})")
    
    print(f"\n✅ PLATAFORMAS DENTRO DE PÁGINA {page_name}: {len(platform_in_target)}")
    for info in platform_in_target:
        print(f"  - {info['basename']:30} pos=({info['x']:.1f}, {info['y']:.1f})")
    
    print(f"\n❌ PLATAFORMAS FUERA DE PÁGINA {page_name}: {len(platform_outside_target)}")
    for info in platform_outside_target[:3]:
        print(f"  - {info['basename']:30} pos=({info['x']:.1f}, {info['y']:.1f})")
    
    print("\n" + "=" * 80)
    print("CONCLUSIÓN")
    print("=" * 80)
    
    if len(platform_in_target) > 0:
        print(f"✅ PLATAFORMAS ENCONTRADAS: {len(platform_in_target)}")
        print("El problema NO es el filtro de coordenadas.")
        print("El problema debe estar en el procesador de Fase 1.")
    else:
        print(f"⚠️  NO SE ENCONTRARON PLATAFORMAS EN PÁGINA {page_name}")
        print(f"Todas las {len(platform_outside_target)} plataformas están fuera del área.")
        print("El problema ES el filtro de coordenadas o el cálculo de bounds.")
