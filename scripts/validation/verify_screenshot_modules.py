"""
Script de verificación rápida para módulos del pantallazo.

Verifica que los módulos 1169, 1116, 1133, 1132, 1131 estén
correctamente extraídos con sus precios del pantallazo.
"""

import json
from pathlib import Path


def verify_screenshot_modules():
    """Verifica módulos del pantallazo."""
    
    # Cargar JSON de salida
    output_file = Path(__file__).parent / 'output' / 'json_fase2' / 'catalogo_fase2.json'
    
    if not output_file.exists():
        print(f"ERROR: No se encontró {output_file}")
        print("Ejecuta primero: python procesaCatalogo_Fase2.py")
        return
    
    with open(output_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    modules = {m['id_modulo']: m for m in data['modules']}
    
    # Módulos del pantallazo
    screenshot_modules = [1169, 1116, 1133, 1132, 1131]
    
    print("="*70)
    print("VERIFICACIÓN DE MÓDULOS DEL PANTALLAZO")
    print("="*70)
    
    for mid in screenshot_modules:
        if mid not in modules:
            print(f"\n✗ MÓDULO {mid}: NO ENCONTRADO")
            continue
        
        module = modules[mid]
        config = module['configuraciones'][0]
        
        print(f"\n✓ MÓDULO {mid}: {module['titulo_seccion']}")
        print(f"  Descripción: {' '.join(config['descripcion'])}")
        print(f"  Frente: {config['frente']}")
        print(f"  Variantes: {len(config['variantes'])}")
        
        # Mostrar primera variante con precios
        if config['variantes']:
            v = config['variantes'][0]
            ref = v['referencia']
            ancho = v.get('ancho_cm', '?')
            precios = v['precios']
            
            print(f"  Primera variante: {ref} (ancho: {ancho} cm)")
            print(f"    Precios grupos 1-9: {', '.join(str(precios[str(i)]) for i in range(1, 10))}")
    
    print("\n" + "="*70)
    print("VERIFICACIÓN CONTRA PANTALLAZO")
    print("="*70)
    
    # Verificar precios específicos del pantallazo
    checks = [
        (1169, 0, '1', 200, "BF 45 84 G26 grupo 1"),
        (1169, 0, '9', 343, "BF 45 84 G26 grupo 9"),
        (1133, 0, '1', 352, "BF 90 84 G grupo 1"),
        (1133, 0, '2', 371, "BF 90 84 G grupo 2"),
    ]
    
    all_ok = True
    for mid, var_idx, grupo, expected, desc in checks:
        if mid in modules:
            variante = modules[mid]['configuraciones'][0]['variantes'][var_idx]
            actual = variante['precios'][grupo]
            
            if actual == expected:
                print(f"✓ {desc}: {actual} (correcto)")
            else:
                print(f"✗ {desc}: {actual} (esperado: {expected})")
                all_ok = False
    
    print("\n" + "="*70)
    if all_ok:
        print("✓ TODOS LOS PRECIOS COINCIDEN CON EL PANTALLAZO")
    else:
        print("✗ HAY DISCREPANCIAS CON EL PANTALLAZO")
    print("="*70 + "\n")


if __name__ == '__main__':
    verify_screenshot_modules()
