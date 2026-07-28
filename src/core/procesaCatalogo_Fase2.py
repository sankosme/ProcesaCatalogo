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
from collections import Counter

from utils import text_classifier
from core.catalog_info_processors import build_catalog_info_entry

KNOWN_VARIANT_OVERRIDES: Dict[Tuple[str, str, str], Dict[str, Any]] = {
    # Corrección validada contra catálogo final (IDML con fila incompleta).
    # Lote 6.2, página 6.26, módulo 1983: referencia L BCS 50 66 35 GGI.
    (
        "6.2.Módulos Living 2025-01-10 ES.idml",
        "6.26",
        "L BCS 50 66 35 GGI",
    ): {
        "ancho_cm": 50,
        "precios": {
            "1": 306,
            "2": 320,
            "3": 322,
            "4": 323,
            "5": 339,
            "6": 356,
            "7": 376,
            "8": 423,
            "9": 445,
        },
    },
    (
        "6.2.Módulos Living 2025-01-10 ES.idml",
        "6.26",
        "L BCS 60 66 35 GGI",
    ): {
        "ancho_cm": 60,
        "precios": {
            "1": 306,
            "2": 320,
            "3": 322,
            "4": 323,
            "5": 339,
            "6": 356,
            "7": 376,
            "8": 423,
            "9": 445,
        },
    },
}

KNOWN_CONFIG_EPS_OVERRIDES: Dict[Tuple[str, str, int, int], str] = {
    # Corrección validada visualmente en IDML:
    # módulo 4714 apunta al EPS 4734 aunque el nombre no coincide.
    (
        "7. Frentes y puertas 2024-12-19 ES.idml",
        "7.9",
        4714,
        0,
    ): "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/4/47/4734_00_00_001.eps",
    # Reutilización intencional: en página 11.9 el canto 338-8810 usa la misma
    # imagen técnica que 338-8808.
    (
        "11. Varios 2024-12-19 ES.idml",
        "11.9",
        8810,
        0,
    ): "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/3/33/338-8808_00_00_001.eps",
    # En 12.23 el módulo 351-4505 apunta en origen al EPS 353-4505.
    (
        "12. Encimeras 2025-01-22 ES.idml",
        "12.23",
        4505,
        0,
    ): "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/3/35/353-4505_00_00_001.eps",
}

HEADER_TABLE_STYLES = {
    'ParagraphStyle/Txt_10_cab_1_9',
    'ParagraphStyle/Txt_10_cab_1_5',
    'ParagraphStyle/Txt_10_cab_1_9_C',
    'ParagraphStyle/Txt_10_cab_1_5_C',
}

DATA_TABLE_STYLES = {
    'ParagraphStyle/Txt_8_Der_tab_1_9',
    'ParagraphStyle/Txt_8_Der_tab_1_5',
    'ParagraphStyle/Txt_8_Der_tab_1_3',
    'ParagraphStyle/Txt_8_Der_tab_precio',
    'ParagraphStyle/Txt_8_Der_tab_1_9_C',
    'ParagraphStyle/Txt_8_Der_tab_1_5_C',
    'ParagraphStyle/Txt_8_Der_tab_1_3_C',
}


@dataclass
class ModuleBlock:
    """Bloque de módulo extraído de una página."""
    id_modulo: int
    module_code_full: Optional[str] = None
    numeric_codes: List[str] = field(default_factory=list)
    numeric_code_details: List[Dict[str, Any]] = field(default_factory=list)
    description_lines: List[str] = field(default_factory=list)
    shared_context_lines: List[str] = field(default_factory=list)
    frente_lines: List[str] = field(default_factory=list)
    data_rows: List[str] = field(default_factory=list)
    data_style: Optional[str] = None
    anchor_y: float = 0.0
    page_number: str = ""
    global_page_number: int = 0
    source_idml: str = ""


@dataclass
class Variante:
    """Variante de módulo con referencia y precios."""
    referencia: str
    mano: Optional[str]
    ancho_cm: Optional[float] = None
    ancho_hasta_cm: Optional[float] = None
    alto_hasta_cm: Optional[float] = None
    pr_hasta_cm: Optional[float] = None
    precios: Dict[str, Optional[float]] = field(default_factory=dict)


@dataclass
class Configuracion:
    """Configuración de módulo (para IDs duplicados)."""
    config_index: int
    descripcion: List[str]
    contexto_compartido: List[str]
    frente: str
    mano_aplicable: bool
    variantes: List[Variante]
    dimension_type: Optional[str] = None
    codigos_numericos: List[str] = field(default_factory=list)
    codigos_numericos_detalle: List[Dict[str, Any]] = field(default_factory=list)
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
    if '__backup_' in input_path.name.lower():
        raise ValueError(f"No se procesan carpetas de backup: {input_path}")

    page_files = sorted(
        page_file for page_file in input_path.glob("page_*.json")
        if re.match(r'^page_\d+\.json$', page_file.name)
        and '__backup_' not in page_file.name.lower()
    )
    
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
    
    has_header = any(style in styles_used for style in HEADER_TABLE_STYLES)
    has_data = any(style in styles_used for style in DATA_TABLE_STYLES)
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


def extract_numeric_codes_marker(text: str) -> Optional[Dict[str, Any]]:
    """
    Extrae marcador de bloque desde párrafos tipo "Códigos numéricos:".

    Ejemplo:
    - Códigos numéricos:
      455-8223 (1,3 cm)
      491-8223 (1,8 cm)
    """
    lines = split_logical_lines(text)
    if not lines:
        return None

    normalized_blob = " ".join(lines).lower()
    if "códigos numéricos" not in normalized_blob and "codigos numericos" not in normalized_blob:
        return None

    detail_matches = []
    for line in lines:
        match = re.search(
            r'\b([A-Z0-9]{1,6}-\d{4})\b\s*\(([\d.,]+)\s*cm\)',
            line,
            flags=re.IGNORECASE
        )
        if not match:
            continue

        code = match.group(1).upper()
        thickness_text = match.group(2).replace(',', '.')
        try:
            espesor_cm = float(thickness_text)
        except ValueError:
            continue

        series_match = re.match(r'^([A-Z0-9]{1,6})-(\d{4})$', code)
        if not series_match:
            continue

        detail_matches.append({
            'codigo': code,
            'serie': series_match.group(1),
            'espesor_cm': espesor_cm,
            'id_modulo': int(series_match.group(2)),
        })

    codes = re.findall(r'\b([A-Z0-9]{1,6}-\d{4})\b', " ".join(lines), flags=re.IGNORECASE)
    if not codes and not detail_matches:
        return None

    unique_codes = list(dict.fromkeys(
        [code.upper() for code in codes] +
        [detail['codigo'] for detail in detail_matches]
    ))
    suffix_match = re.search(r'-(\d{4})$', unique_codes[0])
    if not suffix_match:
        return None

    unique_details = []
    seen_detail_codes = set()
    for detail in detail_matches:
        if detail['codigo'] in seen_detail_codes:
            continue
        seen_detail_codes.add(detail['codigo'])
        unique_details.append(detail)

    return {
        'id_modulo': int(suffix_match.group(1)),
        'module_code_full': unique_codes[0],
        'numeric_codes': unique_codes,
        'numeric_code_details': unique_details,
    }


def segment_module_blocks(page_data: Dict, current_section_title: str) -> List[ModuleBlock]:
    """
    Segmenta párrafos de página en bloques de módulo.
    
    R-IDML-01: id_modulo = 4 dígitos >1000, style Txt_8_Izq_numerico_gris.
    Soporta también formato serie-código (ej: 325-3716), usando el sufijo de 4 dígitos como id.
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
            marker_match = re.match(r'^(?:([A-Z0-9]{1,6})-)?(\d{4})$', id_text, re.IGNORECASE)
            if marker_match:
                id_modulo = int(marker_match.group(2))
                has_series_prefix = bool(marker_match.group(1))
                if has_series_prefix or id_modulo > 1000:
                    module_markers.append({
                        'id_modulo': id_modulo,
                        'module_code_full': id_text if marker_match.group(1) else None,
                        'numeric_codes': [id_text.upper()] if marker_match.group(1) else [],
                        'numeric_code_details': [],
                        'marker_mode': 'footer',
                        'anchor_y': item['y'],
                        'x': item['x'],
                        'y': item['y'],
                        'index': item['index']
                    })
                    continue

            numeric_marker = extract_numeric_codes_marker(item['text'])
            if numeric_marker and (
                str(numeric_marker.get('module_code_full') or '').strip()
                or int(numeric_marker['id_modulo']) > 1000
            ):
                module_markers.append({
                    'id_modulo': int(numeric_marker['id_modulo']),
                    'module_code_full': numeric_marker.get('module_code_full'),
                    'numeric_codes': list(numeric_marker.get('numeric_codes', []) or []),
                    'numeric_code_details': list(numeric_marker.get('numeric_code_details', []) or []),
                    'marker_mode': 'header',
                    'anchor_y': item['y'],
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
    use_header_markers = all(marker.get('marker_mode') == 'header' for marker in module_markers)
    use_footer_markers = all(marker.get('marker_mode') == 'footer' for marker in module_markers)

    # Detectar texto contextual compartido:
    # 1) por subsección (entre Enc_14 y el primer marcador)
    # 2) por cabecera de tabla (entre header y el primer marcador bajo esa tabla)
    shared_context_spans = []

    def _append_shared_context_span(
        content_start_y: float,
        content_end_y: float,
        apply_start_y: float,
        apply_end_y: float,
        allowed_styles: set[str],
        distribution_mode: str = 'all_blocks',
    ) -> None:
        if content_end_y <= content_start_y or apply_end_y <= apply_start_y:
            return

        relevant_markers = [
            marker for marker in module_markers
            if apply_start_y <= marker['y'] < apply_end_y
        ]
        if not relevant_markers:
            return

        shared_lines = []
        seen_lines = set()

        for p in paragraphs:
            style = p.get('paragraph_style', '')
            if style not in allowed_styles:
                continue

            text = p.get('text', '').strip()
            if not text:
                continue

            y = float(p.get('y_pos', 0) or 0)
            if y <= content_start_y or y >= content_end_y:
                continue

            for line in split_logical_lines(text):
                line = line.replace('\t', ' ').strip()
                if not line or line in seen_lines:
                    continue
                seen_lines.add(line)
                shared_lines.append(line)

        if shared_lines:
            shared_context_spans.append({
                'content_start_y': content_start_y,
                'content_end_y': content_end_y,
                'start_y': apply_start_y,
                'end_y': apply_end_y,
                'lines': shared_lines,
                'distribution_mode': distribution_mode,
            })

    header_marker_entries = []
    for index, p in enumerate(paragraphs):
        if p.get('paragraph_style') not in HEADER_TABLE_STYLES:
            continue
        header_marker_entries.append({
            'index': index,
            'y': float(p.get('y_pos', 0) or 0),
        })

    header_marker_entries.sort(key=lambda item: (item['y'], item['index']))

    enc14_entries = []
    for index, p in enumerate(paragraphs):
        if p.get('paragraph_style') != 'ParagraphStyle/Enc_14':
            continue
        enc14_entries.append({
            'index': index,
            'y': float(p.get('y_pos', 0) or 0),
        })

    enc14_entries.sort(key=lambda item: (item['y'], item['index']))
    header_start_ys = sorted(entry['y'] for entry in header_marker_entries)
    for idx, heading in enumerate(enc14_entries):
        start_y = heading['y']
        next_enc14_y = enc14_entries[idx + 1]['y'] if idx + 1 < len(enc14_entries) else float('inf')
        first_header_y = min((y for y in header_start_ys if start_y < y < next_enc14_y), default=None)

        if first_header_y is not None:
            next_header_after_first = min(
                (y for y in header_start_ys if first_header_y < y < next_enc14_y),
                default=next_enc14_y
            )
            _append_shared_context_span(
                content_start_y=start_y,
                content_end_y=first_header_y,
                apply_start_y=first_header_y,
                apply_end_y=next_header_after_first,
                allowed_styles={
                    'ParagraphStyle/Txt_8_Izq',
                    'ParagraphStyle/Txt_7_Izq',
                    'ParagraphStyle/Txt_8_tablas_inf_4_izq',
                }
            )
        else:
            markers_in_range = [
                marker for marker in module_markers
                if start_y < marker['y'] < next_enc14_y
            ]
            if markers_in_range:
                first_marker_y = min(marker['y'] for marker in markers_in_range)
                _append_shared_context_span(
                    content_start_y=start_y,
                    content_end_y=first_marker_y,
                    apply_start_y=start_y,
                    apply_end_y=next_enc14_y,
                    allowed_styles={
                        'ParagraphStyle/Txt_8_Izq',
                        'ParagraphStyle/Txt_7_Izq',
                        'ParagraphStyle/Txt_8_tablas_inf_4_izq',
                    }
                )

    for idx, heading in enumerate(header_marker_entries):
        next_header_y = header_marker_entries[idx + 1]['y'] if idx + 1 < len(header_marker_entries) else float('inf')
        next_section_y = min(
            [enc['y'] for enc in enc14_entries if enc['y'] > heading['y']],
            default=float('inf')
        )
        end_y = min(next_header_y, next_section_y)
        markers_in_range = [
            marker for marker in module_markers
            if heading['y'] < marker['y'] < end_y
        ]
        if markers_in_range:
            first_marker_y = min(marker['y'] for marker in markers_in_range)
            _append_shared_context_span(
                content_start_y=heading['y'],
                content_end_y=first_marker_y,
                apply_start_y=heading['y'],
                apply_end_y=end_y,
                allowed_styles={
                    'ParagraphStyle/Txt_8_Izq',
                    'ParagraphStyle/Txt_7_Izq',
                    'ParagraphStyle/Txt_10_Izq_cab_tab_colores',
                    'ParagraphStyle/Txt_8_Izq_tab_colores',
                },
                distribution_mode='first_block',
            )

    blocks_by_marker = [
        {
            'id_modulo': marker['id_modulo'],
            'module_code_full': marker.get('module_code_full'),
            'numeric_codes': list(marker.get('numeric_codes', []) or []),
            'numeric_code_details': list(marker.get('numeric_code_details', []) or []),
            'data_style': None,
            'anchor_y': float(marker.get('anchor_y', 0.0) or 0.0),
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

        is_shared_intro = any(
            span['content_start_y'] < item['y'] < span['content_end_y']
            for span in shared_context_spans
        )
        if is_shared_intro and style in {
            'ParagraphStyle/Txt_8_Izq',
            'ParagraphStyle/Txt_7_Izq',
            'ParagraphStyle/Txt_8_tablas_inf_4_izq',
            'ParagraphStyle/Txt_10_Izq_cab_tab_colores',
            'ParagraphStyle/Txt_8_Izq_tab_colores',
        }:
            continue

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
            if use_header_markers:
                # Páginas tipo "Códigos numéricos": el marcador abre bloque.
                above_candidates = [
                    (idx, marker) for idx, marker in enumerate(module_markers)
                    if marker['y'] <= (item['y'] + y_alignment_tolerance)
                ]
                if above_candidates:
                    nearest_idx = max(
                        above_candidates,
                        key=lambda pair: (
                            pair[1]['y'],
                            -abs(item['x'] - pair[1]['x']),
                            -abs(item['index'] - pair[1]['index'])
                        )
                    )[0]
                else:
                    nearest_idx = 0
            elif use_footer_markers:
                # Regla clásica: el marcador cierra bloque (ID debajo del contenido).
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
            else:
                # Página mixta: conviven marcadores que abren bloque (header) y
                # marcadores clásicos que cierran bloque (footer). Se evalúan ambos
                # sentidos y se elige el candidato verticalmente más cercano.
                above_header_candidates = [
                    (idx, marker) for idx, marker in enumerate(module_markers)
                    if marker.get('marker_mode') == 'header'
                    and marker['y'] <= (item['y'] + y_alignment_tolerance)
                ]
                below_footer_candidates = [
                    (idx, marker) for idx, marker in enumerate(module_markers)
                    if marker.get('marker_mode') == 'footer'
                    and marker['y'] >= (item['y'] - y_alignment_tolerance)
                ]

                best_header = None
                if above_header_candidates:
                    best_header = max(
                        above_header_candidates,
                        key=lambda pair: (
                            pair[1]['y'],
                            -abs(item['x'] - pair[1]['x']),
                            -abs(item['index'] - pair[1]['index'])
                        )
                    )

                best_footer = None
                if below_footer_candidates:
                    best_footer = min(
                        below_footer_candidates,
                        key=lambda pair: (
                            pair[1]['y'] - item['y'],
                            abs(item['x'] - pair[1]['x']),
                            abs(item['index'] - pair[1]['index'])
                        )
                    )

                if best_header and best_footer:
                    header_distance = abs(item['y'] - best_header[1]['y'])
                    footer_distance = abs(best_footer[1]['y'] - item['y'])
                    nearest_idx = best_header[0] if header_distance <= footer_distance else best_footer[0]
                elif best_header:
                    nearest_idx = best_header[0]
                elif best_footer:
                    nearest_idx = best_footer[0]
                else:
                    nearest_idx = 0

        target_block = blocks_by_marker[nearest_idx]

        if style in ['ParagraphStyle/Txt_9_Izq', 'ParagraphStyle/Txt_8_Izq', 'ParagraphStyle/Txt_8_Izq_numerico_gris']:
            target_block['description'].extend(split_logical_lines(text))
        elif style == 'ParagraphStyle/Txt_7_Izq':
            target_block['frente'].extend(split_logical_lines(text))
        elif style in DATA_TABLE_STYLES:
            target_block['data'].append(text)
            if not target_block.get('data_style'):
                target_block['data_style'] = style

    # 3) Materializar bloques finales
    shared_context_by_block: Dict[int, List[str]] = {idx: [] for idx in range(len(blocks_by_marker))}
    for span in shared_context_spans:
        span_block_indices = [
            idx for idx, block_data in enumerate(blocks_by_marker)
            if span['start_y'] <= float(block_data.get('anchor_y', 0.0) or 0.0) < span['end_y']
        ]
        if not span_block_indices:
            continue

        color_gp_table = parse_color_gp_table(span.get('lines', []))
        color_groups = list(color_gp_table.get('grupos', [])) if color_gp_table else []

        if color_gp_table and len(color_groups) > 1 and len(span_block_indices) > 1:
            header_line = "Color principal GP"
            for group_idx, group in enumerate(color_groups):
                if group_idx >= len(span_block_indices):
                    break
                target_idx = span_block_indices[group_idx]
                group_lines = [header_line]
                familia = str(group.get('familia', '') or '').strip()
                if familia:
                    group_lines.append(familia)
                for item in group.get('items', []) or []:
                    if not isinstance(item, dict):
                        continue
                    codigo_color = str(item.get('codigo_color', '') or '').strip()
                    color = str(item.get('color', '') or '').strip()
                    gp = item.get('gp')
                    line = f"{codigo_color} {color} {gp}".strip()
                    if line:
                        group_lines.append(line)
                for line in group_lines:
                    if line and line not in shared_context_by_block[target_idx]:
                        shared_context_by_block[target_idx].append(line)
            continue

        target_indices = span_block_indices[:1] if span.get('distribution_mode') == 'first_block' else span_block_indices
        for target_idx in target_indices:
            for line in span.get('lines', []):
                if line and line not in shared_context_by_block[target_idx]:
                    shared_context_by_block[target_idx].append(line)

    blocks = []
    for idx, block_data in enumerate(blocks_by_marker):
        if not (block_data['description'] or block_data['frente'] or block_data['data']):
            continue

        shared_context_lines = list(shared_context_by_block.get(idx, []) or [])

        blocks.append(ModuleBlock(
            id_modulo=block_data['id_modulo'],
            module_code_full=block_data.get('module_code_full'),
            numeric_codes=list(block_data.get('numeric_codes', []) or []),
            numeric_code_details=list(block_data.get('numeric_code_details', []) or []),
            description_lines=block_data['description'],
            shared_context_lines=shared_context_lines,
            frente_lines=block_data['frente'],
            data_rows=block_data['data'],
            data_style=block_data.get('data_style'),
            anchor_y=float(block_data.get('anchor_y', 0.0) or 0.0),
            page_number=page_number,
            global_page_number=global_page_number,
            source_idml=source_idml
        ))

    return blocks


def parse_header_row(header_text: str) -> Tuple[List[str], Optional[str]]:
    """
    Parsea fila de header para obtener columnas y detectar tipo de dimensión.
    
    R-IDML-05: Header signature.
    R-IDML-DIM-01: Variantes Ancho/Ancho hasta/Alto/Alto hasta/Pr/Pr hasta.
    R-FIX-03: Grupos de precios variables.
    
    Returns:
        (columns, dimension_type) donde dimension_type puede ser
        'ancho_cm', 'ancho_hasta_cm', 'alto_hasta_cm', 'pr_hasta_cm' o None.
    """
    columns = header_text.split('\t')
    
    # Detectar tipo de dimensión
    dimension_type = None
    for col in columns:
        col_lower = " ".join(str(col).lower().split())
        if 'ancho hasta' in col_lower:
            dimension_type = 'ancho_hasta_cm'
            break
        elif 'pr hasta' in col_lower or col_lower == 'pr':
            dimension_type = 'pr_hasta_cm'
            break
        elif 'alto hasta' in col_lower or col_lower == 'alto':
            dimension_type = 'alto_hasta_cm'
            break
        elif 'ancho' in col_lower:
            dimension_type = 'ancho_cm'
    
    return columns, dimension_type


def parse_data_row(row_text: str, header_columns: List[str], dimension_type: Optional[str]) -> Optional[Variante]:
    """
    Parsea fila de datos tabulados en una Variante.
    
    R-IDML-08: Split por tabs reales.
    R-REF-01/02: Validación de referencias.
    
    Args:
        row_text: texto con tabs
        header_columns: columnas del header (ej: ['Descripción', 'Código', 'M', 'Ancho', '1', '2', ...])
        dimension_type: 'ancho_cm', 'ancho_hasta_cm', 'alto_hasta_cm', 'pr_hasta_cm' o None
    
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
        if dimension_type:
            dimension_str = fields[2] if len(fields) > 2 else None
            precio_fields = fields[3:] if len(fields) > 3 else []
        else:
            dimension_str = None
            precio_fields = fields[2:] if len(fields) > 2 else []
    else:
        mano = None
        if dimension_type:
            dimension_str = fields[1] if len(fields) > 1 else None
            precio_fields = fields[2:] if len(fields) > 2 else []
        else:
            dimension_str = None
            precio_fields = fields[1:] if len(fields) > 1 else []
    
    # Parsear dimensión (admite enteros y decimales con coma)
    dimension_value = None
    if dimension_str:
        try:
            dimension_value = int(dimension_str)
        except ValueError:
            try:
                normalized_dimension = dimension_str.replace(',', '.')
                dimension_value = float(normalized_dimension)
            except ValueError:
                pass
    
    # Parsear precios - obtener nombres de grupos desde header
    price_groups = []
    for col in header_columns:
        if col.isdigit():
            price_groups.append(col)
    if not price_groups:
        has_single_price = any("precio" in " ".join(str(col).lower().split()) for col in header_columns)
        if has_single_price:
            price_groups.append('1')

    # En tablas de precio simple el IDML a veces deja tabs intermedios vacíos:
    # "V CAL50\t\t6". Para estos casos hay que tomar el último valor no vacío
    # como precio efectivo.
    if len(price_groups) == 1 and not dimension_type:
        condensed_price_fields = [field.strip() for field in precio_fields if field.strip()]
        if condensed_price_fields:
            precio_fields = [condensed_price_fields[-1]]

    precios = {}
    has_numeric_price = False
    has_placeholder_price = False
    for i, group in enumerate(price_groups):
        if i < len(precio_fields):
            price_str = precio_fields[i].strip()
            if price_str == '-':
                precios[group] = None  # Precio no disponible
            else:
                try:
                    normalized_price = price_str.replace(',', '.')
                    numeric_value = float(normalized_price)
                    precios[group] = int(numeric_value) if numeric_value.is_integer() else numeric_value
                    has_numeric_price = True
                except ValueError:
                    precios[group] = None
                    if re.fullmatch(r'[xX]+', price_str):
                        has_placeholder_price = True
        else:
            precios[group] = None

    # Caso IDML no final: fila con placeholders ("xxxx") sin ningún precio numérico.
    # Se omite para evitar variantes fantasma en QA y salida final.
    if has_placeholder_price and not has_numeric_price:
        return None
    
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
    elif dimension_type == 'pr_hasta_cm':
        variante.pr_hasta_cm = dimension_value
    
    return variante


def extract_page_headers(page_data: Dict) -> List[Dict[str, Any]]:
    """
    Extrae todas las cabeceras tabulares utilizables de la página.

    Cada entrada incluye posición Y para poder asignar cabecera por bloque.
    """
    headers = []
    paragraphs = page_data.get('text', {}).get('paragraphs', [])

    for p in paragraphs:
        style = p.get('paragraph_style', '')
        if style not in HEADER_TABLE_STYLES:
            continue

        header_text = p.get('text', '')
        columns, dimension_type = parse_header_row(header_text)
        price_groups = [col for col in columns if str(col).isdigit()]
        if not price_groups:
            has_single_price = any("precio" in " ".join(str(col).lower().split()) for col in columns)
            if has_single_price:
                price_groups = ['1']

        headers.append({
            'y': float(p.get('y_pos', 0) or 0),
            'style': style,
            'columns': columns,
            'dimension_type': dimension_type,
            'price_group_count': len(price_groups),
        })

    headers.sort(key=lambda item: item['y'])
    return headers


def resolve_header_for_block(block: ModuleBlock, header_entries: List[Dict[str, Any]]) -> Tuple[List[str], Optional[str]]:
    """
    Selecciona la cabecera más adecuada para un bloque según posición y tipo de tabla.
    """
    if not header_entries:
        return [], None

    expected_price_groups = None
    if block.data_style in {'ParagraphStyle/Txt_8_Der_tab_1_3', 'ParagraphStyle/Txt_8_Der_tab_1_3_C'}:
        expected_price_groups = 3
    elif block.data_style in {'ParagraphStyle/Txt_8_Der_tab_1_5', 'ParagraphStyle/Txt_8_Der_tab_1_5_C'}:
        expected_price_groups = 5
    elif block.data_style in {'ParagraphStyle/Txt_8_Der_tab_1_9', 'ParagraphStyle/Txt_8_Der_tab_1_9_C'}:
        expected_price_groups = 9
    elif block.data_style == 'ParagraphStyle/Txt_8_Der_tab_precio':
        expected_price_groups = 1

    candidates = [entry for entry in header_entries if entry['y'] <= (block.anchor_y + 1.0)]
    if not candidates:
        candidates = list(header_entries)

    if expected_price_groups is not None:
        typed_candidates = [
            entry for entry in candidates
            if int(entry.get('price_group_count', 0) or 0) == expected_price_groups
        ]
        if typed_candidates:
            candidates = typed_candidates

    chosen = max(candidates, key=lambda item: item['y'])
    return list(chosen.get('columns', []) or []), chosen.get('dimension_type')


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
    
    # Patrón: prefijo + _XX_XX_NNN.eps (prefijos alfabéticos, ej. A, ABDEF, CS)
    match = re.match(r'^([A-Z]+)_\d{2}_\d{2}_\d{3}', basename, re.IGNORECASE)
    if match:
        prefix = match.group(1).upper()
        # Aceptar tanto single-letter (A) como combinados (ABDEF, CS)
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
        if not re.match(r'^[A-Z]+_\d{2}_\d{2}_\d{3}\.eps$', basename, re.IGNORECASE):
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


def match_eps_to_module(
    module_id: int,
    all_graphics: List[Dict],
    config_index: int,
    module_code_full: Optional[str] = None
) -> Tuple[Optional[str], Optional[List[str]]]:
    """
    Encuentra EPS vinculado a un módulo/configuración.
    
    Busca basename {module_id}_*_*_*.eps para config 0.
    Busca {module_id}-2P_*_*_*.eps para config 1.
    
    Returns:
        (link_uri, plataformas) o (None, None).
    """
    strict_pattern = re.compile(
        rf'^{module_id}(?:[A-Z]+)?(?:-2P)?_\d{{2}}_\d{{2}}_\d{{3}}\.eps$',
        re.IGNORECASE
    )
    full_code_patterns = []
    if module_code_full:
        escaped_full = re.escape(module_code_full)
        full_code_patterns.append(re.compile(
            rf'^{escaped_full}(?:[A-Z]+)?(?:-2P)?_\d{{2}}_\d{{2}}_\d{{3}}\.eps$',
            re.IGNORECASE
        ))
        # Algunos códigos aparecen en texto con prefijo alfabético (ej: A331-2492),
        # pero el EPS usa solo la parte numérica (331-2492).
        alt_code = re.sub(r'^([A-Z]+)(\d+-\d+)$', r'\2', module_code_full, flags=re.IGNORECASE)
        if alt_code != module_code_full:
            escaped_alt = re.escape(alt_code)
            full_code_patterns.append(re.compile(
                rf'^{escaped_alt}(?:[A-Z]+)?(?:-2P)?_\d{{2}}_\d{{2}}_\d{{3}}\.eps$',
                re.IGNORECASE
            ))
    expected_suffix = '-2P' if config_index > 0 else ''

    matched = []
    for g in all_graphics:
        link_uri = g.get('link_uri', '')
        basename = link_uri.split('/')[-1] if '/' in link_uri else link_uri
        if any(pattern.match(basename) for pattern in full_code_patterns) or strict_pattern.match(basename):
            matched.append(g)

    if not matched:
        return None, None

    preferred = []
    fallback = []
    for g in matched:
        link_uri = g.get('link_uri', '')
        basename = link_uri.split('/')[-1] if '/' in link_uri else link_uri
        has_2p = "-2P_" in basename.upper()
        if module_code_full:
            has_2p = has_2p or False
        if (expected_suffix == '-2P' and has_2p) or (expected_suffix == '' and not has_2p):
            preferred.append(g)
        else:
            fallback.append(g)

    chosen_graphics = preferred if preferred else fallback
    chosen = chosen_graphics[0]
    nearest_platform = find_nearest_platform_for_module_graphic(chosen, all_graphics)
    platform_uri = nearest_platform.get('link_uri') if nearest_platform else None
    plataformas = extract_platforms_from_eps(platform_uri) if platform_uri else None
    return chosen.get('link_uri'), plataformas


def infer_platforms_from_text(lines: List[str]) -> Optional[List[str]]:
    """
    Infere plataformas desde texto descriptivo cuando no hay herencia por EPS.

    Caso observado:
    - "Frente fijo para bajos portahorno Plataforma A"
    """
    found = set()
    for line in lines or []:
        if not line:
            continue
        for match in re.findall(r'\bplataforma\s+([A-F])\b', str(line), flags=re.IGNORECASE):
            found.add(match.upper())

    return sorted(found) if found else None


def process_module_blocks(
    blocks: List[ModuleBlock],
    header_entries: List[Dict[str, Any]],
    section_title: str,
    all_graphics: List[Dict]
) -> List[Module]:
    """
    Procesa bloques parseados en objetos Module completos.
    
    R-CFG-02: Agrupa bloques por id_modulo → múltiples configuraciones.
    """
    # Agrupar por código completo cuando existe (evita mezclar series distintas con mismo sufijo).
    blocks_by_id = {}
    for block in blocks:
        group_key = block.module_code_full if block.module_code_full else str(block.id_modulo)
        if group_key not in blocks_by_id:
            blocks_by_id[group_key] = []
        blocks_by_id[group_key].append(block)
    
    modules = []
    
    for _, module_blocks in blocks_by_id.items():
        id_modulo = module_blocks[0].id_modulo
        module_code_full = module_blocks[0].module_code_full
        configuraciones = []
        source_pages = set()
        source_global_pages = set()
        source_idml = module_blocks[0].source_idml
        
        for config_idx, block in enumerate(module_blocks):
            header_columns, dimension_type = resolve_header_for_block(block, header_entries)

            # Parsear variantes
            variantes = []
            for row_text in block.data_rows:
                variante = parse_data_row(row_text, header_columns, dimension_type)
                if variante is not None:
                    override_key = (
                        str(block.source_idml or ""),
                        str(block.page_number or ""),
                        str(variante.referencia or "").strip(),
                    )
                    override = KNOWN_VARIANT_OVERRIDES.get(override_key)
                    if override:
                        if "ancho_cm" in override:
                            variante.ancho_cm = override.get("ancho_cm")
                        if "ancho_hasta_cm" in override:
                            variante.ancho_hasta_cm = override.get("ancho_hasta_cm")
                        if "alto_hasta_cm" in override:
                            variante.alto_hasta_cm = override.get("alto_hasta_cm")
                        override_prices = override.get("precios")
                        if isinstance(override_prices, dict):
                            for price_group, value in override_prices.items():
                                variante.precios[str(price_group)] = value
                    variantes.append(variante)

            if not variantes:
                continue
            
            # Determinar mano_aplicable
            mano_aplicable = determine_mano_aplicable(variantes, header_columns)
            
            # Buscar EPS vinculado
            eps_uri, plataformas_eps = match_eps_to_module(
                id_modulo,
                all_graphics,
                config_idx,
                module_code_full=block.module_code_full
            )
            eps_override_key = (
                str(block.source_idml or ""),
                str(block.page_number or ""),
                int(id_modulo),
                int(config_idx),
            )
            eps_override_uri = KNOWN_CONFIG_EPS_OVERRIDES.get(eps_override_key)
            if eps_override_uri:
                eps_uri = eps_override_uri
            
            # Frente (mantener separación de líneas con \n para clasificación posterior)
            frente = '\n'.join(block.frente_lines) if block.frente_lines else ''
            
            config = Configuracion(
                config_index=config_idx,
                descripcion=block.description_lines,
                contexto_compartido=block.shared_context_lines,
                frente=frente,
                mano_aplicable=mano_aplicable,
                variantes=variantes,
                dimension_type=dimension_type,
                codigos_numericos=list(block.numeric_codes or []),
                codigos_numericos_detalle=list(block.numeric_code_details or []),
                eps_vinculo=eps_uri
            )
            configuraciones.append(config)
            
            source_pages.add(block.page_number)
            source_global_pages.add(block.global_page_number)
        
        # Determinar plataformas del módulo (desde EPS de config 0)
        # R-IDML-LINK-01 aplicado per módulo, no heredado de sección
        module_plataformas = None
        if configuraciones:
            _, plataformas = match_eps_to_module(
                id_modulo,
                all_graphics,
                0,
                module_code_full=module_code_full
            )
            module_plataformas = plataformas

        if not module_plataformas:
            inferred_platforms = infer_platforms_from_text([
                line
                for block in module_blocks
                for line in (block.description_lines + block.frente_lines)
            ])
            if inferred_platforms:
                module_plataformas = inferred_platforms
        
        module = Module(
            id_modulo=id_modulo,
            titulo_seccion=section_title,
            plataformas=module_plataformas,
            configuraciones=configuraciones,
            source={
                'pages': sorted(list(source_pages)),
                'global_page_numbers': sorted(list(source_global_pages)),
                'source_idml': source_idml,
                'module_code_full': module_code_full,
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
        
        # Extraer cabeceras tabulares disponibles en la página
        header_entries = extract_page_headers(page)

        if not header_entries:
            warnings.append(f"WARNING: Página {page_num} sin header de tabla utilizable (R-IDML-05)")
            continue

        # Segmentar bloques
        blocks = segment_module_blocks(page, current_section_title)
        
        if not blocks:
            warnings.append(f"INFO: Página {page_num} sin bloques de módulo detectados")
            continue
        
        # Procesar bloques en módulos
        page_modules = process_module_blocks(
            blocks,
            header_entries,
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


def build_catalog_info_output(pages: List[Dict], source_files: List[str]) -> Dict[str, Any]:
    """
    Construye salida paralela con contexto no-modular del catalogo.

    Incluye solo paginas no 'spec' para no mezclar con bloques de modulo.
    """
    entries = []

    for page in pages:
        page_type = classify_page(page)
        if page_type == 'spec':
            continue
        entries.append(build_catalog_info_entry(page, page_type))

    type_counter = Counter(entry.get('tipo', 'otros') for entry in entries)
    page_type_counter = Counter(entry.get('page_type', 'other') for entry in entries)

    return {
        'metadata': {
            'generated_at': datetime.now().isoformat(),
            'source_files': source_files,
            'total_pages_input': len(pages),
            'total_info_pages': len(entries),
            'catalog_info_version': '1.0.0'
        },
        'summary': {
            'by_tipo': dict(sorted(type_counter.items())),
            'by_page_type': dict(sorted(page_type_counter.items()))
        },
        'catalog_info': entries
    }


def parse_color_gp_table(lines: List[str]) -> Optional[Dict[str, Any]]:
    """
    Normaliza tablas textuales de tipo "Color principal / GP".

    Entrada esperada en líneas lógicas:
    - Color principal GP
    - Estratificados madera
    - 141 Nogal Tierra H 1
    - ...
    """
    clean_lines = [str(line).strip() for line in lines or [] if str(line).strip()]
    if not clean_lines:
        return None

    header_idx = None
    for idx, line in enumerate(clean_lines):
        normalized = " ".join(line.lower().split())
        if "color principal" in normalized and "gp" in normalized:
            header_idx = idx
            break

    if header_idx is None:
        return None

    groups = []
    current_group = None
    consumed_lines = [clean_lines[header_idx]]

    for line in clean_lines[header_idx + 1:]:
        normalized = " ".join(line.lower().split())
        if normalized.startswith(("opcional", "importante", "nota")):
            break

        numeric_item_match = re.match(r'^(?P<codigo>\d+)\s+(?P<color>.+?)\s+(?P<gp>\d+)$', line)
        generic_item_match = re.match(r'^(?P<color>.+?)\s+(?P<gp>\d+)$', line)

        item_match = numeric_item_match or generic_item_match
        if item_match:
            if current_group is None:
                current_group = {'familia': None, 'items': []}
                groups.append(current_group)

            item = {
                'color': item_match.group('color').strip(),
                'gp': int(item_match.group('gp')),
            }
            if numeric_item_match:
                item['codigo_color'] = item_match.group('codigo').strip()
            current_group['items'].append(item)
            consumed_lines.append(line)
            continue

        current_group = {
            'familia': line,
            'items': []
        }
        groups.append(current_group)
        consumed_lines.append(line)

    normalized_groups = []
    for group in groups:
        if group.get('items'):
            normalized_groups.append(group)

    if not normalized_groups:
        return None

    return {
        'tipo': 'color_principal_gp',
        'columnas': ['color', 'gp'],
        'grupos': normalized_groups,
        'raw_lines': consumed_lines,
    }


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
            contexto_compartido_limpio = text_classifier.preprocess_lines(config.contexto_compartido)
            tabla_colores_gp = parse_color_gp_table(contexto_compartido_limpio)

            config_dict = {
                'config_index': config.config_index,
                # Esquema semántico limpio (sin duplicar contenido)
                'componentes': componentes_limpios,
                'contexto_compartido': contexto_compartido_limpio,
                'descripcion': config.frente,
                'texto_clasificado': text_classification,
                'clasificacion_detallada': {
                    'lineas_clasificadas': detailed_classification.get('lineas_clasificadas', []),
                    'resumen': detailed_classification.get('resumen', {})
                },
                'mano_aplicable': config.mano_aplicable,
                'dimension_type': config.dimension_type,
                'variantes': [],
                'eps_vinculo': config.eps_vinculo
            }
            if config.codigos_numericos:
                config_dict['codigos_numericos'] = config.codigos_numericos
            if config.codigos_numericos_detalle:
                config_dict['codigos_numericos_detalle'] = config.codigos_numericos_detalle
            if tabla_colores_gp:
                config_dict['tabla_colores_gp'] = tabla_colores_gp
            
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
                if variante.pr_hasta_cm is not None:
                    variante_dict['pr_hasta_cm'] = variante.pr_hasta_cm
                
                config_dict['variantes'].append(variante_dict)
            
            module_dict['configuraciones'].append(config_dict)
        
        output['modules'].append(module_dict)
    
    return output


def run_fase2(
    input_dir: str,
    output_file: str,
    catalog_info_output_file: Optional[str] = None
) -> Tuple[Dict, List[str]]:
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
    
    # Guardar salida principal (modulos)
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    # Guardar salida paralela de contexto informativo no-modular
    catalog_info_output = build_catalog_info_output(pages, source_files)
    if catalog_info_output_file:
        catalog_info_path = Path(catalog_info_output_file)
    else:
        catalog_info_path = output_path.parent / 'catalogo_contexto_fase2.json'
    catalog_info_path.parent.mkdir(parents=True, exist_ok=True)
    with open(catalog_info_path, 'w', encoding='utf-8') as f:
        json.dump(catalog_info_output, f, indent=2, ensure_ascii=False)
    
    return output, warnings
