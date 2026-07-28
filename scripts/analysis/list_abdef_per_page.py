"""
Listar cuántos ABDEF tiene cada page_*.json
"""
import json
from pathlib import Path

output_dir = Path('output/json_fase1')
all_files = list(output_dir.glob('page_*.json'))
json_files = sorted([f for f in all_files if f.stem != 'page_mapping_idml'], 
                   key=lambda x: int(x.stem.split('_')[1]))

print("=" * 80)
print("ABDEF POR PÁGINA JSON")
print("=" * 80)

max_abdef_page = None
max_abdef_count = 0

for json_file in json_files:
    data = json.load(open(json_file, encoding='utf-8'))
    
    graphics = data.get('graphics', [])
    
    # Contar ABDEF
    abdef_count = sum(1 for g in graphics if 'ABDEF' in g['link_uri'])
    
    # Contar módulos
    module_count = sum(1 for g in graphics if g['link_uri'].split('/')[-1][0].isdigit())
    
    # Contar otros
    other_count = len(graphics) - abdef_count - module_count
    
    if abdef_count > max_abdef_count:
        max_abdef_count = abdef_count
        max_abdef_page = json_file.name
    
    if abdef_count > 0 or module_count >= 3:  # Mostrar páginas relevantes
        page_num = data.get('page_number', '?')
        spread_idx = data.get('spread_index', '?')
        page_idx = data.get('page_index', '?')
        
        print(f"\n{json_file.name} (InDesign page {page_num}, spread={spread_idx}, page_idx={page_idx}):")
        print(f"  Módulos: {module_count}, ABDEF: {abdef_count}, Otros: {other_count}, Total: {len(graphics)}")
        
        if abdef_count > 0:
            # Listar únicos
            unique_abdef = set(g['link_uri'].split('/')[-1] for g in graphics if 'ABDEF' in g['link_uri'])
            for basename in sorted(unique_abdef):
                count = sum(1 for g in graphics if basename in g['link_uri'])
                print(f"    - {basename} ({count}x)")

print(f"\n{'='*80}")
print(f"Página con más ABDEF: {max_abdef_page} ({max_abdef_count} instancias)")
print(f"{'='*80}")
