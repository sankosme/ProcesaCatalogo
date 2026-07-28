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

PAGE_ITEM_TYPES = ['Rectangle', 'Polygon', 'Oval', 'Group', 'GraphicLine']
MM_TO_PT = 72.0 / 25.4
SPINE_BAND_MM = 10.0
SPINE_BAND_PT = SPINE_BAND_MM * MM_TO_PT
AMBIGUOUS_MIN_RATIO = 0.20
OVERLAP_TIE_RATIO_DELTA = 0.10


def extract_idml_catalog(
    idml_dir: Path,
    output_dir: Path,
    legacy_graphics_filter: bool = False,
    idml_files: Optional[List[Path]] = None
) -> Dict[str, Any]:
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
    if idml_files is None:
        idml_files = sorted(idml_dir.glob('*.idml'))
    else:
        idml_files = sorted(Path(p) for p in idml_files if Path(p).suffix.lower() == '.idml')
    
    if not idml_files:
        print(f"WARNING: No se encontraron archivos .idml en {idml_dir}")
        return {'total_pages': 0, 'total_files': 0}
    
    for idml_file in idml_files:
        print(f"\nProcesando: {idml_file.name}")
        total_files += 1
        
        try:
            pages = process_idml_file(
                idml_file,
                legacy_graphics_filter=legacy_graphics_filter
            )
            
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
            
            print(f"   OK: Extraidas {len(pages)} paginas")
            
        except Exception as e:
            print(f"   ERROR procesando {idml_file.name}: {e}")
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
    
    print(f"\nOK: Mapeo global guardado: {mapping_file}")
    
    return {'total_pages': len(all_pages), 'total_files': total_files}


def process_idml_file(
    idml_path: Path,
    legacy_graphics_filter: bool = False
) -> List[Dict[str, Any]]:
    """
    Procesa un archivo IDML y extrae datos RAW de todas sus páginas.
    
    Args:
        idml_path: Ruta al archivo .idml
        
    Returns:
        Lista de diccionarios con datos de cada página
    """
    pages = []
    
    # Extraer capítulo del nombre del archivo (ej: "1.2 Módulos..." -> "1")
    import re
    chapter_match = re.match(r'^(\d+)', idml_path.stem)
    chapter = chapter_match.group(1) if chapter_match else ""
    
    # IDML es un ZIP con XMLs
    with ZipFile(idml_path, 'r') as idml_zip:
        # Extraer estructura
        spreads_data = extract_spreads(idml_zip)
        stories_data = extract_stories(idml_zip)
        styles_data = extract_styles(idml_zip)
        
        # Procesar cada spread y sus páginas
        for spread_idx, spread_info in enumerate(spreads_data):
            spread_xml = spread_info['xml']
            is_master = spread_info.get('is_master', False)

            # No materializar MasterSpreads como paginas del catalogo.
            # Se preserva su deteccion en extract_spreads para trazabilidad.
            if is_master:
                continue

            page_contexts = []
            for page_idx, page_elem in enumerate(spread_xml.findall('.//Page')):
                page_rect = compute_page_rect_in_spread(page_elem)
                page_contexts.append({
                    'page_index': page_idx,
                    'page_elem': page_elem,
                    'page_name': page_elem.get('Name', f"page_{spread_idx}_{page_idx}"),
                    'page_rect': page_rect
                })

            if not page_contexts:
                continue

            spread_assignment = extract_and_assign_spread_items(
                spread_xml=spread_xml,
                stories_data=stories_data,
                page_contexts=page_contexts,
                is_master_spread=is_master,
                legacy_graphics_filter=legacy_graphics_filter
            )

            for page_ctx in page_contexts:
                page_idx = page_ctx['page_index']
                indesign_page = page_ctx['page_name']
                page_number = f"{chapter}.{indesign_page}" if chapter else indesign_page

                textframes = spread_assignment['textframes_by_page'].get(page_idx, [])
                graphics = spread_assignment['graphics_by_page'].get(page_idx, [])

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
    """Extrae XMLs de spreads del IDML (incluye MasterSpreads)."""
    spreads = []
    
    for filename in idml_zip.namelist():
        # Incluir spreads regulares y masters en ambas rutas posibles.
        if (filename.startswith('Spreads/Spread_') or 
            filename.startswith('Spreads/MasterSpread_') or
            filename.startswith('MasterSpreads/MasterSpread_')) and filename.endswith('.xml'):
            with idml_zip.open(filename) as f:
                xml_content = f.read()
                xml_tree = etree.fromstring(xml_content)
                is_master = (
                    filename.startswith('Spreads/MasterSpread_') or
                    filename.startswith('MasterSpreads/MasterSpread_')
                )
                spreads.append({
                    'filename': filename,
                    'xml': xml_tree,
                    'is_master': is_master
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
        print(f"   WARNING: Error extrayendo estilos: {e}")
    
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


def find_all_links_in_element(
    elem: etree.Element,
    parent_chain: Optional[List[str]] = None
) -> List[Dict[str, Any]]:
    """
    Busca recursivamente todos los Links dentro de un elemento y sus descendientes.
    
    Args:
        elem: Elemento XML a inspeccionar
        parent_chain: Cadena de IDs Self de elementos padre (para trazabilidad)
        
    Returns:
        Lista de diccionarios con:
        - link_element: El elemento Link XML
        - container_element: El elemento que contiene el Link
        - parent_chain: Jerarquía de Self IDs desde raíz
        - transform_chain: Lista de ItemTransforms desde raíz
    """
    if parent_chain is None:
        parent_chain = []
    
    links_found = []
    
    # Agregar este elemento a la cadena si tiene Self
    elem_self = elem.get('Self', '')
    current_chain = parent_chain + ([elem_self] if elem_self else [])

    for link in elem.findall('.//Link'):
        link_uri = link.get('LinkResourceURI', '')
        if not link_uri:
            continue

        container = get_link_container_element(link, elem)
        container_self = container.get('Self', '') if container is not None else ''
        container_tag = get_local_tag(container) if container is not None else get_local_tag(elem)
        chain = build_self_chain(container, stop_elem=elem.getparent()) if container is not None else current_chain

        links_found.append({
            'link_element': link,
            'container_element': container if container is not None else elem,
            'parent_chain': chain,
            'container_tag': container_tag,
            'container_self': container_self
        })

    return links_found


def extract_and_assign_spread_items(
    spread_xml: etree.Element,
    stories_data: Dict[str, Any],
    page_contexts: List[Dict[str, Any]],
    is_master_spread: bool = False,
    legacy_graphics_filter: bool = False
) -> Dict[str, Dict[int, List[Dict[str, Any]]]]:
    """
    Extrae items una sola vez por spread y los reparte a páginas por intersección.
    """
    textframes_by_page: Dict[int, List[Dict[str, Any]]] = {
        ctx['page_index']: [] for ctx in page_contexts
    }
    graphics_by_page: Dict[int, List[Dict[str, Any]]] = {
        ctx['page_index']: [] for ctx in page_contexts
    }

    sorted_pages = sorted(page_contexts, key=lambda ctx: ctx['page_rect'][0])
    spine_x = compute_spine_x(sorted_pages)
    spread_content = get_spread_content_root(spread_xml)

    # TextFrames: extraer a nivel de spread (una sola pasada)
    for child in spread_content:
        if get_local_tag(child) != 'TextFrame':
            continue

        parent_story = child.get('ParentStory', '')
        if not parent_story or parent_story not in stories_data:
            continue

        item_transform = child.get('ItemTransform', '1 0 0 1 0 0')
        tf_x, tf_y = parse_transform(item_transform)
        item_rect, item_bounds, bounds_source = compute_item_rect_in_spread(child)

        assignment = assign_item_to_page(
            item_rect=item_rect,
            page_contexts=page_contexts,
            sorted_pages=sorted_pages,
            spine_x=spine_x
        )
        if assignment is None:
            continue

        assigned_page_index = assignment['assigned_page_index']
        assigned_page_name = assignment['assigned_page_name']

        paragraphs = extract_paragraphs_from_story(stories_data[parent_story], tf_x, tf_y)
        if not paragraphs:
            continue

        textframes_by_page[assigned_page_index].append({
            'story_id': parent_story,
            'x_pos': tf_x,
            'y_pos': tf_y,
            'item_transform': item_transform,
            'geometric_bounds': item_bounds,
            'bounds_source': bounds_source,
            'item_rect': list(item_rect),
            'assigned_page': assigned_page_name,
            'assigned_page_index': assigned_page_index,
            'overlap_area': assignment['overlap_area'],
            'overlap_ratio': assignment['overlap_ratio'],
            'ambiguous': assignment['ambiguous'],
            'paragraphs': paragraphs
        })

    # Gráficos: iterar PageItems de primer nivel y recoger links recursivamente
    links_found_total = 0
    elements_found: Dict[str, int] = {}

    for child in spread_content:
        item_type = get_local_tag(child)
        if item_type not in PAGE_ITEM_TYPES:
            continue

        elements_found[item_type] = elements_found.get(item_type, 0) + 1
        links_in_elem = find_all_links_in_element(child)

        for link_info in links_in_elem:
            link = link_info['link_element']
            link_uri = link.get('LinkResourceURI', '')
            if not link_uri:
                continue

            container_elem = link_info['container_element']
            frame_bounds, bounds_source = extract_bounds_with_fallback(container_elem)
            item_rect, _, _ = compute_item_rect_in_spread(container_elem, precomputed_bounds=frame_bounds)

            assignment = assign_item_to_page(
                item_rect=item_rect,
                page_contexts=page_contexts,
                sorted_pages=sorted_pages,
                spine_x=spine_x
            )
            if assignment is None:
                continue

            assigned_page_index = assignment['assigned_page_index']
            assigned_page_name = assignment['assigned_page_name']
            elem_x, elem_y = parse_transform(container_elem.get('ItemTransform', '1 0 0 1 0 0'))

            graphics_by_page[assigned_page_index].append({
                'link_uri': link_uri,
                'geometric_bounds': frame_bounds,
                'bounds_source': bounds_source,
                'item_transform': container_elem.get('ItemTransform', '1 0 0 1 0 0'),
                'transform_chain': collect_transform_chain(container_elem, stop_elem=spread_xml.getparent()),
                'x_pos': elem_x,
                'y_pos': elem_y,
                'item_rect': list(item_rect),
                'element_type': item_type,
                'container_type': link_info['container_tag'],
                'container_self': link_info['container_self'],
                'parent_chain': link_info['parent_chain'],
                'from_master': is_master_spread,
                'assigned_page': assigned_page_name,
                'assigned_page_index': assigned_page_index,
                'overlap_area': assignment['overlap_area'],
                'overlap_ratio': assignment['overlap_ratio'],
                'ambiguous': assignment['ambiguous']
            })
            links_found_total += 1

    if links_found_total > 0:
        elem_summary = ', '.join([f"{k}: {v}" for k, v in elements_found.items() if v > 0])
        print(f"      Found {links_found_total} Links in [{elem_summary}]")

    # Solo aplicar filtrado semantico en modo legacy.
    if legacy_graphics_filter:
        for page_ctx in page_contexts:
            page_idx = page_ctx['page_index']
            graphics_by_page[page_idx] = filter_graphics_by_text_context(
                graphics_by_page.get(page_idx, []),
                textframes_by_page.get(page_idx, [])
            )

    return {
        'textframes_by_page': textframes_by_page,
        'graphics_by_page': graphics_by_page
    }


def filter_graphics_by_text_context(
    graphics: List[Dict[str, Any]],
    textframes: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Filtra EPS de módulos/plataformas usando códigos detectados en texto de la página."""
    if not textframes:
        return graphics

    def get_effective_xy(graphic: Dict[str, Any]) -> Tuple[float, float]:
        rect = graphic.get('item_rect')
        if isinstance(rect, list) and len(rect) >= 4:
            x_min, y_min, x_max, y_max = rect[:4]
            return ((x_min + x_max) / 2.0, (y_min + y_max) / 2.0)
        return graphic.get('x_pos', 0), graphic.get('y_pos', 0)

    module_codes_in_text = set()
    for tf in textframes:
        for para in tf.get('paragraphs', []):
            normalized_text = str(para.get('text', '')).replace('\u2028', ' ').replace('\t', ' ').strip()
            match_code = re.match(r'^(\d{4})$', normalized_text)
            if match_code:
                module_codes_in_text.add(match_code.group(1))

    indexed_graphics = list(enumerate(graphics))
    valid_module_graphics = []
    platform_candidates = []
    other_graphics = []

    for index, graphic in indexed_graphics:
        link_uri = str(graphic.get('link_uri', ''))
        is_eps = link_uri.lower().endswith('.eps')

        if not is_eps:
            other_graphics.append((index, graphic))
            continue

        match_module_eps = re.search(r'/(\d{4})_\d{2}_\d{2}_\d{3}\.eps$', link_uri, flags=re.IGNORECASE)
        if match_module_eps:
            module_code = match_module_eps.group(1)
            if module_code in module_codes_in_text:
                valid_module_graphics.append((index, graphic))
            continue

        platform_candidates.append((index, graphic))

    filtered_platforms = []
    if valid_module_graphics:
        module_centers = [get_effective_xy(g) for _, g in valid_module_graphics]
        module_x_positions = [center[0] for center in module_centers]
        module_y_positions = [center[1] for center in module_centers]
        y_min, y_max = min(module_y_positions), max(module_y_positions)
        x_min, x_max = min(module_x_positions), max(module_x_positions)
        margin_y = 200
        margin_x = 200

        for item in platform_candidates:
            _, g = item
            x, y = get_effective_xy(g)
            if (y_min - margin_y) <= y <= (y_max + margin_y) and (x_min - margin_x) <= x <= (x_max + margin_x):
                filtered_platforms.append(item)

    combined = valid_module_graphics + filtered_platforms + other_graphics
    combined.sort(key=lambda item: item[0])
    return [graphic for _, graphic in combined]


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
    spread_xml: etree.Element,
    is_master_spread: bool = False,
    page_index: int = 0,
    textframes: Optional[List[Dict[str, Any]]] = None
) -> List[Dict[str, Any]]:
    """
    Extrae TODOS los vínculos gráficos (LinkResourceURI) de una página.
    
    R-IDML-LINK-01: Capturar link_uri para deducción de plataformas
    
    Cambios vs versión anterior:
    - Busca en TODOS los PageItem types (Rectangle, Group, Polygon, Oval, GraphicLine)
    - Extracción recursiva dentro de Groups anidados
    - NO deduplicación: cada instancia física genera entrada distinta
    - Metadatos completos: element_type, parent_chain, transform_chain
    - Resolución mejorada de geometric_bounds desde múltiples fuentes
    - Soporte para elementos en MasterSpreads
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
    
    # Tipos de PageItem a buscar (exhaustivo)
    PAGE_ITEM_TYPES = ['Rectangle', 'Polygon', 'Oval', 'Group', 'GraphicLine']
    
    # Contadores para diagnóstico
    elements_found = {}
    links_found_total = 0
    
    # Buscar en TODOS los tipos de elementos
    for item_type in PAGE_ITEM_TYPES:
        elements = spread_xml.findall(f'.//{item_type}')
        elements_found[item_type] = len(elements)
        
        for elem in elements:
            # Extraer coordenadas del elemento
            item_transform = elem.get('ItemTransform', '1 0 0 1 0 0')
            elem_x, elem_y = parse_transform(item_transform)
            
            # Verificar si está dentro del área de esta página
            # MasterSpreads pueden estar fuera del área (se renderizan en todas las páginas)
            # Márgenes direccionales generosos para captura inicial
            # El filtrado inteligente posterior descartará EPS de módulos que no pertenecen
            if page_index == 0:
                # Página izquierda: ampliar más hacia la izquierda (exterior)
                margin_left = 400
                margin_right = 250   # hacia el centro del spread (capturar plataformas)
                margin_top = 400
                margin_bottom = 400
            else:
                # Página derecha: ampliar más hacia la derecha (exterior)
                margin_left = 250    # hacia el centro del spread (capturar plataformas)
                margin_right = 400
                margin_top = 400
                margin_bottom = 400
            
            if not is_master_spread:
                if not (page_x_min - margin_left <= elem_x <= page_x_max + margin_right and
                        page_y_min - margin_top <= elem_y <= page_y_max + margin_bottom):
                    continue
            
            # Buscar TODOS los Links dentro de este elemento (recursivo)
            links_in_elem = find_all_links_in_element(elem)
            
            for link_info in links_in_elem:
                link = link_info['link_element']
                link_uri = link.get('LinkResourceURI', '')
                
                # Solo vínculos válidos
                if not link_uri:
                    continue
                
                # Extraer GeometricBounds con fallback a múltiples fuentes
                frame_bounds, bounds_source = extract_bounds_with_fallback(
                    link_info['container_element']
                )
                
                # Construir cadena de transformaciones
                transform_chain = []
                current = link_info['container_element']
                while current is not None:
                    curr_transform = current.get('ItemTransform')
                    if curr_transform:
                        transform_chain.append(curr_transform)
                    # No podemos navegar hacia arriba en lxml ElementTree fácilmente,
                    # así que solo guardamos la del elemento directo
                    break
                
                links_found_total += 1
                
                # Cada instancia física del Link genera entrada distinta
                # (NO deduplicación aunque link_uri sea idéntico)
                graphics.append({
                    'link_uri': link_uri,
                    'geometric_bounds': frame_bounds,
                    'bounds_source': bounds_source,
                    'item_transform': item_transform,
                    'transform_chain': transform_chain,
                    'x_pos': elem_x,
                    'y_pos': elem_y,
                    'element_type': item_type,
                    'container_type': link_info['container_tag'],
                    'container_self': link_info['container_self'],
                    'parent_chain': link_info['parent_chain'],
                    'from_master': is_master_spread
                })
    
    # Logging de diagnóstico
    if links_found_total > 0:
        elem_summary = ', '.join([f"{k}: {v}" for k, v in elements_found.items() if v > 0])
        print(f"      Found {links_found_total} Links in [{elem_summary}]")
    
    # Filtrado inteligente: mantener EPS de módulos válidos y EPS de plataforma asociados
    if textframes:
        import re

        module_codes_in_text = set()
        for tf in textframes:
            for para in tf.get('paragraphs', []):
                normalized_text = str(para.get('text', '')).replace('\u2028', ' ').replace('\t', ' ').strip()
                match_code = re.match(r'^(\d{4})$', normalized_text)
                if match_code:
                    module_codes_in_text.add(match_code.group(1))

        indexed_graphics = list(enumerate(graphics))
        valid_module_graphics = []
        platform_candidates = []
        other_graphics = []

        for index, graphic in indexed_graphics:
            link_uri = str(graphic.get('link_uri', ''))
            is_eps = link_uri.lower().endswith('.eps')

            if not is_eps:
                other_graphics.append((index, graphic))
                continue

            match_module_eps = re.search(r'/(\d{4})_\d{2}_\d{2}_\d{3}\.eps$', link_uri, flags=re.IGNORECASE)
            if match_module_eps:
                module_code = match_module_eps.group(1)
                if module_code in module_codes_in_text:
                    valid_module_graphics.append((index, graphic))
                continue

            platform_candidates.append((index, graphic))

        # Filtrar plataformas para que solo caigan en la banda X/Y de los módulos de esta página
        filtered_platforms = []
        if valid_module_graphics:
            module_y_positions = [g.get('y_pos', 0) for _, g in valid_module_graphics]
            module_x_positions = [g.get('x_pos', 0) for _, g in valid_module_graphics]
            y_min, y_max = min(module_y_positions), max(module_y_positions)
            x_min, x_max = min(module_x_positions), max(module_x_positions)
            margin_y = 200
            margin_x = 200

            for item in platform_candidates:
                _, g = item
                y = g.get('y_pos', 0)
                x = g.get('x_pos', 0)
                if (y_min - margin_y) <= y <= (y_max + margin_y) and (x_min - margin_x) <= x <= (x_max + margin_x):
                    filtered_platforms.append(item)

        combined = valid_module_graphics + filtered_platforms + other_graphics
        combined.sort(key=lambda item: item[0])
        return [graphic for _, graphic in combined]
    
    return graphics


def extract_bounds_with_fallback(elem: etree.Element) -> Tuple[List[float], str]:
    """
    Intenta extraer GeometricBounds de múltiples fuentes con fallback.
    
    Orden de prioridad:
    1. GeometricBounds del elemento
    2. VisibleBounds del elemento
    3. GeometricBounds de hijo Image/PDF/EPS
    4. PathGeometry (para Polygon/Oval)
    5. Default [0, 0, 0, 0]
    
    Returns:
        Tuple de (bounds, source_description)
    """
    # 1. GeometricBounds directo
    geom_bounds = elem.get('GeometricBounds')
    if geom_bounds and geom_bounds != '0 0 0 0':
        return parse_bounds(geom_bounds), 'GeometricBounds'
    
    # 2. VisibleBounds
    vis_bounds = elem.get('VisibleBounds')
    if vis_bounds and vis_bounds != '0 0 0 0':
        return parse_bounds(vis_bounds), 'VisibleBounds'
    
    # 3. Buscar en hijos Image/PDF/EPS
    for child_tag in ['Image', 'PDF', 'EPS']:
        child = elem.find(f'.//{child_tag}')
        if child is not None:
            child_bounds = child.get('GeometricBounds')
            if child_bounds and child_bounds != '0 0 0 0':
                return parse_bounds(child_bounds), f'{child_tag}.GeometricBounds'
    
    # 4. PathGeometry (para formas)
    path_geom = elem.find('.//PathGeometry')
    if path_geom is not None:
        path_bounds = path_geom.get('GeometricBounds')
        if path_bounds and path_bounds != '0 0 0 0':
            return parse_bounds(path_bounds), 'PathGeometry.GeometricBounds'

    # 5. PathPointArray Anchor (fallback robusto)
    path_points = elem.findall('.//PathPointType')
    if path_points:
        ys = []
        xs = []
        for point in path_points:
            anchor = point.get('Anchor')
            if not anchor:
                continue
            coords = parse_bounds(anchor)
            if len(coords) >= 2:
                # En PathPointType.Anchor el orden es "x y"
                xs.append(coords[0])
                ys.append(coords[1])

        if ys and xs:
            return [min(ys), min(xs), max(ys), max(xs)], 'PathPointArray.Anchor'
    
    # 6. Default
    return [0.0, 0.0, 0.0, 0.0], 'none'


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


def get_local_tag(elem: Optional[etree.Element]) -> str:
    """Obtiene el tag local sin namespace."""
    if elem is None:
        return ''
    return elem.tag.split('}')[-1] if isinstance(elem.tag, str) else ''


def get_spread_content_root(spread_xml: etree.Element) -> etree.Element:
    """Devuelve el nodo Spread que contiene realmente PageItems y TextFrames."""
    direct_children = list(spread_xml)
    if len(direct_children) == 1 and get_local_tag(direct_children[0]) == 'Spread':
        return direct_children[0]
    return spread_xml


def build_self_chain(elem: Optional[etree.Element], stop_elem: Optional[etree.Element] = None) -> List[str]:
    """Construye cadena de Self IDs desde raíz hasta el elemento."""
    chain = []
    current = elem
    while current is not None and current is not stop_elem:
        self_id = current.get('Self', '')
        if self_id:
            chain.append(self_id)
        current = current.getparent()
    chain.reverse()
    return chain


def get_link_container_element(link_elem: etree.Element, default_elem: etree.Element) -> etree.Element:
    """Busca el contenedor PageItem más cercano para un Link."""
    current = link_elem.getparent()
    while current is not None:
        if get_local_tag(current) in PAGE_ITEM_TYPES:
            return current
        current = current.getparent()
    return default_elem


def collect_transform_chain(elem: Optional[etree.Element], stop_elem: Optional[etree.Element] = None) -> List[str]:
    """Recopila ItemTransform desde el elemento hacia arriba."""
    transforms = []
    current = elem
    while current is not None and current is not stop_elem:
        curr_transform = current.get('ItemTransform')
        if curr_transform:
            transforms.append(curr_transform)
        current = current.getparent()
    return transforms


def compute_page_rect_in_spread(page_elem: etree.Element) -> Tuple[float, float, float, float]:
    """
    Calcula rectángulo de página en coordenadas de spread.
    Retorna (x_min, y_min, x_max, y_max).
    """
    page_tx, page_ty = parse_transform(page_elem.get('ItemTransform', '1 0 0 1 0 0'))
    bounds = parse_bounds(page_elem.get('GeometricBounds', '-421 -297 421 297'))

    if len(bounds) < 4:
        bounds = [-421.0, -297.0, 421.0, 297.0]

    y1, x1, y2, x2 = bounds
    return page_tx + x1, page_ty + y1, page_tx + x2, page_ty + y2


def compute_item_rect_in_spread(
    elem: etree.Element,
    precomputed_bounds: Optional[List[float]] = None
) -> Tuple[Tuple[float, float, float, float], List[float], str]:
    """
    Calcula rectángulo del item en coordenadas spread.
    Retorna: ((x_min, y_min, x_max, y_max), bounds, bounds_source)
    """
    item_tx, item_ty = parse_transform(elem.get('ItemTransform', '1 0 0 1 0 0'))

    # Acumular solo transforms de ancestros PageItem (p.ej. Group), no del wrapper Spread.
    current_parent = elem.getparent()
    while current_parent is not None and get_local_tag(current_parent) in PAGE_ITEM_TYPES:
        parent_tx, parent_ty = parse_transform(current_parent.get('ItemTransform', '1 0 0 1 0 0'))
        item_tx += parent_tx
        item_ty += parent_ty
        current_parent = current_parent.getparent()

    if precomputed_bounds is None:
        bounds, bounds_source = extract_bounds_with_fallback(elem)
    else:
        bounds = precomputed_bounds
        _, bounds_source = extract_bounds_with_fallback(elem)

    if len(bounds) < 4:
        return (item_tx, item_ty, item_tx, item_ty), [0.0, 0.0, 0.0, 0.0], 'none'

    y1, x1, y2, x2 = bounds
    if (y1, x1, y2, x2) == (0.0, 0.0, 0.0, 0.0):
        return (item_tx, item_ty, item_tx, item_ty), bounds, bounds_source

    return (item_tx + x1, item_ty + y1, item_tx + x2, item_ty + y2), bounds, bounds_source


def compute_intersection_area(
    rect_a: Tuple[float, float, float, float],
    rect_b: Tuple[float, float, float, float]
) -> float:
    """Calcula área de intersección entre dos rectángulos (x_min, y_min, x_max, y_max)."""
    ax_min, ay_min, ax_max, ay_max = rect_a
    bx_min, by_min, bx_max, by_max = rect_b

    # Caso punto/línea (bounds degenerados): usar test de contención para no perder items.
    if ax_min == ax_max or ay_min == ay_max:
        px = (ax_min + ax_max) / 2.0
        py = (ay_min + ay_max) / 2.0
        if bx_min <= px <= bx_max and by_min <= py <= by_max:
            return 1.0
        return 0.0

    x_overlap = max(0.0, min(ax_max, bx_max) - max(ax_min, bx_min))
    y_overlap = max(0.0, min(ay_max, by_max) - max(ay_min, by_min))
    return x_overlap * y_overlap


def compute_rect_area(rect: Tuple[float, float, float, float]) -> float:
    """Calcula área de un rectángulo."""
    x_min, y_min, x_max, y_max = rect
    width = max(0.0, x_max - x_min)
    height = max(0.0, y_max - y_min)
    return width * height


def compute_rect_center(rect: Tuple[float, float, float, float]) -> Tuple[float, float]:
    """Devuelve centro del rectángulo."""
    x_min, y_min, x_max, y_max = rect
    return ((x_min + x_max) / 2.0, (y_min + y_max) / 2.0)


def compute_spine_x(sorted_pages: List[Dict[str, Any]]) -> Optional[float]:
    """Calcula posición X aproximada del lomo para spreads de 2 páginas."""
    if len(sorted_pages) < 2:
        return None
    left_rect = sorted_pages[0]['page_rect']
    right_rect = sorted_pages[1]['page_rect']
    return (left_rect[2] + right_rect[0]) / 2.0


def assign_item_to_page(
    item_rect: Tuple[float, float, float, float],
    page_contexts: List[Dict[str, Any]],
    sorted_pages: List[Dict[str, Any]],
    spine_x: Optional[float]
) -> Optional[Dict[str, Any]]:
    """
    Asigna item a página por mayor área de intersección.
    Desempata por centroide cerca del lomo.
    """
    item_area = compute_rect_area(item_rect)
    if item_area == 0.0:
        item_area = 1.0

    overlaps = []
    for page_ctx in page_contexts:
        page_rect = page_ctx['page_rect']
        overlap_area = compute_intersection_area(item_rect, page_rect)
        overlap_ratio = overlap_area / item_area
        overlaps.append({
            'page_index': page_ctx['page_index'],
            'page_name': page_ctx['page_name'],
            'overlap_area': overlap_area,
            'overlap_ratio': overlap_ratio,
            'page_rect': page_rect
        })

    overlaps.sort(key=lambda o: (o['overlap_area'], o['overlap_ratio']), reverse=True)
    best = overlaps[0] if overlaps else None
    if best is None or best['overlap_area'] <= 0:
        return None

    second = overlaps[1] if len(overlaps) > 1 else None
    ambiguous = False
    chosen = best

    if second and second['overlap_area'] > 0:
        area_gap_ratio = abs(best['overlap_area'] - second['overlap_area']) / max(best['overlap_area'], 1.0)
        if best['overlap_ratio'] >= AMBIGUOUS_MIN_RATIO and second['overlap_ratio'] >= AMBIGUOUS_MIN_RATIO:
            ambiguous = True

        if spine_x is not None and area_gap_ratio <= OVERLAP_TIE_RATIO_DELTA:
            center_x, _ = compute_rect_center(item_rect)
            near_spine = abs(center_x - spine_x) <= SPINE_BAND_PT
            if near_spine and len(sorted_pages) >= 2:
                left_page_idx = sorted_pages[0]['page_index']
                right_page_idx = sorted_pages[1]['page_index']
                preferred_idx = left_page_idx if center_x <= spine_x else right_page_idx
                candidate = next((o for o in overlaps if o['page_index'] == preferred_idx), best)
                chosen = candidate

    return {
        'assigned_page_index': chosen['page_index'],
        'assigned_page_name': chosen['page_name'],
        'overlap_area': chosen['overlap_area'],
        'overlap_ratio': chosen['overlap_ratio'],
        'ambiguous': ambiguous
    }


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
