"""
Analizar MasterSpreads para encontrar EPS de plataformas.
"""
from zipfile import ZipFile
from lxml import etree
import re

idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'


def extract_basename(uri):
    return uri.split('/')[-1]


def classify_eps(basename):
    if re.match(r'^\d{4}_\d{2}_\d{2}_\d{3}\.eps$', basename):
        return 'module'
    if re.match(r'^[A-F]+_\d{2}_\d{2}_\d{3}\.eps$', basename):
        return 'platform_identifier'
    return 'other'


print("=" * 80)
print("ANÁLISIS DE MASTERSPREADS")
print("=" * 80)

with ZipFile(idml_path) as z:
    all_files = z.namelist()
    
    master_spreads = sorted([f for f in all_files if f.startswith('Spreads/MasterSpread_') and f.endswith('.xml')])
    
    print(f"\nTotal MasterSpreads: {len(master_spreads)}\n")
    
    all_platform_eps = []
    all_module_eps = []
    
    for ms_file in master_spreads:
        print(f"\n{ms_file}")
        print("-" * 80)
        
        content = z.read(ms_file)
        tree = etree.fromstring(content)
        
        # Contar elementos
        rectangles = tree.findall('.//Rectangle')
        groups = tree.findall('.//Group')
        all_links = tree.findall('.//Link')
        
        print(f"  Rectangles: {len(rectangles)}")
        print(f"  Groups: {len(groups)}")
        print(f"  Links: {len(all_links)}")
        
        # Analizar Links
        platform_eps = []
        module_eps = []
        other_eps = []
        
        for link in all_links:
            uri = link.get('LinkResourceURI', '')
            if not uri:
                continue
            
            basename = extract_basename(uri)
            eps_type = classify_eps(basename)
            
            if eps_type == 'platform_identifier':
                platform_eps.append(basename)
                all_platform_eps.append((ms_file, basename))
            elif eps_type == 'module':
                module_eps.append(basename)
                all_module_eps.append((ms_file, basename))
            else:
                other_eps.append(basename)
        
        if platform_eps or module_eps or other_eps:
            if module_eps:
                print(f"\n  Módulos: {len(module_eps)}")
                for eps in module_eps[:5]:
                    print(f"    - {eps}")
                
            if platform_eps:
                print(f"\n  Plataformas: {len(platform_eps)}")
                # Mostrar todas (asumo que hay pocas por MasterSpread)
                unique_platforms = sorted(set(platform_eps))
                for eps in unique_platforms:
                    count = platform_eps.count(eps)
                    print(f"    - {eps} ({count} instancias)")
            
            if other_eps:
                print(f"\n  Otros: {len(other_eps)}")
                for eps in other_eps[:3]:
                    print(f"    - {eps}")

print("\n" + "=" * 80)
print("RESUMEN")
print("=" * 80)
print(f"Total EPS de módulos en MasterSpreads: {len(all_module_eps)}")
print(f"Total EPS de plataformas en MasterSpreads: {len(all_platform_eps)}")

if all_platform_eps:
    print("\n🎯 PLATAFORMAS EN MASTERSPREADS:")
    unique = {}
    for ms_file, basename in all_platform_eps:
        if basename not in unique:
            unique[basename] = []
        unique[basename].append(ms_file)
    
    for basename in sorted(unique.keys()):
        ms_list = unique[basename]
        print(f"  {basename}: {len(ms_list)} instancias en {len(set(ms_list))} MasterSpreads")
