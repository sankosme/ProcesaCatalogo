"""
Wrapper JSON para consultas sobre conocimiento general de empresa.

V1 es local y sin indice persistente:
- recorre Programacion/Data/conocimiento_empresa bajo demanda
- excluye catalogo por defecto porque tiene wrapper propio
- excluye indices y plantillas por defecto para devolver registros reales
- limita tamano de ficheros, previews y contenido devuelto
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


DOMAIN = "conocimiento"
SOURCE_NAME = "conocimiento_empresa"
PROGRAMACION_ROOT = Path(
    os.environ.get("PROGRAMACION_ROOT", r"D:\resilio\dropbox\Programacion")
).expanduser()
DEFAULT_ROOT = PROGRAMACION_ROOT / "Data" / "conocimiento_empresa"

SUPPORTED_EXTENSIONS = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".log"}
EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "env", "node_modules"}
KNOWN_CATEGORIES = {"convenciones", "sistemas", "procesos", "decisiones", "incidencias", "catalogo"}
WRITABLE_CATEGORIES = {"convenciones", "sistemas", "procesos", "decisiones", "incidencias"}
KNOWN_TYPES = {"convencion", "sistema", "proceso", "decision", "incidencia"}
KNOWN_STATUSES = {"validado", "parcial", "obsoleto"}
METADATA_KEYS = {
    "tipo": "kind",
    "estado": "status",
    "fecha": "knowledge_date",
    "fuente": "declared_source",
    "sistema": "system",
}
SENSITIVE_PART_NAMES = {
    ".env",
    "secret",
    "secrets",
    "credential",
    "credentials",
    "token",
    "tokens",
    "password",
    "passwd",
    "apikey",
    "api_key",
}

MAX_FILE_BYTES = 512 * 1024
MAX_FILES_SCAN = 2000
COMPACT_FIELDS = (
    "id",
    "source",
    "path",
    "title",
    "updated_at",
    "category",
    "kind",
    "status",
    "knowledge_date",
    "summary",
    "matched_section",
)
PREVIEW_CHARS = 400
GET_CONTENT_CHARS = 20000


def _json_dumps(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _emit(payload: Dict[str, Any], exit_code: int = 0) -> None:
    print(_json_dumps(payload))
    raise SystemExit(exit_code)


def _base_response(command: str, query: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ok": True,
        "command": command,
        "domain": DOMAIN,
        "query": query,
        "source_order": [SOURCE_NAME],
        "sources_used": [],
        "count": 0,
        "results": [],
        "warnings": [],
    }


def _error_response(command: Optional[str], query: Optional[Dict[str, Any]], error: str) -> Dict[str, Any]:
    return {
        "ok": False,
        "command": command,
        "domain": DOMAIN,
        "query": query or {},
        "source_order": [SOURCE_NAME],
        "sources_used": [],
        "count": 0,
        "results": [],
        "warnings": [],
        "error": error,
    }


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # pragma: no cover - argparse integration
        command = None
        argv = sys.argv[1:]
        if argv:
            command = argv[0]
        _emit(_error_response(command, {}, f"argument_error:{message}"), exit_code=2)


def _normalize(value: Any) -> str:
    text = str(value or "").strip().casefold()
    if not text:
        return ""
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", text)


def _slugify(value: str) -> str:
    text = _normalize(value)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = text.strip("-")
    return text or "entrada"


def _format_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp).isoformat(timespec="seconds")


def _safe_rel_path(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _is_within_root(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _is_sensitive_path(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return True
    for part in rel_parts:
        lowered = part.lower()
        stem = Path(lowered).stem
        if lowered in SENSITIVE_PART_NAMES or stem in SENSITIVE_PART_NAMES:
            return True
    return False


def _is_catalogo_path(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return False
    return bool(rel_parts) and rel_parts[0].lower() == "catalogo"


def _is_index_file(path: Path) -> bool:
    return path.name.lower() == "indice.txt"


def _is_template_path(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return False
    return bool(rel_parts) and rel_parts[0].lower() == "plantillas"


def _is_knowledge_excluded(
    path: Path,
    root: Path,
    include_catalogo: bool,
    include_index: bool,
    include_templates: bool,
) -> bool:
    if not include_catalogo and _is_catalogo_path(path, root):
        return True
    if not include_index and _is_index_file(path):
        return True
    if not include_templates and _is_template_path(path, root):
        return True
    return False


def _add_warning(warnings: List[str], warning: str) -> None:
    if warning not in warnings:
        warnings.append(warning)


def _read_text_limited(path: Path, max_bytes: int, warnings: Optional[List[str]] = None) -> str:
    size = path.stat().st_size
    read_bytes = min(size, max_bytes)
    with open(path, "rb") as f:
        data = f.read(read_bytes)
    if warnings is not None and size > max_bytes:
        _add_warning(warnings, f"file_truncated:{path.name}")
    return data.decode("utf-8", errors="replace")


def _preview(text: str, limit: int = PREVIEW_CHARS) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    return compact[:limit].rstrip() + "..."


def _title_from_text(path: Path, text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            if title:
                return title
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120]
    return path.stem


def _category_from_path(path: Path, root: Path) -> Optional[str]:
    try:
        rel_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return None
    if not rel_parts:
        return None
    category = rel_parts[0].lower()
    return category if category in KNOWN_CATEGORIES else None


def _normalize_section_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _normalize(value)).strip("_")


def _parse_metadata_line(line: str) -> Optional[tuple[str, str]]:
    match = re.match(r"^([A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]+):\s*(.+)$", line.strip())
    if not match:
        return None
    key = _normalize(match.group(1)).replace(" ", "_")
    if key not in METADATA_KEYS:
        return None
    return METADATA_KEYS[key], match.group(2).strip()


def _normalize_date(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    text = value.strip()
    match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if match:
        return match.group(0)
    match = re.search(r"\b(\d{2})-(\d{2})-(\d{4})\b", text)
    if match:
        day, month, year = match.groups()
        return f"{year}-{month}-{day}"
    return text


def _split_sections(text: str) -> Dict[str, str]:
    sections: Dict[str, List[str]] = {}
    current_key: Optional[str] = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            current_key = _normalize_section_name(stripped.lstrip("#").strip())
            sections.setdefault(current_key, [])
            continue
        if current_key is not None:
            sections[current_key].append(line)
    return {key: "\n".join(lines).strip() for key, lines in sections.items()}


def _metadata_from_text(text: str) -> Dict[str, str]:
    metadata: Dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        parsed = _parse_metadata_line(stripped)
        if parsed:
            key, value = parsed
            metadata[key] = value
    if "knowledge_date" in metadata:
        normalized = _normalize_date(metadata.get("knowledge_date"))
        if normalized:
            metadata["knowledge_date"] = normalized
    elif "status" in metadata:
        normalized = _normalize_date(metadata.get("status"))
        if normalized and normalized != metadata.get("status"):
            metadata["knowledge_date"] = normalized
    return metadata


def _first_paragraph(text: str) -> Optional[str]:
    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n", text or "") if chunk.strip()]
    for chunk in chunks:
        if chunk.startswith("- "):
            continue
        compact = _preview(chunk, 280)
        if compact:
            return compact
    return None


def _bullet_lines(text: str, limit: int = 8) -> List[str]:
    items: List[str] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            item = stripped[2:].strip()
        elif re.match(r"^\d+\.\s+", stripped):
            item = re.sub(r"^\d+\.\s+", "", stripped).strip()
        else:
            continue
        if item:
            items.append(item)
        if len(items) >= limit:
            break
    return items


def _section_for_match(text: str, query: Optional[str]) -> Optional[str]:
    normalized_query = _normalize(query)
    if not normalized_query:
        return None
    if normalized_query in _normalize(_title_from_text(Path("entry.txt"), text)):
        return "title"
    for key, content in _split_sections(text).items():
        if normalized_query in _normalize(content):
            return key
    return "body" if normalized_query in _normalize(text) else None


def _match_score(path: Path, root: Path, text: str, query: str) -> int:
    normalized_query = _normalize(query)
    if not normalized_query:
        return 0

    score = 0
    title = _title_from_text(path, text)
    rel_path = _safe_rel_path(path, root)
    sections = _split_sections(text)

    if normalized_query in _normalize(title):
        score += 120
    if normalized_query in _normalize(rel_path):
        score += 80
    if normalized_query in _normalize(sections.get("conocimiento_persistente", "")):
        score += 70
    if normalized_query in _normalize(sections.get("regla", "")):
        score += 65
    if normalized_query in _normalize(sections.get("contexto", "")):
        score += 40
    if normalized_query in _normalize(sections.get("evidencia", "")):
        score += 20
    if normalized_query in _normalize(text):
        score += 10
    return score


def _knowledge_summary(sections: Dict[str, str], key_points: List[str], preview: str) -> str:
    for key in ("contexto", "resumen", "regla", "decision", "sintoma", "causa_confirmada", "resolucion"):
        paragraph = _first_paragraph(sections.get(key, ""))
        if paragraph:
            return paragraph
    if key_points:
        return key_points[0]
    return preview


def _knowledge_details(path: Path, root: Path, text: str, preview: str, match_text: Optional[str]) -> Dict[str, Any]:
    metadata = _metadata_from_text(text)
    sections = _split_sections(text)
    key_points = _bullet_lines(sections.get("conocimiento_persistente", ""))
    if not key_points:
        rule = _first_paragraph(sections.get("regla", ""))
        if rule:
            key_points = [rule]
    evidence = _bullet_lines(sections.get("evidencia", ""))
    if not evidence:
        evidence_text = _first_paragraph(sections.get("evidencia", ""))
        if evidence_text:
            evidence = [evidence_text]
    implications = _bullet_lines(sections.get("implicaciones", ""))
    if not implications:
        implications = _bullet_lines(sections.get("implicacion_para_desarrollo", ""))
    if not implications:
        implication_text = _first_paragraph(sections.get("implicacion_para_desarrollo", ""))
        if implication_text:
            implications = [implication_text]
    pending = _bullet_lines(sections.get("pendiente", ""))
    category = _category_from_path(path, root)
    return {
        "category": category,
        "kind": metadata.get("kind"),
        "status": metadata.get("status"),
        "knowledge_date": metadata.get("knowledge_date"),
        "declared_source": metadata.get("declared_source"),
        "summary": _knowledge_summary(sections, key_points, preview),
        "key_points": key_points,
        "evidence": evidence,
        "implications": implications,
        "pending": pending,
        "matched_section": _section_for_match(text, match_text),
        "record": {
            "metadata": metadata,
            "sections_available": sorted(sections),
        },
    }


def _knowledge_sort_key(path: Path) -> tuple[str, float]:
    try:
        text = _read_text_limited(path, MAX_FILE_BYTES)
        metadata = _metadata_from_text(text)
        knowledge_date = metadata.get("knowledge_date") or ""
    except OSError:
        knowledge_date = ""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", knowledge_date):
        knowledge_date = "0000-00-00"
    return knowledge_date, path.stat().st_mtime


def _iter_indexable_files(
    root: Path,
    include_catalogo: bool,
    warnings: List[str],
    include_index: bool = False,
    include_templates: bool = False,
) -> Iterable[Path]:
    if not root.exists():
        _add_warning(warnings, "missing_root")
        return
    if not root.is_dir():
        _add_warning(warnings, "root_is_not_directory")
        return

    scanned = 0
    for current_root, dirs, files in os.walk(root):
        current_path = Path(current_root)
        dirs[:] = [
            dirname
            for dirname in dirs
            if dirname not in EXCLUDED_DIRS
            and not _is_sensitive_path(current_path / dirname, root)
            and (include_catalogo or not _is_catalogo_path(current_path / dirname, root))
            and (include_templates or not _is_template_path(current_path / dirname, root))
        ]

        for filename in files:
            path = current_path / filename
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            if _is_sensitive_path(path, root):
                continue
            if not include_catalogo and _is_catalogo_path(path, root):
                continue
            if _is_knowledge_excluded(path, root, include_catalogo, include_index, include_templates):
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    _add_warning(warnings, "skipped_large_files")
                    continue
            except OSError as exc:
                _add_warning(warnings, f"stat_error:{filename}:{exc}")
                continue

            scanned += 1
            if scanned > MAX_FILES_SCAN:
                _add_warning(warnings, "scan_limit_reached")
                return
            yield path


def _file_item(
    path: Path,
    root: Path,
    warnings: List[str],
    include_content: bool = False,
    match_text: Optional[str] = None,
    compact: bool = False,
) -> Dict[str, Any]:
    stat = path.stat()
    text_limit = GET_CONTENT_CHARS if include_content else PREVIEW_CHARS * 4
    text = _read_text_limited(
        path,
        MAX_FILE_BYTES if include_content else min(MAX_FILE_BYTES, text_limit),
        warnings if include_content else None,
    )
    if not include_content and path.stat().st_size > text_limit:
        # Parse metadata from the full file only when needed; common entries are small.
        text = _read_text_limited(path, MAX_FILE_BYTES)
    preview = _preview(text)
    details = _knowledge_details(path, root, text, preview, match_text)
    item: Dict[str, Any] = {
        "id": _safe_rel_path(path, root),
        "source": SOURCE_NAME,
        "path": _safe_rel_path(path, root),
        "title": _title_from_text(path, text),
        "created_at": _format_timestamp(stat.st_ctime),
        "updated_at": _format_timestamp(stat.st_mtime),
        "extension": path.suffix.lower(),
        "size_bytes": stat.st_size,
        "preview": preview,
        "category": details["category"],
        "kind": details["kind"],
        "status": details["status"],
        "knowledge_date": details["knowledge_date"],
        "declared_source": details["declared_source"],
        "summary": details["summary"],
        "key_points": details["key_points"],
        "evidence": details["evidence"],
        "implications": details["implications"],
        "pending": details["pending"],
        "matched_section": details["matched_section"],
        "record": details["record"],
    }
    if include_content:
        item["content"] = text[:GET_CONTENT_CHARS]
        if len(text) > GET_CONTENT_CHARS:
            _add_warning(warnings, "content_truncated")
    if compact:
        return {field: item.get(field) for field in COMPACT_FIELDS}
    return item


def _finalize(response: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    response["results"] = results
    response["count"] = len(results)
    response["sources_used"] = sorted({str(item.get("source")) for item in results if item.get("source")})
    return response


def run_info(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root).expanduser()
    response = _base_response(
        "info",
        {
            "root": str(root),
            "include_catalogo": bool(args.include_catalogo),
            "include_index": bool(args.include_index),
            "include_templates": bool(args.include_templates),
        },
    )
    warnings = response["warnings"]
    files = list(
        _iter_indexable_files(
            root,
            args.include_catalogo,
            warnings,
            include_index=args.include_index,
            include_templates=args.include_templates,
        )
    )
    result = {
        "id": "info",
        "source": SOURCE_NAME,
        "path": str(root),
        "title": "Conocimiento empresa",
        "created_at": None,
        "updated_at": None,
        "extension": None,
        "size_bytes": None,
        "preview": "Diagnostico del wrapper de conocimiento",
        "record": {
            "base_root": str(root),
            "exists": root.exists(),
            "is_dir": root.is_dir() if root.exists() else False,
            "indexable_files_approx": len(files),
            "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
            "excluded_dirs": sorted(EXCLUDED_DIRS),
            "sensitive_path_markers": sorted(SENSITIVE_PART_NAMES),
            "catalogo_excluded_by_default": not args.include_catalogo,
            "index_excluded_by_default": not args.include_index,
            "templates_excluded_by_default": not args.include_templates,
            "max_file_bytes": MAX_FILE_BYTES,
            "max_files_scan": MAX_FILES_SCAN,
        },
    }
    return _finalize(response, [result])


def run_latest(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root).expanduser()
    limit = max(0, args.limit)
    response = _base_response(
        "latest",
        {
            "root": str(root),
            "limit": limit,
            "sort": "knowledge_date_desc",
            "include_catalogo": bool(args.include_catalogo),
            "include_index": bool(args.include_index),
            "include_templates": bool(args.include_templates),
            "compact": bool(args.compact),
        },
    )
    files = sorted(
        _iter_indexable_files(
            root,
            args.include_catalogo,
            response["warnings"],
            include_index=args.include_index,
            include_templates=args.include_templates,
        ),
        key=_knowledge_sort_key,
        reverse=True,
    )
    results = [
        _file_item(path, root, response["warnings"], compact=args.compact)
        for path in files[:limit]
    ]
    return _finalize(response, results)


def run_search(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root).expanduser()
    limit = max(0, args.limit)
    query_text = args.text or ""
    normalized_query = _normalize(query_text)
    response = _base_response(
        "search",
        {
            "root": str(root),
            "text": query_text,
            "limit": limit,
            "include_catalogo": bool(args.include_catalogo),
            "include_index": bool(args.include_index),
            "include_templates": bool(args.include_templates),
            "compact": bool(args.compact),
        },
    )
    if not normalized_query:
        _add_warning(response["warnings"], "empty_text")
        return _finalize(response, [])

    matched: List[tuple[int, tuple[str, float], Path]] = []
    for path in _iter_indexable_files(
        root,
        args.include_catalogo,
        response["warnings"],
        include_index=args.include_index,
        include_templates=args.include_templates,
    ):
        try:
            text = _read_text_limited(path, MAX_FILE_BYTES)
        except OSError as exc:
            _add_warning(response["warnings"], f"read_error:{path.name}:{exc}")
            continue
        if normalized_query not in _normalize(text):
            continue
        matched.append((_match_score(path, root, text, query_text), _knowledge_sort_key(path), path))
    matched.sort(key=lambda item: (item[0], item[1]), reverse=True)
    results = [
        _file_item(
            path,
            root,
            response["warnings"],
            match_text=query_text,
            compact=args.compact,
        )
        for _, _, path in matched[:limit]
    ]
    return _finalize(response, results)


def _resolve_get_path(root: Path, id_value: Optional[str], path_value: Optional[str]) -> Optional[Path]:
    if id_value:
        candidate = root / id_value
    elif path_value:
        path = Path(path_value)
        candidate = path if path.is_absolute() else root / path
    else:
        return None

    resolved_root = root.resolve()
    resolved_candidate = candidate.resolve()
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError:
        return None
    return resolved_candidate


def run_get(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root).expanduser()
    query = {
        "root": str(root),
        "id": args.id,
        "path": args.path,
        "include_catalogo": bool(args.include_catalogo),
        "include_index": bool(args.include_index),
        "include_templates": bool(args.include_templates),
    }
    response = _base_response("get", query)
    path = _resolve_get_path(root, args.id, args.path)
    if path is None:
        _add_warning(response["warnings"], "invalid_path")
        return _finalize(response, [])
    if not path.exists():
        _add_warning(response["warnings"], "not_found")
        return _finalize(response, [])
    if not path.is_file():
        _add_warning(response["warnings"], "not_a_file")
        return _finalize(response, [])
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        _add_warning(response["warnings"], "unsupported_extension")
        return _finalize(response, [])
    if _is_sensitive_path(path, root):
        _add_warning(response["warnings"], "sensitive_path_skipped")
        return _finalize(response, [])
    if _is_catalogo_path(path, root) and not args.include_catalogo:
        _add_warning(response["warnings"], "catalogo_excluded")
        return _finalize(response, [])
    if _is_index_file(path) and not args.include_index:
        _add_warning(response["warnings"], "index_excluded")
        return _finalize(response, [])
    if _is_template_path(path, root) and not args.include_templates:
        _add_warning(response["warnings"], "template_excluded")
        return _finalize(response, [])
    if path.stat().st_size > MAX_FILE_BYTES:
        _add_warning(response["warnings"], "file_too_large")
        return _finalize(response, [])
    return _finalize(response, [_file_item(path, root, response["warnings"], include_content=True)])


def _fail(response: Dict[str, Any], warning: str, error: Optional[str] = None) -> Dict[str, Any]:
    response["ok"] = False
    _add_warning(response["warnings"], warning)
    if error:
        response["error"] = error
    return _finalize(response, [])


def _argument_text(value: Any) -> str:
    if isinstance(value, list):
        return "\n".join(str(item) for item in value if item is not None).strip()
    return str(value or "").strip()


def _format_section_text(value: Any, bulletize: bool = False) -> str:
    text = _argument_text(value).replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not bulletize:
        return "\n".join(lines)

    result: List[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("- ") or re.match(r"^\d+\.\s+", stripped):
            result.append(stripped)
        else:
            result.append(f"- {stripped}")
    return "\n".join(result)


def _normalize_entry_date(value: Optional[str]) -> str:
    if not value:
        return datetime.now().strftime("%d-%m-%Y")
    text = value.strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        year, month, day = match.groups()
        return f"{day}-{month}-{year}"
    match = re.fullmatch(r"(\d{2})-(\d{2})-(\d{4})", text)
    if match:
        return text
    raise ValueError("invalid_date_format")


def _build_entry_content(args: argparse.Namespace, entry_date: str) -> str:
    sections = [
        f"# {_argument_text(args.title)}",
        "",
        f"Tipo: {_argument_text(args.type)}",
        f"Estado: {_argument_text(args.status)}",
        f"Fecha: {entry_date}",
        f"Fuente: {_argument_text(args.source)}",
        "",
        "## Contexto",
        "",
        _format_section_text(args.context),
        "",
        "## Conocimiento persistente",
        "",
        _format_section_text(args.knowledge, bulletize=True),
        "",
        "## Evidencia",
        "",
        _format_section_text(args.evidence, bulletize=True),
        "",
        "## Implicaciones",
        "",
        _format_section_text(args.implications, bulletize=True),
        "",
        "## Pendiente",
        "",
        _format_section_text(args.pending, bulletize=True),
        "",
    ]
    return "\n".join(sections)


def _append_index_link(index_path: Path, label: str, target: str) -> bool:
    link_line = f"- [{label}]({target})"
    if index_path.exists():
        content = index_path.read_text(encoding="utf-8")
        if link_line in content:
            return False
        separator = "" if content.endswith("\n") else "\n"
        index_path.write_text(f"{content}{separator}{link_line}\n", encoding="utf-8")
        return True

    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(f"# Indice\n\n{link_line}\n", encoding="utf-8")
    return True


def register_knowledge_entry(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root).expanduser()
    category = _argument_text(args.category).lower()
    title = _argument_text(args.title)
    entry_type = _argument_text(args.type).lower()
    status = _argument_text(args.status).lower()
    source = _argument_text(args.source)
    slug = _slugify(_argument_text(args.slug) or title)
    query = {
        "root": str(root),
        "category": category,
        "title": title,
        "type": entry_type,
        "status": status,
        "source": source,
        "date": args.date,
        "slug": slug,
        "featured": bool(args.featured),
    }
    response = _base_response("add", query)

    required_fields = {
        "title": title,
        "source": source,
        "context": _argument_text(args.context),
        "knowledge": _argument_text(args.knowledge),
        "evidence": _argument_text(args.evidence),
    }
    missing = [field for field, value in required_fields.items() if not value]
    if missing:
        return _fail(response, "missing_required_fields", ",".join(missing))
    if category not in WRITABLE_CATEGORIES:
        return _fail(response, "invalid_category", category)
    if entry_type not in KNOWN_TYPES:
        return _fail(response, "invalid_type", entry_type)
    if status not in KNOWN_STATUSES:
        return _fail(response, "invalid_status", status)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        return _fail(response, "invalid_slug", slug)

    try:
        entry_date = _normalize_entry_date(args.date)
    except ValueError as exc:
        return _fail(response, str(exc), _argument_text(args.date))

    target_dir = root / category
    target_path = target_dir / f"{slug}.txt"
    if not _is_within_root(target_path, root):
        return _fail(response, "invalid_path", str(target_path))
    if _is_sensitive_path(target_path, root):
        return _fail(response, "sensitive_path_skipped", _safe_rel_path(target_path, root))
    if target_path.exists():
        return _fail(response, "already_exists", _safe_rel_path(target_path, root))

    target_dir.mkdir(parents=True, exist_ok=True)
    content = _build_entry_content(args, entry_date)
    target_path.write_text(content, encoding="utf-8")

    category_index_updated = _append_index_link(target_dir / "INDICE.txt", title, f"{slug}.txt")
    root_index_updated = False
    if args.featured:
        root_index_updated = _append_index_link(root / "INDICE.txt", title, f"{category}/{slug}.txt")

    item = _file_item(target_path, root, response["warnings"], include_content=True)
    item["record"]["index_updates"] = {
        "category_index": category_index_updated,
        "root_index": root_index_updated,
    }
    return _finalize(response, [item])


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="Carpeta base de conocimiento_empresa")
    parser.add_argument("--include-catalogo", action="store_true", help="Incluye conocimiento_empresa/catalogo")
    parser.add_argument("--include-index", action="store_true", help="Incluye ficheros INDICE.txt")
    parser.add_argument("--include-templates", action="store_true", help="Incluye plantillas")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = JsonArgumentParser(description="Wrapper JSON para conocimiento general de empresa")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info", help="Diagnostico del wrapper")
    _add_common_args(info)
    info.set_defaults(func=run_info)

    latest = subparsers.add_parser("latest", help="Ultimos registros de conocimiento por fecha interna")
    _add_common_args(latest)
    latest.add_argument("--limit", type=int, default=5)
    latest.add_argument("--compact", action="store_true", help="Devuelve solo campos de identificacion y resumen")
    latest.set_defaults(func=run_latest)

    search = subparsers.add_parser("search", help="Busqueda textual simple sobre registros de conocimiento")
    _add_common_args(search)
    search.add_argument("--text", required=True)
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--compact", action="store_true", help="Devuelve solo campos de identificacion y resumen")
    search.set_defaults(func=run_search)

    get = subparsers.add_parser("get", help="Recupera un apunte por id o path")
    _add_common_args(get)
    group = get.add_mutually_exclusive_group(required=True)
    group.add_argument("--id", default=None)
    group.add_argument("--path", default=None)
    get.set_defaults(func=run_get)

    add = subparsers.add_parser("add", help="Registra una nueva entrada de conocimiento")
    add.add_argument("--root", default=str(DEFAULT_ROOT), help="Carpeta base de conocimiento_empresa")
    add.add_argument("--category", required=True, help="Categoria destino")
    add.add_argument("--title", required=True, help="Titulo de la entrada")
    add.add_argument("--type", required=True, help="Tipo: convencion, sistema, proceso, decision o incidencia")
    add.add_argument("--status", required=True, help="Estado: validado, parcial u obsoleto")
    add.add_argument("--source", required=True, help="Fuente que sustenta la entrada")
    add.add_argument("--context", required=True, action="append", help="Contexto de aplicacion")
    add.add_argument("--knowledge", required=True, action="append", help="Hecho reutilizable")
    add.add_argument("--evidence", required=True, action="append", help="Evidencia que sustenta la entrada")
    add.add_argument("--implications", action="append", default=[], help="Implicacion para futuras decisiones")
    add.add_argument("--pending", action="append", default=[], help="Duda o hueco pendiente")
    add.add_argument("--date", default=None, help="Fecha DD-MM-YYYY o YYYY-MM-DD. Por defecto, hoy")
    add.add_argument("--slug", default=None, help="Nombre de fichero sin extension. Por defecto, derivado del titulo")
    add.add_argument("--featured", action="store_true", help="Tambien enlaza la entrada desde el INDICE raiz")
    add.set_defaults(func=register_knowledge_entry)

    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args(argv)
    try:
        response = args.func(args)
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - defensive CLI boundary
        response = _error_response(getattr(args, "command", None), {}, str(exc))
        print(_json_dumps(response))
        raise SystemExit(1)

    print(_json_dumps(response))
    raise SystemExit(0 if response.get("ok") else 1)


if __name__ == "__main__":
    main()
