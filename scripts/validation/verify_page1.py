"""Verificar contenido de page_1.json (InDesign página 20)"""
import json
from pathlib import Path

page_1 = Path('output/json_fase1/page_1.json')

with open(page_1, 'r', encoding='utf-8') as f:
    data = json.load(f)

graphics = data.get('graphics', [])

print(f"📄 page_1.json (InDesign página 20)")
print(f"📊 Total graphics: {len(graphics)}")
print()

# Agrupar por tipo
modules = []
platforms = []
others = []

for g in graphics:
    basename = g['link_uri'].split('/')[-1]
    code = basename.split('_')[0]
    
    if code.isdigit():
        modules.append(basename)
    elif code.isalpha() and len(code) <= 6:
        platforms.append(basename)
    else:
        others.append(basename)

print(f"✅ MÓDULOS: {len(modules)}")
for m in set(modules):
    count = modules.count(m)
    print(f"   - {m} ({count}x)")

print(f"\n✅ PLATAFORMAS: {len(platforms)}")
for p in set(platforms):
    count = platforms.count(p)
    print(f"   - {p} ({count}x)")

if others:
    print(f"\n📋 OTROS: {len(others)}")
    for o in set(others):
        count = others.count(o)
        print(f"   - {o} ({count}x)")

print(f"\n{'='*60}")
print(f"TOTAL: {len(graphics)} EPS")
print(f"  - Módulos: {len(modules)}")
print(f"  - Plataformas: {len(platforms)}")
print(f"  - Otros: {len(others)}")
