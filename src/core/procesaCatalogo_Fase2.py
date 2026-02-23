"""
Fase 2: Extracción semántica de módulos desde JSON de Fase 1.

Lee los JSON por página generados por Fase 1 y extrae información estructurada
de módulos del catálogo: descripciones, variantes, precios, plataformas.

Reglas aplicadas:
- R-IDML-01: id_modulo = 4 dígitos >1000, style Txt_8_Izq_numerico_gris
- R-IDML-03: id_modulo cierra el bloque de especificación
- R-IDML-05: Header signature con columnas Descripción/Código/M/Ancho/1..9
- R-IDML-08: Parse tabulated rows por tabs reales
- R-IDML-LINK-01: Plataformas desde EPS basename
- R-CFG-02: Múltiples id_modulo iguales = múltiples configuraciones
- R-MANO-01/02: mano_aplicable según columna M
- R-FIX-03: Grupos de precios variables (no hardcoded a 9)
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime

from utils import text_classifier


@dataclass
class ModuleBlock:
    """Bloque de módulo extraído de una página."""
    id_modulo: int
    description_lines: List[str] = field(default_factory=list)
    frente_lines: List[str] = field(default_factory=list)
    data_rows: List[str] = field(default_factory=list)
    page_number: str = ""
    global_page_number: int = 0
    source_idml: str = ""


@dataclass
class Variante:
    """Variante de módulo con referencia y precios."""
    referencia: str
    mano: Optional[str]
    ancho_cm: Optional[int] = None
    ancho_hasta_cm: Optional[int] = None
    alto_hasta_cm: Optional[int] = None
    precios: Dict[str, Optional[int]] = field(default_factory=dict)


@dataclass
class Configuracion:
    """Configuración de módulo (para IDs duplicados)."""
    config_index: int
    descripcion: List[str]
    frente: str
    mano_aplicable: bool
    variantes: List[Variante]
    eps_vinculo: Optional[str] = None


@dataclass
class Module:
    """Módulo completo con todas sus configuraciones."""
    id_modulo: int
    titulo_seccion: str
    plataformas: Optional[List[str]]
    configuraciones: List[Configuracion]
    source: Dict[str, any]


@dataclass
class Section:
    """Sección del catálogo."""
    titulo: str
    plataformas: Optional[List[str]]
    pages: List[int]


def load_page_jsons(input_dir: Path) -> List[Dict]:
    """
    Carga todos los page_*.json desde input_dir, ordenados por global_page_number.
    
    R-IDML-09: Cross-validate contra page_mapping si existe.
    """
    input_path = Path(input_dir)
    page_files = sorted(input_path.glob("page_*.json"))
    
    if not page_files:
        raise ValueError(f"No se encontraron archivos page_*.json en {input_dir}")
    
    pages = []
    for page_file in page_files:
        with open(page_file, 'r', encoding='utf-8') as f:
            page_data = json.load(f)
            pages.append(page_data)
    
    # Ordenar por global_page_number
    pages.sort(key=lambda p: p.get('global_page_number', 0))
    
    return pages


def classify_page(page_data: Dict) -> str:
    """
    Clasifica página como 'spec', 'index', 'diagram', u 'other'.
    
    R-SCOPE-01/02/03: Solo spec e index se procesan.
    
    - spec: tiene Txt_10_cab_1_9 + Txt_8_Der_tab_1_9 + Txt_8_Izq_numerico_gris
    - index: tiene Txt_10_Izq_indice
    - diagram/other: resto
    """
    paragraphs = page_data.get('text', {}).get('paragraphs', [])
    styles_used = {p.get('paragraph_style', '') for p in paragraphs}
    
    has_header = 'ParagraphStyle/Txt_10_cab_1_9' in styles_used
    has_data = 'ParagraphStyle/Txt_8_Der_tab_1_9' in styles_used
    has_module_id = 'ParagraphStyle/Txt_8_Izq_numerico_gris' in styles_used
    has_index = 'ParagraphStyle/Txt_10_Izq_indice' in styles_used
    
    if has_header and has_data and has_module_id:
        return 'spec'
    elif has_index:
        return 'index'
    elif has_header or has_data:
        # Caso edge: tabla sin IDs = posible diagram con texto
        return 'diagram'
    else:
        return 'other'


def extract_section_context(page_data: Dict) -> Tuple[str, Optional[List[str]]]:
    """
    Extrae título de sección (Enc_14) y plataformas desde EPS decorativos.
    
    R-IDML-06: Títulos de sección son contexto, no id_modulo.
    R-IDML-LINK-01: EPS con prefijo alfabético → plataformas.
    
    Returns:
        (titulo, plataformas) donde plataformas es None si no hay evidencia.
    """
    paragraphs = page_data.get('text', {}).get('paragraphs', [])
    graphics = page_data.get('graphics', [])
    
    # Extraer título
    titulo = None
    for p in paragraphs:
        if p.get('paragraph_style') == 'ParagraphStyle/Enc_14':
            titulo = p.get('text', '').strip()
            break
    
    # Extraer plataformas desde EPS decorativos
    plataformas_set = set()
    for g in graphics:
        link_uri = g.get('link_uri', '')
        basename = link_uri.split('/')[-1] if '/' in link_uri else link_uri
        
        # Patrón: prefijo alfabético + _XX_XX_NNN.eps
        match = re.match(r'^([A-Z]+)_\d{2}_\d{2}_\d{3}\.eps$', basename)
        if match:
            prefix = match.group(1)
            # Solo si el prefijo es enteramente letras (no numérico como ID de módulo)
            if prefix.isalpha() and len(prefix) > 1:
                # Cada letra es una plataforma
                plataformas_set.update(list(prefix))
    
    plataformas = sorted(list(plataformas_set)) if plataformas_set else None
    
    return titulo, plataformas


def is_page_footer(text: str) -> bool:
    """Detecta si un párrafo es pie de página (ej: '1.21')."""
    return bool(re.match(r'^\d+\.\d+$', text.strip()))


def split_logical_lines(text: str) -> List[str]:
    """
    Divide un texto en líneas lógicas respetando saltos internos de InDesign.

    InDesign suele usar U+2028 (line separator) dentro de un mismo párrafo.
    Si no se separa, puede pegar tokens entre líneas (ej: "H84" + "1 ..." => "H841 ...").
    """
    if not text:
        return []

    normalized = (
        text
        .replace('\u2028', '\n')
        .replace('\u2029', '\n')
        .replace('\r\n', '\n')
        .replace('\r', '\n')
    )

    lines = [line.strip() for line in normalized.split('\n')]
    return [line for line in lines if line]


def segment_module_blocks(page_data: Dict, current_section_title: str) -> List[ModuleBlock]:
    """
    Segmenta párrafos de página en bloques de módulo.
    
    R-IDML-01: id_modulo = 4 dígitos >1000, style Txt_8_Izq_numerico_gris.
    R-IDML-03: id_modulo cierra el bloque.
    R-IDML-07: Agrupar por banda vertical (Y overlap).
    
    Returns:
        Lista de ModuleBlock con contenido segmentado.
    """
    paragraphs = page_data.get('text', {}).get('paragraphs', [])
    page_number = page_data.get('page_number', '')
    global_page_number = page_data.get('global_page_number', 0)
    source_idml = page_data.get('source_idml', '')
    
    # Filtrar párrafos relevantes (excluir headers, títulos, footers)
    content_paragraphs = []
    for index, p in enumerate(paragraphs):
        style = p.get('paragraph_style', '')
        text = p.get('text', '').strip()

        if style == 'ParagraphStyle/Enc_14':
            continue
        if style == 'ParagraphStyle/Txt_10_cab_1_9':
            continue
        if style in ['ParagraphStyle/Txt_7_Der', 'ParagraphStyle/Txt_7_Izq'] and is_page_footer(text):
            continue

        content_paragraphs.append({
            'index': index,
            'style': style,
            'text': text,
            'x': float(p.get('x_pos', 0) or 0),
            'y': float(p.get('y_pos', 0) or 0)
        })

    # 1) Detectar marcadores de módulo (ID 4 dígitos >1000)
    module_markers = []
    content_without_ids = []
    for item in content_paragraphs:
        if item['style'] == 'ParagraphStyle/Txt_8_Izq_numerico_gris':
            id_text = re.sub(r'\s+', '', item['text'])
            if re.match(r'^\d{4}$', id_text):
                id_modulo = int(id_text)
                if id_modulo > 1000:
                    module_markers.append({
                        'id_modulo': id_modulo,
                        'x': item['x'],
                        'y': item['y'],
                        'index': item['index']
                    })
                    continue

        content_without_ids.append(item)

    if not module_markers:
        return []

    # Orden natural de bloques por posición vertical (y) y orden de aparición
    module_markers.sort(key=lambda marker: (marker['y'], marker['index']))

    blocks_by_marker = [
        {
            'id_modulo': marker['id_modulo'],
            'description': [],
            'frente': [],
            'data': []
        }
        for marker in module_markers
    ]

    # 2) Asignación determinista:
    #    a) Si el párrafo está en la misma banda vertical de un ID, usar el más cercano por Y absoluta.
    #    b) En otro caso, aplicar "ID cierra bloque" (primer ID por debajo).
    y_alignment_tolerance = 1.0
    same_row_tolerance = 18.0
    for item in content_without_ids:
        style = item['style']
        text = item['text']

        # a) Misma banda vertical de un ID (evita perder módulos con pequeñas diferencias de Y)
        same_row_candidates = [
            (idx, marker) for idx, marker in enumerate(module_markers)
            if abs(marker['y'] - item['y']) <= same_row_tolerance
        ]

        if same_row_candidates:
            nearest_idx = min(
                same_row_candidates,
                key=lambda pair: (
                    abs(pair[1]['y'] - item['y']),
                    abs(item['x'] - pair[1]['x']),
                    abs(item['index'] - pair[1]['index'])
                )
            )[0]
        else:
            # b) Regla principal: seleccionar el marcador con menor Y que siga por debajo
            below_candidates = [
                (idx, marker) for idx, marker in enumerate(module_markers)
                if marker['y'] >= (item['y'] - y_alignment_tolerance)
            ]

            if below_candidates:
                nearest_idx = min(
                    below_candidates,
                    key=lambda pair: (
                        pair[1]['y'] - item['y'],
                        abs(item['x'] - pair[1]['x']),
                        abs(item['index'] - pair[1]['index'])
                    )
                )[0]
            else:
                # Si la línea cae por debajo de todos los IDs, pertenece al último bloque
                nearest_idx = len(module_markers) - 1

        target_block = blocks_by_marker[nearest_idx]

        if style in ['ParagraphStyle/Txt_9_Izq', 'ParagraphStyle/Txt_8_Izq']:
            target_block['description'].extend(split_logical_lines(text))
        elif style == 'ParagraphStyle/Txt_7_Izq':
            target_block['frente'].extend(split_logical_lines(text))
        elif style == 'ParagraphStyle/Txt_8_Der_tab_1_9':
            target_block['data'].append(text)

    # 3) Materializar bloques finales
    blocks = []
    for block_data in blocks_by_marker:
        if not (block_data['description'] or block_data['frente'] or block_data['data']):
            continue

        blocks.append(ModuleBlock(
            id_modulo=block_data['id_modulo'],
            description_lines=block_data['description'],
            frente_lines=block_data['frente'],
            data_rows=block_data['data'],
            page_number=page_number,
            global_page_number=global_page_number,
            source_idml=source_idml
        ))

    return blocks


def parse_header_row(header_text: str) -> Tuple[List[str], str]:
    """
    Parsea fila de header para obtener columnas y detectar tipo de dimensión.
    
    R-IDML-05: Header signature.
    R-IDML-DIM-01: Variantes Ancho/Ancho hasta/Alto hasta.
    R-FIX-03: Grupos de precios variables.
    
    Returns:
        (columns, dimension_type) donde dimension_type es 'ancho_cm', 'ancho_hasta_cm', o 'alto_hasta_cm'.
    """
    columns = header_text.split('\t')
    
    # Detectar tipo de dimensión
    dimension_type = 'ancho_cm'  # default
    for col in columns:
        col_lower = col.lower()
        if 'ancho hasta' in col_lower:
            dimension_type = 'ancho_hasta_cm'
            break
        elif 'alto hasta' in col_lower:
            dimension_type = 'alto_hasta_cm'
            break
        elif 'ancho' in col_lower:
            dimension_type = 'ancho_cm'
    
    return columns, dimension_type


def parse_data_row(row_text: str, header_columns: List[str], dimension_type: str) -> Variante:
    """
    Parsea fila de datos tabulados en una Variante.
    
    R-IDML-08: Split por tabs reales.
    R-REF-01/02: Validación de referencias.
    
    Args:
        row_text: texto con tabs
        header_columns: columnas del header (ej: ['Descripción', 'Código', 'M', 'Ancho', '1', '2', ...])
        dimension_type: 'ancho_cm', 'ancho_hasta_cm', o 'alto_hasta_cm'
    
    Returns:
        Variante con campos parseados. Precio "-" → None.
    """
    fields = row_text.split('\t')
    
    # Mapeo: header tiene 'Descripción' pero en data no hay columna equivalente
    # data[0] = referencia (concatenada desde Descripción+Código en algunos casos)
    # data[1] = mano (si existe columna M)
    # data[2] = dimensión
    # data[3..] = precios
    
    referencia = fields[0] if len(fields) > 0 else ''
    
    # Detectar si hay columna M (segunda columna en header después de Descripción/Código)
    has_mano_col = 'M' in header_columns or 'm' in [c.lower() for c in header_columns]
    
    if has_mano_col:
        mano = fields[1].strip() if len(fields) > 1 and fields[1].strip() else None
        dimension_str = fields[2] if len(fields) > 2 else None
        precio_fields = fields[3:] if len(fields) > 3 else []
    else:
        mano = None
        dimension_str = fields[1] if len(fields) > 1 else None
        precio_fields = fields[2:] if len(fields) > 2 else []
    
    # Parsear dimensión
    dimension_value = None
    if dimension_str:
        try:
            dimension_value = int(dimension_str)
        except ValueError:
            pass
    
    # Parsear precios - obtener nombres de grupos desde header
    price_groups = []
    for col in header_columns:
        if col.isdigit():
            price_groups.append(col)
    
    precios = {}
    for i, group in enumerate(price_groups):
        if i < len(precio_fields):
            price_str = precio_fields[i].strip()
            if price_str == '-':
                precios[group] = None  # Precio no disponible
            else:
                try:
                    precios[group] = int(price_str)
                except ValueError:
                    precios[group] = None
        else:
            precios[group] = None
    
    # Construir Variante con el tipo de dimensión correcto
    variante = Variante(
        referencia=referencia,
        mano=mano,
        precios=precios
    )
    
    if dimension_type == 'ancho_cm':
        variante.ancho_cm = dimension_value
    elif dimension_type == 'ancho_hasta_cm':
        variante.ancho_hasta_cm = dimension_value
    elif dimension_type == 'alto_hasta_cm':
        variante.alto_hasta_cm = dimension_value
    
    return variante


def determine_mano_aplicable(variantes: List[Variante], header_columns: List[str]) -> bool:
    """
    Determina si mano es aplicable en este módulo.
    
    R-MANO-01: True solo si alguna fila tiene I/D.
    R-MANO-02: Si columna M existe pero está vacía → asignar I/D (pero aquí ya parseamos, así que si todas son None = False).
    
    Returns:
        True si hay valores I/D efectivos, False si columna vacía o no existe.
    """
    has_mano_col = 'M' in header_columns or 'm' in [c.lower() for c in header_columns]
    
    if not has_mano_col:
        return False
    
    # Verificar si alguna variante tiene mano no nula
    has_values = any(v.mano is not None for v in variantes)
    
    return has_values


def classify_configuration_text(componentes: List[str], frente_text: str) -> Dict[str, Any]:
    """
    Clasifica texto de configuración usando motor de reglas determinista.
    
    Aplica clasificación por prioridad a todas las líneas (componentes + frente):
    - descripcion_base: tipo de módulo ("Bajo...", "Columna...")
    - componentes: inventario físico ("2 Estantes...")
    - frente_puerta: códigos de frente ("Puerta PB..84")
    - restricciones: limitaciones ("No disponibles...")
    - montaje: instrucciones ("Desmontado", "derecha")
    - observaciones: notas no restrictivas
    - otros: fallback
    
    Args:
        componentes: Lista de líneas de componentes
        frente_text: Texto de frente/restricciones (puede contener múltiples líneas)
        
    Returns:
        Diccionario con categorías y listas de textos clasificados
    """
    # Preparar todas las líneas para clasificar
    all_lines = []
    
    # Agregar líneas de componentes
    if componentes:
        all_lines.extend(componentes)
    
    # Dividir frente_text en líneas lógicas
    if frente_text:
        frente_lines = split_logical_lines(frente_text)
        all_lines.extend(frente_lines)
    
    # Clasificar usando motor de reglas (salida compacta)
    return text_classifier.classify_lines(all_lines)


def classify_configuration_text_detailed(componentes: List[str], frente_text: str) -> Dict[str, Any]:
    """
    Clasificación detallada con trazabilidad por línea y resumen.
    """
    all_lines = []

    if componentes:
        all_lines.extend(componentes)

    if frente_text:
        frente_lines = split_logical_lines(frente_text)
        all_lines.extend(frente_lines)

    return text_classifier.classify_lines_with_trace(all_lines)


def extract_platforms_from_eps(link_uri: str) -> Optional[List[str]]:
    """
    Extrae plataformas desde basename de EPS.
    
    R-IDML-LINK-01: Solo EPS con prefijo alfabético multi-letra.
    EPS de módulo (ej: 1169_00_00_001.eps) → None.
    EPS decorativo (ej: ABDEF_00_00_001.eps) → ['A','B','D','E','F'].
    
    Returns:
        Lista de plataformas o None.
    """
    basename = link_uri.split('/')[-1] if '/' in link_uri else link_uri
    
    # Patrón: prefijo + _XX_XX_NNN.eps (prefijos válidos A-F)
    match = re.match(r'^([A-F]+)_\d{2}_\d{2}_\d{3}', basename)
    if match:
        prefix = match.group(1)
        # Aceptar tanto single-letter (A) como combinados (ABDEF)
        if prefix.isalpha() and len(prefix) >= 1:
            return sorted(list(prefix))
    
    return None


def get_graphic_center(graphic: Dict) -> Tuple[float, float]:
    """Calcula centro geométrico de un graphic desde item_rect con fallback a x_pos/y_pos."""
    rect = graphic.get('item_rect')
    if isinstance(rect, list) and len(rect) >= 4:
        x_min, y_min, x_max, y_max = rect[:4]
        return ((x_min + x_max) / 2.0, (y_min + y_max) / 2.0)
    return float(graphic.get('x_pos', 0)), float(graphic.get('y_pos', 0))


def find_nearest_platform_for_module_graphic(module_graphic: Dict, all_graphics: List[Dict]) -> Optional[Dict]:
    """
    Encuentra el EPS de plataforma más cercano al EPS del módulo.
    Prioriza misma página asignada (assigned_page).
    """
    module_assigned_page = module_graphic.get('assigned_page')
    module_x, module_y = get_graphic_center(module_graphic)

    platform_candidates = []
    for g in all_graphics:
        link_uri = g.get('link_uri', '')
        basename = link_uri.split('/')[-1] if '/' in link_uri else link_uri
        if not re.match(r'^[A-F]+_\d{2}_\d{2}_\d{3}\.eps$', basename, re.IGNORECASE):
            continue

        platform_assigned_page = g.get('assigned_page')
        same_page = (module_assigned_page is not None and platform_assigned_page == module_assigned_page)

        px, py = get_graphic_center(g)
        vertical_distance = abs(py - module_y)
        horizontal_distance = abs(px - module_x)
        weighted_distance = vertical_distance + (horizontal_distance * 0.35)

        platform_candidates.append({
            'graphic': g,
            'same_page': same_page,
            'distance': weighted_distance
        })

    if not platform_candidates:
        return None

    platform_candidates.sort(key=lambda item: (not item['same_page'], item['distance']))
    return platform_candidates[0]['graphic']


def match_eps_to_module(module_id: int, all_graphics: List[Dict], config_index: int) -> Tuple[Optional[str], Optional[List[str]]]:
    """
    Encuentra EPS vinculado a un módulo/configuración.
    
    Busca basename {module_id}_*_*_*.eps para config 0.
    Busca {module_id}-2P_*_*_*.eps para config 1.
    
    Returns:
        (link_uri, plataformas) o (None, None).
    """
    suffix = '' if config_index == 0 else '-2P'
    pattern = f'{module_id}{suffix}_'
    
    for g in all_graphics:
        link_uri = g.get('link_uri', '')
        basename = link_uri.split('/')[-1] if '/' in link_uri else link_uri
        
        if basename.startswith(pattern):
            nearest_platform = find_nearest_platform_for_module_graphic(g, all_graphics)
            platform_uri = nearest_platform.get('link_uri') if nearest_platform else None
            plataformas = extract_platforms_from_eps(platform_uri) if platform_uri else None
            return link_uri, plataformas
    
    return None, None


def process_module_blocks(
    blocks: List[ModuleBlock],
    header_columns: List[str],
    dimension_type: str,
    section_title: str,
    all_graphics: List[Dict]
) -> List[Module]:
    """
    Procesa bloques parseados en objetos Module completos.
    
    R-CFG-02: Agrupa bloques por id_modulo → múltiples configuraciones.
    """
    # Agrupar por id_modulo
    blocks_by_id = {}
    for block in blocks:
        if block.id_modulo not in blocks_by_id:
            blocks_by_id[block.id_modulo] = []
        blocks_by_id[block.id_modulo].append(block)
    
    modules = []
    
    for id_modulo, module_blocks in blocks_by_id.items():
        configuraciones = []
        source_pages = set()
        source_global_pages = set()
        source_idml = module_blocks[0].source_idml
        
        for config_idx, block in enumerate(module_blocks):
            # Parsear variantes
            variantes = []
            for row_text in block.data_rows:
                variante = parse_data_row(row_text, header_columns, dimension_type)
                variantes.append(variante)
            
            # Determinar mano_aplicable
            mano_aplicable = determine_mano_aplicable(variantes, header_columns)
            
            # Buscar EPS vinculado
            eps_uri, plataformas_eps = match_eps_to_module(id_modulo, all_graphics, config_idx)
            
            # Frente (mantener separación de líneas con \n para clasificación posterior)
            frente = '\n'.join(block.frente_lines) if block.frente_lines else ''
            
            config = Configuracion(
                config_index=config_idx,
                descripcion=block.description_lines,
                frente=frente,
                mano_aplicable=mano_aplicable,
                variantes=variantes,
                eps_vinculo=eps_uri
            )
            configuraciones.append(config)
            
            source_pages.add(block.page_number)
            source_global_pages.add(block.global_page_number)
        
        # Determinar plataformas del módulo (desde EPS de config 0)
        # R-IDML-LINK-01 aplicado per módulo, no heredado de sección
        module_plataformas = None
        if configuraciones:
            _, plataformas = match_eps_to_module(id_modulo, all_graphics, 0)
            module_plataformas = plataformas
        
        module = Module(
            id_modulo=id_modulo,
            titulo_seccion=section_title,
            plataformas=module_plataformas,
            configuraciones=configuraciones,
            source={
                'pages': sorted(list(source_pages)),
                'global_page_numbers': sorted(list(source_global_pages)),
                'source_idml': source_idml
            }
        )
        modules.append(module)
    
    return modules


def extract_modules_from_pages(pages: List[Dict]) -> Tuple[List[Module], List[Section], List[str]]:
    """
    Extrae todos los módulos de las páginas.
    
    Returns:
        (modules, sections, warnings)
    """
    modules = []
    sections = []
    warnings = []
    
    current_section_title = ''
    current_section_platforms = None
    current_section_pages = []
    
    # Acumular todos los graphics de todas las páginas del mismo spread
    # para resolver cross-page EPS references
    all_graphics = []
    for page in pages:
        all_graphics.extend(page.get('graphics', []))
    
    for page in pages:
        page_type = classify_page(page)
        page_num = page.get('page_number', '?')
        global_page_num = page.get('global_page_number', 0)
        
        if page_type != 'spec':
            warnings.append(f"INFO: Página {page_num} (global {global_page_num}) clasificada como '{page_type}', omitida")
            continue
        
        # Extraer contexto de sección
        section_title, section_platforms = extract_section_context(page)
        
        # Si cambió la sección, guardar la anterior
        if section_title and section_title != current_section_title:
            if current_section_title and current_section_pages:
                sections.append(Section(
                    titulo=current_section_title,
                    plataformas=current_section_platforms,
                    pages=current_section_pages.copy()
                ))
            current_section_title = section_title
            current_section_platforms = section_platforms
            current_section_pages = []
        
        current_section_pages.append(global_page_num)
        
        # Extraer header de la página
        paragraphs = page.get('text', {}).get('paragraphs', [])
        header_text = None
        for p in paragraphs:
            if p.get('paragraph_style') == 'ParagraphStyle/Txt_10_cab_1_9':
                header_text = p.get('text', '')
                break
        
        if not header_text:
            warnings.append(f"WARNING: Página {page_num} sin header de tabla (R-IDML-05)")
            continue
        
        header_columns, dimension_type = parse_header_row(header_text)
        
        # Segmentar bloques
        blocks = segment_module_blocks(page, current_section_title)
        
        if not blocks:
            warnings.append(f"INFO: Página {page_num} sin bloques de módulo detectados")
            continue
        
        # Procesar bloques en módulos
        page_modules = process_module_blocks(
            blocks,
            header_columns,
            dimension_type,
            current_section_title,
            all_graphics
        )
        
        modules.extend(page_modules)
    
    # Guardar última sección
    if current_section_title and current_section_pages:
        sections.append(Section(
            titulo=current_section_title,
            plataformas=current_section_platforms,
            pages=current_section_pages
        ))
    
    return modules, sections, warnings


def build_output(modules: List[Module], sections: List[Section], source_files: List[str]) -> Dict:
    """
    Construye el JSON de salida según el contrato definido.
    """
    total_configs = sum(len(m.configuraciones) for m in modules)
    total_variantes = sum(
        len(c.variantes) 
        for m in modules 
        for c in m.configuraciones
    )
    
    output = {
        'metadata': {
            'generated_at': datetime.now().isoformat(),
            'source_files': source_files,
            'total_modules': len(modules),
            'total_configurations': total_configs,
            'total_variantes': total_variantes,
            'total_pages_processed': len(source_files),
            'phase2_version': '1.0.0'
        },
        'sections': [
            {
                'titulo': s.titulo,
                'plataformas': s.plataformas,
                'pages': s.pages
            }
            for s in sections
        ],
        'modules': []
    }
    
    # Convertir módulos a dict (serialización)
    for module in modules:
        module_dict = {
            'id_modulo': module.id_modulo,
            'titulo_seccion': module.titulo_seccion,
            'plataformas': module.plataformas,
            'configuraciones': [],
            'source': module.source
        }
        
        for config in module.configuraciones:
            detailed_classification = classify_configuration_text_detailed(config.descripcion, config.frente)
            text_classification = detailed_classification.get('categorias', {})
            componentes_limpios = text_classifier.preprocess_lines(config.descripcion)

            config_dict = {
                'config_index': config.config_index,
                # Esquema semántico limpio (sin duplicar contenido)
                'componentes': componentes_limpios,
                'descripcion': config.frente,
                'texto_clasificado': text_classification,
                'clasificacion_detallada': {
                    'lineas_clasificadas': detailed_classification.get('lineas_clasificadas', []),
                    'resumen': detailed_classification.get('resumen', {})
                },
                'mano_aplicable': config.mano_aplicable,
                'variantes': [],
                'eps_vinculo': config.eps_vinculo
            }
            
            for variante in config.variantes:
                variante_dict = {
                    'referencia': variante.referencia,
                    'mano': variante.mano,
                    'precios': variante.precios
                }
                
                # Añadir campo de dimensión según esté presente
                if variante.ancho_cm is not None:
                    variante_dict['ancho_cm'] = variante.ancho_cm
                if variante.ancho_hasta_cm is not None:
                    variante_dict['ancho_hasta_cm'] = variante.ancho_hasta_cm
                if variante.alto_hasta_cm is not None:
                    variante_dict['alto_hasta_cm'] = variante.alto_hasta_cm
                
                config_dict['variantes'].append(variante_dict)
            
            module_dict['configuraciones'].append(config_dict)
        
        output['modules'].append(module_dict)
    
    return output


def run_fase2(input_dir: str, output_file: str) -> Tuple[Dict, List[str]]:
    """
    Ejecuta Fase 2 completa.
    
    Returns:
        (output_json, warnings)
    """
    input_path = Path(input_dir)
    
    # Cargar páginas
    pages = load_page_jsons(input_path)
    source_files = [f"page_{i+1}.json" for i in range(len(pages))]
    
    # Extraer módulos
    modules, sections, warnings = extract_modules_from_pages(pages)
    
    # Construir output
    output = build_output(modules, sections, source_files)
    
    # Guardar
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    return output, warnings
