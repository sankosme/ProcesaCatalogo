"""
Procesador IDML - Fase 1: Extracción RAW de contenido
Extrae textos, estilos, gráficos y coordenadas desde archivos IDML sin interpretaciones.
Genera JSONs por página para consumo de Fase 2.
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional
from zipfile import ZipFile
from lxml import etree

# Namespaces comunes en archivos IDML
IDML_NAMESPACES = {
    'idPkg': 'http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging',
    'xsi': 'http://www.w3.org/2001/XMLSchema-instance'
}


def extract_idml_catalog(idml_dir: Path, output_dir: Path) -> Dict[str, Any]:
    """
    Extrae contenido RAW de archivos IDML y genera JSONs por página.
    
    Args:
        idml_dir: Directorio con archivos .idml
        output_dir: Directorio de salida para JSONs
        
    Returns:
        Dict con total_pages, total_files
        
    Reglas aplicadas:
        - R-FIX-01: Cada párrafo termina con \n
        - R-TRACE-01: Trazabilidad completa (source_idml, spread_index, page_index)
        - R-IDML-LINK-01: Extracción de LinkResourceURI
        - R-IDML-04: Delimitación por página dentro de spread
    """
    idml_dir = Path(idml_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    all_pages = []
    total_files = 0
    
    # Procesar cada archivo IDML
    idml_files = sorted(idml_dir.glob('*.idml'))
    
    if not idml_files:
        print(f"⚠️  No se encontraron archivos .idml en {idml_dir}")
        return {'total_pages': 0, 'total_files': 0}
    
    for idml_file in idml_files:
        print(f"\n📄 Procesando: {idml_file.name}")
        total_files += 1
        
        try:
            pages = process_idml_file(idml_file)
            
            # Guardar cada página
            for page_data in pages:
                page_num = len(all_pages) + 1
                page_data['global_page_number'] = page_num
                
                output_file = output_dir / f"page_{page_num}.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(page_data, f, ensure_ascii=False, indent=2)
                
                all_pages.append({
                    'page_number': page_num,
                    'source_idml': page_data['source_idml'],
                    'spread_index': page_data['spread_index'],
                    'page_index': page_data['page_index'],
                    'output_file': f"page_{page_num}.json"
                })
            
            print(f"   ✓ Extraídas {len(pages)} páginas")
            
        except Exception as e:
            print(f"   ✗ Error procesando {idml_file.name}: {e}")
            import traceback
            traceback.print_exc()
            continue
    
    # Generar mapeo global
    mapping_data = {
        'total_pages': len(all_pages),
        'total_files': total_files,
        'pages': all_pages
    }
    
    mapping_file = output_dir / 'page_mapping_idml.json'
    with open(mapping_file, 'w', encoding='utf-8') as f:
        json.dump(mapping_data, f, ensure_ascii=False, indent=2)
    
    print(f"\n✓ Mapeo global guardado: {mapping_file}")
    
    return {'total_pages': len(all_pages), 'total_files': total_files}


def process_idml_file(idml_path: Path) -> List[Dict[str, Any]]:
    """
    Procesa un archivo IDML y extrae datos RAW de todas sus páginas.
    
    Args:
        idml_path: Ruta al archivo .idml
        
    Returns:
        Lista de diccionarios con datos de cada página
    """
    pages = []
    
    # IDML es un ZIP con XMLs
    with ZipFile(idml_path, 'r') as idml_zip:
        # Extraer estructura
        spreads_data = extract_spreads(idml_zip)
        stories_data = extract_stories(idml_zip)
        styles_data = extract_styles(idml_zip)
        
        # Procesar cada spread y sus páginas
        for spread_idx, spread_info in enumerate(spreads_data):
            spread_xml = spread_info['xml']
            
            # Extraer páginas del spread
            for page_idx, page_elem in enumerate(spread_xml.findall('.//Page')):
                page_number = page_elem.get('Name', f"page_{spread_idx}_{page_idx}")
                
                # Extraer TextFrames de esta página
                textframes = extract_textframes_for_page(
                    page_elem, spread_xml, stories_data
                )
                
                # Extraer gráficos/links de esta página
                graphics = extract_graphics_for_page(page_elem, spread_xml)
                
                # Construir JSON de página
                page_data = build_page_json(
                    page_number=page_number,
                    spread_index=spread_idx,
                    page_index=page_idx,
                    idml_name=idml_path.name,
                    textframes=textframes,
                    graphics=graphics,
                    styles=styles_data
                )
                
                pages.append(page_data)
    
    return pages


def extract_spreads(idml_zip: ZipFile) -> List[Dict[str, Any]]:
    """Extrae XMLs de spreads del IDML."""
    spreads = []
    
    for filename in idml_zip.namelist():
        if filename.startswith('Spreads/Spread_') and filename.endswith('.xml'):
            with idml_zip.open(filename) as f:
                xml_content = f.read()
                xml_tree = etree.fromstring(xml_content)
                spreads.append({
                    'filename': filename,
                    'xml': xml_tree
                })
    
    return sorted(spreads, key=lambda x: x['filename'])


def extract_stories(idml_zip: ZipFile) -> Dict[str, Any]:
    """Extrae Stories (contenido textual) del IDML."""
    stories = {}
    
    for filename in idml_zip.namelist():
        if filename.startswith('Stories/Story_') and filename.endswith('.xml'):
            # Extraer ID sin prefijo: Stories/Story_u15b4de.xml -> u15b4de
            story_id = filename.split('/')[-1].replace('Story_', '').replace('.xml', '')
            
            with idml_zip.open(filename) as f:
                xml_content = f.read()
                xml_tree = etree.fromstring(xml_content)
                stories[story_id] = xml_tree
    
    return stories


def extract_styles(idml_zip: ZipFile) -> Dict[str, Any]:
    """Extrae definiciones de estilos del IDML."""
    styles = {
        'paragraph_styles': {},
        'character_styles': {}
    }
    
    # Buscar archivo de estilos
    styles_file = 'Resources/Styles.xml'
    
    if styles_file not in idml_zip.namelist():
        return styles
    
    try:
        with idml_zip.open(styles_file) as f:
            xml_content = f.read()
            xml_tree = etree.fromstring(xml_content)
            
            # Extraer ParagraphStyles
            for pstyle in xml_tree.findall('.//ParagraphStyle'):
                style_name = pstyle.get('Self', '')
                if style_name:
                    styles['paragraph_styles'][style_name] = extract_style_properties(pstyle)
            
            # Extraer CharacterStyles
            for cstyle in xml_tree.findall('.//CharacterStyle'):
                style_name = cstyle.get('Self', '')
                if style_name:
                    styles['character_styles'][style_name] = extract_style_properties(cstyle)
    
    except Exception as e:
        print(f"   ⚠️  Error extrayendo estilos: {e}")
    
    return styles


def extract_style_properties(style_elem: etree.Element) -> Dict[str, Any]:
    """Extrae propiedades relevantes de un estilo."""
    props = {
        'Name': style_elem.get('Name', ''),
        'Self': style_elem.get('Self', '')
    }
    
    # Extraer propiedades comunes
    for attr in ['FontStyle', 'PointSize', 'Justification']:
        if style_elem.get(attr):
            props[attr] = style_elem.get(attr)
    
    # Buscar en Properties anidadas
    properties_elem = style_elem.find('.//Properties')
    if properties_elem is not None:
        for child in properties_elem:
            tag = child.tag.split('}')[-1]  # Remover namespace
            props[tag] = child.text or child.get('type', '')
    
    return props


def extract_textframes_for_page(
    page_elem: etree.Element,
    spread_xml: etree.Element,
    stories_data: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """
    Extrae TextFrames de una página con sus coordenadas y contenido.
    
    R-IDML-04: Solo frames dentro de esta página específica
    
    Los TextFrames están a nivel de Spread, no anidados en Page.
    Usamos el ItemTransform de la página para determinar su área en el spread.
    """
    textframes = []
    
    # Obtener posición de la página en el spread
    page_transform = page_elem.get('ItemTransform', '1 0 0 1 0 0')
    page_x, page_y = parse_transform(page_transform)
    
    # Obtener dimensiones de la página
    page_bounds = parse_bounds(page_elem.get('GeometricBounds', '0 0 0 0'))
    # GeometricBounds format: [y1, x1, y2, x2]
    page_width = page_bounds[3] - page_bounds[1] if len(page_bounds) >= 4 else 595
    page_height = page_bounds[2] - page_bounds[0] if len(page_bounds) >= 2 else 842
    
    # Calcular área de la página en coordenadas del spread
    # Página va desde (page_x, page_y) hasta (page_x + width, page_y + height)
    page_x_min = page_x
    page_x_max = page_x + page_width
    page_y_min = page_y
    page_y_max = page_y + page_height
    
    # Buscar todos los TextFrames del spread
    for textframe in spread_xml.findall('.//TextFrame'):
        # Extraer transformación para obtener coordenadas del frame
        item_transform = textframe.get('ItemTransform', '1 0 0 1 0 0')
        tf_x, tf_y = parse_transform(item_transform)
        
        # Verificar si el TextFrame está dentro del área de esta página
        # Permitir margen de tolerancia para frames en el borde
        margin = 50  # puntos de tolerancia
        if not (page_x_min - margin <= tf_x <= page_x_max + margin and
                page_y_min - margin <= tf_y <= page_y_max + margin):
            continue
        
        # Obtener Story asociado
        parent_story = textframe.get('ParentStory', '')
        
        if not parent_story or parent_story not in stories_data:
            continue
        
        story_xml = stories_data[parent_story]
        
        # Extraer párrafos del Story (orden XML original - R-FIX-01)
        paragraphs = extract_paragraphs_from_story(story_xml, tf_x, tf_y)
        
        if not paragraphs:  # Solo agregar si tiene contenido
            continue
        
        textframes.append({
            'story_id': parent_story,
            'x_pos': tf_x,
            'y_pos': tf_y,
            'item_transform': item_transform,
            'paragraphs': paragraphs
        })
    
    return textframes


def extract_paragraphs_from_story(
    story_xml: etree.Element,
    frame_x: float,
    frame_y: float
) -> List[Dict[str, Any]]:
    """
    Extrae párrafos de un Story en orden XML original.
    
    R-FIX-01: Cada párrafo incluirá \n al construir text.raw
    """
    paragraphs = []
    
    for para_range in story_xml.findall('.//ParagraphStyleRange'):
        para_style = para_range.get('AppliedParagraphStyle', '')
        
        # Extraer texto del párrafo
        para_text = ''
        char_styles = []
        
        # Recoger todo el texto y estilos de carácter
        for content_elem in para_range.iter():
            if content_elem.tag == 'Content':
                para_text += content_elem.text or ''
            
            # Capturar estilos de carácter aplicados
            if content_elem.tag == 'CharacterStyleRange':
                char_style = content_elem.get('AppliedCharacterStyle', '')
                if char_style and char_style != 'CharacterStyle/$ID/[No character style]':
                    if char_style not in char_styles:
                        char_styles.append(char_style)
        
        # Solo agregar si hay texto
        if para_text.strip():
            paragraphs.append({
                'text': para_text,
                'paragraph_style': para_style,
                'character_styles': char_styles,
                'x_pos': frame_x,  # Heredar del TextFrame
                'y_pos': frame_y
            })
    
    return paragraphs


def extract_graphics_for_page(
    page_elem: etree.Element,
    spread_xml: etree.Element
) -> List[Dict[str, Any]]:
    """
    Extrae vínculos gráficos (LinkResourceURI) de una página.
    
    R-IDML-LINK-01: Capturar link_uri para deducción de plataformas
    """
    graphics = []
    
    # Obtener posición de la página en el spread
    page_transform = page_elem.get('ItemTransform', '1 0 0 1 0 0')
    page_x, page_y = parse_transform(page_transform)
    
    # Obtener dimensiones de la página
    page_bounds = parse_bounds(page_elem.get('GeometricBounds', '0 0 0 0'))
    page_width = page_bounds[3] - page_bounds[1] if len(page_bounds) >= 4 else 595
    page_height = page_bounds[2] - page_bounds[0] if len(page_bounds) >= 2 else 842
    
    # Calcular área de la página en coordenadas del spread
    page_x_min = page_x
    page_x_max = page_x + page_width
    page_y_min = page_y
    page_y_max = page_y + page_height
    
    # Buscar elementos Rectangle/Image con Links
    for elem in spread_xml.findall('.//Rectangle'):
        # Extraer coordenadas del elemento
        item_transform = elem.get('ItemTransform', '1 0 0 1 0 0')
        elem_x, elem_y = parse_transform(item_transform)
        
        # Verificar si está dentro del área de esta página
        margin = 50
        if not (page_x_min - margin <= elem_x <= page_x_max + margin and
                page_y_min - margin <= elem_y <= page_y_max + margin):
            continue
        
        # Buscar Link dentro del Rectangle
        link = elem.find('.//Link')
        if link is None:
            continue
        
        link_uri = link.get('LinkResourceURI', '')
        
        # Filtrar solo vínculos válidos
        if not link_uri:
            continue
        
        # Extraer GeometricBounds si existe
        frame_bounds = parse_bounds(elem.get('GeometricBounds', '0 0 0 0'))
        
        graphics.append({
            'link_uri': link_uri,
            'geometric_bounds': frame_bounds,
            'item_transform': item_transform,
            'x_pos': elem_x,
            'y_pos': elem_y
        })
    
    return graphics


def build_page_json(
    page_number: str,
    spread_index: int,
    page_index: int,
    idml_name: str,
    textframes: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]],
    styles: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Construye JSON de página con estructura estándar.
    
    R-TRACE-01: Incluye trazabilidad completa
    R-FIX-01: text.raw con \n entre párrafos
    """
    # Recopilar todos los párrafos manteniendo orden XML original
    all_paragraphs = []
    for tf in textframes:
        all_paragraphs.extend(tf['paragraphs'])
    
    # Construir text.raw con \n explícito después de cada párrafo
    text_raw = ''.join(p['text'] + '\n' for p in all_paragraphs)
    
    return {
        # Trazabilidad (R-TRACE-01)
        'source_idml': idml_name,
        'spread_index': spread_index,
        'page_index': page_index,
        'page_number': page_number,
        
        # Textos en orden XML original
        'text': {
            'raw': text_raw,
            'paragraphs': all_paragraphs
        },
        
        # Gráficos con links (R-IDML-LINK-01)
        'graphics': graphics,
        
        # Estilos
        'styles': styles
    }


# ============================================================================
# Funciones auxiliares de geometría
# ============================================================================

def parse_bounds(bounds_str: str) -> List[float]:
    """Parsea string de GeometricBounds a lista de floats."""
    try:
        return [float(x) for x in bounds_str.split()]
    except:
        return [0.0, 0.0, 0.0, 0.0]


def parse_transform(transform_str: str) -> Tuple[float, float]:
    """
    Extrae coordenadas (x, y) de ItemTransform.
    
    ItemTransform format: "a b c d tx ty"
    Retorna: (tx, ty)
    """
    try:
        parts = transform_str.split()
        if len(parts) >= 6:
            return float(parts[4]), float(parts[5])
    except:
        pass
    
    return 0.0, 0.0


def bounds_overlap(bounds1: List[float], bounds2: List[float]) -> bool:
    """
    Determina si dos rectangulos (bounds) se superponen.
    
    Bounds format: [y1, x1, y2, x2] (InDesign convention)
    """
    if len(bounds1) < 4 or len(bounds2) < 4:
        return False
    
    y1_1, x1_1, y2_1, x2_1 = bounds1
    y1_2, x1_2, y2_2, x2_2 = bounds2
    
    # Verificar si NO se superponen (más fácil)
    if x2_1 < x1_2 or x2_2 < x1_1:
        return False
    if y2_1 < y1_2 or y2_2 < y1_1:
        return False
    
    return True
