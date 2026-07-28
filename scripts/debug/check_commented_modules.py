import json

path = 'output/json_fase2/catalogo_fase2.json'
d = json.load(open(path, encoding='utf-8'))
mods = {m['id_modulo']: m for m in d['modules']}
check_ids = [1311, 1528, 1536, 1537, 1612, 1614, 1618, 1622]

for mid in check_ids:
    m = mods.get(mid)
    if not m:
        print(f'\nMID {mid}: MISSING')
        continue
    c = m['configuraciones'][0] if m.get('configuraciones') else {}
    tc = c.get('texto_clasificado', {})
    print(f'\nMID {mid}')
    print('  descripcion_base =', tc.get('descripcion_base'))
    print('  componentes =', tc.get('componentes'))
    print('  restricciones =', tc.get('restricciones'))
    print('  frente_puerta =', tc.get('frente_puerta'))

issues = []


def values(mid, cat):
    if mid not in mods or not mods[mid].get('configuraciones'):
        return []
    return mods[mid]['configuraciones'][0].get('texto_clasificado', {}).get(cat, [])


def has(mid, cat, substr):
    return any(substr in x for x in values(mid, cat))


def not_has(mid, cat, substr):
    return all(substr not in x for x in values(mid, cat))

if 1311 in mods:
    if not has(1311, 'componentes', '1 Frente extraíble H84 con herraje portabotellas'):
        issues.append('1311: falta componente fusionado herraje portabotellas')

if 1528 in mods:
    if not has(1528, 'componentes', '1 Gaveta H48 con gaveta interior'):
        issues.append('1528: falta fusión de "gaveta interior"')

if 1536 in mods:
    if not has(1536, 'descripcion_base', 'Pr 60'):
        issues.append('1536: descripcion_base no es Pr 60')
    if not not_has(1536, 'componentes', 'Pr 60'):
        issues.append('1536: componentes contiene Pr 60 (solape)')

if 1537 in mods:
    if not has(1537, 'descripcion_base', 'Pr 65'):
        issues.append('1537: descripcion_base no es Pr 65')
    if not not_has(1537, 'componentes', 'Pr 55'):
        issues.append('1537: componentes contiene Pr 55 (solape)')

if 1612 in mods:
    if not has(1612, 'componentes', 'Puertas entrantes H84'):
        issues.append('1612: falta "Puertas entrantes H84"')
    if not not_has(1612, 'componentes', '2 Puertas H84'):
        issues.append('1612: arrastra "2 Puertas H84" de otro módulo')

if 1614 in mods:
    if not has(1614, 'componentes', '2 Estantes regulables'):
        issues.append('1614: falta "2 Estantes regulables"')

if 1618 in mods:
    if not has(1618, 'restricciones', 'Ancho 123 cm solo disponible con tiradores'):
        issues.append('1618: restricción principal no fusionada')

if 1622 in mods:
    if not has(1622, 'componentes', '2 Puertas H84'):
        issues.append('1622: falta "2 Puertas H84"')

print('\n=== RESUMEN ===')
if issues:
    print('PENDIENTES:', len(issues))
    for item in issues:
        print('-', item)
else:
    print('TODOS LOS MÓDULOS COMENTADOS: OK')
