"""
Verificar si los ABDEF están en MasterSpreads aplicados a la página
"""
from zipfile import ZipFile
from lxml import etree
from pathlib import Path

idml_path = Path('ficheros_idml/1.2 Módulos H84 2024-12-13 ES.idml')

print("=" * 80)
print("VERIFICANDO MASTERSPREADS")
print("=" * 80)

with ZipFile(idml_path) as z:
    # Buscar página InDesign '21'
    spread_files = sorted([f for f in z.namelist() if f.startswith('Spreads/Spread_') and f.endswith('.xml')])
    
    target_spread = None
    target_page_elem = None
    
    for spread_file in spread_files:
        content = z.read(spread_file)
        root = etree.fromstring(content)
        pages = root.findall('.//Page')
        
        for page in pages:
            if page.get('Name') == '21':
                target_spread = spread_file
                target_page_elem = page
                break
        if target_spread:
            break
    
    # Ver si la página tiene MasterSpread aplicado
    if target_page_elem is not None:
        applied_master = target_page_elem.get('AppliedMaster')
        applied_alt = target_page_elem.get('AppliedAlternateLayout')
        
        print(f"\nPágina InDesign '21':")
        print(f"  AppliedMaster: {applied_master or 'None'}")
        print(f"  AppliedAlternateLayout: {applied_alt or 'None'}")
        
        # Buscar MasterSpreads
        master_files = [f for f in z.namelist() if f.startswith('Spreads/MasterSpread_') and f.endswith('.xml')]
        
        print(f"\n📋 MasterSpreads en IDML: {len(master_files)}")
        
        for mf in master_files:
            mcontent = z.read(mf)
            mroot = etree.fromstring(mcontent)
            
            # Buscar Self del MasterSpread
            master_self = mroot.get('Self', '')
            
            print(f"\n  {mf}")
            print(f"    Self: {master_self}")
            
            # Ver si coincide con AppliedMaster
            if applied_master and master_self in applied_master:
                print(f"    ✅ APLICADO a página 21")
            
            # Contar Links
            mlinks = mroot.findall('.//Link[@LinkResourceURI]')
            print(f"    Total Links: {len(mlinks)}")
            
            if len(mlinks) > 0:
                # Filtrar ABDEF
                abdef_links = [l for l in mlinks if 'ABDEF' in l.get('LinkResourceURI', '')]
                module_links = [l for l in mlinks if l.get('LinkResourceURI', '').split('/')[-1][0].isdigit()]
                
                print(f"    Links ABDEF: {len(abdef_links)}")
                print(f"    Links módulos: {len(module_links)}")
                
                # Mostrar primeros 3 ABDEF
                if abdef_links:
                    print(f"\n    Primeros ABDEF:")
                    for i, link in enumerate(abdef_links[:3], 1):
                        uri = link.get('LinkResourceURI', '')
                        basename = uri.split('/')[-1]
                        
                        # Buscar Rectangle padre
                        parent = link.getparent()
                        while parent is not None:
                            if 'Rectangle' in parent.tag:
                                transform = parent.get('ItemTransform', 'N/A')
                                bounds = parent.get('GeometricBounds', 'N/A')
                                print(f"      {i}. {basename}")
                                print(f"         Transform: {transform[:50]}...")
                                print(f"         Bounds: {bounds}")
                                break
                            parent = parent.getparent()
    
    # También verificar si hay elementos fuera de Page pero dentro de Spread
    print(f"\n{'='*80}")
    print("ELEMENTOS A NIVEL DE SPREAD (fuera de <Page>)")
    print(f"{'='*80}")
    
    content = z.read(target_spread)
    root = etree.fromstring(content)
    
    # Buscar Rectangles que NO estén dentro de un <Page>
    all_rectangles = root.findall('.//Rectangle')
    pages = root.findall('.//Page')
    
    rectangles_in_pages = []
    for page in pages:
        rectangles_in_pages.extend(page.findall('.//Rectangle'))
    
    # Rectangles a nivel de Spread (no anidados en Page)
    spread_level_rectangles = []
    for rect in all_rectangles:
        # Verificar si algún ancestro es <Page>
        ancestor = rect.getparent()
        in_page = False
        while ancestor is not None:
            if 'Page' in ancestor.tag:
                in_page = True
                break
            ancestor = ancestor.getparent()
        
        if not in_page:
            spread_level_rectangles.append(rect)
    
    print(f"\nRectangles a nivel de Spread (fuera de <Page>): {len(spread_level_rectangles)}")
    
    if spread_level_rectangles:
        # Ver cuántos tienen ABDEF
        abdef_at_spread = []
        for rect in spread_level_rectangles:
            links = rect.findall('.//Link[@LinkResourceURI]')
            for link in links:
                uri = link.get('LinkResourceURI', '')
                if 'ABDEF' in uri:
                    abdef_at_spread.append((rect, uri))
        
        print(f"  Con ABDEF: {len(abdef_at_spread)}")
        
        if abdef_at_spread:
            print(f"\n  Detalles:")
            for i, (rect, uri) in enumerate(abdef_at_spread[:5], 1):
                basename = uri.split('/')[-1]
                transform = rect.get('ItemTransform', 'N/A')
                print(f"    {i}. {basename}")
                print(f"       Transform: {transform}")
