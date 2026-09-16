"""
Clasificador determinista de líneas de texto de catálogo.

Aplica reglas en orden de prioridad estricta para clasificar cada línea
en categorías semánticas: descripcion_base, componentes, frente_puerta,
restricciones, montaje, observaciones, otros.
"""

import re
import unicodedata
from typing import List, Dict, Any


CATEGORY_KEYS = [
    'descripcion_base',
    'componentes',
    'frente_puerta',
    'restricciones',
    'montaje',
    'observaciones',
    'otros'
]


def normalize_text(text: str) -> str:
    """
    Normaliza texto: minúsculas, espacios simples, sin inicio/fin vacío.
    
    Args:
        text: Texto original
        
    Returns:
        Texto normalizado
    """
    if not text:
        return ""

    normalized = (
        text
        .replace('\u2028', ' ')
        .replace('\u2029', ' ')
        .replace('\xa0', ' ')
        .replace('“', '"')
        .replace('”', '"')
        .replace('’', "'")
    )
    normalized = unicodedata.normalize('NFC', normalized)
    normalized = re.sub(r'\s+', ' ', normalized.strip())
    return normalized


def normalize_catalog_line(text: str) -> str:
    """
    Normalización específica de líneas de catálogo para corregir pegados frecuentes.
    """
    line = normalize_text(text)

    # Separar patrón típico pegado: H36Gavetas / H84Puertas / etc.
    line = re.sub(
        r'\b(H\d{2})(?=(Gaveta|Gavetas|Puerta|Puertas|Frente|Frentes|Estante|Estantes|Bandeja|Bandejas|Cajón|Cajones|Cajon|Cajones))',
        r'\1 ',
        line,
        flags=re.IGNORECASE
    )

    return line


def split_embedded_catalog_segments(line: str) -> List[str]:
    """
    Separa segmentos pegados que realmente representan líneas distintas.

    Caso observado:
    - "1 Gaveta H36Gavetas Pr 55" -> ["1 Gaveta H36", "Gavetas Pr 55"]
    """
    if not line:
        return []

    compact_pattern = re.compile(
        r'^(\d+\s+Gaveta(?:s)?\s+H\d{2})\s+(Gavetas?\s+Pr\s+\d+)\b',
        re.IGNORECASE
    )
    match = compact_pattern.match(line.strip())
    if match:
        first_part = normalize_text(match.group(1))
        second_part = normalize_text(match.group(2))
        return [first_part, second_part]

    compact_pattern_cajones = re.compile(
        r'^(\d+\s+Gaveta(?:s)?\s+H\d{2})\s+((?:Cajones?\s+y\s+gaveta(?:s)?|Caj[oó]n(?:es)?\s+y\s+gavetas?)\s+Pr\s+\d+)\b',
        re.IGNORECASE
    )
    match_cajones = compact_pattern_cajones.match(line.strip())
    if match_cajones:
        first_part = normalize_text(match_cajones.group(1))
        second_part = normalize_text(match_cajones.group(2))
        return [first_part, second_part]

    return [line]


def preprocess_lines(lines: List[str]) -> List[str]:
    """
    Limpia y fusiona líneas de catálogo preservando el contenido semántico.
    """
    cleaned_lines = []
    for line in lines or []:
        normalized_line = normalize_catalog_line(line)
        for segment in split_embedded_catalog_segments(normalized_line):
            if not is_empty_line(segment):
                cleaned_lines.append(segment)

    return merge_continuation_lines(cleaned_lines)


def is_empty_line(text: str) -> bool:
    """
    R0: Detecta líneas vacías o solo símbolos/puntuación.
    
    Args:
        text: Línea a evaluar
        
    Returns:
        True si debe descartarse
    """
    if not text or not text.strip():
        return True
    
    # Solo símbolos/puntuación sin contenido alfanumérico
    clean = re.sub(r'[^\w]', '', text, flags=re.UNICODE)
    return len(clean) == 0


def is_frente_puerta(text: str) -> bool:
    """
    R1: Identifica identificadores de frente/puerta del catálogo.
    
    Patrones:
    - "Puerta ...", "Frente ..."
    - Códigos compactos: PB..84, FG..84, FF.., FC.., PBR..84BPE
    
    Args:
        text: Línea normalizada (lowercase)
        
    Returns:
        True si es frente/puerta
    """
    # Patrones de códigos compactos (PB..84, FCZ..26, etc.)
    if re.search(r'\b[A-Z]{1,4}\.{2,}\d{1,3}[A-Z0-9-]*\b', text):
        return True

    # Inicio con "Puerta/Frente" + sufijo con pinta de código.
    # Evita falsos positivos tipo "frente inclinado".
    match = re.match(r'^(puerta|frente)\s+(.+)$', text, re.IGNORECASE)
    if match:
        suffix = match.group(2).strip()
        if '..' in suffix or re.search(r'\d', suffix) or suffix == suffix.upper():
            return True

    # Casos abreviados sin prefijo (ej: PB..84)
    if re.match(r'^(PB|FG|FF|FC|PBR)[A-Z0-9.\-]*\d', text):
        return True
    
    return False


def is_restriccion(text: str) -> bool:
    """
    R2: Identifica restricciones, limitaciones, incompatibilidades.
    
    Disparadores:
    - no disponible(s), no admite(n), no compatible, incompatible
    - solo, excepto, salvo, obligatorio, requiere, máximo, mínimo
    - Comparadores: >, <, ≥, ≤, a partir de, hasta
    - Condiciones: en ancho, en altura, para tiradores
    
    Args:
        text: Línea normalizada (lowercase)
        
    Returns:
        True si expresa restricción
    """
    restriccion_keywords = [
        r'\bno\s+disponible(s)?\b',
        r'\bno\s+admite(n)?\b',
        r'\bno\s+compatible\b',
        r'\bincompatible\b',
        r'\bsolo\b',
        r'\bexcepto\b',
        r'\bsalvo\b',
        r'\bobligatorio\b',
        r'\brequiere\b',
        r'\bmáximo\b',
        r'\bmaximo\b',
        r'\bmínimo\b',
        r'\bminimo\b',
    ]
    
    for pattern in restriccion_keywords:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    
    # Comparadores
    if re.search(r'[><≥≤]', text):
        return True
    
    # Condiciones dimensionales
    if re.search(r'\b(a partir de|hasta|en ancho|en altura|para tiradores?)\b', text, re.IGNORECASE):
        return True
    
    # Listas de números con comas (ej: "294, 297 y 304")
    # precedidas por palabras de restricción
    if re.search(r'\d{2,}[\s,y]+\d{2,}', text):
        if re.search(r'(para|tiradores?|no disponible)', text, re.IGNORECASE):
            return True
    
    return False


def is_montaje(text: str) -> bool:
    """
    R3: Identifica instrucciones de montaje, posición, instalación.
    
    Disparadores:
    - desmontado, montado
    - izquierda, derecha, I / D
    - posición, instalar, fijación
    - tirador en puerta [dir] (si NO contiene restricción)
    
    Args:
        text: Línea normalizada (lowercase)
        
    Returns:
        True si es instrucción de montaje
    """
    # Excluir si es restricción (prioridad superior)
    if is_restriccion(text):
        return False
    
    montaje_keywords = [
        r'\bdesmontado\b',
        r'\bmontado\b',
        r'\bizquierda\b',
        r'\bderecha\b',
        r'\bposición\b',
        r'\bposicion\b',
        r'\binstalar\b',
        r'\bfijación\b',
        r'\bfijacion\b',
        r'\b[ID]\s*/\s*[ID]\b',  # I / D
    ]
    
    for pattern in montaje_keywords:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    
    # "Tirador en puerta [derecha|izquierda]"
    if re.search(r'\btirador\s+en\s+puerta\s+(derecha|izquierda)\b', text, re.IGNORECASE):
        return True
    
    return False


def is_componente(text: str) -> bool:
    """
    R4: Identifica inventario físico/componentes del módulo.
    
    Patrones:
    - Cantidad al inicio: "1 ...", "2 ...", "3 ..."
    - Sustantivos típicos: puerta(s), estante(s), gaveta(s), cajón(es), 
      bandeja(s), nicho, rejilla, saco, herraje
    - Alturas asociadas: H84, H78, H16, H32
    
    NO debe capturar líneas de frente/puerta (R1 tiene prioridad).
    
    Args:
        text: Línea normalizada (lowercase)
        
    Returns:
        True si es componente físico
    """
    # NO si ya es frente/puerta
    if is_frente_puerta(text):
        return False
    
    # Cantidad al inicio
    if re.match(r'^\d+\s+', text):
        componente_nouns = [
            r'\bpuerta(s)?\b',
            r'\bfrente(s)?\b',
            r'\bestante(s)?\b',
            r'\bgaveta(s)?\b',
            r'\bcajón(es)?\b',
            r'\bcajon(es)?\b',
            r'\bbandeja(s)?\b',
            r'\bnicho(s)?\b',
            r'\brejilla(s)?\b',
            r'\bprotector(es)?\b',
            r'\bcubo(s)?\b',
            r'\bsaco(s)?\b',
            r'\bherraje(s)?\b',
            r'\bencimera(s)?\b',
            r'\bentrante(s)?\b',
            r'\bgiratori[oa](s)?\b',
        ]
        
        for pattern in componente_nouns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
    
    # Alturas asociadas a piezas (debe incluir sustantivo)
    if re.search(r'\bH\d{2}\b', text):
        for pattern in [r'\bpuerta(s)?\b', r'\bestante(s)?\b', r'\bcajón(es)?\b', r'\bcajon(es)?\b']:
            if re.search(pattern, text, re.IGNORECASE):
                return True

    # Componentes sin cantidad explícita al inicio (casos observados: Nicho/Rejilla)
    if re.match(r'^(nicho|rejilla)(s)?\b', text, re.IGNORECASE):
        return True

    # Líneas de acabado/medida de gavetas sin cantidad inicial (ej: "Gavetas Pr 55")
    if re.match(r'^gavetas?\s+pr\s+\d+\b', text, re.IGNORECASE):
        return True

    # Variante sin cantidad inicial (ej: "Cajones y gaveta Pr 55")
    if re.match(r'^(cajones?\s+y\s+gaveta(?:s)?|caj[oó]n(?:es)?\s+y\s+gavetas?)\s+pr\s+\d+\b', text, re.IGNORECASE):
        return True
    
    return False


def is_descripcion_base(text: str) -> bool:
    """
    R5: Identifica la descripción base que define el tipo de módulo.
    
    Patrones:
    - Inicio: "Bajo ...", "Columna ...", "Módulo ...", "Living ..."
    - Propiedades: "Pr XX", "en rincón", "esquina"
    
    Args:
        text: Línea normalizada (lowercase)
        
    Returns:
        True si define el tipo de módulo
    """
    # Inicio con tipo de mueble
    if re.match(r'^(bajo|columna|módulo|modulo|living|alto|armario)\s+', text, re.IGNORECASE):
        # Confirmar con propiedades típicas
        if re.search(r'\bPr\s*\d+\b', text, re.IGNORECASE):
            return True
        if re.search(r'\b(en rincón|rincón|esquina|rincon)\b', text, re.IGNORECASE):
            return True
    
    return False


def is_observacion(text: str) -> bool:
    """
    R6: Identifica observaciones/notas no restrictivas.
    
    Patrones:
    - "para combinar con...", "para ...", "ver capítulo...", 
      "incluye...", "indicar..."
    - NO debe incluir restricciones (R2 prioriza)
    
    Args:
        text: Línea normalizada (lowercase)
        
    Returns:
        True si es observación
    """
    if is_restriccion(text):
        return False
    
    observacion_patterns = [
        r'^para combinar',
        r'^ver\b',
        r'^ver capítulo',
        r'^ver capitulo',
        r'\bincluye\b',
        r'\bindicar\b',
        r'^regletas?\s+canteadas?\b',
    ]
    
    for pattern in observacion_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    
    return False


def classify_line(line: str) -> str:
    """
    Clasifica una línea según reglas de prioridad estricta.
    
    Orden de prioridad:
    R0: Vacías (descartadas)
    R1: frente_puerta
    R2: restricciones
    R3: montaje
    R4: componentes
    R5: descripcion_base
    R6: observaciones
    R7: otros (fallback)
    
    Args:
        line: Línea original a clasificar
        
    Returns:
        Categoría asignada
    """
    result = classify_line_with_rule(line)
    return result['categoria']


def classify_line_with_rule(line: str) -> Dict[str, Any]:
    """
    Clasifica una línea e informa la regla aplicada y score de confianza.

    score_confianza:
    - 1.0 para reglas duras
    - 0.7 para heurística
    - 0.4 para fallback
    """
    if is_empty_line(line):
        return {
            'categoria': 'empty',
            'regla_activada': 'R0_empty',
            'score_confianza': 1.0
        }

    normalized = normalize_text(line)

    if is_frente_puerta(normalized):
        return {
            'categoria': 'frente_puerta',
            'regla_activada': 'R1_frente_puerta',
            'score_confianza': 1.0
        }

    if is_restriccion(normalized):
        return {
            'categoria': 'restricciones',
            'regla_activada': 'R2_restricciones',
            'score_confianza': 1.0
        }

    if is_montaje(normalized):
        return {
            'categoria': 'montaje',
            'regla_activada': 'R3_montaje',
            'score_confianza': 1.0
        }

    if is_componente(normalized):
        return {
            'categoria': 'componentes',
            'regla_activada': 'R4_componentes',
            'score_confianza': 1.0
        }

    if is_descripcion_base(normalized):
        return {
            'categoria': 'descripcion_base',
            'regla_activada': 'R5_descripcion_base',
            'score_confianza': 1.0
        }

    if is_observacion(normalized):
        return {
            'categoria': 'observaciones',
            'regla_activada': 'R6_observaciones',
            'score_confianza': 0.7
        }

    return {
        'categoria': 'otros',
        'regla_activada': 'R7_fallback',
        'score_confianza': 0.4
    }


def is_continuation_line(line: str) -> bool:
    """
    Detecta si una línea es continuación de la anterior.
    
    Patrones de continuación:
    - Empieza con conectores: y, o, pero, ni
    - Solo números/códigos cortos: "y 304", "215, 240"
    - Muy corta (<15 chars) sin verbos/sustantivos principales
    - Empieza con sustantivo después de preposición (tiradores:, cajones)
    - Empieza con preposición + sustantivo (para tiradores, con cajones)
      PERO NO si es un código de frente/puerta (Puerta PB..84)
    
    Args:
        line: Línea a evaluar
        
    Returns:
        True si es continuación
    """
    if not line or not line.strip():
        return False
    
    stripped = line.strip()

    # Líneas de componente autónomas (no continuación)
    if re.match(r'^(gavetas?\s+pr\s+\d+|(cajones?\s+y\s+gaveta(?:s)?|caj[oó]n(?:es)?\s+y\s+gavetas?)\s+pr\s+\d+)\b', stripped, re.IGNORECASE):
        return False
    
    # Empieza con conectores
    if re.match(r'^(y|o|pero|ni)\s+', stripped, re.IGNORECASE):
        return True
    
    # NO es continuación si empieza con "Puerta" o "Frente" seguido de código
    if re.match(r'^(Puerta|Frente)\s+[A-Z]{1,3}\.{2,}', stripped, re.IGNORECASE):
        return False
    
    # Empieza con preposición + sustantivo típico (para tiradores, con cajones, con bandejas)
    if re.match(r'^(para|con|de)\s+(tiradores?|cajón(es)?|cajon(es)?|puerta(s)?|bandeja(s)?)', stripped, re.IGNORECASE):
        return True
    
    # Empieza con sustantivos típicos que completan restricciones/notas
    # (continuación después de "para", "con", "de", etc.)
    if re.match(r'^(tiradores?|cajón(es)?|cajon(es)?|bandeja(s)?):?\s+', stripped, re.IGNORECASE):
        return True

    # Línea que es lista numérica pura (continuación típica de tiradores)
    if re.match(r'^\d{2,}(\s*,\s*\d{2,})*(\s*y\s*\d{2,})?\s*,?\s*$', stripped, re.IGNORECASE):
        return True
    
    # Muy corta y solo contiene números/puntuación
    if len(stripped) < 15:
        # Quitar números, comas, espacios, "y", "o"
        clean = re.sub(r'[\d,\s]', '', stripped, flags=re.IGNORECASE)
        clean = re.sub(r'\b(y|o)\b', '', clean, flags=re.IGNORECASE)
        # Si queda muy poco, probablemente es continuación
        if len(clean.strip()) < 3:
            return True
    
    return False


def starts_with_lowercase_letter(line: str) -> bool:
    """Indica si la primera letra visible de la línea está en minúscula."""
    if not line:
        return False
    match = re.search(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]', line.strip())
    if not match:
        return False
    return match.group(0).islower()


def previous_ends_with_connector(previous_line: str) -> bool:
    """Indica si la línea anterior termina en conector típico de continuidad."""
    if not previous_line:
        return False

    prev = previous_line.strip()
    if not prev:
        return False

    if prev.endswith(',') or prev.endswith(':'):
        return True

    return bool(re.search(r'\b(con|sin|de|en|para|y|o|del|al|por|según|segun|incluye|indicar)$', prev, re.IGNORECASE))


def is_strong_new_block_start(line: str) -> bool:
    """Detecta inicios fuertes de bloque que no deberían fusionarse con la línea anterior."""
    if not line or not line.strip():
        return False

    stripped = line.strip()

    # "Puerta/Frente" solo corta bloque si realmente es código de frente.
    if re.match(r'^(Puerta|Frente)\s+', stripped, re.IGNORECASE):
        return is_frente_puerta(stripped)

    strong_patterns = [
        r'^\d+\s+',
        r'^(Bajo|Alto|Columna|Módulo|Modulo|Living|Armario)\b',
        r'^(Ancho|Alto)\b',
        r'^(Desmontado|Montado)\b'
    ]

    return any(re.match(pattern, stripped, re.IGNORECASE) for pattern in strong_patterns)


def should_merge_with_previous(previous_line: str, current_line: str) -> bool:
    """
    Regla contextual de continuidad (OR lógico):
    - línea actual empieza en minúscula
    O
    - línea anterior termina en conector/coma
    """
    if not previous_line or not current_line:
        return False

    # Si la actual es un frente/código claro, NO fusionar
    if re.match(r'^(Puerta|Frente)\s+[A-Z]{1,3}\.{2,}', current_line.strip(), re.IGNORECASE):
        return False

    # Anti-fusión para inicios fuertes de bloque
    if is_strong_new_block_start(current_line):
        return False

    return starts_with_lowercase_letter(current_line) or previous_ends_with_connector(previous_line)


def merge_continuation_lines(lines: List[str]) -> List[str]:
    """
    Fusiona líneas de continuación con sus predecesoras.
    
    Ejemplo:
        ["No disponibles tiradores 294, 297", "y 304"]
        -> ["No disponibles tiradores 294, 297 y 304"]
    
    Args:
        lines: Lista de líneas potencialmente fragmentadas
        
    Returns:
        Lista con continuaciones fusionadas
    """
    if not lines:
        return []
    
    merged = []
    current = None
    
    for line in lines:
        if not line or not line.strip():
            continue
        
        stripped = line.strip()
        
        if is_continuation_line(stripped) or should_merge_with_previous(current, stripped):
            # Fusionar con la línea anterior
            if current:
                current = current + ' ' + stripped
            else:
                # No hay línea anterior, añadir como nueva
                current = stripped
        else:
            # Nueva línea independiente
            if current:
                merged.append(current)
            current = stripped
    
    # Añadir última línea acumulada
    if current:
        merged.append(current)
    
    return merged


def classify_lines(lines: List[str]) -> Dict[str, List[str]]:
    """
    Clasifica múltiples líneas en categorías semánticas.
    
    Args:
        lines: Lista de líneas a clasificar
        
    Returns:
        Diccionario con categorías como claves y listas de textos como valores.
        No incluye categorías vacías ni líneas descartadas (empty).
    """
    detailed = classify_lines_with_trace(lines)
    return detailed['categorias']


def classify_lines_with_trace(lines: List[str]) -> Dict[str, Any]:
    """
    Clasifica líneas con trazabilidad detallada por línea y resumen.

    Incluye:
    - categorias: salida compacta por categoría
    - lineas_clasificadas: detalle por línea
    - resumen: métricas de conteo y líneas en otros
    """
    cleaned_lines = [normalize_catalog_line(line) for line in (lines or []) if not is_empty_line(normalize_catalog_line(line))]

    merged_lines = preprocess_lines(lines or [])

    dedup_counts: Dict[str, int] = {}
    dedup_first_text: Dict[str, str] = {}
    ordered_lines: List[str] = []

    for line in merged_lines:
        key = normalize_text(line).lower()
        dedup_counts[key] = dedup_counts.get(key, 0) + 1
        if key not in dedup_first_text:
            dedup_first_text[key] = line.strip()
        ordered_lines.append(line.strip())

    classified = {category: [] for category in CATEGORY_KEYS}
    classified_lines = []

    seen_descripcion_base = False
    discarded_lines = []

    for line in ordered_lines:
        line_result = classify_line_with_rule(line)
        category = line_result['categoria']

        # Regla de consistencia: solo una descripcion_base (la primera en orden)
        if category == 'descripcion_base':
            if seen_descripcion_base:
                discarded_lines.append({
                    'texto_original': line,
                    'motivo': 'descripcion_base_duplicada'
                })
                continue
            seen_descripcion_base = True

        if category != 'empty' and category in classified:
            classified[category].append(line)

        normalized_line = normalize_text(line)
        repetitions = dedup_counts.get(normalized_line.lower(), 1)

        if category != 'empty':
            classified_lines.append({
                'texto_original': line,
                'texto_normalizado': normalized_line.lower(),
                'categoria': category,
                'regla_activada': line_result['regla_activada'],
                'score_confianza': line_result['score_confianza'],
                'repeticiones': repetitions
            })

    filtered_categories = {k: v for k, v in classified.items() if v}
    n_por_categoria = {k: len(v) for k, v in filtered_categories.items()}

    repeticiones = [
        {
            'texto_original': dedup_first_text[key],
            'texto_normalizado': key,
            'apariciones': count
        }
        for key, count in dedup_counts.items()
        if count > 1
    ]

    return {
        'categorias': filtered_categories,
        'lineas_clasificadas': classified_lines,
        'resumen': {
            'n_lineas_entrada': len(lines or []),
            'n_lineas_limpias': len(cleaned_lines),
            'n_lineas_fusionadas': len(merged_lines),
            'n_lineas_totales': len(ordered_lines),
            'n_por_categoria': n_por_categoria,
            'lineas_en_otros': filtered_categories.get('otros', []),
            'lineas_repetidas': repeticiones,
            'lineas_descartadas': discarded_lines
        }
    }
