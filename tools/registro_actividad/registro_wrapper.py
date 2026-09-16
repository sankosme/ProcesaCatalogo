"""
Wrapper JSON para el registro de actividad tecnica.

La fuente es SQLite sincronizada en Programacion/Data/registro-actividad/registro.sqlite3.
Expone consulta y altas locales estructuradas para el orquestador empresa_llm.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


DOMAIN = "registro"
SOURCE_NAME = "registro_actividad"
PROGRAMACION_ROOT = Path(
    os.environ.get("PROGRAMACION_ROOT", r"D:\resilio\dropbox\Programacion")
).expanduser()
DEFAULT_DB_PATH = PROGRAMACION_ROOT / "Data" / "registro-actividad" / "registro.sqlite3"

MAX_LIMIT = 100
MAX_SCAN_ROWS = 5000
PREVIEW_CHARS = 400

SEARCH_FIELDS = (
    "id",
    "timestamp",
    "project",
    "category",
    "summary",
    "detail",
    "validation",
    "result",
    "files_json",
    "sql_objects_json",
    "db_targets_json",
    "pending_json",
    "tags_json",
    "origin",
    "context_root",
)

FILTER_FIELDS = ("project", "category", "result", "since", "until", "tag", "pending")
VALID_CATEGORIES = {"code", "sql", "infra", "validation", "decision", "documentation", "process"}
VALID_RESULTS = {"ok", "warning", "blocked", "error", "info"}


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
        argv = sys.argv[1:]
        command = argv[0] if argv else None
        _emit(_error_response(command, {}, f"argument_error:{message}"), exit_code=2)


def _normalize(value: Any) -> str:
    text = str(value or "").strip().casefold()
    if not text:
        return ""
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", text)


def _preview(*parts: Any) -> str:
    text = " ".join(str(part or "") for part in parts if part)
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= PREVIEW_CHARS:
        return compact
    return compact[:PREVIEW_CHARS].rstrip() + "..."


def _safe_json_list(value: Any) -> List[str]:
    if not value:
        return []
    try:
        parsed = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if item is not None and str(item).strip()]


def _limit(value: int) -> int:
    return max(0, min(int(value), MAX_LIMIT))


def _compact_enabled(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "compact", False))


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _connect_readonly(db_path: Path, warnings: List[str]) -> Optional[sqlite3.Connection]:
    if not db_path.exists():
        warnings.append("missing_db")
        return None
    if not db_path.is_file():
        warnings.append("db_path_is_not_file")
        return None
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _connect_writable(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA journal_mode=DELETE;")
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        create table if not exists activities (
            id text primary key,
            timestamp text not null,
            project text not null,
            category text not null,
            summary text not null,
            detail text not null default '',
            validation text not null default '',
            result text not null,
            files_json text not null default '[]',
            sql_objects_json text not null default '[]',
            db_targets_json text not null default '[]',
            pending_json text not null default '[]',
            tags_json text not null default '[]',
            origin text not null default 'codex',
            context_root text not null default '',
            notion_status text not null default 'legacy-disabled',
            notion_page_id text,
            notion_last_error text,
            notion_attempts integer not null default 0,
            notion_synced_at text,
            created_at text not null,
            updated_at text not null
        )
        """
    )
    existing_columns = {
        str(row["name"])
        for row in conn.execute("pragma table_info(activities)").fetchall()
    }
    legacy_columns = {
        "notion_status": "text not null default 'legacy-disabled'",
        "notion_page_id": "text",
        "notion_last_error": "text",
        "notion_attempts": "integer not null default 0",
        "notion_synced_at": "text",
    }
    for column, definition in legacy_columns.items():
        if column not in existing_columns:
            conn.execute(f"alter table activities add column {column} {definition}")
    conn.execute("create index if not exists idx_activities_timestamp on activities(timestamp)")
    conn.execute("create index if not exists idx_activities_project on activities(project)")
    conn.execute("create index if not exists idx_activities_category on activities(category)")
    conn.commit()


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _clean_list(values: Optional[List[str]]) -> List[str]:
    cleaned: List[str] = []
    seen: set[str] = set()
    for item in values or []:
        text = _clean_text(item)
        key = text.casefold()
        if not text or key in seen:
            continue
        cleaned.append(text)
        seen.add(key)
    return cleaned


def _json_list(values: Optional[List[str]]) -> str:
    return json.dumps(_clean_list(values), ensure_ascii=False)


def _detect_context_root(cwd: Path) -> Path:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            check=True,
        )
        candidate = result.stdout.strip()
        if candidate:
            return Path(candidate)
    except Exception:
        pass
    return cwd


def _activity_item(row: sqlite3.Row, compact: bool = False) -> Dict[str, Any]:
    files = _safe_json_list(row["files_json"])
    sql_objects = _safe_json_list(row["sql_objects_json"])
    db_targets = _safe_json_list(row["db_targets_json"])
    pending = _safe_json_list(row["pending_json"])
    tags = _safe_json_list(row["tags_json"])
    item = {
        "id": row["id"],
        "source": SOURCE_NAME,
        "title": row["summary"],
        "timestamp": row["timestamp"],
        "project": row["project"],
        "category": row["category"],
        "result": row["result"],
        "summary": row["summary"],
        "detail": row["detail"],
        "validation": row["validation"],
        "files": files,
        "sql_objects": sql_objects,
        "db_targets": db_targets,
        "pending": pending,
        "tags": tags,
        "origin": row["origin"],
        "context_root": row["context_root"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "preview": _preview(row["summary"], row["detail"], row["validation"]),
        "record": {
            "files_json": row["files_json"],
            "sql_objects_json": row["sql_objects_json"],
            "db_targets_json": row["db_targets_json"],
            "pending_json": row["pending_json"],
            "tags_json": row["tags_json"],
        },
    }
    if compact:
        return {
            key: item[key]
            for key in (
                "id",
                "source",
                "title",
                "timestamp",
                "project",
                "category",
                "result",
                "summary",
                "preview",
                "pending",
                "tags",
            )
        }
    return item


def _overview(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    projects: Dict[str, int] = {}
    categories: Dict[str, int] = {}
    result_counts: Dict[str, int] = {}
    pending_count = 0
    latest_timestamp: Optional[str] = None
    for item in results:
        project = item.get("project")
        category = item.get("category")
        result = item.get("result")
        timestamp = item.get("timestamp")
        if project:
            projects[str(project)] = projects.get(str(project), 0) + 1
        if category:
            categories[str(category)] = categories.get(str(category), 0) + 1
        if result:
            result_counts[str(result)] = result_counts.get(str(result), 0) + 1
        if item.get("pending"):
            pending_count += 1
        if timestamp and (latest_timestamp is None or str(timestamp) > latest_timestamp):
            latest_timestamp = str(timestamp)
    return {
        "projects": projects,
        "categories": categories,
        "results": result_counts,
        "pending_count": pending_count,
        "latest_timestamp": latest_timestamp,
    }


def _finalize(response: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    response["results"] = results
    response["count"] = len(results)
    response["sources_used"] = sorted({str(item.get("source")) for item in results if item.get("source")})
    response["overview"] = _overview(results)
    return response


def _filter_query(args: argparse.Namespace) -> Dict[str, Optional[str]]:
    return {name: getattr(args, name, None) for name in FILTER_FIELDS if getattr(args, name, None)}


def _where_from_filters(filters: Dict[str, Optional[str]]) -> tuple[str, List[str]]:
    clauses: List[str] = []
    params: List[str] = []
    for field in ("project", "category", "result"):
        value = filters.get(field)
        if value:
            clauses.append(f"lower({field}) = lower(?)")
            params.append(value)
    since = filters.get("since")
    if since:
        clauses.append("timestamp >= ?")
        params.append(since)
    until = filters.get("until")
    if until:
        clauses.append("timestamp <= ?")
        params.append(until)
    if not clauses:
        return "", params
    return " where " + " and ".join(clauses), params


def _list_contains(values: List[str], expected: Optional[str]) -> bool:
    if not expected:
        return True
    normalized_expected = _normalize(expected)
    return any(normalized_expected in _normalize(value) for value in values)


def _row_matches_json_filters(row: sqlite3.Row, filters: Dict[str, Optional[str]]) -> bool:
    if not _list_contains(_safe_json_list(row["tags_json"]), filters.get("tag")):
        return False
    if not _list_contains(_safe_json_list(row["pending_json"]), filters.get("pending")):
        return False
    return True


def _rows_filtered(conn: sqlite3.Connection, filters: Dict[str, Optional[str]], scan_limit: int = MAX_SCAN_ROWS) -> List[sqlite3.Row]:
    where, params = _where_from_filters(filters)
    rows = list(
        conn.execute(
            f"select * from activities{where} order by timestamp desc, created_at desc limit ?",
            [*params, scan_limit],
        )
    )
    return [row for row in rows if _row_matches_json_filters(row, filters)]


def _rows_latest(conn: sqlite3.Connection, filters: Dict[str, Optional[str]], limit: int) -> List[sqlite3.Row]:
    return _rows_filtered(conn, filters, max(limit, MAX_SCAN_ROWS))[:limit]


def _all_recent_rows(conn: sqlite3.Connection, filters: Dict[str, Optional[str]]) -> Iterable[sqlite3.Row]:
    return _rows_filtered(conn, filters)


def _row_text(row: sqlite3.Row) -> str:
    return " ".join(str(row[field] or "") for field in SEARCH_FIELDS)


def _match_score(row: sqlite3.Row, query: str) -> int:
    normalized_query = _normalize(query)
    if not normalized_query:
        return 0
    score = 0
    if normalized_query in _normalize(row["summary"]):
        score += 120
    if normalized_query in _normalize(row["project"]):
        score += 80
    if normalized_query in _normalize(row["tags_json"]):
        score += 70
    if normalized_query in _normalize(row["files_json"]):
        score += 60
    if normalized_query in _normalize(row["sql_objects_json"]):
        score += 60
    if normalized_query in _normalize(row["detail"]):
        score += 40
    if normalized_query in _normalize(row["validation"]):
        score += 30
    if normalized_query in _normalize(row["category"]):
        score += 20
    if normalized_query in _normalize(_row_text(row)):
        score += 10
    return score


def run_info(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    response = _base_response("info", {"db_path": str(db_path)})
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return _finalize(response, [])
    with conn:
        total = conn.execute("select count(*) as n from activities").fetchone()["n"]
        categories = {
            row["category"]: row["n"]
            for row in conn.execute("select category, count(*) as n from activities group by category order by n desc")
        }
        results = {
            row["result"]: row["n"]
            for row in conn.execute("select result, count(*) as n from activities group by result order by n desc")
        }
        projects = [
            {"project": row["project"], "count": row["n"]}
            for row in conn.execute(
                "select project, count(*) as n from activities group by project order by n desc, project limit 20"
            )
        ]
        latest_timestamp = conn.execute("select max(timestamp) as value from activities").fetchone()["value"]
    item = {
        "id": "info",
        "source": SOURCE_NAME,
        "title": "Registro de actividad",
        "timestamp": latest_timestamp,
        "project": None,
        "category": None,
        "result": None,
        "summary": "Diagnostico del registro de actividad",
        "detail": "",
        "validation": "",
        "files": [],
        "sql_objects": [],
        "db_targets": [],
        "pending": [],
        "tags": [],
        "origin": None,
        "context_root": str(db_path),
        "created_at": None,
        "updated_at": None,
        "preview": "Diagnostico del registro de actividad",
        "record": {
            "db_path": str(db_path),
            "exists": db_path.exists(),
            "activities_count": total,
            "categories": categories,
            "results": results,
            "top_projects": projects,
            "latest_timestamp": latest_timestamp,
            "max_limit": MAX_LIMIT,
            "max_scan_rows": MAX_SCAN_ROWS,
        },
    }
    return _finalize(response, [item])


def run_latest(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    limit = _limit(args.limit)
    filters = _filter_query(args)
    response = _base_response(
        "latest",
        {"db_path": str(db_path), "limit": limit, "filters": filters, "compact": _compact_enabled(args)},
    )
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return _finalize(response, [])
    with conn:
        rows = _rows_latest(conn, filters, limit)
    return _finalize(response, [_activity_item(row, compact=_compact_enabled(args)) for row in rows])


def run_search(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    limit = _limit(args.limit)
    query_text = args.text or ""
    normalized_query = _normalize(query_text)
    filters = _filter_query(args)
    response = _base_response(
        "search",
        {"db_path": str(db_path), "text": query_text, "limit": limit, "filters": filters, "compact": _compact_enabled(args)},
    )
    if not normalized_query:
        response["warnings"].append("empty_text")
        return _finalize(response, [])

    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return _finalize(response, [])
    with conn:
        matched = [
            (_match_score(row, query_text), row["timestamp"], row)
            for row in _all_recent_rows(conn, filters)
            if normalized_query in _normalize(_row_text(row))
        ]
    matched.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return _finalize(response, [_activity_item(row, compact=_compact_enabled(args)) for _, _, row in matched[:limit]])


def run_get(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    response = _base_response("get", {"db_path": str(db_path), "id": args.id})
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return _finalize(response, [])
    with conn:
        row = conn.execute("select * from activities where id = ?", (args.id,)).fetchone()
    if row is None:
        response["warnings"].append("not_found")
        return _finalize(response, [])
    return _finalize(response, [_activity_item(row)])


def run_add(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    category = _normalize(args.category)
    result = _normalize(args.result)
    context_root = _detect_context_root(Path(args.project_path).expanduser() if args.project_path else Path.cwd())
    project = _clean_text(args.project) or context_root.name
    summary = _clean_text(args.summary)
    query = {
        "db_path": str(db_path),
        "project": project,
        "category": category,
        "summary": summary,
        "result": result,
        "context_root": str(context_root),
    }
    response = _base_response("add", query)

    if category not in VALID_CATEGORIES:
        return _error_response("add", query, "invalid_category")
    if result not in VALID_RESULTS:
        return _error_response("add", query, "invalid_result")
    if not summary:
        return _error_response("add", query, "missing_required_fields:summary")

    timestamp = _now()
    values = {
        "id": uuid.uuid4().hex,
        "timestamp": timestamp,
        "project": project,
        "category": category,
        "summary": summary,
        "detail": _clean_text(args.detail),
        "validation": _clean_text(args.validation),
        "result": result,
        "files_json": _json_list(args.file),
        "sql_objects_json": _json_list(args.sql_object),
        "db_targets_json": _json_list(args.db_target),
        "pending_json": _json_list(args.pending),
        "tags_json": _json_list(args.tag),
        "origin": "codex",
        "context_root": str(context_root.resolve()),
        "notion_status": "legacy-disabled",
        "notion_page_id": None,
        "notion_last_error": None,
        "notion_attempts": 0,
        "notion_synced_at": None,
        "created_at": timestamp,
        "updated_at": timestamp,
    }

    conn = _connect_writable(db_path)
    try:
        conn.execute(
            """
            insert into activities (
                id, timestamp, project, category, summary, detail, validation, result,
                files_json, sql_objects_json, db_targets_json, pending_json, tags_json,
                origin, context_root, notion_status, notion_page_id, notion_last_error,
                notion_attempts, notion_synced_at, created_at, updated_at
            ) values (
                :id, :timestamp, :project, :category, :summary, :detail, :validation, :result,
                :files_json, :sql_objects_json, :db_targets_json, :pending_json, :tags_json,
                :origin, :context_root, :notion_status, :notion_page_id, :notion_last_error,
                :notion_attempts, :notion_synced_at, :created_at, :updated_at
            )
            """,
            values,
        )
        conn.commit()
        row = conn.execute("select * from activities where id = ?", (values["id"],)).fetchone()
        response["sources_used"] = [SOURCE_NAME]
        return _finalize(response, [_activity_item(row)])
    finally:
        conn.close()


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH), help="Ruta a registro.sqlite3")


def _add_filter_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project", default=None, help="Filtra por proyecto exacto")
    parser.add_argument("--category", default=None, help="Filtra por categoria exacta")
    parser.add_argument("--result", default=None, help="Filtra por resultado exacto")
    parser.add_argument("--tag", default=None, help="Filtra por tag contenido en tags_json")
    parser.add_argument("--pending", default=None, help="Filtra por texto contenido en pendientes")
    parser.add_argument("--since", default=None, help="Filtra timestamp >= valor indicado")
    parser.add_argument("--until", default=None, help="Filtra timestamp <= valor indicado")
    parser.add_argument("--compact", action="store_true", help="Devuelve campos esenciales y omite detalle/record")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = JsonArgumentParser(description="Wrapper JSON para registro de actividad")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info", help="Diagnostico del registro de actividad")
    _add_common_args(info)
    info.set_defaults(func=run_info)

    latest = subparsers.add_parser("latest", help="Ultimos registros de actividad")
    _add_common_args(latest)
    _add_filter_args(latest)
    latest.add_argument("--limit", type=int, default=10)
    latest.set_defaults(func=run_latest)

    search = subparsers.add_parser("search", help="Busqueda textual sobre actividad")
    _add_common_args(search)
    _add_filter_args(search)
    search.add_argument("--text", required=True)
    search.add_argument("--limit", type=int, default=10)
    search.set_defaults(func=run_search)

    get = subparsers.add_parser("get", help="Recupera un registro por id")
    _add_common_args(get)
    get.add_argument("--id", required=True)
    get.set_defaults(func=run_get)

    add = subparsers.add_parser("add", help="Registra una entrada de actividad local")
    _add_common_args(add)
    add.add_argument("--project", default=None, help="Proyecto. Si se omite, se deriva de project-path o cwd")
    add.add_argument("--project-path", default=None, help="Raiz de contexto para derivar project/context_root")
    add.add_argument("--category", required=True, choices=sorted(VALID_CATEGORIES))
    add.add_argument("--summary", required=True)
    add.add_argument("--detail", default="")
    add.add_argument("--validation", default="")
    add.add_argument("--result", default="ok", choices=sorted(VALID_RESULTS))
    add.add_argument("--file", action="append", default=[])
    add.add_argument("--sql-object", action="append", default=[])
    add.add_argument("--db-target", action="append", default=[])
    add.add_argument("--pending", action="append", default=[])
    add.add_argument("--tag", action="append", default=[])
    add.set_defaults(func=run_add)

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


if __name__ == "__main__":
    main()
