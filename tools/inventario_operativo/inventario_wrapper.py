"""
Wrapper JSON para inventario operativo interno.

La fuente es SQLite sincronizada en Programacion/Data/inventario-operativo/inventario.sqlite3.
La v1 esta pensada para altas manuales validadas y consulta estructurada; no hace
descubrimiento automatico de servicios, hosts ni repositorios.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


DOMAIN = "inventario-operativo"
SOURCE_NAME = "inventario_operativo"
PROGRAMACION_ROOT = Path(
    os.environ.get("PROGRAMACION_ROOT", r"D:\resilio\dropbox\Programacion")
).expanduser()
DEFAULT_DB_PATH = PROGRAMACION_ROOT / "Data" / "inventario-operativo" / "inventario.sqlite3"

MAX_LIMIT = 100
MAX_SCAN_ROWS = 5000
PREVIEW_CHARS = 400

VALID_KINDS = {"servicio", "api", "script", "app", "job", "otro"}
VALID_STATUSES = {"activo", "parcial", "obsoleto", "desconocido"}
SECRET_PATTERNS = [
    r"password\s*=",
    r"passwd\s*=",
    r"pwd\s*=",
    r"token\s*=",
    r"secret\s*=",
    r"apikey\s*=",
    r"api_key\s*=",
    r"authorization:\s*bearer\s+",
]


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


def _error_response(command: Optional[str], query: Optional[Dict[str, Any]], warning: str, error: str = "") -> Dict[str, Any]:
    response = _base_response(command or "", query or {})
    response["ok"] = False
    response["warnings"] = [warning]
    if error:
        response["error"] = error
    return response


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # pragma: no cover - argparse integration
        argv = sys.argv[1:]
        command = argv[0] if argv else None
        _emit(_error_response(command, {}, f"argument_error:{message}"), exit_code=2)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _normalize(value: Any) -> str:
    text = str(value or "").strip().casefold()
    if not text:
        return ""
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", text)


def _slug(value: str) -> str:
    text = _normalize(value)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = text.strip("-")
    return text or "activo"


def _safe_json_list(value: Any) -> List[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    try:
        parsed = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item).strip()]


def _clean_list(values: Optional[List[str]]) -> List[str]:
    cleaned: List[str] = []
    seen: set[str] = set()
    for item in values or []:
        text = re.sub(r"\s+", " ", str(item or "")).strip()
        key = text.casefold()
        if not text or key in seen:
            continue
        cleaned.append(text)
        seen.add(key)
    return cleaned


def _json_list(values: Optional[List[str]]) -> str:
    return json.dumps(_clean_list(values), ensure_ascii=False)


def _limit(value: int) -> int:
    return max(0, min(int(value), MAX_LIMIT))


def _preview(*parts: Any) -> str:
    text = " ".join(str(part or "") for part in parts if part)
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= PREVIEW_CHARS:
        return compact
    return compact[:PREVIEW_CHARS].rstrip() + "..."


def _connect_readonly(db_path: Path, warnings: List[str]) -> Optional[sqlite3.Connection]:
    if not db_path.exists():
        warnings.append("missing_db")
        return None
    if not db_path.is_file():
        warnings.append("db_path_is_not_file")
        return None
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _connect_writable(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA journal_mode=DELETE;")
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        create table if not exists inventory_items (
            id text primary key,
            name text not null,
            kind text not null,
            host text not null,
            location text not null,
            entrypoint text not null,
            status text not null,
            evidence text not null,
            url text not null default '',
            port text not null default '',
            dependencies_json text not null default '[]',
            tags_json text not null default '[]',
            notes text not null default '',
            source_project text not null default '',
            context_root text not null default '',
            created_at text not null,
            updated_at text not null
        )
        """
    )
    existing_columns = {
        str(row["name"])
        for row in conn.execute("pragma table_info(inventory_items)").fetchall()
    }
    for column in ("source_project", "context_root"):
        if column not in existing_columns:
            conn.execute(f"alter table inventory_items add column {column} text not null default ''")
    conn.execute("create index if not exists idx_inventory_updated on inventory_items(updated_at)")
    conn.execute("create index if not exists idx_inventory_kind on inventory_items(kind)")
    conn.execute("create index if not exists idx_inventory_host on inventory_items(host)")
    conn.execute("create index if not exists idx_inventory_status on inventory_items(status)")
    conn.commit()


def _row_value(row: sqlite3.Row, key: str, default: str = "") -> str:
    return str(row[key]) if key in row.keys() and row[key] is not None else default


def _row_to_item(row: sqlite3.Row, compact: bool = False) -> Dict[str, Any]:
    dependencies = _safe_json_list(row["dependencies_json"])
    tags = _safe_json_list(row["tags_json"])
    item = {
        "id": row["id"],
        "source": SOURCE_NAME,
        "title": row["name"],
        "name": row["name"],
        "kind": row["kind"],
        "host": row["host"],
        "location": row["location"],
        "entrypoint": row["entrypoint"],
        "url": row["url"],
        "port": row["port"],
        "status": row["status"],
        "dependencies": dependencies,
        "tags": tags,
        "notes": row["notes"],
        "evidence": row["evidence"],
        "source_project": _row_value(row, "source_project"),
        "context_root": _row_value(row, "context_root"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "preview": _preview(row["name"], row["kind"], row["host"], row["location"], row["entrypoint"], row["notes"]),
        "record": {
            "dependencies_json": row["dependencies_json"],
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
                "kind",
                "host",
                "location",
                "entrypoint",
                "url",
                "port",
                "status",
                "updated_at",
                "preview",
                "tags",
            )
        }
    return item


def _all_rows(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return list(conn.execute("select * from inventory_items order by updated_at desc limit ?", (MAX_SCAN_ROWS,)))


def _match_filters(item: Dict[str, Any], args: argparse.Namespace) -> bool:
    for field in ("kind", "host", "status"):
        value = getattr(args, field, None)
        if value and _normalize(item.get(field)) != _normalize(value):
            return False
    tag = getattr(args, "tag", None)
    if tag:
        normalized_tag = _normalize(tag)
        if not any(normalized_tag in _normalize(existing) for existing in item.get("tags", [])):
            return False
    return True


def _search_score(item: Dict[str, Any], query: str) -> int:
    normalized_query = _normalize(query)
    if not normalized_query:
        return 0
    fields = [
        item.get("id"),
        item.get("name"),
        item.get("kind"),
        item.get("host"),
        item.get("location"),
        item.get("entrypoint"),
        item.get("url"),
        item.get("port"),
        item.get("status"),
        item.get("notes"),
        item.get("evidence"),
        item.get("source_project"),
        item.get("context_root"),
        " ".join(item.get("dependencies") or []),
        " ".join(item.get("tags") or []),
    ]
    haystack = _normalize(" ".join(str(field or "") for field in fields))
    if normalized_query in haystack:
        return 100 + haystack.count(normalized_query)
    terms = [term for term in normalized_query.split() if term]
    return sum(1 for term in terms if term in haystack)


def _overview(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    hosts: Dict[str, int] = {}
    kinds: Dict[str, int] = {}
    statuses: Dict[str, int] = {}
    latest_updated_at: Optional[str] = None
    for item in results:
        for target, key in ((hosts, "host"), (kinds, "kind"), (statuses, "status")):
            value = item.get(key)
            if value:
                target[str(value)] = target.get(str(value), 0) + 1
        updated_at = item.get("updated_at")
        if updated_at and (latest_updated_at is None or str(updated_at) > latest_updated_at):
            latest_updated_at = str(updated_at)
    return {
        "hosts": hosts,
        "kinds": kinds,
        "statuses": statuses,
        "latest_updated_at": latest_updated_at,
    }


def _validate_required(values: Dict[str, str]) -> Optional[str]:
    required = ("name", "host", "location", "entrypoint", "evidence")
    missing = [field for field in required if not values.get(field, "").strip()]
    return ",".join(missing) if missing else None


def _validate_no_secret(values: Dict[str, str], dependencies: List[str], tags: List[str]) -> bool:
    text = "\n".join(
        [
            values.get("location", ""),
            values.get("entrypoint", ""),
            values.get("url", ""),
            values.get("evidence", ""),
            values.get("notes", ""),
            *dependencies,
            *tags,
        ]
    ).casefold()
    return not any(re.search(pattern, text) for pattern in SECRET_PATTERNS)


def _find_related(conn: sqlite3.Connection, values: Dict[str, str], target_id: str) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[str] = []
    for field in ("name", "location", "entrypoint", "url"):
        value = values.get(field, "").strip()
        if value:
            clauses.append(f"lower({field}) = lower(?)")
            params.append(value)
    if not clauses:
        return []
    sql = "select * from inventory_items where id <> ? and (" + " or ".join(clauses) + ") order by updated_at desc"
    rows = conn.execute(sql, (target_id, *params)).fetchall()
    return [_row_to_item(row, compact=True) for row in rows]


def run_info(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path)
    response = _base_response("info", {"db_path": str(db_path)})
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return response
    try:
        rows = _all_rows(conn)
        items = [_row_to_item(row, compact=False) for row in rows]
        response["sources_used"] = [SOURCE_NAME]
        response["results"] = [
            {
                "id": "inventario-operativo-info",
                "source": SOURCE_NAME,
                "title": "Inventario operativo",
                "record": {
                    "db_path": str(db_path),
                    "items_count": len(rows),
                    "overview": _overview(items),
                    "valid_kinds": sorted(VALID_KINDS),
                    "valid_statuses": sorted(VALID_STATUSES),
                },
            }
        ]
    finally:
        conn.close()
    response["count"] = len(response["results"])
    return response


def run_add(args: argparse.Namespace) -> Dict[str, Any]:
    kind = _normalize(args.kind)
    status = _normalize(args.status)
    query = {
        "db_path": str(args.db_path),
        "name": args.name,
        "kind": kind,
        "host": args.host,
        "location": args.location,
        "status": status,
        "update_id": args.update_id,
        "force_new": bool(args.force_new),
    }
    response = _base_response("add", query)
    if kind not in VALID_KINDS:
        return _error_response("add", query, "invalid_kind", kind)
    if status not in VALID_STATUSES:
        return _error_response("add", query, "invalid_status", status)

    item_id = args.id or f"{_slug(args.host)}-{kind}-{_slug(args.name)}"
    target_id = args.update_id or item_id
    dependencies = _clean_list(args.dependency)
    tags = _clean_list(args.tag)
    values = {
        "id": target_id,
        "name": args.name.strip(),
        "kind": kind,
        "host": args.host.strip(),
        "location": args.location.strip(),
        "entrypoint": (args.entrypoint or "").strip(),
        "url": (args.url or "").strip(),
        "port": str(args.port or "").strip(),
        "status": status,
        "dependencies_json": _json_list(dependencies),
        "tags_json": _json_list(tags),
        "notes": (args.notes or "").strip(),
        "source_project": (args.source_project or "").strip(),
        "context_root": (args.context_root or "").strip(),
        "evidence": args.evidence.strip(),
    }
    missing = _validate_required(values)
    if missing:
        return _error_response("add", query, "missing_required_fields", missing)
    if not _validate_no_secret(values, dependencies, tags):
        return _error_response("add", query, "secret_like_value_detected")

    conn = _connect_writable(Path(args.db_path))
    try:
        existing = conn.execute("select * from inventory_items where id = ?", (target_id,)).fetchone()
        if existing is not None and not args.update_id:
            return _error_response("add", query, "already_exists", target_id)

        if args.update_id and existing is None:
            return _error_response("add", query, "update_target_not_found", args.update_id)

        if not args.update_id and not args.force_new:
            related = _find_related(conn, values, target_id)
            if related:
                response["ok"] = False
                response["warnings"] = ["related_records_found"]
                response["results"] = related
                response["count"] = len(related)
                response["sources_used"] = [SOURCE_NAME]
                return response

        timestamp = _now()
        values["created_at"] = existing["created_at"] if existing is not None else timestamp
        values["updated_at"] = timestamp
        conn.execute(
            """
            insert into inventory_items (
                id, name, kind, host, location, entrypoint, status, evidence, url, port,
                dependencies_json, tags_json, notes, source_project, context_root, created_at, updated_at
            )
            values (
                :id, :name, :kind, :host, :location, :entrypoint, :status, :evidence, :url, :port,
                :dependencies_json, :tags_json, :notes, :source_project, :context_root, :created_at, :updated_at
            )
            on conflict(id) do update set
                name = excluded.name,
                kind = excluded.kind,
                host = excluded.host,
                location = excluded.location,
                entrypoint = excluded.entrypoint,
                status = excluded.status,
                evidence = excluded.evidence,
                url = excluded.url,
                port = excluded.port,
                dependencies_json = excluded.dependencies_json,
                tags_json = excluded.tags_json,
                notes = excluded.notes,
                source_project = excluded.source_project,
                context_root = excluded.context_root,
                updated_at = excluded.updated_at
            """,
            values,
        )
        conn.commit()
        row = conn.execute("select * from inventory_items where id = ?", (target_id,)).fetchone()
        response["action"] = "updated" if existing is not None else "created"
        response["sources_used"] = [SOURCE_NAME]
        response["results"] = [_row_to_item(row)]
    finally:
        conn.close()
    response["count"] = len(response["results"])
    return response


def run_latest(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path)
    limit = _limit(args.limit)
    filters = {field: getattr(args, field) for field in ("kind", "host", "status", "tag") if getattr(args, field)}
    response = _base_response("latest", {"db_path": str(db_path), "limit": limit, "filters": filters})
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return response
    try:
        rows = _all_rows(conn)
        items = [_row_to_item(row, compact=args.compact) for row in rows]
        filtered = [item for item in items if _match_filters(item, args)]
        response["results"] = filtered[:limit]
        response["sources_used"] = [SOURCE_NAME] if response["results"] else []
        response["overview"] = _overview(response["results"])
    finally:
        conn.close()
    response["count"] = len(response["results"])
    return response


def run_search(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path)
    limit = _limit(args.limit)
    filters = {field: getattr(args, field) for field in ("kind", "host", "status", "tag") if getattr(args, field)}
    response = _base_response("search", {"db_path": str(db_path), "text": args.text, "limit": limit, "filters": filters})
    if not _normalize(args.text):
        response["warnings"].append("empty_text")
        return response
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return response
    try:
        rows = _all_rows(conn)
        scored: List[tuple[int, Dict[str, Any]]] = []
        for row in rows:
            item = _row_to_item(row, compact=args.compact)
            if not _match_filters(item, args):
                continue
            score = _search_score(item, args.text)
            if score > 0:
                item["score"] = score
                scored.append((score, item))
        scored.sort(key=lambda pair: (pair[0], pair[1].get("updated_at") or ""), reverse=True)
        response["results"] = [item for _, item in scored[:limit]]
        response["sources_used"] = [SOURCE_NAME] if response["results"] else []
        response["overview"] = _overview(response["results"])
    finally:
        conn.close()
    response["count"] = len(response["results"])
    return response


def run_get(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path)
    response = _base_response("get", {"db_path": str(db_path), "id": args.id})
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return response
    try:
        row = conn.execute("select * from inventory_items where id = ?", (args.id,)).fetchone()
        if row is None:
            response["warnings"].append("not_found")
            return response
        response["sources_used"] = [SOURCE_NAME]
        response["results"] = [_row_to_item(row)]
    finally:
        conn.close()
    response["count"] = len(response["results"])
    return response


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description="Wrapper JSON de inventario operativo")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info", help="Diagnostico del inventario operativo")
    info.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    info.set_defaults(func=run_info)

    add = subparsers.add_parser("add", help="Registra un activo operativo validado")
    add.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    add.add_argument("--id", default=None)
    add.add_argument("--update-id", default=None)
    add.add_argument("--force-new", action="store_true")
    add.add_argument("--name", required=True)
    add.add_argument("--kind", required=True, choices=sorted(VALID_KINDS))
    add.add_argument("--host", required=True)
    add.add_argument("--location", required=True)
    add.add_argument("--entrypoint", required=True)
    add.add_argument("--url", default="")
    add.add_argument("--port", default="")
    add.add_argument("--status", required=True, choices=sorted(VALID_STATUSES))
    add.add_argument("--dependency", action="append", default=[])
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--notes", default="")
    add.add_argument("--source-project", default="")
    add.add_argument("--context-root", default="")
    add.add_argument("--evidence", required=True)
    add.set_defaults(func=run_add)

    latest = subparsers.add_parser("latest", help="Ultimos activos actualizados")
    latest.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    latest.add_argument("--limit", type=int, default=10)
    latest.add_argument("--kind", default=None)
    latest.add_argument("--host", default=None)
    latest.add_argument("--status", default=None)
    latest.add_argument("--tag", default=None)
    latest.add_argument("--compact", action="store_true")
    latest.set_defaults(func=run_latest)

    search = subparsers.add_parser("search", help="Busqueda textual sobre el inventario")
    search.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    search.add_argument("--text", required=True)
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--kind", default=None)
    search.add_argument("--host", default=None)
    search.add_argument("--status", default=None)
    search.add_argument("--tag", default=None)
    search.add_argument("--compact", action="store_true")
    search.set_defaults(func=run_search)

    get = subparsers.add_parser("get", help="Recupera un activo por id")
    get.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    get.add_argument("--id", required=True)
    get.set_defaults(func=run_get)

    return parser


def main(argv: Optional[List[str]] = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        response = args.func(args)
    except Exception as exc:  # pragma: no cover - defensive CLI boundary
        response = _error_response(getattr(args, "command", None), {}, "wrapper_exception", str(exc))
    print(_json_dumps(response))
    raise SystemExit(0 if response.get("ok") else 1)


if __name__ == "__main__":
    main()
