"""
Analizar cómo determinar a qué página pertenece cada Rectangle
"""
from zipfile import ZipFile
from lxml import etree
from pathlib import Path
import sys
sys.path.append('src/core')
from procesaCatalogo_Fase1 import parse_transform, parse_bounds

idml_path = Path('ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml')

print("=" * 80)
print("ANÁLISIS: Cómo vincular Rectangles a páginas")
print("=" * 80)

with ZipFile(idml_path) as z:
    # Buscar spread con página '21'
    spread_files = sorted([f for f in z.namelist() if f.startswith('Spreads/Spread_') and f.endswith('.xml')])
    
    target_spread = None
    for spread_file in spread_files:
        content = z.read(spread_file)
        root = etree.fromstring(content)
        pages = root.findall('.//Page')
        
        for page in pages:
            if page.get('Name') == '21':
                target_spread = spread_file
                break
        if target_spread:
            break
    
    content = z.read(target_spread)
    root = etree.fromstring(content)
    
    pages = root.findall('.//Page')
    rectangles = root.findall('.//Rectangle')
    
    print(f"\nSpread: {target_spread}")
    print(f"Páginas: {len(pages)}")
    print(f"Rectangles: {len(rectangles)}")
    
    # Analizar páginas
    print(f"\n{'='*80}")
    print("PÁGINAS EN EL SPREAD:")
    print(f"{'='*80}")
    
    page_info = []
    for i, page in enumerate(pages):
        name = page.get('Name', f'page_{i}')
        self_id = page.get('Self', '')
        transform = page.get('ItemTransform', '1 0 0 1 0 0')
        bounds_str = page.get('GeometricBounds', '0 0 0 0')
        
        x, y = parse_transform(transform)
        bounds = parse_bounds(bounds_str)
        width = bounds[3] - bounds[1] if len(bounds) >= 4 else 0
        height = bounds[2] - bounds[0] if len(bounds) >= 2 else 0
        
        x_min = x
        x_max = x + width
        y_min = y
        y_max = y + height
        
        page_info.append({
            'name': name,
            'self': self_id,
            'x_min': x_min,
            'x_max': x_max,
            'y_min': y_min,
            'y_max': y_max
        })
        
        print(f"\nPágina '{name}' (Self={self_id}):")
        print(f"  X: [{x_min:.1f}, {x_max:.1f}]")
        print(f"  Y: [{y_min:.1f}, {y_max:.1f}]")
    
    # Analizar Rectangles
    print(f"\n{'='*80}")
    print("RECTANGLES Y SU RELACIÓN CON PÁGINAS:")
    print(f"{'='*80}")
    
    # Contar por página
    counts = {p['name']: {'module': 0, 'abdef': 0, 'dentro': 0, 'fuera': 0} for p in page_info}
    counts['ninguna'] = {'module': 0, 'abdef': 0, 'dentro': 0, 'fuera': 0}
    
    for rect in rectangles:
        links = rect.findall('.//Link[@LinkResourceURI]')
        if not links:
            continue
        
        link = links[0]
        uri = link.get('LinkResourceURI', '')
        basename = uri.split('/')[-1]
        
        is_abdef = 'ABDEF' in basename or (basename[0].isalpha() and len(basename.split('_')[0]) <= 6)
        
        transform = rect.get('ItemTransform', '1 0 0 1 0 0')
        x, y = parse_transform(transform)
        
        # Ver en qué página cae
        margin = 1000  # Margin muy grande para capturar todo
        belongs_to = None
        
        for pinfo in page_info:
            if (pinfo['x_min'] - margin <= x <= pinfo['x_max'] + margin and
                pinfo['y_min'] - margin <= y <= pinfo['y_max'] + margin):
                belongs_to = pinfo['name']
                break
        
        if belongs_to:
            if is_abdef:
                counts[belongs_to]['abdef'] += 1
            else:
                counts[belongs_to]['module'] += 1
            
            # Sin margin
            strictly_inside = (pinfo['x_min'] <= x <= pinfo['x_max'] and
                              pinfo['y_min'] <= y <= pinfo['y_max'])
            if strictly_inside:
                counts[belongs_to]['dentro'] += 1
            else:
                counts[belongs_to]['fuera'] += 1
        else:
            if is_abdef:
                counts['ninguna']['abdef'] += 1
            else:
                counts['ninguna']['module'] += 1
    
    print(f"\nConteo con margin=1000:")
    for page_name, data in counts.items():
        if data['module'] + data['abdef'] > 0:
            print(f"\n  {page_name}:")
            print(f"    Módulos: {data['module']}")
            print(f"    ABDEF: {data['abdef']}")
            print(f"    Dentro área estricta: {data['dentro']}")
            print(f"    Fuera área (pero cerca): {data['fuera']}")
    
    # Mostrar rectangles ABDEF con sus coordenadas
    print(f"\n{'='*80}")
    print("LISTADO COMPLETO DE ABDEF:")
    print(f"{'='*80}")
    
    abdef_list = []
    for rect in rectangles:
        links = rect.findall('.//Link[@LinkResourceURI]')
        if not links:
            continue
        
        link = links[0]
        uri = link.get('LinkResourceURI', '')
        basename = uri.split('/')[-1]
        
        if 'ABDEF' in basename:
            transform = rect.get('ItemTransform', '1 0 0 1 0 0')
            bounds_str = rect.get('GeometricBounds', '0 0 0 0')
            x, y = parse_transform(transform)
            abdef_list.append((basename, x, y, bounds_str))
    
    print(f"\nTotal ABDEF: {len(abdef_list)}")
    print(f"\nOrdenados por Y:")
    for basename, x, y, bounds in sorted(abdef_list, key=lambda t: t[2]):
        print(f"  {basename:25s} | X={x:7.1f}, Y={y:7.1f} | bounds={bounds}")
