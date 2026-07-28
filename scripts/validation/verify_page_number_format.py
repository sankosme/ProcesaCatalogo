"""
Verificación del formato de page_number después de la modificación.

El campo page_number ahora debe tener el formato "capítulo.página" donde:
- capítulo: primer número del nombre del archivo IDML (ej: "1.2 Módulos..." -> "1")
- página: atributo Name del elemento <Page> en el XML (ej: "20")
- Resultado: "1.20"
"""

import json
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / 'output' / 'json_fase1'

print("=" * 70)
print("VERIFICACIÓN: Formato page_number = 'capítulo.página'")
print("=" * 70)
print()

# Verificar todas las páginas
for page_num in range(1, 22):  # 21 páginas totales
    json_file = OUTPUT_DIR / f'page_{page_num}.json'
    
    if json_file.exists():
        with open(json_file, encoding='utf-8') as f:
            data = json.load(f)
            page_number = data.get('page_number', 'N/A')
            source_idml = data.get('source_idml', 'N/A')
            
            # Verificar formato
            if '.' in page_number:
                parts = page_number.split('.')
                if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                    status = '✅'
                else:
                    status = '❌'
            else:
                status = '❌'
            
            print(f"{status} page_{page_num:02d}.json -> page_number: '{page_number}' (fuente: {source_idml})")

print()
print("=" * 70)
print("Formato esperado: 'X.YY' donde X=capítulo (del nombre del IDML)")
print("                              YY=página (del atributo Name en XML)")
print("=" * 70)
