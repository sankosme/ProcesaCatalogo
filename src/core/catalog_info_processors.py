"""
Procesadores modulares para extraer contexto no-modular del catalogo.

Cada pagina informativa se clasifica en un tipo de contexto y se serializa
con trazabilidad para permitir ampliaciones por dominio (tablas, croquis, etc.).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


MatcherFn = Callable[[str, List[Dict[str, Any]], List[Dict[str, Any]]], bool]


@dataclass(frozen=True)
class CatalogInfoProcessor:
    """Regla de clasificacion para paginas informativas."""
    type_name: str
    priority: int
    matcher: MatcherFn


def _normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return without_accents.lower()


def _matches_keywords(text_blob: str, patterns: List[str]) -> bool:
    return any(re.search(pattern, text_blob, flags=re.IGNORECASE) for pattern in patterns)


def _match_croquis(text_blob: str, paragraphs: List[Dict[str, Any]], graphics: List[Dict[str, Any]]) -> bool:
    has_graphics = len(graphics) > 0
    has_tabular_layout = any("\t" in str(p.get("text", "")) for p in paragraphs)

    patterns = [
        r"\bcroquis\b",
        r"\besquema\b",
        r"\bmodulacion\b",
        r"\bmodulacion living\b",
        r"\bcotas?\b",
        r"\bpr costado\b",
        r"\bpr zocalo\b",
    ]
    if _matches_keywords(text_blob, patterns):
        return True

    # Paginas de "Distribucion de cubos": matriz de variantes/anchos con EPS de referencia.
    is_distribucion_cubos = (
        has_graphics
        and "distribucion de cubos" in text_blob
        and re.search(r"\banchos?\b", text_blob, flags=re.IGNORECASE) is not None
        and re.search(r"\bvariante\b", text_blob, flags=re.IGNORECASE) is not None
    )
    if is_distribucion_cubos:
        return True

    # Paginas de "Portahornos": tablas por plataforma/codigo representadas como croquis EPS.
    is_portahornos_croquis = (
        has_graphics
        and has_tabular_layout
        and "portahornos" in text_blob
        and "plataforma" in text_blob
        and "codigos" in text_blob
    )
    if is_portahornos_croquis:
        return True

    # Paginas de "Portaplacas" con matrices de espacio por plataforma/altura.
    is_portaplacas_croquis = (
        has_graphics
        and has_tabular_layout
        and "portaplacas" in text_blob
        and "espacio disponible para la instalacion de la placa" in text_blob
        and "plataforma" in text_blob
    )
    if is_portaplacas_croquis:
        return True

    # Paginas de alzados por plataforma (composicion grafica EPS por plataformas A/B/D/E/F).
    has_columna_h_title = bool(re.search(r"\bmodulos?\s+columna\s+h\d+\b", text_blob, flags=re.IGNORECASE))
    has_alzados_plataformas_title = "alzados plataformas" in text_blob
    is_alzados_plataformas = (
        has_graphics
        and "plataforma" in text_blob
        and (
            has_alzados_plataformas_title
            or (
                "alzados" in text_blob
                and ("frente fijo" in text_blob or "nicho electrodomestico" in text_blob)
            )
            or (has_columna_h_title and "nicho electrodomestico" in text_blob)
        )
    )
    if is_alzados_plataformas:
        return True

    return False


def _match_compatibilidad_tiradores(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del graphics
    if "tiradores disponibles para la plataforma" in text_blob:
        return True

    styles = {str(p.get("paragraph_style", "")) for p in paragraphs}
    has_tiradores_rows = "ParagraphStyle/Txt_8_Der_Tiradores" in styles
    has_tiradores_title = any(
        "tiradores disponibles para la plataforma" in _normalize_text(str(p.get("text", "")))
        for p in paragraphs
    )
    return has_tiradores_rows and has_tiradores_title


def _match_series_colores(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del graphics
    has_series_title = bool(re.search(r"\bseries\s+[a-z0-9]+\b", text_blob, flags=re.IGNORECASE))
    has_color_block = "color principal" in text_blob
    has_gp_markers = bool(re.search(r"\bgp\s*[1-9]\b", text_blob, flags=re.IGNORECASE))
    has_color_codes = any(
        re.match(r"^\d{3}\s+\S+", str(p.get("text", "")).strip())
        for p in paragraphs
        if str(p.get("paragraph_style", "")) in {"ParagraphStyle/Txt_7_Izq", "ParagraphStyle/Txt_8_Izq"}
    )
    return has_series_title and has_color_block and (has_gp_markers or has_color_codes)


def _match_matriz_series_plataforma(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del graphics
    if "matriz de series por plataforma" in text_blob:
        return True
    return any(
        str(p.get("paragraph_style", "")) == "ParagraphStyle/Txt_8_Izq_Matriz_series"
        for p in paragraphs
    )


def _match_equivalencia_colores(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del paragraphs, graphics
    return "equivalencia de colores" in text_blob


def _match_estructura_codigo(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del paragraphs, graphics
    has_title = "estructura del codigo" in text_blob
    has_familias = "definicion familias" in text_blob
    has_dimensiones = "dimensiones" in text_blob
    has_frentes_utilidades = (
        "definicion frentes / utilidades" in text_blob
        or ("definicion frentes" in text_blob and "utilidades" in text_blob)
    )
    has_key_codes = bool(
        re.search(
            r"\b(?:bf|bfe|bfr|brd|bh|bp|bpx|bpxs|bpxe|bc|bcm|bpn|bl|bcz|bczx|bczxs|bx|bj)\b",
            text_blob,
            flags=re.IGNORECASE
        )
    )
    return has_title and has_familias and has_dimensiones and (has_frentes_utilidades or has_key_codes)


def _is_footer_like_text(text: str) -> bool:
    stripped = text.strip()
    if re.match(r"^\d+\.\d+$", stripped):
        return True
    if re.match(r"^20\d{2}$", stripped):
        return True
    return False


def _match_pagina_blanca(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del text_blob
    if graphics:
        return False

    meaningful = []
    for paragraph in paragraphs:
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue
        if _is_footer_like_text(text):
            continue
        meaningful.append(text)
    return len(meaningful) == 0


def _match_ficha_plataforma(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del graphics
    has_platform_title = bool(re.search(r"\bplataforma\s+[a-f]\b", text_blob, flags=re.IGNORECASE))
    has_series_block = "series disponibles" in text_blob
    has_description = "descripcion" in text_blob
    if has_platform_title and has_series_block:
        return True
    if has_platform_title and has_series_block and has_description:
        return True
    return any(
        str(p.get("paragraph_style", "")) == "ParagraphStyle/Enc_14"
        and bool(re.search(r"^plataforma\s+[a-f]\b", _normalize_text(str(p.get("text", "")))))
        for p in paragraphs
    )


def _match_utilidades(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del graphics
    has_util_title = (
        "utilidades para" in text_blob
        or "protectores para zona de extraccion" in text_blob
        or "complementos para lavavajillas" in text_blob
    )
    has_header = any(
        (
            ("descripcion" in _normalize_text(str(p.get("text", ""))))
            and ("codigo" in _normalize_text(str(p.get("text", ""))))
            and ("\t" in str(p.get("text", "")))
        )
        for p in paragraphs
    )
    has_color_gp_table = (
        "color principal" in text_blob
        and "gp" in text_blob
    )
    has_precio_header = "precio" in text_blob
    has_serie_codes = any(
        re.match(r"^\d{3}-\d{4}(?:-\d+)?$", str(p.get("text", "")).strip())
        for p in paragraphs
        if str(p.get("paragraph_style", "")) == "ParagraphStyle/Txt_8_Izq_numerico_gris"
    )
    has_price_rows = any(
        str(p.get("paragraph_style", "")).startswith("ParagraphStyle/Txt_8_Der_tab_")
        and "\t" in str(p.get("text", ""))
        for p in paragraphs
    )
    has_structured_utilidades = (
        has_header
        and has_serie_codes
        and (has_color_gp_table or (has_precio_header and has_price_rows))
    )
    if not has_structured_utilidades:
        return False
    # Aceptar por título explícito o por estructura inequívoca de lista utilidades/complementos.
    return has_util_title or has_color_gp_table or has_precio_header


def _match_modulos_especiales(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del paragraphs, graphics
    return "modulos bajos especiales" in text_blob


def _match_variantes_incompatibles(
    text_blob: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> bool:
    del graphics
    if "variantes incompatibles" in text_blob:
        return True

    return any(
        str(p.get("paragraph_style", "")) == "ParagraphStyle/Txt_8_Izq_var_incomp"
        for p in paragraphs
    )


def _match_limitaciones(text_blob: str, paragraphs: List[Dict[str, Any]], graphics: List[Dict[str, Any]]) -> bool:
    del paragraphs, graphics
    patterns = [
        r"\bno disponible\b",
        r"\bno incluye\b",
        r"\blimitacion(?:es)?\b",
        r"\bmaxim[oa]s?\b",
        r"\bminim[oa]s?\b",
        r"\bno apt[oa]s?\b",
        r"\bno recomendad[oa]s?\b",
        r"\bexcluy[ea]\b",
    ]
    return _matches_keywords(text_blob, patterns)


def _match_funcionamiento(text_blob: str, paragraphs: List[Dict[str, Any]], graphics: List[Dict[str, Any]]) -> bool:
    del paragraphs, graphics
    patterns = [
        r"\bfuncionamiento\b",
        r"\buso\b",
        r"\binstalacion\b",
        r"\bmontaje\b",
        r"\bapertura\b",
        r"\bcierre\b",
        r"\bregulacion\b",
        r"\bmantenimiento\b",
        r"\blimpieza\b",
    ]
    return _matches_keywords(text_blob, patterns)


def _match_info_general(text_blob: str, paragraphs: List[Dict[str, Any]], graphics: List[Dict[str, Any]]) -> bool:
    del paragraphs, graphics
    patterns = [
        r"\bcatalogo\b",
        r"\binformacion\b",
        r"\bprograma\b",
        r"\bpedido\b",
        r"\bcaracteristicas?\b",
        r"\bacabados?\b",
        r"\bespecificaciones?\b",
        r"\bcondiciones?\b",
    ]
    return _matches_keywords(text_blob, patterns)


PROCESSORS = sorted([
    CatalogInfoProcessor(type_name="pagina_blanca", priority=1, matcher=_match_pagina_blanca),
    CatalogInfoProcessor(type_name="croquis", priority=5, matcher=_match_croquis),
    CatalogInfoProcessor(type_name="compatibilidad_tiradores", priority=6, matcher=_match_compatibilidad_tiradores),
    CatalogInfoProcessor(type_name="series_colores", priority=7, matcher=_match_series_colores),
    CatalogInfoProcessor(type_name="matriz_series_plataforma", priority=8, matcher=_match_matriz_series_plataforma),
    CatalogInfoProcessor(type_name="equivalencia_colores", priority=9, matcher=_match_equivalencia_colores),
    CatalogInfoProcessor(type_name="estructura_codigo", priority=9, matcher=_match_estructura_codigo),
    CatalogInfoProcessor(type_name="ficha_plataforma", priority=9, matcher=_match_ficha_plataforma),
    CatalogInfoProcessor(type_name="utilidades", priority=9, matcher=_match_utilidades),
    CatalogInfoProcessor(type_name="modulos_especiales", priority=9, matcher=_match_modulos_especiales),
    CatalogInfoProcessor(type_name="variantes_incompatibles", priority=9, matcher=_match_variantes_incompatibles),
    CatalogInfoProcessor(type_name="limitaciones", priority=10, matcher=_match_limitaciones),
    CatalogInfoProcessor(type_name="funcionamiento", priority=20, matcher=_match_funcionamiento),
    CatalogInfoProcessor(type_name="informacion_general", priority=30, matcher=_match_info_general),
], key=lambda processor: processor.priority)


def classify_catalog_info_type(paragraphs: List[Dict[str, Any]], graphics: List[Dict[str, Any]]) -> str:
    text_blob = _normalize_text("\n".join(str(p.get("text", "")) for p in paragraphs))
    for processor in PROCESSORS:
        if processor.matcher(text_blob, paragraphs, graphics):
            return processor.type_name
    return "otros"


def _detect_title(paragraphs: List[Dict[str, Any]], default_page_label: str) -> str:
    def _to_float(value: Any) -> Optional[float]:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        try:
            return float(str(value).replace(",", ".").strip())
        except (TypeError, ValueError):
            return None

    heading_candidates = []
    for index, paragraph in enumerate(paragraphs):
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue
        if style == "ParagraphStyle/Enc_14" or style.startswith("ParagraphStyle/Enc_"):
            y_pos = _to_float(paragraph.get("y_pos"))
            heading_candidates.append((index, y_pos if y_pos is not None else float("inf"), text))

    if heading_candidates:
        # Prioriza el encabezado más alto en la página (menor y_pos).
        heading_candidates.sort(key=lambda item: (item[1], item[0]))
        return heading_candidates[0][2]

    for paragraph in paragraphs:
        text = str(paragraph.get("text", "")).strip()
        if text:
            return text
    return default_page_label


def _split_logical_lines(text: str) -> List[str]:
    normalized = (
        str(text or "")
        .replace("\u2028", "\n")
        .replace("\u2029", "\n")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )
    return [line.strip() for line in normalized.split("\n") if line.strip()]


def _extract_series_labels(paragraphs: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    labels: List[Dict[str, str]] = []
    series_pattern = re.compile(r'^([A-F]\d{3})\s+(.+)$')

    candidates = [
        p for p in paragraphs
        if str(p.get("paragraph_style", "")) == "ParagraphStyle/Txt_8_Izq_Vertical"
    ]
    if not candidates:
        return labels

    vertical_text = str(candidates[0].get("text", ""))
    for raw_line in _split_logical_lines(vertical_text):
        for token in [piece.strip() for piece in raw_line.split("|") if piece.strip()]:
            match = series_pattern.match(token)
            if match:
                labels.append({
                    "serie_id": match.group(1),
                    "serie_nombre": match.group(2).strip()
                })
    return labels


def _parse_increment_text(increment_text: str) -> Dict[str, Any]:
    normalized = " ".join(_split_logical_lines(increment_text))
    plus_match = re.search(r'\+(\d+)', normalized)
    page_match = re.search(r'p[aá]g\.\s*([0-9.]+)', normalized, flags=re.IGNORECASE)
    return {
        "texto": normalized,
        "puntos": int(plus_match.group(1)) if plus_match else None,
        "referencia_pagina": page_match.group(1) if page_match else None,
    }


def _map_symbol(symbol: str) -> Dict[str, Any]:
    token = symbol.strip()
    if not token:
        return {"disponible": None, "orientacion": None, "simbolo": ""}

    if token.startswith("H"):
        return {"disponible": True, "orientacion": "horizontal", "simbolo": token}

    if token in {"•", "·", "."}:
        return {"disponible": True, "orientacion": None, "simbolo": token}

    if token == "-":
        return {"disponible": False, "orientacion": None, "simbolo": token}

    return {"disponible": None, "orientacion": None, "simbolo": token}


def _extract_eps_code_from_basename(basename: str) -> Optional[str]:
    match = re.match(r"^([A-Za-z0-9-]+)_[0-9]{2}_[0-9]{2}_[0-9]{3}\.eps$", basename, flags=re.IGNORECASE)
    if not match:
        return None
    return match.group(1)


def _extract_series_codes_and_description(paragraphs: List[Dict[str, Any]]) -> Dict[str, Any]:
    series_codes: List[str] = []
    description_lines: List[str] = []

    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if style != "ParagraphStyle/Txt_8_Izq" or not text:
            continue

        logical_lines = _split_logical_lines(text)
        for line in logical_lines:
            if re.match(r"^[A-Z]\d{3}$", line):
                series_codes.append(line)
            elif re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", line):
                description_lines.append(line)

    deduped_codes = list(dict.fromkeys(series_codes))
    return {
        "series_codes": deduped_codes,
        "descripcion": description_lines,
    }


def _extract_gp_markers(paragraphs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    markers: List[Dict[str, Any]] = []
    gp_pattern = re.compile(r"^GP\s*([1-9])$", flags=re.IGNORECASE)

    for paragraph in paragraphs:
        text = str(paragraph.get("text", "")).strip()
        match = gp_pattern.match(text)
        if not match:
            continue

        try:
            y_pos = float(paragraph.get("y_pos", 0) or 0)
        except (TypeError, ValueError):
            y_pos = 0.0

        markers.append({
            "grupo": f"GP {match.group(1)}",
            "numero": int(match.group(1)),
            "y_pos": y_pos,
        })

    markers.sort(key=lambda item: item["y_pos"])
    return markers


def _resolve_color_group(y_pos: float, gp_markers: List[Dict[str, Any]]) -> Optional[str]:
    if not gp_markers:
        return None

    eligible = [marker for marker in gp_markers if marker["y_pos"] <= y_pos + 0.5]
    if not eligible:
        return gp_markers[0]["grupo"]
    return max(eligible, key=lambda marker: marker["y_pos"])["grupo"]


def _extract_color_orientation(name: str) -> Optional[str]:
    normalized = name.strip()
    if normalized.endswith(" V"):
        return "vertical"
    if normalized.endswith(" H"):
        return "horizontal"
    return None


def _build_series_colores_data(
    title: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> Dict[str, Any]:
    del title
    series_info = _extract_series_codes_and_description(paragraphs)
    gp_markers = _extract_gp_markers(paragraphs)

    eps_by_code: Dict[str, List[Dict[str, Any]]] = {}
    for graphic in graphics:
        link_uri = str(graphic.get("link_uri", ""))
        basename = Path(link_uri).name if link_uri else ""
        eps_code = _extract_eps_code_from_basename(basename)
        if not eps_code or not eps_code.isdigit() or len(eps_code) != 3:
            continue
        eps_by_code.setdefault(eps_code, []).append({
            "basename": basename,
            "link_uri": link_uri,
            "assigned_page": graphic.get("assigned_page"),
            "item_rect": graphic.get("item_rect"),
        })

    colors = []
    color_pattern = re.compile(r"^(\d{3})\s+(.+)$")
    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        if style != "ParagraphStyle/Txt_7_Izq":
            continue

        text = str(paragraph.get("text", "")).strip()
        match = color_pattern.match(text)
        if not match:
            continue

        code = match.group(1)
        name = match.group(2).strip()
        try:
            y_pos = float(paragraph.get("y_pos", 0) or 0)
        except (TypeError, ValueError):
            y_pos = 0.0

        colors.append({
            "codigo_color": code,
            "nombre": name,
            "grupo_precio": _resolve_color_group(y_pos, gp_markers),
            "orientacion": _extract_color_orientation(name),
            "eps_refs": eps_by_code.get(code, []),
            "has_eps": code in eps_by_code,
        })

    return {
        "series_codes": series_info["series_codes"],
        "descripcion_serie": series_info["descripcion"],
        "grupos_precio": [marker["grupo"] for marker in gp_markers],
        "colores": colors,
    }


def _parse_decimal_comma(value: str) -> Optional[float]:
    text = value.strip().replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _build_matriz_series_plataforma_data(paragraphs: List[Dict[str, Any]]) -> Dict[str, Any]:
    target_paragraph = next(
        (
            p for p in paragraphs
            if str(p.get("paragraph_style", "")) == "ParagraphStyle/Txt_8_Izq_Matriz_series"
        ),
        None
    )
    if not target_paragraph:
        return {"platforms": ["A", "B", "D", "E", "F"], "rows": []}

    platforms = ["A", "B", "D", "E", "F"]
    rows = []
    raw_text = str(target_paragraph.get("text", ""))

    for line in _split_logical_lines(raw_text):
        if "\t" not in line:
            continue

        fields = [field.strip() for field in line.split("\t")]
        while fields and fields[-1] == "":
            fields.pop()
        if len(fields) < 7:
            continue

        serie_name = fields[0]
        if not serie_name:
            continue

        normalized = _normalize_text(serie_name)
        if normalized in {"series", "plataformas"}:
            continue

        grosor = _parse_decimal_comma(fields[1])
        platform_values = fields[2:7]

        mapping = {}
        active_platforms = []
        for platform, token in zip(platforms, platform_values):
            code = token if token and token != "-" else None
            mapping[platform] = {
                "codigo_serie": code,
                "disponible": code is not None,
            }
            if code is not None:
                active_platforms.append(platform)

        rows.append({
            "serie": serie_name,
            "grosor_frente_cm": grosor,
            "plataformas": mapping,
            "active_platforms": active_platforms,
        })

    return {"platforms": platforms, "rows": rows}


def _detect_section_for_y(y_pos: float, section_markers: List[Dict[str, Any]]) -> Optional[str]:
    if not section_markers:
        return None
    eligible = [section for section in section_markers if section["y_pos"] <= y_pos + 0.5]
    if not eligible:
        return section_markers[0]["name"]
    return max(eligible, key=lambda section: section["y_pos"])["name"]


def _parse_equivalencia_line(line: str) -> Optional[Dict[str, Any]]:
    text = line.strip()
    if not text:
        return None

    match_sm_hg = re.match(r"^(\d{3})\s+SM\s*-\s*(\d{3})\s+HG\s+(.+)$", text, flags=re.IGNORECASE)
    if match_sm_hg:
        return {
            "line_type": "equivalencia_sm_hg",
            "codigo_sm": match_sm_hg.group(1),
            "codigo_hg": match_sm_hg.group(2),
            "nombre": match_sm_hg.group(3).strip(),
        }

    match_pair = re.match(r"^(\d{3})\s*/\s*(\d{3})\s+(.+)$", text)
    if match_pair:
        return {
            "line_type": "equivalencia_par",
            "codigos": [match_pair.group(1), match_pair.group(2)],
            "nombre": match_pair.group(3).strip(),
        }

    match_single = re.match(r"^(\d{3})\s+(.+)$", text)
    if match_single:
        return {
            "line_type": "codigo_simple",
            "codigo": match_single.group(1),
            "nombre": match_single.group(2).strip(),
        }

    return None


def _assign_nearest_swatch(
    paragraph: Dict[str, Any],
    graphics_swatches: List[Dict[str, Any]],
    used_indices: set
) -> Optional[Dict[str, Any]]:
    try:
        px = float(paragraph.get("x_pos", 0) or 0)
        py = float(paragraph.get("y_pos", 0) or 0)
    except (TypeError, ValueError):
        px, py = 0.0, 0.0

    best_index: Optional[int] = None
    best_score: Optional[float] = None
    for index, swatch in enumerate(graphics_swatches):
        if index in used_indices:
            continue
        dx = abs(px - swatch["center_x"])
        dy = abs(py - swatch["center_y"])
        score = dx + (0.4 * dy)
        if best_score is None or score < best_score:
            best_score = score
            best_index = index

    if best_index is None:
        return None
    used_indices.add(best_index)
    return graphics_swatches[best_index]["ref"]


def _build_equivalencia_colores_data(
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> Dict[str, Any]:
    section_markers = []
    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if style != "ParagraphStyle/Txt_10_Izq":
            continue
        if not text:
            continue
        if re.match(r"^\d+\.\d+$", text):
            continue
        try:
            y_pos = float(paragraph.get("y_pos", 0) or 0)
        except (TypeError, ValueError):
            y_pos = 0.0
        section_markers.append({"name": text, "y_pos": y_pos})

    section_markers.sort(key=lambda marker: marker["y_pos"])

    graphics_swatches = []
    for graphic in graphics:
        link_uri = str(graphic.get("link_uri", ""))
        basename = Path(link_uri).name if link_uri else ""
        item_rect = graphic.get("item_rect")
        center_x = 0.0
        center_y = 0.0
        if isinstance(item_rect, list) and len(item_rect) == 4:
            try:
                center_x = (float(item_rect[0]) + float(item_rect[2])) / 2.0
                center_y = (float(item_rect[1]) + float(item_rect[3])) / 2.0
            except (TypeError, ValueError):
                center_x, center_y = 0.0, 0.0

        graphics_swatches.append({
            "center_x": center_x,
            "center_y": center_y,
            "ref": {
                "basename": basename,
                "link_uri": link_uri,
                "eps_code": _extract_eps_code_from_basename(basename),
                "assigned_page": graphic.get("assigned_page"),
                "item_rect": item_rect,
            }
        })

    entries = []
    used_swatches = set()
    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        if style != "ParagraphStyle/Txt_7_Izq":
            continue

        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue

        try:
            y_pos = float(paragraph.get("y_pos", 0) or 0)
        except (TypeError, ValueError):
            y_pos = 0.0
        section = _detect_section_for_y(y_pos, section_markers)

        parsed_lines = []
        for line in _split_logical_lines(text):
            parsed = _parse_equivalencia_line(line)
            if parsed:
                parsed_lines.append(parsed)

        entries.append({
            "section": section,
            "x_pos": paragraph.get("x_pos"),
            "y_pos": paragraph.get("y_pos"),
            "raw_lines": _split_logical_lines(text),
            "parsed_lines": parsed_lines,
            "swatch_ref": _assign_nearest_swatch(paragraph, graphics_swatches, used_swatches),
        })

    return {
        "sections": [marker["name"] for marker in section_markers],
        "entries": entries,
        "unmatched_swatches": [
            swatch["ref"]
            for index, swatch in enumerate(graphics_swatches)
            if index not in used_swatches
        ],
    }


def _build_pagina_blanca_data(paragraphs: List[Dict[str, Any]], graphics: List[Dict[str, Any]]) -> Dict[str, Any]:
    footer_texts = []
    for paragraph in paragraphs:
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue
        if _is_footer_like_text(text):
            footer_texts.append(text)

    return {
        "is_blank": True,
        "footer_texts": footer_texts,
        "graphics_count": len(graphics),
    }


def _build_ficha_plataforma_data(
    title: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> Dict[str, Any]:
    platform_match = re.search(r"plataforma\s+([A-F])", _normalize_text(title), flags=re.IGNORECASE)
    platform = platform_match.group(1).upper() if platform_match else None

    section_labels = []
    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue
        if style not in {"ParagraphStyle/Txt_10_Izq", "ParagraphStyle/Txt_10_Izq_Interlineado_9"}:
            continue
        if _is_footer_like_text(text):
            continue
        section_labels.append(text)

    series_codes: List[str] = []
    description_lines: List[str] = []
    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if style != "ParagraphStyle/Txt_8_Izq" or not text:
            continue

        lines = _split_logical_lines(text)
        if lines and all(re.match(r"^[A-F]\d{3}$", line) for line in lines):
            series_codes.extend(lines)
        else:
            for line in lines:
                if re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", line):
                    description_lines.append(line)

    unique_series_codes = list(dict.fromkeys(series_codes))

    hero_graphics = []
    for graphic in graphics:
        link_uri = str(graphic.get("link_uri", ""))
        basename = Path(link_uri).name if link_uri else ""
        hero_graphics.append({
            "basename": basename,
            "link_uri": link_uri,
            "eps_code": _extract_eps_code_from_basename(basename),
            "assigned_page": graphic.get("assigned_page"),
            "item_rect": graphic.get("item_rect"),
        })

    return {
        "plataforma": platform,
        "series_disponibles": unique_series_codes,
        "description_lines": description_lines,
        "section_labels": section_labels,
        "hero_graphics": hero_graphics,
    }


def _parse_optional_number(token: str) -> Optional[Any]:
    value = str(token or "").strip()
    if value in {"", "-", "–", "·", "."}:
        return None
    if re.match(r"^-?\d+$", value):
        try:
            return int(value)
        except ValueError:
            return None
    decimal = _parse_decimal_comma(value)
    if decimal is None:
        return None
    if float(decimal).is_integer():
        return int(decimal)
    return decimal


def _parse_utilidad_price_row(text: str, price_labels: List[str]) -> Optional[Dict[str, Any]]:
    fields = [field.strip() for field in str(text or "").split("\t")]
    while fields and fields[-1] == "":
        fields.pop()
    if not fields:
        return None

    if price_labels and len(fields) >= len(price_labels):
        price_tokens = fields[-len(price_labels):]
        prefix = fields[:-len(price_labels)]
    else:
        price_tokens = []
        prefix = fields

    if not prefix:
        return None

    non_empty_prefix = [token for token in prefix if token]
    if not non_empty_prefix:
        return None

    codigo_comercial = non_empty_prefix[0]
    mano_raw = prefix[-1] if len(prefix) >= 2 else ""
    mano = mano_raw if mano_raw and mano_raw != "-" else None

    precios: Dict[str, Optional[Any]] = {}
    for label, token in zip(price_labels, price_tokens):
        precios[label] = _parse_optional_number(token)

    return {
        "codigo_comercial": codigo_comercial,
        "mano": mano,
        "precios": precios,
    }


def _extract_color_principal_gp_rows(paragraphs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    current_family: Optional[str] = None

    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        if style != "ParagraphStyle/Txt_8_Izq_tab_colores":
            continue

        for raw_line in _split_logical_lines(str(paragraph.get("text", ""))):
            fields = [field.strip() for field in raw_line.split("\t") if field.strip()]
            if not fields:
                continue

            if len(fields) == 1:
                token = fields[0]
                if (
                    re.match(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]+$", token)
                    and not re.match(r"^\d{3}\b", token)
                ):
                    current_family = token
                continue

            left = fields[0]
            right = fields[-1]

            gp_value = _parse_optional_number(right)
            if not isinstance(gp_value, int):
                inline = re.match(r"^(.+?)\s+(\d+)$", left)
                if inline:
                    left = inline.group(1).strip()
                    gp_value = int(inline.group(2))

            if not isinstance(gp_value, int):
                continue

            match = re.match(r"^(\d{3})(?:\s+(.+))?$", left)
            if not match:
                continue

            color_code = match.group(1)
            color_name = (match.group(2) or "").strip()
            rows.append({
                "codigo_color": color_code,
                "nombre_color": color_name,
                "grupo": current_family,
                "gp": gp_value,
            })

    return rows


def _build_utilidades_data(
    title: str,
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> Dict[str, Any]:
    del title
    header_columns: List[str] = []
    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if (
            style.startswith("ParagraphStyle/Txt_10_cab_")
            and "\t" in text
            and "descripcion" in _normalize_text(text)
            and "codigo" in _normalize_text(text)
        ):
            header_columns = [field.strip() for field in text.split("\t") if field.strip()]
            break

    price_groups = [column for column in header_columns if re.match(r"^\d+$", column)]
    normalized_header = [_normalize_text(column) for column in header_columns]
    has_precio_column = any("precio" in column for column in normalized_header)
    price_labels = price_groups if price_groups else (["precio"] if has_precio_column else [])
    color_principal_gp = _extract_color_principal_gp_rows(paragraphs)

    eps_by_serie: Dict[str, List[Dict[str, Any]]] = {}
    for graphic in graphics:
        link_uri = str(graphic.get("link_uri", ""))
        basename = Path(link_uri).name if link_uri else ""
        eps_code = _extract_eps_code_from_basename(basename)
        if not eps_code:
            continue
        series_match = re.match(r"^(\d{3}-\d{4})", eps_code)
        if not series_match:
            continue
        serie_code = series_match.group(1)
        eps_by_serie.setdefault(serie_code, []).append({
            "basename": basename,
            "link_uri": link_uri,
            "eps_code": eps_code,
            "assigned_page": graphic.get("assigned_page"),
            "item_rect": graphic.get("item_rect"),
        })

    code_rows: List[tuple[int, str]] = []
    for index, paragraph in enumerate(paragraphs):
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if style != "ParagraphStyle/Txt_8_Izq_numerico_gris":
            continue
        if re.match(r"^\d{3}-\d{4}(?:-\d+)?$", text):
            code_rows.append((index, text))

    utilidades: List[Dict[str, Any]] = []
    segment_start = 0
    for item_index, (segment_end, serie_code_raw) in enumerate(code_rows):
        serie_match = re.match(r"^(\d{3}-\d{4})", serie_code_raw)
        serie_code = serie_match.group(1) if serie_match else serie_code_raw
        serie_prefix = None
        codigo_modulo = None
        serie_parts_match = re.match(r"^(\d{3})-(\d{4})$", serie_code)
        if serie_parts_match:
            serie_prefix = serie_parts_match.group(1)
            codigo_modulo = serie_parts_match.group(2)
        segment = paragraphs[segment_start:segment_end + 1]
        segment_start = segment_end + 1

        title_lines: List[str] = []
        description_lines: List[str] = []
        code_variants: List[Dict[str, Any]] = []

        for paragraph in segment:
            style = str(paragraph.get("paragraph_style", ""))
            text = str(paragraph.get("text", "")).strip()
            if not text:
                continue

            if style == "ParagraphStyle/Txt_9_Izq":
                title_lines.extend(_split_logical_lines(text))
                continue

            if style in {"ParagraphStyle/Txt_8_Izq", "ParagraphStyle/Txt_7_Izq"}:
                for line in _split_logical_lines(text):
                    if not _is_footer_like_text(line):
                        description_lines.append(line)
                continue

            if style.startswith("ParagraphStyle/Txt_8_Der_tab_") and "\t" in text:
                parsed = _parse_utilidad_price_row(text, price_labels)
                if parsed:
                    code_variants.append(parsed)

        if not code_variants:
            continue

        unique_title_lines = list(dict.fromkeys(title_lines))
        unique_description_lines = list(dict.fromkeys(description_lines))
        utilidades.append({
            "index": item_index,
            "nombre": " ".join(unique_title_lines).strip() or f"Utilidad {item_index + 1}",
            "descripcion_lines": unique_description_lines,
            "codigo_serie": serie_code,
            "serie": serie_prefix,
            "codigo_modulo": codigo_modulo,
            "codigos_comerciales": [row["codigo_comercial"] for row in code_variants],
            "variantes": code_variants,
            "eps_refs": eps_by_serie.get(serie_code, []),
        })

    return {
        "header_columns": header_columns,
        "price_groups": price_groups,
        "color_principal_gp": color_principal_gp,
        "items": utilidades,
    }


def _build_modulos_especiales_data(paragraphs: List[Dict[str, Any]]) -> Dict[str, Any]:
    header_columns: List[str] = []
    variaciones: List[Dict[str, Any]] = []
    normas: List[str] = []

    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue

        if style == "ParagraphStyle/Txt_10_cab_esp" and "\t" in text:
            header_columns = [field.strip() for field in text.split("\t") if field.strip()]
            continue

        if style == "ParagraphStyle/Txt_8_Izq_C1_esp":
            lines = _split_logical_lines(text)
            first_line = lines[0] if lines else ""
            parts = [piece.strip() for piece in first_line.split("\t")]
            variaciones.append({
                "variacion": parts[0] if parts else first_line,
                "incremento": parts[1] if len(parts) > 1 else None,
                "detalle_lines": lines[1:],
            })
            continue

        if style == "ParagraphStyle/Txt_8_Izq":
            for line in _split_logical_lines(text):
                if not _is_footer_like_text(line):
                    normas.append(line)

    return {
        "header_columns": header_columns,
        "variaciones": variaciones,
        "normas": normas,
    }


def _section_key_from_heading(text: str) -> Optional[str]:
    normalized = _normalize_text(text).strip()
    if "definicion familias" in normalized:
        return "familias"
    if "definicion frentes / utilidades" in normalized:
        return "frentes_utilidades"
    if "definicion frentes" in normalized and "utilidades" in normalized:
        return "frentes_utilidades"
    if normalized == "dimensiones" or normalized.startswith("dimensiones"):
        return "dimensiones"
    return None


def _split_raw_lines_keep_tabs(text: str) -> List[str]:
    normalized = (
        str(text or "")
        .replace("\u2028", "\n")
        .replace("\u2029", "\n")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )
    return [line for line in normalized.split("\n") if line.strip()]


def _parse_code_description_block(block_text: str) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    current: Optional[Dict[str, str]] = None
    code_pattern = re.compile(r"^[A-Z0-9]{1,5}$")

    for raw_line in _split_raw_lines_keep_tabs(block_text):
        parts = raw_line.split("\t")
        code = parts[0].strip() if parts else ""
        description = " ".join(piece.strip() for piece in parts[1:] if piece.strip())

        if code_pattern.match(code) and description:
            current = {"codigo": code, "descripcion": description}
            entries.append(current)
            continue

        continuation = description if description else raw_line.strip()
        if current and continuation and not code_pattern.match(continuation):
            current["descripcion"] = f"{current['descripcion']} {continuation}".strip()

    deduped: List[Dict[str, str]] = []
    seen_codes = set()
    for entry in entries:
        code = entry["codigo"]
        if code in seen_codes:
            continue
        seen_codes.add(code)
        deduped.append(entry)
    return deduped


def _parse_nicho_dimensions(entries: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    parsed = []
    for entry in entries:
        description = entry.get("descripcion", "")
        normalized = _normalize_text(description)
        match = re.search(
            r"nicho\s+(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*cm",
            normalized,
            flags=re.IGNORECASE
        )
        parsed.append({
            "codigo": entry.get("codigo"),
            "descripcion": description,
            "nicho_min_cm": _parse_decimal_comma(match.group(1)) if match else None,
            "nicho_max_cm": _parse_decimal_comma(match.group(2)) if match else None,
        })
    return parsed


def _build_estructura_codigo_data(
    paragraphs: List[Dict[str, Any]],
    graphics: List[Dict[str, Any]]
) -> Dict[str, Any]:
    section_blocks: Dict[str, List[str]] = {
        "familias": [],
        "dimensiones": [],
        "frentes_utilidades": [],
    }
    current_section: Optional[str] = None

    for paragraph in paragraphs:
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue

        if style in {"ParagraphStyle/Txt_10_Izq", "ParagraphStyle/Txt_10_Izq_Interlineado_9"}:
            section_key = _section_key_from_heading(text)
            if section_key:
                current_section = section_key
                continue

        if style == "ParagraphStyle/Txt_8_Izq_2tab_cod" and current_section in section_blocks:
            section_blocks[current_section].append(text)

    familias: List[Dict[str, str]] = []
    frentes_utilidades: List[Dict[str, str]] = []
    dimensiones_raw: List[Dict[str, str]] = []

    for block in section_blocks["familias"]:
        familias.extend(_parse_code_description_block(block))
    for block in section_blocks["frentes_utilidades"]:
        frentes_utilidades.extend(_parse_code_description_block(block))
    for block in section_blocks["dimensiones"]:
        dimensiones_raw.extend(_parse_code_description_block(block))

    dimensiones_nicho = _parse_nicho_dimensions(dimensiones_raw)

    eps_referencias = []
    for graphic in graphics:
        link_uri = str(graphic.get("link_uri", ""))
        basename = Path(link_uri).name if link_uri else ""
        eps_referencias.append({
            "basename": basename,
            "link_uri": link_uri,
            "eps_code": _extract_eps_code_from_basename(basename),
            "assigned_page": graphic.get("assigned_page"),
            "item_rect": graphic.get("item_rect"),
        })

    return {
        "familias": familias,
        "dimensiones_nicho": dimensiones_nicho,
        "frentes_utilidades": frentes_utilidades,
        "eps_referencias": eps_referencias,
    }


def _build_compatibilidad_tiradores_matrix(
    title: str,
    paragraphs: List[Dict[str, Any]]
) -> Dict[str, Any]:
    series = _extract_series_labels(paragraphs)
    series_ids = [item["serie_id"] for item in series]

    platform_match = re.search(r'plataforma\s+([A-F])', _normalize_text(title), flags=re.IGNORECASE)
    platform = platform_match.group(1).upper() if platform_match else None

    rows = []
    notes = []
    current_group: Optional[str] = None
    current_spacing_cm: Optional[float] = None

    for idx, paragraph in enumerate(paragraphs):
        style = str(paragraph.get("paragraph_style", ""))
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue

        if style in {"ParagraphStyle/Txt_8_Izq", "ParagraphStyle/Txt_10_Izq", "ParagraphStyle/Txt_10_Izq_Interlineado_9"}:
            normalized = _normalize_text(text)
            if re.match(r'^\d+(?:[.,]\d+)?\s*cm entre ejes$', normalized):
                try:
                    current_spacing_cm = float(normalized.split("cm")[0].replace(",", ".").strip())
                except ValueError:
                    current_spacing_cm = None
                continue

            if normalized in {"tiradores", "pomos", "tirador de barra"}:
                current_group = text
                continue

        if style == "ParagraphStyle/Txt_7_Izq" and text.startswith("*"):
            notes.append(" ".join(_split_logical_lines(text)))
            continue

        if style != "ParagraphStyle/Txt_8_Der_Tiradores":
            continue

        fields = [field.strip() for field in text.split("\t")]
        if not fields:
            continue

        label = fields[0]
        match = re.match(r'^(\d{3})\s+(.+)$', label)
        if not match:
            continue

        code = match.group(1)
        name = match.group(2).strip()

        symbols = fields[1:]
        if len(symbols) < len(series_ids):
            symbols += [""] * (len(series_ids) - len(symbols))
        if len(symbols) > len(series_ids):
            symbols = symbols[:len(series_ids)]

        compatibilidad = {}
        symbols_by_serie = {}
        for serie_id, symbol in zip(series_ids, symbols):
            info = _map_symbol(symbol)
            compatibilidad[serie_id] = info
            symbols_by_serie[serie_id] = info["simbolo"]

        increment = None
        if idx + 1 < len(paragraphs):
            next_paragraph = paragraphs[idx + 1]
            next_style = str(next_paragraph.get("paragraph_style", ""))
            next_text = str(next_paragraph.get("text", "")).strip()
            if next_style == "ParagraphStyle/Txt_7_Izq" and "incremento" in _normalize_text(next_text):
                increment = _parse_increment_text(next_text)

        rows.append({
            "codigo_tirador": code,
            "nombre": name,
            "grupo": current_group,
            "entre_ejes_cm": current_spacing_cm,
            "incremento": increment,
            "symbols_by_serie": symbols_by_serie,
            "compatibilidad": compatibilidad,
        })

    legend = {
        "H": "horizontal",
        "•": "sin_orientacion",
        "-": "no_disponible",
    }

    return {
        "plataforma": platform,
        "series": series,
        "rows": rows,
        "notes": notes,
        "legend": legend,
    }


def _parse_marker_value(token: str) -> Optional[bool]:
    value = str(token or "").strip()
    if not value:
        return None
    normalized = _normalize_text(value)
    if normalized in {"-", "–"}:
        return False
    if value in {"•", "·", ".", "H", "h"}:
        return True
    return None


def _build_acabados_limitaciones_data(paragraphs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    target_styles = {
        "ParagraphStyle/Txt_8_tablas_acabados_2C",
        "ParagraphStyle/Txt_8_tablas_acabados_2c",
    }
    table_paragraphs = [
        paragraph
        for paragraph in paragraphs
        if str(paragraph.get("paragraph_style", "")) in target_styles
    ]
    if not table_paragraphs:
        return None

    columns: List[str] = []
    notes: List[str] = []
    rows: List[Dict[str, Any]] = []
    group_order: List[str] = []
    grouped_rows: Dict[str, List[Dict[str, Any]]] = {}
    current_group = "Sin grupo"

    for paragraph in table_paragraphs:
        for raw_line in _split_raw_lines_keep_tabs(str(paragraph.get("text", ""))):
            compact = [field.strip() for field in raw_line.split("\t") if field.strip()]
            if not compact:
                continue

            first = compact[0]
            first_normalized = _normalize_text(first)
            if first.startswith("*"):
                notes.append(" ".join(_split_logical_lines(first)))
                continue

            if first_normalized.startswith("color principal"):
                if not columns:
                    columns = compact[:5]
                continue

            if len(compact) == 1:
                if first and not first[0].isdigit():
                    current_group = first
                    if current_group not in grouped_rows:
                        grouped_rows[current_group] = []
                        group_order.append(current_group)
                continue

            label = compact[0]
            gp = compact[1] if len(compact) > 1 else None
            marker_13 = compact[2] if len(compact) > 2 else None
            marker_18 = compact[3] if len(compact) > 3 else None
            max_width_token = compact[4] if len(compact) > 4 else None
            max_width_value = _parse_optional_number(max_width_token) if max_width_token else None

            code_match = re.match(r"^(\d{3})\s+(.+)$", label)
            row = {
                "grupo": current_group,
                "label": label,
                "codigo_color": code_match.group(1) if code_match else None,
                "nombre_color": code_match.group(2).strip() if code_match else label,
                "gp": gp,
                "grosor_1_3": {
                    "simbolo": marker_13,
                    "disponible": _parse_marker_value(marker_13),
                },
                "grosor_1_8": {
                    "simbolo": marker_18,
                    "disponible": _parse_marker_value(marker_18),
                },
                "ancho_max_cm": max_width_value if isinstance(max_width_value, (int, float)) else None,
                "ancho_max_raw": max_width_token,
            }
            rows.append(row)

            if current_group not in grouped_rows:
                grouped_rows[current_group] = []
                group_order.append(current_group)
            grouped_rows[current_group].append(row)

    groups = [
        {"nombre": group_name, "rows": grouped_rows.get(group_name, [])}
        for group_name in group_order
    ]

    return {
        "columns": columns if columns else ["Color principal", "GP", "1,3", "1,8", "A máx."],
        "groups": groups,
        "rows": rows,
        "notes": notes,
    }


def _build_variantes_incompatibles_data(paragraphs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    target_style = "ParagraphStyle/Txt_8_Izq_var_incomp"
    blocks = [
        str(paragraph.get("text", ""))
        for paragraph in paragraphs
        if str(paragraph.get("paragraph_style", "")) == target_style and str(paragraph.get("text", "")).strip()
    ]
    if not blocks:
        return None

    incompat_map: Dict[str, List[str]] = {}
    pairs: List[Dict[str, Any]] = []
    columns = ["Variante", "Variantes incompatibles"]

    for block in blocks:
        for line in _split_logical_lines(block):
            if "\t" not in line:
                continue

            left, right = line.split("\t", 1)
            variante = left.strip()
            incompat_text = right.strip()
            if not variante or not incompat_text:
                continue

            variante_norm = _normalize_text(variante)
            if variante_norm == "variante":
                continue

            incompatibles = [
                token.strip()
                for token in incompat_text.split(",")
                if token.strip()
            ]
            if not incompatibles:
                continue

            if variante not in incompat_map:
                incompat_map[variante] = []

            for token in incompatibles:
                if token not in incompat_map[variante]:
                    incompat_map[variante].append(token)

            pairs.append({
                "variante": variante,
                "incompatibles": list(incompatibles),
            })

    if not incompat_map:
        return None

    # Cierre simétrico: si A indica incompatibilidad con B, registrar también B con A.
    for variante, incompatibles in list(incompat_map.items()):
        for incompatible in incompatibles:
            incompat_map.setdefault(incompatible, [])
            if variante not in incompat_map[incompatible]:
                incompat_map[incompatible].append(variante)

    # Orden estable y sin duplicados.
    incompat_map = {
        key: list(dict.fromkeys(values))
        for key, values in sorted(incompat_map.items(), key=lambda item: item[0])
    }

    normalized_rows = [
        {"variante": key, "incompatibles": values}
        for key, values in incompat_map.items()
    ]

    return {
        "columns": columns,
        "pairs_raw": pairs,
        "map": incompat_map,
        "rows": normalized_rows,
    }


def build_catalog_info_entry(page_data: Dict[str, Any], page_type: str) -> Dict[str, Any]:
    paragraphs = page_data.get("text", {}).get("paragraphs", [])
    graphics = page_data.get("graphics", [])

    info_type = classify_catalog_info_type(paragraphs, graphics)
    title = _detect_title(paragraphs, default_page_label=f"Pagina {page_data.get('page_number', '?')}")

    text_lines = []
    table_rows = []
    for index, paragraph in enumerate(paragraphs):
        text = str(paragraph.get("text", "")).strip()
        if not text:
            continue

        text_lines.append({
            "index": index,
            "text": text,
            "paragraph_style": paragraph.get("paragraph_style"),
            "x_pos": paragraph.get("x_pos"),
            "y_pos": paragraph.get("y_pos"),
        })

        if "\t" in text:
            table_rows.append({
                "index": index,
                "columns": [field.strip() for field in text.split("\t")],
                "paragraph_style": paragraph.get("paragraph_style"),
            })

    graphics_refs = []
    croquis_refs = []
    for graphic in graphics:
        link_uri = str(graphic.get("link_uri", ""))
        basename = Path(link_uri).name if link_uri else ""
        eps_code = _extract_eps_code_from_basename(basename)
        ref = {
            "link_uri": link_uri,
            "basename": basename,
            "is_eps": basename.lower().endswith(".eps"),
            "eps_code": eps_code,
            "element_type": graphic.get("element_type"),
            "assigned_page": graphic.get("assigned_page"),
            "item_rect": graphic.get("item_rect"),
        }
        graphics_refs.append(ref)

        basename_normalized = _normalize_text(basename)
        if "croquis" in basename_normalized or "esquema" in basename_normalized:
            croquis_refs.append(ref)

    raw_text = page_data.get("text", {}).get("raw", "")
    normalized_raw_text = (
        raw_text.replace("\u2028", "\n")
        .replace("\u2029", "\n")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )
    acabados_limitaciones_data = _build_acabados_limitaciones_data(paragraphs)
    variantes_incompatibles_data = (
        _build_variantes_incompatibles_data(paragraphs)
        if info_type == "variantes_incompatibles" else None
    )

    return {
        "tipo": info_type,
        "page_type": page_type,
        "titulo": title,
        "texto_raw": normalized_raw_text,
        "items": {
            "text_lines": text_lines,
            "table_rows": table_rows,
            "graphics": graphics_refs,
            "croquis_refs": croquis_refs,
            "compatibilidad_tiradores": (
                _build_compatibilidad_tiradores_matrix(title, paragraphs)
                if info_type == "compatibilidad_tiradores" else None
            ),
            "series_colores": (
                _build_series_colores_data(title, paragraphs, graphics)
                if info_type == "series_colores" else None
            ),
            "matriz_series_plataforma": (
                _build_matriz_series_plataforma_data(paragraphs)
                if info_type == "matriz_series_plataforma" else None
            ),
            "equivalencia_colores": (
                _build_equivalencia_colores_data(paragraphs, graphics)
                if info_type == "equivalencia_colores" else None
            ),
            "pagina_blanca": (
                _build_pagina_blanca_data(paragraphs, graphics)
                if info_type == "pagina_blanca" else None
            ),
            "ficha_plataforma": (
                _build_ficha_plataforma_data(title, paragraphs, graphics)
                if info_type == "ficha_plataforma" else None
            ),
            "estructura_codigo": (
                _build_estructura_codigo_data(paragraphs, graphics)
                if info_type == "estructura_codigo" else None
            ),
            "utilidades": (
                _build_utilidades_data(title, paragraphs, graphics)
                if info_type == "utilidades" else None
            ),
            "modulos_especiales": (
                _build_modulos_especiales_data(paragraphs)
                if info_type == "modulos_especiales" else None
            ),
            "variantes_incompatibles": variantes_incompatibles_data,
            "acabados_limitaciones": acabados_limitaciones_data,
        },
        "hints": {
            "has_tables": len(table_rows) > 0,
            "has_graphics": len(graphics_refs) > 0,
            "has_croquis_like_graphics": len(croquis_refs) > 0,
            "is_croquis_page": info_type == "croquis",
            "is_compatibilidad_tiradores": info_type == "compatibilidad_tiradores",
            "is_series_colores": info_type == "series_colores",
            "is_matriz_series_plataforma": info_type == "matriz_series_plataforma",
            "is_equivalencia_colores": info_type == "equivalencia_colores",
            "is_pagina_blanca": info_type == "pagina_blanca",
            "is_ficha_plataforma": info_type == "ficha_plataforma",
            "is_estructura_codigo": info_type == "estructura_codigo",
            "is_utilidades": info_type == "utilidades",
            "is_modulos_especiales": info_type == "modulos_especiales",
            "is_variantes_incompatibles": info_type == "variantes_incompatibles",
            "has_acabados_limitaciones_table": acabados_limitaciones_data is not None,
        },
        "source": {
            "source_idml": page_data.get("source_idml"),
            "page_number": page_data.get("page_number"),
            "global_page_number": page_data.get("global_page_number"),
            "spread_index": page_data.get("spread_index"),
            "page_index": page_data.get("page_index"),
        },
    }
