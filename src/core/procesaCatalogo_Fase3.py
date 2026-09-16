"""
Fase 3: Consolidacion global de lotes Fase 2.

Lee multiples salidas de Fase 2 y construye un indice global del catalogo:
- catalogo_global.json: consolidado completo con trazabilidad
- modulos_index.jsonl: una linea por modulo, optimizada para consulta
- contexto_index.jsonl: una linea por pagina de contexto
- lookup.json: mapas de acceso rapido por claves relevantes
"""

from __future__ import annotations

import copy
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from utils import text_classifier


PHASE3_VERSION = "1.0.0"


def is_backup_name(name: str) -> bool:
    """Detecta si el nombre corresponde a un backup generado por runners."""
    return "__backup_" in str(name).lower()


def _read_json(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False))
            f.write("\n")


def _normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    return re.sub(r"\s+", " ", text)


def _normalize_platform(value: Any) -> str:
    return str(value or "").strip().upper()


def _compact_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").strip().lower())


def _as_clean_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def _extract_source_idml(
    manifest_data: Optional[Dict[str, Any]],
    modules_data: Optional[Dict[str, Any]],
    context_data: Optional[Dict[str, Any]],
) -> Optional[str]:
    if manifest_data and manifest_data.get("source_idml"):
        return str(manifest_data["source_idml"]).strip() or None

    for module in (modules_data or {}).get("modules", []) or []:
        source = module.get("source", {}) or {}
        source_idml = str(source.get("source_idml", "")).strip()
        if source_idml:
            return source_idml

    for entry in (context_data or {}).get("catalog_info", []) or []:
        source = entry.get("source", {}) or {}
        source_idml = str(source.get("source_idml", "")).strip()
        if source_idml:
            return source_idml

    return None


def discover_fase2_lots(input_dir: Path) -> List[Tuple[str, Path]]:
    """
    Descubre lotes Fase 2 activos.

    Acepta dos formatos:
    - input_dir/catalogo_fase2.json (un unico lote)
    - input_dir/<lote>/catalogo_fase2.json
    """
    input_dir = Path(input_dir)
    if is_backup_name(input_dir.name):
        return []

    if (input_dir / "catalogo_fase2.json").exists():
        return [(input_dir.name, input_dir)]

    lots: List[Tuple[str, Path]] = []
    for child in sorted(input_dir.iterdir()):
        if not child.is_dir() or is_backup_name(child.name):
            continue
        if (child / "catalogo_fase2.json").exists():
            lots.append((child.name, child))
    return lots


def _append_lookup(bucket: Dict[str, List[str]], key: str, doc_key: str) -> None:
    if not key:
        return
    doc_keys = bucket.setdefault(key, [])
    if doc_key not in doc_keys:
        doc_keys.append(doc_key)


def _list_to_sorted_unique(values: Iterable[str]) -> List[str]:
    cleaned = {str(value).strip() for value in values if str(value).strip()}
    return sorted(cleaned)


def _extract_config_text(config: Dict[str, Any]) -> List[str]:
    parts: List[str] = []

    parts.extend(_as_clean_list(config.get("componentes")))
    parts.extend(_as_clean_list(config.get("contexto_compartido")))
    parts.extend(_as_clean_list(config.get("codigos_numericos")))

    descripcion = config.get("descripcion")
    if isinstance(descripcion, list):
        parts.extend(_as_clean_list(descripcion))
    else:
        text = str(descripcion or "").strip()
        if text:
            parts.append(text)

    frente = str(config.get("frente", "")).strip()
    if frente:
        parts.append(frente)

    classified = config.get("texto_clasificado", {}) or {}
    if isinstance(classified, dict):
        for value in classified.values():
            parts.extend(_as_clean_list(value))

    detail = config.get("clasificacion_detallada", {}) or {}
    if isinstance(detail, dict):
        summary = detail.get("resumen", {}) or {}
        for item in summary.get("lineas_en_otros", []) or []:
            text = str(item).strip()
            if text:
                parts.append(text)

    color_gp = config.get("tabla_colores_gp", {}) or {}
    if isinstance(color_gp, dict):
        for group in color_gp.get("grupos", []) or []:
            if not isinstance(group, dict):
                continue
            familia = str(group.get("familia", "")).strip()
            if familia:
                parts.append(familia)
            for item in group.get("items", []) or []:
                if not isinstance(item, dict):
                    continue
                codigo_color = str(item.get("codigo_color", "")).strip()
                color = str(item.get("color", "")).strip()
                gp = item.get("gp")
                if codigo_color:
                    parts.append(codigo_color)
                if color:
                    parts.append(color)
                if gp is not None:
                    parts.append(str(gp))

    return parts


def _build_module_index_entry(module_data: Dict[str, Any]) -> Dict[str, Any]:
    configs = module_data.get("configuraciones", []) or []
    source = module_data.get("source", {}) or {}
    references: List[str] = []
    numeric_codes: List[str] = []
    series: List[str] = []
    pages = [str(page).strip() for page in source.get("pages", []) or [] if str(page).strip()]
    config_text_parts: List[str] = []
    dimensions: List[str] = []
    module_code_full = str(source.get("module_code_full", "")).strip()

    for config in configs:
        config_text_parts.extend(_extract_config_text(config))
        numeric_codes.extend(_as_clean_list(config.get("codigos_numericos")))

        for detail in config.get("codigos_numericos_detalle", []) or []:
            if not isinstance(detail, dict):
                continue
            serie = str(detail.get("serie", "")).strip()
            if serie:
                series.append(serie)

        for variante in config.get("variantes", []) or []:
            if not isinstance(variante, dict):
                continue
            referencia = str(variante.get("referencia", "")).strip()
            if referencia:
                references.append(referencia)
            for key in ("ancho_cm", "ancho_hasta_cm", "alto_hasta_cm", "pr_hasta_cm"):
                value = variante.get(key)
                if value is not None:
                    dimensions.append(f"{key}:{value}")

    tokens: List[str] = [
        str(module_data.get("lote", "")).strip(),
        str(module_data.get("id_modulo", "")).strip(),
        str(module_data.get("titulo_seccion", "")).strip(),
        str(source.get("source_idml", "")).strip(),
        module_code_full,
    ]
    tokens.extend(str(platform).strip() for platform in module_data.get("plataformas", []) or [])
    tokens.extend(pages)
    tokens.extend(references)
    tokens.extend(numeric_codes)
    tokens.extend(series)
    tokens.extend(config_text_parts)

    return {
        "doc_key": module_data["doc_key"],
        "lote": module_data.get("lote"),
        "source_idml": source.get("source_idml"),
        "id_modulo": module_data.get("id_modulo"),
        "module_code_full": module_code_full or None,
        "titulo_seccion": module_data.get("titulo_seccion"),
        "plataformas": module_data.get("plataformas"),
        "page_numbers": pages,
        "config_count": len(configs),
        "variant_count": sum(len(config.get("variantes", []) or []) for config in configs),
        "references": _list_to_sorted_unique(references),
        "numeric_codes": _list_to_sorted_unique(numeric_codes),
        "series": _list_to_sorted_unique(series),
        "dimensions": _list_to_sorted_unique(dimensions),
        "search_blob": _normalize_text(" ".join(tokens)),
    }


def _collect_context_tokens(entry: Dict[str, Any]) -> List[str]:
    tokens: List[str] = [
        str(entry.get("tipo", "")).strip(),
        str(entry.get("titulo", "")).strip(),
        str(entry.get("texto_raw", "")).strip(),
        str(entry.get("page_type", "")).strip(),
    ]

    source = entry.get("source", {}) or {}
    tokens.extend(
        [
            str(entry.get("lote", "")).strip(),
            str(source.get("source_idml", "")).strip(),
            str(source.get("page_number", "")).strip(),
        ]
    )

    items = entry.get("items", {}) or {}
    if isinstance(items, dict):
        for key, value in items.items():
            if value is None:
                continue
            if key == "graphics" and isinstance(value, list):
                for graphic in value:
                    if not isinstance(graphic, dict):
                        continue
                    basename = str(graphic.get("basename", "")).strip()
                    link_uri = str(graphic.get("link_uri", "")).strip()
                    if basename:
                        tokens.append(basename)
                    if link_uri:
                        tokens.append(link_uri)
                continue
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        for nested_value in item.values():
                            text = str(nested_value).strip()
                            if text:
                                tokens.append(text)
                    else:
                        text = str(item).strip()
                        if text:
                            tokens.append(text)
                continue
            if isinstance(value, dict):
                for nested_value in value.values():
                    text = str(nested_value).strip()
                    if text:
                        tokens.append(text)
                continue
            text = str(value).strip()
            if text:
                tokens.append(text)

    context_annotation = entry.get("context_annotation", {}) or {}
    if isinstance(context_annotation, dict):
        for value in context_annotation.values():
            text = str(value).strip()
            if text:
                tokens.append(text)

    return tokens


def _build_context_index_entry(entry: Dict[str, Any]) -> Dict[str, Any]:
    source = entry.get("source", {}) or {}
    tokens = _collect_context_tokens(entry)
    context_annotation = entry.get("context_annotation", {}) or {}
    return {
        "doc_key": entry["doc_key"],
        "lote": entry.get("lote"),
        "source_idml": source.get("source_idml"),
        "tipo": entry.get("tipo"),
        "titulo": entry.get("titulo"),
        "page_type": entry.get("page_type"),
        "page_number": source.get("page_number"),
        "global_page_number": source.get("global_page_number"),
        "context_scope": context_annotation.get("scope"),
        "context_collection": context_annotation.get("collection"),
        "context_source_kind": context_annotation.get("source_kind"),
        "search_blob": _normalize_text(" ".join(tokens)),
    }


def _build_context_annotation(lot_name: str, source_idml: Optional[str]) -> Dict[str, Any]:
    lot_key = _compact_text(lot_name)
    source_key = _compact_text(source_idml)

    if "dossiercoleccion2025" in {lot_key, source_key}:
        return {
            "scope": "presentacion_coleccion",
            "collection": "coleccion_2025",
            "source_kind": "dossier",
        }

    return {}


SEMANTIC_TYPE_RULES: List[Tuple[str, List[str]]] = [
    ("escamoteable", [r"\bescamoteable(?:s)?\b"]),
    ("columna", [r"\bcolumna(?:s)?\b"]),
    ("alto", [r"\balto(?:s)?\b", r"\bmuebles?\s+altos?\b"]),
    ("bajo", [r"\bbajo(?:s)?\b", r"\bmuebles?\s+bajos?\b"]),
    ("superponible", [r"\bsuperponible(?:s)?\b"]),
    ("gavetero", [r"\bgavetero(?:s)?\b", r"\bcajonero(?:s)?\b", r"\bgaveta(?:s)?\b", r"\bcaj[oó]n(?:es)?\b"]),
    ("auxiliar", [r"\bauxiliar(?:es)?\b"]),
    ("living", [r"\bliving\b"]),
    ("iluminacion", [r"\biluminaci[oó]n\b", r"\biluminacion\b"]),
]

SEMANTIC_SUBTYPE_RULES: List[Tuple[str, List[str]]] = [
    ("portafregadero", [r"\bportafregadero(?:s)?\b"]),
    ("portahorno", [r"\bportahorno(?:s)?\b"]),
    ("portaplacas", [r"\bportaplacas\b"]),
    ("portafrigorifico", [r"\bportafrigor[ií]fico(?:s)?\b", r"\bfrigor[ií]fico(?:s)?\b"]),
    ("portavinoteca", [r"\bportavinoteca(?:s)?\b", r"\bvinoteca(?:s)?\b"]),
    ("fregadero", [r"\bfregadero(?:s)?\b"]),
    ("puerta", [r"\bpuerta(?:s)?\b"]),
    ("costado", [r"\bcostado(?:s)?\b"]),
]

MECHANISM_RULES: List[Tuple[str, List[str]]] = [
    ("escamoteable", [r"\bescamoteable(?:s)?\b"]),
    ("persiana", [r"\bpersiana(?:s)?\b"]),
    ("extraible", [r"\bextra[ií]ble(?:s)?\b"]),
    ("abatible", [r"\babatible(?:s)?\b"]),
    ("plegable", [r"\bplegable(?:s)?\b"]),
    ("elevable", [r"\belevable(?:s)?\b"]),
    ("corredera", [r"\bcorredera(?:s)?\b", r"\bcorredero(?:s)?\b"]),
    ("gaveta", [r"\bgaveta(?:s)?\b"]),
    ("cajon", [r"\bcaj[oó]n(?:es)?\b"]),
    ("tirador_interior", [r"\btirador\s+interior\b"]),
]


def _detect_semantic_labels(text: str, rules: List[Tuple[str, List[str]]]) -> List[str]:
    labels: List[str] = []
    for label, patterns in rules:
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns):
            labels.append(label)
    return labels


def _extract_height_family(text: str) -> Optional[str]:
    match = re.search(r"\bH\d{2,3}\b", str(text or ""), re.IGNORECASE)
    if not match:
        return None
    return match.group(0).upper()


def _build_config_semantic_view(config: Dict[str, Any]) -> Dict[str, Any]:
    texto_clasificado = config.get("texto_clasificado", {}) or {}
    contexto_clasificado = text_classifier.classify_lines(
        _as_clean_list(config.get("contexto_compartido"))
    )
    variantes = config.get("variantes", []) or []
    front_lines = _as_clean_list(texto_clasificado.get("frente_puerta"))
    if not front_lines:
        front_lines = _as_clean_list(config.get("frente"))

    component_lines = (
        _as_clean_list(config.get("componentes"))
        or _as_clean_list(texto_clasificado.get("componentes"))
    )
    component_lines.extend(_as_clean_list(contexto_clasificado.get("componentes")))

    limitaciones = _as_clean_list(texto_clasificado.get("restricciones"))
    limitaciones.extend(_as_clean_list(contexto_clasificado.get("restricciones")))

    montaje = _as_clean_list(texto_clasificado.get("montaje"))
    montaje.extend(_as_clean_list(contexto_clasificado.get("montaje")))

    observaciones = _as_clean_list(texto_clasificado.get("observaciones"))
    observaciones.extend(_as_clean_list(contexto_clasificado.get("observaciones")))

    dimensions = []
    for variante in variantes:
        if not isinstance(variante, dict):
            continue
        for key in ("ancho_cm", "ancho_hasta_cm", "alto_hasta_cm", "pr_hasta_cm"):
            value = variante.get(key)
            if value is not None:
                dimensions.append(f"{key}:{value}")

    return {
        "config_index": config.get("config_index"),
        "descripcion_base": _as_clean_list(texto_clasificado.get("descripcion_base")),
        "componentes": _list_to_sorted_unique(component_lines),
        "frentes": _list_to_sorted_unique(front_lines),
        "mano_aplicable": bool(config.get("mano_aplicable")),
        "dimension_type": config.get("dimension_type"),
        "variant_count": len(variantes),
        "dimensions": _list_to_sorted_unique(dimensions),
        "limitaciones": _list_to_sorted_unique(limitaciones),
        "montaje": _list_to_sorted_unique(montaje),
        "observaciones": _list_to_sorted_unique(observaciones),
    }


def _build_module_semantic_entry(module_data: Dict[str, Any]) -> Dict[str, Any]:
    source = module_data.get("source", {}) or {}
    configs = module_data.get("configuraciones", []) or []
    title = str(module_data.get("titulo_seccion", "")).strip()

    combined_lines: List[str] = [title]
    component_lines: List[str] = []
    limitaciones: List[str] = []
    montaje: List[str] = []
    observaciones: List[str] = []
    frentes: List[str] = []
    config_views: List[Dict[str, Any]] = []

    for config in configs:
        config_view = _build_config_semantic_view(config)
        config_views.append(config_view)
        component_lines.extend(config_view["componentes"])
        limitaciones.extend(config_view["limitaciones"])
        montaje.extend(config_view["montaje"])
        observaciones.extend(config_view["observaciones"])
        frentes.extend(config_view["frentes"])
        combined_lines.extend(config_view["descripcion_base"])
        combined_lines.extend(config_view["componentes"])
        combined_lines.extend(_as_clean_list(config.get("contexto_compartido")))
        combined_lines.extend(config_view["limitaciones"])
        combined_lines.extend(config_view["montaje"])
        combined_lines.extend(config_view["observaciones"])
        combined_lines.extend(config_view["frentes"])

    combined_text = " ".join(combined_lines)
    semantic_tags = _detect_semantic_labels(combined_text, SEMANTIC_TYPE_RULES)
    semantic_subtypes = _detect_semantic_labels(combined_text, SEMANTIC_SUBTYPE_RULES)
    mechanisms = _detect_semantic_labels(combined_text, MECHANISM_RULES)
    height_family = _extract_height_family(combined_text)

    type_priority = ["escamoteable", "columna", "alto", "bajo", "superponible", "gavetero", "auxiliar", "living", "iluminacion"]
    tipo_principal = next((label for label in type_priority if label in semantic_tags), None)
    if tipo_principal is None and semantic_subtypes:
        tipo_principal = semantic_subtypes[0]
    if tipo_principal is None:
        tipo_principal = "modulo"

    component_lines = _list_to_sorted_unique(component_lines)
    limitaciones = _list_to_sorted_unique(limitaciones)
    montaje = _list_to_sorted_unique(montaje)
    observaciones = _list_to_sorted_unique(observaciones)
    frentes = _list_to_sorted_unique(frentes)

    resumen_parts = [f"{tipo_principal}: {title}"]
    if height_family:
        resumen_parts.append(height_family)
    if component_lines:
        resumen_parts.append(f"componentes={', '.join(component_lines[:3])}")
    if mechanisms:
        resumen_parts.append(f"mecanismos={', '.join(mechanisms)}")
    if limitaciones:
        resumen_parts.append(f"limitaciones={len(limitaciones)}")

    search_tokens = [
        str(module_data.get("lote", "")).strip(),
        str(module_data.get("id_modulo", "")).strip(),
        title,
        str(source.get("source_idml", "")).strip(),
        tipo_principal,
        " ".join(semantic_tags),
        " ".join(semantic_subtypes),
        " ".join(mechanisms),
        " ".join(component_lines),
        " ".join(limitaciones),
        " ".join(montaje),
        " ".join(observaciones),
        " ".join(frentes),
        " ".join(
            referencia
            for config in configs
            for referencia in [
                str(variante.get("referencia", "")).strip()
                for variante in config.get("variantes", []) or []
                if isinstance(variante, dict)
            ]
            if referencia
        ),
    ]

    return {
        "doc_key": module_data["doc_key"],
        "lote": module_data.get("lote"),
        "source_idml": source.get("source_idml"),
        "id_modulo": module_data.get("id_modulo"),
        "titulo_seccion": title,
        "plataformas": module_data.get("plataformas"),
        "page_numbers": [str(page).strip() for page in source.get("pages", []) or [] if str(page).strip()],
        "tipo_principal": tipo_principal,
        "semantic_tags": semantic_tags,
        "semantic_subtypes": semantic_subtypes,
        "height_family": height_family,
        "mecanismos": mechanisms,
        "componentes_principales": component_lines,
        "frentes": frentes,
        "limitaciones": limitaciones,
        "montaje": montaje,
        "peculiaridades_constructivas": observaciones,
        "variaciones_constructivas": config_views,
        "resumen_constructivo": " | ".join(resumen_parts),
        "search_blob": _normalize_text(" ".join(search_tokens)),
    }


def _finalize_lookup(lookup: Dict[str, Dict[str, List[str]]]) -> Dict[str, Dict[str, List[str]]]:
    finalized: Dict[str, Dict[str, List[str]]] = {}
    for bucket_name, bucket in lookup.items():
        finalized[bucket_name] = {}
        for key in sorted(bucket):
            finalized[bucket_name][key] = sorted(bucket[key])
    return finalized


def run_fase3(input_dir: str, output_dir: str) -> Dict[str, Any]:
    """
    Construye el indice global desde lotes Fase 2.

    Args:
        input_dir: Carpeta raiz con lotes Fase 2.
        output_dir: Carpeta destino donde se escribiran artefactos globales.

    Returns:
        Resumen estructurado del consolidado generado.
    """
    input_root = Path(input_dir)
    output_root = Path(output_dir)
    output_root.mkdir(parents=True, exist_ok=True)

    lots = discover_fase2_lots(input_root)
    if not lots:
        raise ValueError(f"No se encontraron lotes Fase 2 en {input_root}")

    module_doc_counts: Dict[Tuple[str, int], int] = defaultdict(int)
    context_doc_counts: Dict[Tuple[str, str], int] = defaultdict(int)

    global_sections: List[Dict[str, Any]] = []
    global_modules: List[Dict[str, Any]] = []
    global_context: List[Dict[str, Any]] = []
    module_index_rows: List[Dict[str, Any]] = []
    context_index_rows: List[Dict[str, Any]] = []
    semantic_module_rows: List[Dict[str, Any]] = []
    lot_summaries: List[Dict[str, Any]] = []

    lookup_working: Dict[str, Dict[str, List[str]]] = {
        "by_lote": {},
        "by_id_modulo": {},
        "by_referencia": {},
        "by_numeric_code": {},
        "by_serie": {},
        "by_titulo_seccion": {},
        "by_plataforma": {},
        "by_page_number": {},
        "by_source_idml": {},
        "by_context_tipo": {},
        "by_context_titulo": {},
        "by_context_scope": {},
        "by_context_collection": {},
        "by_semantic_tag": {},
        "by_tipo_principal": {},
        "by_mecanismo": {},
        "by_height_family": {},
    }

    for lot_name, lot_dir in lots:
        catalog_path = lot_dir / "catalogo_fase2.json"
        context_path = lot_dir / "catalogo_contexto_fase2.json"
        manifest_path = lot_dir / "manifest.json"

        modules_data = _read_json(catalog_path) if catalog_path.exists() else {}
        context_data = _read_json(context_path) if context_path.exists() else {}
        manifest_data = _read_json(manifest_path) if manifest_path.exists() else {}

        source_idml = _extract_source_idml(manifest_data, modules_data, context_data)

        modules = modules_data.get("modules", []) or []
        sections = modules_data.get("sections", []) or []
        context_entries = context_data.get("catalog_info", []) or []

        for section in sections:
            section_entry = copy.deepcopy(section)
            section_entry["lote"] = lot_name
            section_entry["source_idml"] = source_idml
            global_sections.append(section_entry)

        for module in modules:
            module_entry = copy.deepcopy(module)
            module_entry["lote"] = lot_name

            module_id = int(module_entry.get("id_modulo") or 0)
            module_key = (lot_name, module_id)
            module_doc_counts[module_key] += 1
            suffix = module_doc_counts[module_key]
            doc_key = f"{lot_name}::module::{module_id}"
            if suffix > 1:
                doc_key = f"{doc_key}::{suffix}"
            module_entry["doc_key"] = doc_key
            global_modules.append(module_entry)

            module_index = _build_module_index_entry(module_entry)
            module_index_rows.append(module_index)
            semantic_module = _build_module_semantic_entry(module_entry)
            semantic_module_rows.append(semantic_module)

            _append_lookup(lookup_working["by_lote"], lot_name, doc_key)
            _append_lookup(lookup_working["by_id_modulo"], str(module_id), doc_key)

            title_key = _normalize_text(module_entry.get("titulo_seccion"))
            _append_lookup(lookup_working["by_titulo_seccion"], title_key, doc_key)

            for platform in module_entry.get("plataformas", []) or []:
                platform_key = _normalize_platform(platform)
                _append_lookup(lookup_working["by_plataforma"], platform_key, doc_key)

            source = module_entry.get("source", {}) or {}
            source_idml_value = str(source.get("source_idml", "")).strip()
            if source_idml_value:
                _append_lookup(lookup_working["by_source_idml"], source_idml_value, doc_key)

            for page in source.get("pages", []) or []:
                page_key = str(page).strip()
                _append_lookup(lookup_working["by_page_number"], page_key, doc_key)

            for reference in module_index["references"]:
                _append_lookup(lookup_working["by_referencia"], _normalize_text(reference), doc_key)

            for numeric_code in module_index["numeric_codes"]:
                _append_lookup(lookup_working["by_numeric_code"], _normalize_text(numeric_code), doc_key)

            for serie in module_index["series"]:
                _append_lookup(lookup_working["by_serie"], _normalize_text(serie), doc_key)

            for semantic_tag in semantic_module["semantic_tags"]:
                _append_lookup(lookup_working["by_semantic_tag"], _normalize_text(semantic_tag), doc_key)

            tipo_principal = str(semantic_module.get("tipo_principal", "")).strip()
            if tipo_principal:
                _append_lookup(lookup_working["by_tipo_principal"], _normalize_text(tipo_principal), doc_key)

            for mechanism in semantic_module["mecanismos"]:
                _append_lookup(lookup_working["by_mecanismo"], _normalize_text(mechanism), doc_key)

            height_family = str(semantic_module.get("height_family", "")).strip()
            if height_family:
                _append_lookup(lookup_working["by_height_family"], height_family, doc_key)

        for entry in context_entries:
            context_entry = copy.deepcopy(entry)
            context_entry["lote"] = lot_name
            context_annotation = _build_context_annotation(lot_name, source_idml)
            if context_annotation:
                context_entry["context_annotation"] = context_annotation
            source = context_entry.get("source", {}) or {}
            page_number = str(source.get("page_number", "")).strip() or "unknown"
            context_key = (lot_name, page_number)
            context_doc_counts[context_key] += 1
            suffix = context_doc_counts[context_key]
            doc_key = f"{lot_name}::context::{page_number}"
            if suffix > 1:
                doc_key = f"{doc_key}::{suffix}"
            context_entry["doc_key"] = doc_key
            global_context.append(context_entry)

            context_index = _build_context_index_entry(context_entry)
            context_index_rows.append(context_index)

            _append_lookup(lookup_working["by_lote"], lot_name, doc_key)
            _append_lookup(lookup_working["by_page_number"], page_number, doc_key)

            source_idml_value = str(source.get("source_idml", "")).strip()
            if source_idml_value:
                _append_lookup(lookup_working["by_source_idml"], source_idml_value, doc_key)

            tipo = str(context_entry.get("tipo", "")).strip()
            if tipo:
                _append_lookup(lookup_working["by_context_tipo"], _normalize_text(tipo), doc_key)

            titulo = str(context_entry.get("titulo", "")).strip()
            if titulo:
                _append_lookup(lookup_working["by_context_titulo"], _normalize_text(titulo), doc_key)

            context_scope = str((context_entry.get("context_annotation", {}) or {}).get("scope", "")).strip()
            if context_scope:
                _append_lookup(lookup_working["by_context_scope"], _normalize_text(context_scope), doc_key)

            context_collection = str((context_entry.get("context_annotation", {}) or {}).get("collection", "")).strip()
            if context_collection:
                _append_lookup(lookup_working["by_context_collection"], _normalize_text(context_collection), doc_key)

        module_meta = modules_data.get("metadata", {}) or {}
        context_meta = context_data.get("metadata", {}) or {}
        lot_summaries.append(
            {
                "lote": lot_name,
                "source_idml": source_idml,
                "modules": len(modules),
                "configurations": sum(len(module.get("configuraciones", []) or []) for module in modules),
                "variantes": sum(
                    len(config.get("variantes", []) or [])
                    for module in modules
                    for config in module.get("configuraciones", []) or []
                ),
                "sections": len(sections),
                "context_entries": len(context_entries),
                "pages_processed": module_meta.get("total_pages_processed"),
                "info_pages": context_meta.get("total_info_pages"),
            }
        )

    global_modules.sort(key=lambda item: (str(item.get("lote", "")), int(item.get("id_modulo") or 0), item["doc_key"]))
    global_sections.sort(key=lambda item: (str(item.get("lote", "")), str(item.get("titulo", ""))))
    global_context.sort(
        key=lambda item: (
            str(item.get("lote", "")),
            str((item.get("source", {}) or {}).get("page_number", "")),
            item["doc_key"],
        )
    )
    module_index_rows.sort(key=lambda item: (str(item.get("lote", "")), int(item.get("id_modulo") or 0), item["doc_key"]))
    context_index_rows.sort(
        key=lambda item: (
            str(item.get("lote", "")),
            str(item.get("page_number", "")),
            item["doc_key"],
        )
    )
    semantic_module_rows.sort(key=lambda item: (str(item.get("lote", "")), int(item.get("id_modulo") or 0), item["doc_key"]))
    lot_summaries.sort(key=lambda item: str(item.get("lote", "")))

    lookup = _finalize_lookup(lookup_working)

    metadata = {
        "generated_at": datetime.now().isoformat(),
        "phase3_version": PHASE3_VERSION,
        "input_dir": str(input_root.resolve()),
        "total_lotes": len(lot_summaries),
        "total_sections": len(global_sections),
        "total_modules": len(global_modules),
        "total_configurations": sum(item["configurations"] for item in lot_summaries),
        "total_variantes": sum(item["variantes"] for item in lot_summaries),
        "total_context_entries": len(global_context),
        "total_semantic_modules": len(semantic_module_rows),
        "lookup_keys_normalized": [
            "by_referencia",
            "by_numeric_code",
            "by_serie",
            "by_titulo_seccion",
            "by_context_tipo",
            "by_context_titulo",
            "by_context_scope",
            "by_context_collection",
            "by_semantic_tag",
            "by_tipo_principal",
            "by_mecanismo",
        ],
        "artifacts": {
            "catalog": "catalogo_global.json",
            "modules_index": "modulos_index.jsonl",
            "context_index": "contexto_index.jsonl",
            "semantic_modules": "modulos_semanticos.jsonl",
            "lookup": "lookup.json",
        },
    }

    global_output = {
        "metadata": metadata,
        "lots": lot_summaries,
        "sections": global_sections,
        "modules": global_modules,
        "catalog_info": global_context,
        "semantic_modules_summary": {
            "total": len(semantic_module_rows),
            "by_tipo_principal": {
                key: len(value)
                for key, value in lookup.get("by_tipo_principal", {}).items()
            },
            "by_semantic_tag": {
                key: len(value)
                for key, value in lookup.get("by_semantic_tag", {}).items()
            },
        },
    }

    _write_json(output_root / "catalogo_global.json", global_output)
    _write_jsonl(output_root / "modulos_index.jsonl", module_index_rows)
    _write_jsonl(output_root / "contexto_index.jsonl", context_index_rows)
    _write_jsonl(output_root / "modulos_semanticos.jsonl", semantic_module_rows)
    _write_json(output_root / "lookup.json", {"metadata": metadata, "lookup": lookup})

    return {
        "metadata": metadata,
        "lots": lot_summaries,
        "files": {
            "catalog": str((output_root / "catalogo_global.json").resolve()),
            "modules_index": str((output_root / "modulos_index.jsonl").resolve()),
            "context_index": str((output_root / "contexto_index.jsonl").resolve()),
            "semantic_modules": str((output_root / "modulos_semanticos.jsonl").resolve()),
            "lookup": str((output_root / "lookup.json").resolve()),
        },
    }
