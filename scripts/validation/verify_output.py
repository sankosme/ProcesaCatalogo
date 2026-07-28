import json

with open('output/json_fase1/page_3.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print(f"Total graphics: {len(data['graphics'])}")
print(f"Total paragraphs: {len(data['text']['paragraphs'])}")
print(f"Text raw length: {len(data['text']['raw'])}")
print()

# Mostrar primeros 5 links de gráficos
print("Primeros links EPS:")
for g in data['graphics'][:5]:
    filename = g['link_uri'].split('/')[-1]
    print(f"  {filename}")
    
# Verificar patron de plataformas en nombres de archivos
print("\nPatrones de plataformas encontrados:")
eps_names = [g['link_uri'].split('/')[-1] for g in data['graphics']]
for name in set(eps_names[:10]):
    if '_' in name:
        prefix = name.split('_')[0]
        print(f"  {name} -> plataformas: {''.join(sorted(set(prefix)))}")
