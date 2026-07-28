import json

# Verificar formato de page_number en varios archivos
test_files = ['page_1.json', 'page_2.json', 'page_20.json', 'page_21.json']

print("Verificando formato de page_number:")
print("="*60)

for filename in test_files:
    path = f'output/json_fase1/{filename}'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
            page_num = data.get('page_number', 'N/A')
            source = data.get('source_idml', 'N/A')
            print(f"{filename:20} -> page_number: '{page_num}'")
    except FileNotFoundError:
        print(f"{filename:20} -> No encontrado")
print("="*60)
