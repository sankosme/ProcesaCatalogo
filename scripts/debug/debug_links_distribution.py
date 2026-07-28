"""
Script para inspeccionar distribución de Links en el IDML.
Busca específicamente dónde están los EPS de plataformas.
"""
from zipfile import ZipFile
from lxml import etree
import re

idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'


def extract_basename(uri):
    """Extrae basename del LinkResourceURI."""
    return uri.split('/')[-1]


def classify_eps(basename):
    """Clasifica un EPS."""
    if re.match(r'^\d{4}_\d{2}_\d{2}_\d{3}\.eps$', basename):
        return 'module'
    if re.match(r'^[A-F]+_\d{2}_\d{2}_\d{3}\.eps$', basename):
        return 'platform_identifier'
    return 'other'


def inspect_spread(z, filename):
    """Inspecciona un spread y extrae info deLinks."""
    content = z.read(filename)
    tree = etree.fromstring(content)
    
    results = {
        'filename': filename,
        'is_master': 'MasterSpread' in filename,
        'pages': len(tree.findall('.//Page')),
        'elements': {},
        'links': []
    }
    
    # Contar elementos
    for elem_type in ['Rectangle', 'Polygon', 'Oval', 'Group', 'GraphicLine', 'TextFrame']:
        elems = tree.findall(f'.//{elem_type}')
        results['elements'][elem_type] = len(elems)
    
    # Buscar TODOS los Links, analizando el elemento contenedor
    all_links = tree.findall('.//Link')
    
    for link in all_links:
        uri = link.get('LinkResourceURI', '')
        if not uri:
            continue
        
        basename = extract_basename(uri)
        
        # Encontrar el elemento padre del Link
        parent = link.getparent()
        parent_tag = parent.tag.split('}')[-1] if parent is not None else 'unknown'
        
        # Subir más en la jerarquía para ver el contenedor real
        container = parent
        depth = 0
        container_chain = []
        while container is not None and depth < 5:
            tag = container.tag.split('}')[-1]
            container_chain.append(tag)
            container = container.getparent()
            depth += 1
        
        results['links'].append({
            'uri': uri,
            'basename': basename,
            'type': classify_eps(basename),
            'parent_tag': parent_tag,
            'container_chain': ' > '.join(reversed(container_chain))
        })
    
    return results


print("=" * 80)
print("INSPECCIÓN DE LINKS EN IDML")
print("=" * 80)

with ZipFile(idml_path) as z:
    all_files = z.namelist()
    
    # Procesar Spreads regulares
    spreads = sorted([f for f in all_files if f.startswith('Spreads/Spread_') and f.endswith('.xml')])
    
    print(f"\n📄 SPREADS REGULARES: {len(spreads)}")
    print("-" * 80)
    
    module_eps = []
    platform_eps = []
    
    for spread_file in spreads:
        info = inspect_spread(z, spread_file)
        
        # Filtrar solo spreads con links
        if info['links']:
            print(f"\n{info['filename']} (Páginas: {info['pages']})")
            print(f"  Elementos: {', '.join([f'{k}={v}' for k, v in info['elements'].items() if v > 0])}")
            print(f"  Links encontrados: {len(info['links'])}")
            
            # Agrupar por tipo
            by_type = {}
            for link in info['links']:
                link_type = link['type']
                if link_type not in by_type:
                    by_type[link_type] = []
                by_type[link_type].append(link)
            
            for link_type, links in by_type.items():
                print(f"\n  {link_type}: {len(links)}")
                for link in links[:3]:  # Mostrar primeros 3
                    print(f"    - {link['basename']}")
                    print(f"      Parent: {link['parent_tag']}")
                    print(f"      Chain: {link['container_chain']}")
                if len(links) > 3:
                    print(f"    ... y {len(links) - 3} más")
                
                if link_type == 'module':
                    module_eps.extend(links)
                elif link_type == 'platform_identifier':
                    platform_eps.extend(links)
    
    # Procesar MasterSpreads
    master_spreads = sorted([f for f in all_files if f.startswith('Spreads/MasterSpread_') and f.endswith('.xml')])
    
    print(f"\n\n📐 MASTERSPREADS: {len(master_spreads)}")
    print("-" * 80)
    
    for spread_file in master_spreads:
        info = inspect_spread(z, spread_file)
        
        if info['links']:
            print(f"\n{info['filename']}")
            print(f"  Elementos: {', '.join([f'{k}={v}' for k, v in info['elements'].items() if v > 0])}")
            print(f"  Links encontrados: {len(info['links'])}")
            
            # Agrupar por tipo
            by_type = {}
            for link in info['links']:
                link_type = link['type']
                if link_type not in by_type:
                    by_type[link_type] = []
                by_type[link_type].append(link)
            
            for link_type, links in by_type.items():
                print(f"\n  {link_type}: {len(links)}")
                for link in links:  # Mostrar todos
                    print(f"    - {link['basename']}")
                    print(f"      Parent: {link['parent_tag']}")
                    print(f"      Chain: {link['container_chain']}")
                
                if link_type == 'module':
                    module_eps.extend(links)
                elif link_type == 'platform_identifier':
                    platform_eps.extend(links)

print("\n" + "=" * 80)
print("RESUMEN GLOBAL")
print("=" * 80)
print(f"Total EPS de módulos: {len(module_eps)}")
print(f"Total EPS de plataformas: {len(platform_eps)}")

if platform_eps:
    print(f"\n🎯 PLATAFORMAS ENCONTRADAS:")
    unique_platforms = set([link['basename'] for link in platform_eps])
    for basename in sorted(unique_platforms):
        count = sum(1 for link in platform_eps if link['basename'] == basename)
        print(f"  - {basename} ({count} instancias)")
else:
    print("\n⚠️  NO SE ENCONTRARON EPS DE PLATAFORMAS")
    print("Esto sugiere que:")
    print("  1. No existen en el IDML, o")
    print("  2. Están en una estructura diferente (no como Link), o")
    print("  3. El patrón de clasificación es incorrecto")
