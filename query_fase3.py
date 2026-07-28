"""
CLI de consulta directa sobre el indice global de Fase 3.

Ejemplos:
    python query_fase3.py --tipo bajo
    python query_fase3.py --tag escamoteable
    python query_fase3.py --mecanismo gaveta --height-family H84
    python query_fase3.py --id-modulo 1130 --format full
    python query_fase3.py --text "limitaciones portafregadero"
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set


def _read_json(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def _normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    return re.sub(r"\s+", " ", text)


def _normalize_lookup_key(bucket_name: str, value: Any) -> str:
    if bucket_name == "by_height_family":
        return str(value or "").strip().upper()
    if bucket_name in {"by_lote", "by_source_idml"}:
        return str(value or "").strip()
    return _normalize_text(value)


def load_phase3_data(root_dir: str) -> Dict[str, Any]:
    root = Path(root_dir).expanduser()
    semantic_path = root / "modulos_semanticos.jsonl"
    lookup_path = root / "lookup.json"

    if not semantic_path.exists():
        raise FileNotFoundError(f"No existe archivo: {semantic_path}")
    if not lookup_path.exists():
        raise FileNotFoundError(f"No existe archivo: {lookup_path}")

    semantic_rows = _read_jsonl(semantic_path)
    semantic_by_doc_key = {row.get("doc_key"): row for row in semantic_rows if row.get("doc_key")}
    lookup_data = _read_json(lookup_path)

    return {
        "root": root,
        "semantic_rows": semantic_rows,
        "semantic_by_doc_key": semantic_by_doc_key,
        "lookup": lookup_data.get("lookup", {}) or {},
    }


def _lookup_doc_keys(lookup: Dict[str, Dict[str, List[str]]], bucket_name: str, value: Any) -> Set[str]:
    bucket = lookup.get(bucket_name, {}) or {}
    key = _normalize_lookup_key(bucket_name, value)
    return set(bucket.get(key, []) or [])


def _intersect_doc_keys(current: Optional[Set[str]], incoming: Set[str]) -> Set[str]:
    if current is None:
        return set(incoming)
    return current & incoming


def _apply_row_filters(rows: Iterable[Dict[str, Any]], args: argparse.Namespace) -> List[Dict[str, Any]]:
    filtered: List[Dict[str, Any]] = []
    text_query = _normalize_text(args.text)
    lote = str(args.lote or "").strip()
    source_idml = str(args.source_idml or "").strip()
    page_number = str(args.page or "").strip()

    for row in rows:
        if args.id_modulo is not None and int(row.get("id_modulo") or 0) != int(args.id_modulo):
            continue
        if lote and str(row.get("lote", "")).strip() != lote:
            continue
        if source_idml and str(row.get("source_idml", "")).strip() != source_idml:
            continue
        if page_number:
            pages = {str(page).strip() for page in row.get("page_numbers", []) or []}
            if page_number not in pages:
                continue
        if text_query and text_query not in str(row.get("search_blob", "")):
            continue
        filtered.append(row)

    return filtered


def query_semantic_modules(data: Dict[str, Any], args: argparse.Namespace) -> List[Dict[str, Any]]:
    lookup = data.get("lookup", {}) or {}
    semantic_by_doc_key = data.get("semantic_by_doc_key", {}) or {}

    candidate_doc_keys: Optional[Set[str]] = None

    if args.doc_key:
        candidate_doc_keys = _intersect_doc_keys(candidate_doc_keys, {str(args.doc_key).strip()})

    if args.id_modulo is not None:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_id_modulo", str(args.id_modulo)),
        )

    if args.tipo:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_tipo_principal", args.tipo),
        )

    if args.tag:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_semantic_tag", args.tag),
        )

    if args.mecanismo:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_mecanismo", args.mecanismo),
        )

    if args.height_family:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_height_family", args.height_family),
        )

    if args.lote:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_lote", args.lote),
        )

    if args.source_idml:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_source_idml", args.source_idml),
        )

    if args.page:
        candidate_doc_keys = _intersect_doc_keys(
            candidate_doc_keys,
            _lookup_doc_keys(lookup, "by_page_number", args.page),
        )

    if candidate_doc_keys is None:
        base_rows = list(data.get("semantic_rows", []) or [])
    else:
        base_rows = [
            semantic_by_doc_key[doc_key]
            for doc_key in sorted(candidate_doc_keys)
            if doc_key in semantic_by_doc_key
        ]

    filtered_rows = _apply_row_filters(base_rows, args)
    filtered_rows.sort(
        key=lambda row: (
            str(row.get("lote", "")),
            int(row.get("id_modulo") or 0),
            str(row.get("doc_key", "")),
        )
    )
    return filtered_rows[: args.limit]


def load_full_modules(root_dir: Path) -> Dict[str, Dict[str, Any]]:
    catalog_path = root_dir / "catalogo_global.json"
    if not catalog_path.exists():
        raise FileNotFoundError(f"No existe archivo: {catalog_path}")

    catalog = _read_json(catalog_path)
    modules = catalog.get("modules", []) or []
    return {
        str(module.get("doc_key")).strip(): module
        for module in modules
        if str(module.get("doc_key", "")).strip()
    }


def render_summary(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "Sin resultados."

    lines: List[str] = [f"Resultados: {len(rows)}"]
    for index, row in enumerate(rows, start=1):
        lines.append(f"[{index}] {row.get('doc_key')}")
        lines.append(
            "  "
            f"Modulo {row.get('id_modulo')} | Tipo={row.get('tipo_principal')} | "
            f"Seccion={row.get('titulo_seccion')} | H={row.get('height_family') or '-'}"
        )

        tags = ", ".join(row.get("semantic_tags", []) or []) or "-"
        subtypes = ", ".join(row.get("semantic_subtypes", []) or []) or "-"
        mechanisms = ", ".join(row.get("mecanismos", []) or []) or "-"
        components = ", ".join((row.get("componentes_principales", []) or [])[:4]) or "-"
        limitaciones = ", ".join((row.get("limitaciones", []) or [])[:3]) or "-"

        lines.append(f"  Tags: {tags}")
        lines.append(f"  Subtipos: {subtypes}")
        lines.append(f"  Mecanismos: {mechanisms}")
        lines.append(f"  Componentes: {components}")
        lines.append(f"  Limitaciones: {limitaciones}")
        lines.append(f"  Resumen: {row.get('resumen_constructivo')}")
        lines.append(
            "  "
            f"Lote={row.get('lote')} | Paginas={', '.join(row.get('page_numbers', []) or []) or '-'}"
        )
    return "\n".join(lines)


def build_output(rows: List[Dict[str, Any]], args: argparse.Namespace, data: Dict[str, Any]) -> Any:
    if args.format == "summary":
        return render_summary(rows)

    if args.format == "json":
        return rows

    full_by_doc_key = load_full_modules(data["root"])
    details = []
    for row in rows:
        doc_key = str(row.get("doc_key", "")).strip()
        detail = full_by_doc_key.get(doc_key)
        if detail is not None:
            details.append(detail)
    return details


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Consulta local del indice global Fase 3")
    parser.add_argument("--root", default="output/fase3", help="Carpeta raiz de Fase 3")
    parser.add_argument("--doc-key", default=None, help="Buscar un doc_key exacto")
    parser.add_argument("--id-modulo", type=int, default=None, help="Filtrar por id_modulo exacto")
    parser.add_argument("--tipo", default=None, help="Filtrar por tipo_principal (ej: bajo, alto, columna)")
    parser.add_argument("--tag", default=None, help="Filtrar por semantic_tag (ej: escamoteable, gavetero)")
    parser.add_argument("--mecanismo", default=None, help="Filtrar por mecanismo (ej: gaveta, persiana)")
    parser.add_argument("--height-family", default=None, help="Filtrar por familia H (ej: H84, H204)")
    parser.add_argument("--lote", default=None, help="Filtrar por nombre exacto de lote")
    parser.add_argument("--source-idml", default=None, help="Filtrar por source_idml exacto")
    parser.add_argument("--page", default=None, help="Filtrar por page_number (ej: 1.20)")
    parser.add_argument("--text", default=None, help="Busqueda simple dentro de search_blob")
    parser.add_argument("--limit", type=int, default=20, help="Maximo de resultados (default: 20)")
    parser.add_argument(
        "--format",
        choices=["summary", "json", "full"],
        default="summary",
        help="Formato de salida (default: summary)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not any(
        [
            args.doc_key,
            args.id_modulo is not None,
            args.tipo,
            args.tag,
            args.mecanismo,
            args.height_family,
            args.lote,
            args.source_idml,
            args.page,
            args.text,
        ]
    ):
        print("ERROR: Debes indicar al menos un filtro o texto de busqueda.")
        sys.exit(1)

    try:
        data = load_phase3_data(args.root)
        rows = query_semantic_modules(data, args)
        output = build_output(rows, args, data)
    except Exception as exc:
        print(f"ERROR: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    if args.format == "summary":
        print(output)
        return

    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
