"""Wrapper JSON para informacion personal persistente y sincronizada.

La fuente canonica vive en Programacion/Data/personal/personal.sqlite3. En
produccion solo programacion-mcp debe escribirla; las copias sincronizadas se
abren en modo de solo lectura.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


DOMAIN = "personal"
SOURCE_NAME = "personal"
PROGRAMACION_ROOT = Path(
    os.environ.get("PROGRAMACION_ROOT", Path(__file__).resolve().parents[3])
).expanduser()
DEFAULT_DB_PATH = PROGRAMACION_ROOT / "Data" / "personal" / "personal.sqlite3"

MAX_LIMIT = 100
MAX_SCAN_ROWS = 5000
PREVIEW_CHARS = 400

SENSITIVE_KEYS = {
    "api-key",
    "apikey",
    "api_key",
    "authorization",
    "card-number",
    "card_number",
    "contrasena",
    "credential",
    "credentials",
    "cvv",
    "cvc",
    "numero-tarjeta",
    "numero_tarjeta",
    "pan",
    "passwd",
    "password",
    "pwd",
    "secret",
    "token",
}
SECRET_ASSIGNMENT_PATTERNS = (
    r"\b(?:password|passwd|pwd|token|secret|api[_ -]?key|authorization|contrasena)\b\s*[:=]\s*\S+",
    r"\bauthorization\s*:\s*bearer\s+\S+",
)
CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def _json_dumps(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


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


def _error_response(
    command: Optional[str],
    query: Optional[Dict[str, Any]],
    warning: str,
    error: str = "",
) -> Dict[str, Any]:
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
        print(_json_dumps(_error_response(command, {}, f"argument_error:{message}")))
        raise SystemExit(2)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _normalize(value: Any) -> str:
    text = _clean_text(value).casefold()
    if not text:
        return ""
    text = unicodedata.normalize("NFD", text)
    return "".join(char for char in text if unicodedata.category(char) != "Mn")


def _normalize_identifier(value: Any) -> str:
    text = _normalize(value)
    text = re.sub(r"[^a-z0-9_-]+", "-", text)
    return text.strip("-")


def _clean_list(values: Optional[List[str]]) -> List[str]:
    cleaned: List[str] = []
    seen: set[str] = set()
    for item in values or []:
        text = _clean_text(item)
        key = _normalize(text)
        if not text or key in seen:
            continue
        cleaned.append(text)
        seen.add(key)
    return cleaned


def _safe_json_list(value: Any) -> List[str]:
    if not value:
        return []
    try:
        parsed = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
        return []
    if not isinstance(parsed, list):
        return []
    return _clean_list([str(item) for item in parsed if item is not None])


def _safe_json_object(value: Any) -> Dict[str, Any]:
    if not value:
        return {}
    try:
        parsed = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _parse_data_json(value: str) -> Dict[str, Any]:
    try:
        parsed = json.loads(value or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("invalid_data_json") from exc
    if not isinstance(parsed, dict):
        raise ValueError("data_json_must_be_object")
    return parsed


def _validate_iso(value: str, field: str) -> str:
    text = _clean_text(value)
    if not text:
        return ""
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid_{field}") from exc
    return text


def _limit(value: int) -> int:
    return max(0, min(int(value), MAX_LIMIT))


def _preview(*parts: Any) -> str:
    text = _clean_text(" ".join(str(part or "") for part in parts if part))
    if len(text) <= PREVIEW_CHARS:
        return text
    return text[:PREVIEW_CHARS].rstrip() + "..."


def _connect_readonly(db_path: Path, warnings: List[str]) -> Optional[sqlite3.Connection]:
    if not db_path.exists():
        warnings.append("missing_db")
        return None
    if not db_path.is_file():
        warnings.append("db_path_is_not_file")
        return None
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000;")
    return conn


def _connect_writable(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA journal_mode=DELETE;")
    conn.execute("PRAGMA synchronous=FULL;")
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        create table if not exists personal_entries (
            id text primary key,
            timestamp text not null,
            category text not null,
            title text not null,
            summary text not null default '',
            detail text not null default '',
            data_json text not null default '{}',
            tags_json text not null default '[]',
            source text not null default 'user',
            status text not null default 'active',
            created_at text not null,
            updated_at text not null
        )
        """
    )
    conn.execute("create index if not exists idx_personal_timestamp on personal_entries(timestamp)")
    conn.execute("create index if not exists idx_personal_category on personal_entries(category)")
    conn.execute("create index if not exists idx_personal_updated_at on personal_entries(updated_at)")
    conn.commit()


def _luhn_valid(candidate: str) -> bool:
    digits = [int(char) for char in candidate if char.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _sensitive_key(value: Any) -> bool:
    key = _normalize_identifier(value).replace("_", "-")
    return key in {item.replace("_", "-") for item in SENSITIVE_KEYS}


def _iter_json(value: Any) -> Iterable[tuple[Optional[str], Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key), item
            yield from _iter_json(item)
    elif isinstance(value, list):
        for item in value:
            yield None, item
            yield from _iter_json(item)


def _contains_secret_like(text_values: Iterable[str], data: Dict[str, Any]) -> bool:
    values = [str(value or "") for value in text_values]
    for key, value in _iter_json(data):
        if key is not None and _sensitive_key(key):
            return True
        if isinstance(value, (str, int, float)):
            values.append(str(value))
    joined = "\n".join(values)
    normalized = _normalize(joined)
    if any(re.search(pattern, normalized) for pattern in SECRET_ASSIGNMENT_PATTERNS):
        return True
    return any(_luhn_valid(match.group(0)) for match in CARD_CANDIDATE.finditer(joined))


def _row_to_item(row: sqlite3.Row, compact: bool = False) -> Dict[str, Any]:
    data = _safe_json_object(row["data_json"])
    tags = _safe_json_list(row["tags_json"])
    item = {
        "id": row["id"],
        "source": SOURCE_NAME,
        "title": row["title"],
        "timestamp": row["timestamp"],
        "category": row["category"],
        "summary": row["summary"],
        "detail": row["detail"],
        "data": data,
        "tags": tags,
        "origin": row["source"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "preview": _preview(row["title"], row["summary"], row["detail"]),
        "record": {
            "data_json": row["data_json"],
            "tags_json": row["tags_json"],
            "source": row["source"],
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
                "category",
                "summary",
                "tags",
                "origin",
                "status",
                "updated_at",
                "preview",
            )
        }
    return item


def _all_rows(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return list(
        conn.execute(
            "select * from personal_entries order by timestamp desc, created_at desc limit ?",
            (MAX_SCAN_ROWS,),
        )
    )


def _date_matches(timestamp: str, value: Optional[str], *, lower: bool) -> bool:
    if not value:
        return True
    if len(value) == 10:
        return timestamp[:10] >= value if lower else timestamp[:10] <= value
    return timestamp >= value if lower else timestamp <= value


def _matches_filters(item: Dict[str, Any], args: argparse.Namespace) -> bool:
    for field in ("category", "status"):
        expected = getattr(args, field, None)
        if expected and _normalize(item.get(field)) != _normalize(expected):
            return False
    tag = getattr(args, "tag", None)
    if tag and not any(_normalize(existing) == _normalize(tag) for existing in item.get("tags", [])):
        return False
    timestamp = str(item.get("timestamp") or "")
    if not _date_matches(timestamp, getattr(args, "since", None), lower=True):
        return False
    if not _date_matches(timestamp, getattr(args, "until", None), lower=False):
        return False
    return True


def _search_haystack(item: Dict[str, Any]) -> str:
    return _normalize(
        " ".join(
            [
                item.get("id", ""),
                item.get("title", ""),
                item.get("summary", ""),
                item.get("detail", ""),
                item.get("category", ""),
                json.dumps(item.get("data") or {}, ensure_ascii=False),
                " ".join(item.get("tags") or []),
            ]
        )
    )


def _search_score(item: Dict[str, Any], query: str) -> int:
    normalized_query = _normalize(query)
    terms = [term for term in normalized_query.split() if term]
    haystack = _search_haystack(item)
    if not terms or not all(term in haystack for term in terms):
        return 0
    score = 20 * len(terms)
    weighted = (
        ("title", 120),
        ("category", 80),
        ("tags", 70),
        ("summary", 60),
        ("detail", 40),
        ("data", 30),
    )
    for field, weight in weighted:
        value = item.get(field)
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        normalized_value = _normalize(value)
        if normalized_query and normalized_query in normalized_value:
            score += weight
        score += sum(max(1, weight // 10) for term in terms if term in normalized_value)
    return score


def _filters_query(args: argparse.Namespace) -> Dict[str, str]:
    return {
        name: str(value)
        for name in ("category", "tag", "status", "since", "until")
        if (value := getattr(args, name, None))
    }


def _validate_filter_dates(args: argparse.Namespace) -> None:
    for field in ("since", "until"):
        value = getattr(args, field, None)
        if value:
            _validate_iso(value, field)


def _finalize(response: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    response["results"] = results
    response["count"] = len(results)
    response["sources_used"] = [SOURCE_NAME] if results else []
    return response


def run_info(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    response = _base_response("info", {"db_path": str(db_path)})
    conn = _connect_readonly(db_path, response["warnings"])
    record: Dict[str, Any] = {
        "db_path": str(db_path),
        "exists": conn is not None,
        "entries_count": 0,
        "categories": {},
        "latest_timestamp": None,
        "observed_categories": [],
    }
    if conn is not None:
        try:
            record["entries_count"] = conn.execute(
                "select count(*) as n from personal_entries"
            ).fetchone()["n"]
            record["categories"] = {
                row["category"]: row["n"]
                for row in conn.execute(
                    "select category, count(*) as n from personal_entries group by category order by n desc, category"
                )
            }
            record["observed_categories"] = sorted(record["categories"])
            record["latest_timestamp"] = conn.execute(
                "select max(timestamp) as value from personal_entries"
            ).fetchone()["value"]
        finally:
            conn.close()
    item = {
        "id": "personal-info",
        "source": SOURCE_NAME,
        "title": "Informacion personal",
        "preview": "Diagnostico del dominio personal",
        "record": record,
    }
    return _finalize(response, [item])


def run_add(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    category = _normalize_identifier(args.category)
    status = _normalize_identifier(args.status)
    title = _clean_text(args.title)
    query = {
        "db_path": str(db_path),
        "id": args.id,
        "category": category,
        "title": title,
        "status": status,
    }
    if not category or not title:
        return _error_response("add", query, "missing_required_fields")
    if not status:
        return _error_response("add", query, "invalid_status")
    try:
        data = _parse_data_json(args.data_json)
        timestamp = _validate_iso(args.timestamp, "timestamp") if args.timestamp else _now()
    except ValueError as exc:
        return _error_response("add", query, str(exc))

    tags = _clean_list(args.tag)
    summary = _clean_text(args.summary)
    detail = _clean_text(args.detail)
    origin = _clean_text(args.source) or "user"
    if _contains_secret_like([title, summary, detail, origin, *tags], data):
        return _error_response("add", query, "secret_like_value_detected")

    item_id = _clean_text(args.id) or uuid.uuid4().hex
    now = _now()
    values = {
        "id": item_id,
        "timestamp": timestamp,
        "category": category,
        "title": title,
        "summary": summary,
        "detail": detail,
        "data_json": json.dumps(data, ensure_ascii=False, separators=(",", ":")),
        "tags_json": json.dumps(tags, ensure_ascii=False),
        "source": origin,
        "status": status,
        "created_at": now,
        "updated_at": now,
    }
    conn = _connect_writable(db_path)
    try:
        if conn.execute("select 1 from personal_entries where id = ?", (item_id,)).fetchone():
            return _error_response("add", query, "already_exists", item_id)
        conn.execute(
            """
            insert into personal_entries (
                id, timestamp, category, title, summary, detail, data_json,
                tags_json, source, status, created_at, updated_at
            ) values (
                :id, :timestamp, :category, :title, :summary, :detail, :data_json,
                :tags_json, :source, :status, :created_at, :updated_at
            )
            """,
            values,
        )
        conn.commit()
        row = conn.execute("select * from personal_entries where id = ?", (item_id,)).fetchone()
        response = _base_response("add", query)
        response["action"] = "created"
        return _finalize(response, [_row_to_item(row)])
    finally:
        conn.close()


def run_latest(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    limit = _limit(args.limit)
    _validate_filter_dates(args)
    response = _base_response(
        "latest",
        {"db_path": str(db_path), "limit": limit, "filters": _filters_query(args), "compact": args.compact},
    )
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return _finalize(response, [])
    try:
        items = [_row_to_item(row, compact=args.compact) for row in _all_rows(conn)]
    finally:
        conn.close()
    return _finalize(response, [item for item in items if _matches_filters(item, args)][:limit])


def run_search(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    limit = _limit(args.limit)
    _validate_filter_dates(args)
    response = _base_response(
        "search",
        {
            "db_path": str(db_path),
            "text": args.text,
            "limit": limit,
            "filters": _filters_query(args),
            "compact": args.compact,
        },
    )
    if not _normalize(args.text):
        response["warnings"].append("empty_text")
        return _finalize(response, [])
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return _finalize(response, [])
    try:
        scored: List[tuple[int, str, Dict[str, Any]]] = []
        for row in _all_rows(conn):
            full_item = _row_to_item(row)
            if not _matches_filters(full_item, args):
                continue
            score = _search_score(full_item, args.text)
            if score:
                item = _row_to_item(row, compact=args.compact)
                item["score"] = score
                scored.append((score, str(item.get("timestamp") or ""), item))
    finally:
        conn.close()
    scored.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    return _finalize(response, [item for _, _, item in scored[:limit]])


def run_get(args: argparse.Namespace) -> Dict[str, Any]:
    db_path = Path(args.db_path).expanduser()
    response = _base_response("get", {"db_path": str(db_path), "id": args.id})
    conn = _connect_readonly(db_path, response["warnings"])
    if conn is None:
        return _finalize(response, [])
    try:
        row = conn.execute("select * from personal_entries where id = ?", (args.id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        response["warnings"].append("not_found")
        return _finalize(response, [])
    return _finalize(response, [_row_to_item(row)])


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH), help="Ruta a personal.sqlite3")


def _add_filter_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--category", default=None)
    parser.add_argument("--tag", default=None)
    parser.add_argument("--status", default=None)
    parser.add_argument("--since", default=None)
    parser.add_argument("--until", default=None)
    parser.add_argument("--compact", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description="Wrapper JSON para informacion personal")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info")
    _add_common_args(info)
    info.set_defaults(func=run_info)

    add = subparsers.add_parser("add")
    _add_common_args(add)
    add.add_argument("--id", default=None)
    add.add_argument("--category", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--summary", default="")
    add.add_argument("--detail", default="")
    add.add_argument("--data-json", default="{}")
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--source", default="user")
    add.add_argument("--status", default="active")
    add.add_argument("--timestamp", default=None)
    add.set_defaults(func=run_add)

    latest = subparsers.add_parser("latest")
    _add_common_args(latest)
    _add_filter_args(latest)
    latest.add_argument("--limit", type=int, default=10)
    latest.set_defaults(func=run_latest)

    search = subparsers.add_parser("search")
    _add_common_args(search)
    _add_filter_args(search)
    search.add_argument("--text", required=True)
    search.add_argument("--limit", type=int, default=10)
    search.set_defaults(func=run_search)

    get = subparsers.add_parser("get")
    _add_common_args(get)
    get.add_argument("--id", required=True)
    get.set_defaults(func=run_get)

    return parser


def main(argv: Optional[List[str]] = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        response = args.func(args)
    except sqlite3.Error as exc:
        response = _error_response(
            getattr(args, "command", None),
            {},
            "database_temporarily_unavailable",
            str(exc),
        )
    except ValueError as exc:
        response = _error_response(getattr(args, "command", None), {}, str(exc))
    except Exception as exc:  # pragma: no cover - defensive CLI boundary
        response = _error_response(getattr(args, "command", None), {}, "wrapper_exception", str(exc))
    print(_json_dumps(response))
    raise SystemExit(0 if response.get("ok") else 1)


if __name__ == "__main__":
    main()
