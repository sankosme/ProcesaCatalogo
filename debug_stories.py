"""Debug: verificar contenido de Stories"""
from zipfile import ZipFile
from lxml import etree

idml_path = 'ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml'

try:
    with ZipFile(idml_path) as z:
        # Listar archivos Story
        story_files = [f for f in z.namelist() if f.startswith('Stories/Story_')]
        print(f"Total Stories: {len(story_files)}\n")
        
        # Analizar primer Story
        if story_files:
            first_story = story_files[0]
            print(f"Analizando: {first_story}")
            
            content = z.read(first_story)
            tree = etree.fromstring(content)
            
            # Verificar ParagraphStyleRange
            para_ranges = tree.findall('.//ParagraphStyleRange')
            print(f"Total ParagraphStyleRange: {len(para_ranges)}\n")
            
            # Mostrar primer párrafo completo
            if para_ranges:
                pr = para_ranges[0]
                print("Primer ParagraphStyleRange:")
                print(f"  AppliedParagraphStyle: {pr.get('AppliedParagraphStyle', 'N/A')}")
                
                # Obtener todo el texto
                text_parts = []
                for elem in pr.iter():
                    if elem.tag == 'Content':
                        text_parts.append(elem.text or '')
                
                combined_text = ''.join(text_parts)
                print(f"  Texto extraído: '{combined_text[:100]}'")
                print(f"  Longitud: {len(combined_text)}")

except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()

