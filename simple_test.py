print("Iniciando...")
from zipfile import ZipFile
print("ZipFile importado")

try:
    print("Abriendo IDML...")
    with ZipFile('ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml') as z:
        print("IDML abierto")
        stories = [f for f in z.namelist() if f.startswith('Stories/Story_')]
        print(f"Stories: {len(stories)}")
except Exception as e:
    print(f"ERROR: {e}")
