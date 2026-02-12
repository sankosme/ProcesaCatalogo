from zipfile import ZipFile
from lxml import etree

with ZipFile('ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml') as z:
    story_files = [f for f in z.namelist() if f.startswith('Stories/Story_')]
    story_ids = {sf.replace('Stories/Story_', '').replace('.xml', '') for sf in story_files}
    
    print(f"Story IDs: {len(story_ids)}")
    
    spreads = sorted([f for f in z.namelist() if f.startswith('Spreads/Spread_')])
    tree = etree.fromstring(z.read(spreads[0]))
    textframes = tree.findall('.//TextFrame')
    
    print(f"TextFrames: {len(textframes)}\n")
    
    for i, tf in enumerate(textframes[:5]):
        parent = tf.get('ParentStory', 'N/A')
        exists = parent in story_ids
        file_exists = f"Stories/Story_{parent}.xml" in z.namelist()
        print(f"TF{i}: {parent} -> in_set={exists}, file={file_exists}")
