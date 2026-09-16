"""
Wrapper JSON para consultas del catalogo tecnico.

V1 es local y sin SQL:
- consulta primero la KB normalizada en Programacion/Data/conocimiento_empresa/catalogo/datos
- baja a procesaCatalogo/output/fase3 solo cuando no hay resultado local
- devuelve JSON estable para consumo por LLMs externos
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

PROGRAMACION_ROOT = Path(
    os.environ.get("PROGRAMACION_ROOT", r"D:\resilio\dropbox\Programacion")
).expanduser()
DEFAULT_KB_ROOT = PROGRAMACION_ROOT / "Data" / "conocimiento_empresa" / "catalogo" / "datos"
DEFAULT_FASE3_ROOT = PROGRAMACION_ROOT / "procesaCatalogo" / "output" / "fase3"

DATASET_FILES = {
    "modulos": "modulos.jsonl",
    "referencias": "referencias.jsonl",
    "componentes": "componentes.jsonl",
    "variantes": "variantes.jsonl",
    "contextos": "contextos_catalogo.jsonl",
}

TOPIC_DATASETS = {
    "metodologia": ["contextos"],
    "series": ["contextos", "modulos"],
    "frentes": ["modulos", "contextos"],
    "variantes": ["variantes", "contextos"],
    "tipos_muebles": ["modulos"],
    "limitaciones": ["contextos", "modulos"],
}

CONTEXT_TOPIC_TYPES = {
    "metodologia": {"estructura_codigo", "funcionamiento", "informacion_general", "matriz_series_plataforma"},
    "series": {"series_colores", "matriz_series_plataforma", "ficha_plataforma"},
    "limitaciones": {"limitaciones", "variantes_incompatibles"},
}

TOPIC_TEXT_HINTS = {
    "series": "serie series plataforma",
    "frentes": "frente frentes puerta puertas",
    "variantes": "variante variantes incompatibles",
    "tipos_muebles": "",
    "limitaciones": "limitacion limitaciones no disponible",
    "metodologia": "estructura codigo funcionamiento informacion general catalogo",
}


def _read_json(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _normalize(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", text)


def _compact_code(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", _normalize(value))


def _looks_like_variant_code(value: Any) -> bool:
    text = _normalize(value)
    if not text or " " in text:
        return False
    compact = _compact_code(text)
    return 1 <= len(compact) <= 8


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _row_text(row: Dict[str, Any]) -> str:
    return _normalize(json.dumps(row, ensure_ascii=False, sort_keys=True))


def _load_dataset(kb_root: Path, dataset: str, warnings: List[str]) -> List[Dict[str, Any]]:
    file_name = DATASET_FILES[dataset]
    path = kb_root / file_name
    if not path.exists():
        warnings.append(f"missing_kb_dataset:{file_name}")
        return []
    return _read_jsonl(path)


def _result(source: str, dataset: str, row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "source": source,
        "dataset": dataset,
        "doc_key": row.get("doc_key"),
        "lote": row.get("lote"),
        "source_idml": row.get("source_idml"),
        "page_numbers": row.get("page_numbers"),
        "page_number": row.get("page_number"),
        "record": row,
    }


def _base_response(command: str, query: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ok": True,
        "command": command,
        "domain": "catalogo",
        "query": query,
        "source_order": ["kb_normalizada", "fase3"],
        "sources_used": [],
        "count": 0,
        "results": [],
        "warnings": [],
    }


def _finalize_response(response: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    response["results"] = results
    response["count"] = len(results)
    response["sources_used"] = sorted({str(item.get("source")) for item in results if item.get("source")})
    return response


def _match_text(row: Dict[str, Any], text: Optional[str]) -> bool:
    if not text:
        return True
    query = _normalize(text)
    if not query:
        return True
    return query in _row_text(row)


def _match_exact(row: Dict[str, Any], field: str, value: Optional[str]) -> bool:
    if value is None:
        return True
    return _normalize(row.get(field)) == _normalize(value)


def _match_code(row_value: Any, value: str) -> bool:
    return _compact_code(row_value) == _compact_code(value)


def _contains_normalized(values: Iterable[Any], value: Optional[str]) -> bool:
    if value is None:
        return True
    expected = _normalize(value)
    return any(_normalize(item) == expected for item in values)


def _row_matches_filters(row: Dict[str, Any], filters: Dict[str, Any]) -> bool:
    id_modulo = filters.get("id_modulo")
    if id_modulo is not None and str(row.get("id_modulo")) != str(id_modulo):
        return False

    if not _match_exact(row, "tipo_principal", filters.get("tipo_principal")):
        return False
    if not _match_exact(row, "height_family", filters.get("height_family")):
        return False
    if not _match_exact(row, "lote", filters.get("lote")):
        return False
    if not _match_exact(row, "source_idml", filters.get("source_idml")):
        return False
    if not _contains_normalized(_as_list(row.get("semantic_tags")), filters.get("semantic_tag")):
        return False
    if not _contains_normalized(_as_list(row.get("mecanismos")), filters.get("mecanismo")):
        return False

    context_tipo = filters.get("context_tipo")
    if context_tipo is not None and not _match_exact(row, "tipo", context_tipo):
        return False

    referencia = filters.get("referencia")
    if referencia is not None:
        row_reference = row.get("referencia") or row.get("referencia_normalizada")
        if not _match_code(row_reference, referencia):
            return False

    variante = filters.get("variante")
    if variante is not None:
        aliases = [row.get("codigo")]
        aliases.extend(_as_list(row.get("aliases")))
        if not any(_match_code(alias, variante) for alias in aliases):
            return False

    return True


def _filter_rows(rows: Iterable[Dict[str, Any]], text: Optional[str], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        row
        for row in rows
        if _match_text(row, text) and _row_matches_filters(row, filters)
    ]


def _dataset_names(dataset: str) -> List[str]:
    if dataset == "auto":
        return list(DATASET_FILES)
    return [dataset]


def _search_kb(
    kb_root: Path,
    dataset: str,
    text: Optional[str],
    filters: Dict[str, Any],
    limit: int,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for dataset_name in _dataset_names(dataset):
        rows = _load_dataset(kb_root, dataset_name, warnings)
        matches = _filter_rows(rows, text, filters)
        results.extend(_result("kb_normalizada", dataset_name, row) for row in matches)
        if len(results) >= limit:
            break
    return results[:limit]


def _load_fase3_context_rows(fase3_root: Path, warnings: List[str]) -> List[Dict[str, Any]]:
    path = fase3_root / "contexto_index.jsonl"
    if not path.exists():
        warnings.append("missing_fase3_contexto_index")
        return []
    return _read_jsonl(path)


def _fallback_fase3_search(
    fase3_root: Path,
    dataset: str,
    text: Optional[str],
    filters: Dict[str, Any],
    limit: int,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    if dataset in {"contextos", "auto"} and filters.get("id_modulo") is None:
        rows = _load_fase3_context_rows(fase3_root, warnings)
        matches = _filter_rows(rows, text, filters)
        if matches:
            return [_result("fase3", "contexto_index", row) for row in matches[:limit]]

    if dataset not in {"modulos", "auto"}:
        return []

    try:
        import query_fase3

        data = query_fase3.load_phase3_data(str(fase3_root))
        args = argparse.Namespace(
            doc_key=None,
            id_modulo=filters.get("id_modulo"),
            tipo=filters.get("tipo_principal"),
            tag=filters.get("semantic_tag"),
            mecanismo=filters.get("mecanismo"),
            height_family=filters.get("height_family"),
            lote=filters.get("lote"),
            source_idml=filters.get("source_idml"),
            page=None,
            text=text,
            limit=limit,
            format="json",
        )
        rows = query_fase3.query_semantic_modules(data, args)
        return [_result("fase3", "modulos_semanticos", row) for row in rows]
    except Exception as exc:  # pragma: no cover - defensive for external use
        warnings.append(f"fase3_fallback_error:{exc}")
        return []


def run_search(args: argparse.Namespace) -> Dict[str, Any]:
    query = {
        "dataset": args.dataset,
        "text": args.text,
        "limit": args.limit,
        "filters": _filters_from_args(args),
        "include_sql": bool(args.include_sql),
    }
    response = _base_response("search", query)
    if args.include_sql:
        response["warnings"].append("sql_not_available_in_v1")

    filters = _filters_from_args(args)
    results = _search_kb(
        Path(args.kb_root).expanduser(),
        args.dataset,
        args.text,
        filters,
        args.limit,
        response["warnings"],
    )
    if not results:
        results = _fallback_fase3_search(
            Path(args.fase3_root).expanduser(),
            args.dataset,
            args.text,
            filters,
            args.limit,
            response["warnings"],
        )
    return _finalize_response(response, results)


def _lookup_to_search(kind: str, value: str) -> tuple[str, Optional[str], Dict[str, Any]]:
    if kind == "id_modulo":
        return "modulos", None, {"id_modulo": value}
    if kind == "referencia":
        return "referencias", None, {"referencia": value}
    if kind == "tipo_principal":
        return "modulos", None, {"tipo_principal": value}
    if kind == "semantic_tag":
        return "modulos", None, {"semantic_tag": value}
    if kind == "mecanismo":
        return "modulos", None, {"mecanismo": value}
    if kind == "height_family":
        return "modulos", None, {"height_family": value}
    if kind == "context_tipo":
        return "contextos", None, {"context_tipo": value}
    if kind == "variante":
        return "variantes", None, {"variante": value}
    raise ValueError(f"lookup kind no soportado: {kind}")


def run_lookup(args: argparse.Namespace) -> Dict[str, Any]:
    dataset, text, filters = _lookup_to_search(args.kind, args.value)
    response = _base_response(
        "lookup",
        {
            "kind": args.kind,
            "value": args.value,
            "limit": args.limit,
            "include_sql": bool(args.include_sql),
        },
    )
    if args.include_sql:
        response["warnings"].append("sql_not_available_in_v1")

    results = _search_kb(
        Path(args.kb_root).expanduser(),
        dataset,
        text,
        filters,
        args.limit,
        response["warnings"],
    )
    if not results:
        results = _fallback_fase3_search(
            Path(args.fase3_root).expanduser(),
            dataset,
            text,
            filters,
            args.limit,
            response["warnings"],
        )
    return _finalize_response(response, results)


def _get_from_kb(kb_root: Path, doc_key: str, warnings: List[str]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for dataset in DATASET_FILES:
        rows = _load_dataset(kb_root, dataset, warnings)
        for row in rows:
            if str(row.get("doc_key", "")).strip() == doc_key:
                results.append(_result("kb_normalizada", dataset, row))
    return results


def _get_from_fase3(fase3_root: Path, doc_key: str, warnings: List[str]) -> List[Dict[str, Any]]:
    catalog_path = fase3_root / "catalogo_global.json"
    if catalog_path.exists():
        catalog = _read_json(catalog_path)
        for dataset_name, rows_key in (("modules", "modules"), ("catalog_info", "catalog_info")):
            for row in catalog.get(rows_key, []) or []:
                if str(row.get("doc_key", "")).strip() == doc_key:
                    return [_result("fase3", dataset_name, row)]

    semantic_path = fase3_root / "modulos_semanticos.jsonl"
    if semantic_path.exists():
        for row in _read_jsonl(semantic_path):
            if str(row.get("doc_key", "")).strip() == doc_key:
                return [_result("fase3", "modulos_semanticos", row)]

    warnings.append("doc_key_not_found_in_fase3")
    return []


def run_get(args: argparse.Namespace) -> Dict[str, Any]:
    response = _base_response(
        "get",
        {
            "doc_key": args.doc_key,
            "limit": args.limit,
            "include_sql": bool(args.include_sql),
        },
    )
    if args.include_sql:
        response["warnings"].append("sql_not_available_in_v1")

    results = _get_from_kb(Path(args.kb_root).expanduser(), args.doc_key, response["warnings"])
    if not results:
        results = _get_from_fase3(Path(args.fase3_root).expanduser(), args.doc_key, response["warnings"])
    return _finalize_response(response, results[: args.limit])


def _topic_rows(
    kb_root: Path,
    name: str,
    text: Optional[str],
    filters: Dict[str, Any],
    limit: int,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    topic_text = text if text is not None else TOPIC_TEXT_HINTS.get(name)

    for dataset in TOPIC_DATASETS[name]:
        rows = _load_dataset(kb_root, dataset, warnings)
        dataset_filters = dict(filters)
        if dataset == "contextos" and text is None and name in CONTEXT_TOPIC_TYPES:
            allowed = CONTEXT_TOPIC_TYPES[name]
            rows = [row for row in rows if _normalize(row.get("tipo")) in allowed]
            dataset_text = None
        elif dataset == "modulos" and name == "limitaciones" and text is None:
            rows = [row for row in rows if row.get("limitaciones")]
            dataset_text = None
        elif dataset == "variantes" and name == "variantes" and text is not None and _looks_like_variant_code(text):
            dataset_filters.setdefault("variante", text)
            dataset_text = None
        else:
            dataset_text = topic_text

        matches = _filter_rows(rows, dataset_text, dataset_filters)
        results.extend(_result("kb_normalizada", dataset, row) for row in matches)
        if len(results) >= limit:
            break
    return results[:limit]


def run_topic(args: argparse.Namespace) -> Dict[str, Any]:
    query = {
        "name": args.name,
        "text": args.text,
        "limit": args.limit,
        "filters": _filters_from_args(args),
        "include_sql": bool(args.include_sql),
    }
    response = _base_response("topic", query)
    if args.include_sql:
        response["warnings"].append("sql_not_available_in_v1")

    filters = _filters_from_args(args)
    results = _topic_rows(
        Path(args.kb_root).expanduser(),
        args.name,
        args.text,
        filters,
        args.limit,
        response["warnings"],
    )
    if not results:
        fallback_dataset = "contextos" if "contextos" in TOPIC_DATASETS[args.name] else "modulos"
        fallback_text = args.text if args.text is not None else TOPIC_TEXT_HINTS.get(args.name)
        results = _fallback_fase3_search(
            Path(args.fase3_root).expanduser(),
            fallback_dataset,
            fallback_text,
            filters,
            args.limit,
            response["warnings"],
        )
    return _finalize_response(response, results)


def _filters_from_args(args: argparse.Namespace) -> Dict[str, Any]:
    names = [
        "id_modulo",
        "tipo_principal",
        "semantic_tag",
        "mecanismo",
        "height_family",
        "context_tipo",
        "referencia",
        "variante",
        "lote",
        "source_idml",
    ]
    return {
        name: getattr(args, name, None)
        for name in names
        if getattr(args, name, None) is not None
    }


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--kb-root", default=str(DEFAULT_KB_ROOT), help="Carpeta datos de la KB normalizada")
    parser.add_argument("--fase3-root", default=str(DEFAULT_FASE3_ROOT), help="Carpeta output/fase3")
    parser.add_argument("--limit", type=int, default=20, help="Maximo de resultados")
    parser.add_argument("--include-sql", action="store_true", help="Reservado: SQL no esta disponible en v1")


def _add_filter_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--id-modulo", default=None)
    parser.add_argument("--tipo-principal", default=None)
    parser.add_argument("--semantic-tag", default=None)
    parser.add_argument("--mecanismo", default=None)
    parser.add_argument("--height-family", default=None)
    parser.add_argument("--context-tipo", default=None)
    parser.add_argument("--referencia", default=None)
    parser.add_argument("--variante", default=None)
    parser.add_argument("--lote", default=None)
    parser.add_argument("--source-idml", default=None)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Wrapper JSON para consultas del catalogo tecnico")
    subparsers = parser.add_subparsers(dest="command", required=True)

    search = subparsers.add_parser("search", help="Busqueda textual y filtrada")
    _add_common_args(search)
    _add_filter_args(search)
    search.add_argument("--dataset", choices=["auto", *DATASET_FILES.keys()], default="auto")
    search.add_argument("--text", default=None)
    search.set_defaults(func=run_search)

    lookup = subparsers.add_parser("lookup", help="Resolver claves frecuentes")
    _add_common_args(lookup)
    lookup.add_argument(
        "--kind",
        required=True,
        choices=[
            "id_modulo",
            "referencia",
            "tipo_principal",
            "semantic_tag",
            "mecanismo",
            "height_family",
            "context_tipo",
            "variante",
        ],
    )
    lookup.add_argument("--value", required=True)
    lookup.set_defaults(func=run_lookup)

    get = subparsers.add_parser("get", help="Recuperar detalle por doc_key")
    _add_common_args(get)
    get.add_argument("--doc-key", required=True)
    get.set_defaults(func=run_get)

    topic = subparsers.add_parser("topic", help="Consulta guiada por tema")
    _add_common_args(topic)
    _add_filter_args(topic)
    topic.add_argument("--name", required=True, choices=sorted(TOPIC_DATASETS))
    topic.add_argument("--text", default=None)
    topic.set_defaults(func=run_topic)

    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args(argv)
    try:
        response = args.func(args)
    except Exception as exc:
        response = {
            "ok": False,
            "command": getattr(args, "command", None),
            "domain": "catalogo",
            "query": {},
            "source_order": ["kb_normalizada", "fase3"],
            "sources_used": [],
            "count": 0,
            "results": [],
            "warnings": [],
            "error": str(exc),
        }
        print(json.dumps(response, ensure_ascii=False, indent=2))
        sys.exit(1)

    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
