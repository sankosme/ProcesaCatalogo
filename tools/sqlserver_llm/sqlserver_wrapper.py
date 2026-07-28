"""
Wrapper JSON para consultas SQL Server de solo lectura.

Usa mssql-python y mantiene el mismo contrato JSON que empresa_llm.
No descubre esquema global ni ejecuta DML/DDL; el consumidor debe declarar target.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from datetime import date, datetime, time
from decimal import Decimal
from importlib import metadata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence


DOMAIN = "sqlserver"
SOURCE_NAME = "sqlserver_llm"
DEFAULT_ENV_PATH = Path(__file__).resolve().parent / ".env"

TARGET_ALIASES = {
    "general": "general",
    "registros": "general",
    "tracking": "general",
    "sqlserver": "general",
    "produccion": "general",
    "prod": "general",
    "semanal": "semanal",
    "muebles": "semanal",
    "piezas": "semanal",
    "proceso-semanal": "semanal",
    "sqlserver-pruebas": "semanal",
    "sqlserver_pruebas": "semanal",
    "pruebas": "semanal",
}

TARGET_PREFIXES = {
    "general": "SQLSERVER_PRODUCCION",
    "semanal": "SQLSERVER_PRUEBAS",
}

TARGET_ROLES = {
    "general": "Instancia sqlserver: tablas generales, registros y tracking.",
    "semanal": "Instancia sqlserver.dsantos.com\\pruevas: tablas productivas del proceso semanal de muebles y piezas.",
}

REQUIRED_CONFIG_KEYS = ("SERVER", "DATABASE", "USER", "PASSWORD")
OPTIONAL_CONFIG_KEYS = {
    "ENCRYPT": "yes",
    "TRUST_SERVER_CERTIFICATE": "yes",
}

MAX_ROWS_DEFAULT = 200
MAX_ROWS_HARD_LIMIT = 1000

DANGEROUS_TOKENS = {
    "insert",
    "update",
    "delete",
    "merge",
    "create",
    "alter",
    "drop",
    "truncate",
    "exec",
    "execute",
    "use",
    "grant",
    "revoke",
    "deny",
    "backup",
    "restore",
    "dbcc",
}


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


def _finalize(response: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    response["results"] = results
    response["count"] = len(results)
    response["sources_used"] = [SOURCE_NAME] if results else []
    return response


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


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _normalize_target(value: str) -> Optional[str]:
    return TARGET_ALIASES.get(str(value or "").strip().casefold())


def _target_alias_warning(value: str, target: Optional[str]) -> Optional[str]:
    alias = str(value or "").strip().casefold()
    if target == "semanal" and alias == "pruebas":
        return "target_alias_pruebas_maps_to_weekly_production"
    if target == "general" and alias in {"produccion", "prod"}:
        return "target_alias_produccion_maps_to_general_tracking"
    if alias == "test":
        return "target_alias_test_not_supported"
    return None


def _load_env_file(path: Path) -> Dict[str, str]:
    if not path.exists():
        return {}
    values: Dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _config_value(env_values: Dict[str, str], name: str) -> str:
    return os.environ.get(name, env_values.get(name, ""))


def _target_config(target: str, env_values: Dict[str, str]) -> Dict[str, str]:
    prefix = TARGET_PREFIXES[target]
    config = {
        key.lower(): _config_value(env_values, f"{prefix}_{key}")
        for key in REQUIRED_CONFIG_KEYS
    }
    for key, default in OPTIONAL_CONFIG_KEYS.items():
        raw_value = _config_value(env_values, f"{prefix}_{key}") or default
        if key == "ENCRYPT":
            config[key.lower()] = _normalize_encrypt_option(raw_value)
        elif key == "TRUST_SERVER_CERTIFICATE":
            config[key.lower()] = _normalize_trust_server_certificate(raw_value)
        else:
            config[key.lower()] = str(raw_value or "").strip()
    return config


def _normalize_encrypt_option(value: str) -> str:
    normalized = str(value or "").strip().casefold()
    truthy = {"true", "yes", "y", "1", "mandatory"}
    falsy = {"false", "no", "n", "0", "optional"}
    if normalized in truthy:
        return "mandatory"
    if normalized in falsy:
        return "optional"
    return str(value or "").strip()


def _normalize_trust_server_certificate(value: str) -> str:
    normalized = str(value or "").strip().casefold()
    truthy = {"true", "yes", "y", "1"}
    falsy = {"false", "no", "n", "0"}
    if normalized in truthy:
        return "yes"
    if normalized in falsy:
        return "no"
    return str(value or "").strip()


def _missing_config(config: Dict[str, str]) -> List[str]:
    return [key for key in ("server", "database", "user", "password") if not config.get(key)]


def _driver_version() -> Optional[str]:
    try:
        return metadata.version("mssql-python")
    except metadata.PackageNotFoundError:
        return None


def _import_driver() -> Any:
    try:
        import mssql_python  # type: ignore
    except Exception as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(f"mssql_python_not_available:{exc}") from exc
    return mssql_python


def _mask_sql(sql: str) -> str:
    result: List[str] = []
    i = 0
    state = "normal"
    while i < len(sql):
        char = sql[i]
        nxt = sql[i + 1] if i + 1 < len(sql) else ""

        if state == "normal":
            if char == "'":
                result.append(" ")
                state = "single"
            elif char == "[":
                result.append(" ")
                state = "bracket"
            elif char == "-" and nxt == "-":
                result.extend("  ")
                i += 1
                state = "line_comment"
            elif char == "/" and nxt == "*":
                result.extend("  ")
                i += 1
                state = "block_comment"
            else:
                result.append(char)
        elif state == "single":
            result.append(" ")
            if char == "'" and nxt == "'":
                result.append(" ")
                i += 1
            elif char == "'":
                state = "normal"
        elif state == "bracket":
            result.append(" ")
            if char == "]":
                state = "normal"
        elif state == "line_comment":
            if char in "\r\n":
                result.append(char)
                state = "normal"
            else:
                result.append(" ")
        elif state == "block_comment":
            result.append(" ")
            if char == "*" and nxt == "/":
                result.append(" ")
                i += 1
                state = "normal"
        i += 1
    return "".join(result)


def _validate_readonly_sql(sql: str) -> Optional[str]:
    text = str(sql or "").strip()
    if not text:
        return "empty_sql"

    masked = _mask_sql(text)
    compact = masked.strip()
    lowered = compact.casefold()
    if not re.match(r"^(select|with)\b", lowered):
        return "only_select_or_cte_allowed"

    semicolon_positions = [match.start() for match in re.finditer(";", masked)]
    if semicolon_positions:
        last_non_space = len(masked.rstrip()) - 1
        if len(semicolon_positions) > 1 or semicolon_positions[0] != last_non_space:
            return "multiple_statements_not_allowed"

    for token in sorted(DANGEROUS_TOKENS):
        if re.search(rf"\b{re.escape(token)}\b", lowered):
            return f"blocked_token:{token}"

    if re.search(r"\bselect\b[\s\S]*\binto\b", lowered):
        return "select_into_not_allowed"

    return None


def _limit_rows(value: int) -> int:
    return max(0, min(int(value), MAX_ROWS_HARD_LIMIT))


def _read_sql(args: argparse.Namespace) -> tuple[str, Optional[str]]:
    if args.sql:
        return args.sql, None
    if args.file:
        path = Path(args.file)
        if not path.exists():
            return "", "sql_file_not_found"
        if not path.is_file():
            return "", "sql_file_is_not_file"
        return path.read_text(encoding="utf-8"), None
    return "", "missing_sql"


def _unique_column_names(description: Sequence[Any]) -> List[str]:
    names: List[str] = []
    seen: Dict[str, int] = {}
    for index, column in enumerate(description or []):
        raw_name = str(column[0] or f"column_{index + 1}")
        base_name = raw_name.strip() or f"column_{index + 1}"
        count = seen.get(base_name, 0)
        seen[base_name] = count + 1
        names.append(base_name if count == 0 else f"{base_name}_{count + 1}")
    return names


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii")}
    return str(value)


def _columns_from_description(description: Sequence[Any]) -> List[Dict[str, Any]]:
    columns: List[Dict[str, Any]] = []
    for index, column in enumerate(description or []):
        columns.append(
            {
                "name": str(column[0] or f"column_{index + 1}"),
                "type_code": str(column[1]) if len(column) > 1 else None,
                "display_size": column[2] if len(column) > 2 else None,
                "internal_size": column[3] if len(column) > 3 else None,
                "precision": column[4] if len(column) > 4 else None,
                "scale": column[5] if len(column) > 5 else None,
                "null_ok": column[6] if len(column) > 6 else None,
            }
        )
    return columns


def _rows_to_dicts(rows: Iterable[Any], description: Sequence[Any]) -> List[Dict[str, Any]]:
    names = _unique_column_names(description)
    result: List[Dict[str, Any]] = []
    for row in rows:
        values = list(row)
        result.append({name: _json_value(values[index] if index < len(values) else None) for index, name in enumerate(names)})
    return result


def _connect(config: Dict[str, str]) -> Any:
    driver = _import_driver()
    return driver.connect(
        autocommit=False,
        server=config["server"],
        database=config["database"],
        user=config["user"],
        password=config["password"],
        encrypt=config["encrypt"],
        trust_server_certificate=config["trust_server_certificate"],
    )


def _close_connection(conn: Any) -> None:
    try:
        conn.rollback()
    except Exception:
        pass
    try:
        conn.close()
    except Exception:
        pass


def run_info(args: argparse.Namespace) -> Dict[str, Any]:
    env_path = Path(args.env_path)
    env_values = _load_env_file(env_path)
    response = _base_response("info", {"env_path": str(env_path)})
    targets: Dict[str, Any] = {}
    for target in TARGET_PREFIXES:
        config = _target_config(target, env_values)
        missing = _missing_config(config)
        if missing:
            response["warnings"].append(f"target_incomplete:{target}:{','.join(missing)}")
        targets[target] = {
            "configured": not missing,
            "missing": missing,
            "role": TARGET_ROLES[target],
            "env_prefix": TARGET_PREFIXES[target],
            "server_configured": bool(config.get("server")),
            "database": config.get("database") or None,
            "user_configured": bool(config.get("user")),
            "password_configured": bool(config.get("password")),
            "encrypt": config.get("encrypt"),
            "trust_server_certificate": config.get("trust_server_certificate"),
        }
    version = _driver_version()
    if version is None:
        response["warnings"].append("mssql_python_not_installed")
    return _finalize(
        response,
        [
            {
                "id": "sqlserver-info",
                "source": SOURCE_NAME,
                "title": "SQL Server LLM",
                "preview": "Diagnostico del wrapper SQL Server",
                "record": {
                    "driver": "mssql-python",
                    "driver_available": version is not None,
                    "driver_version": version,
                    "env_path": str(env_path),
                    "env_exists": env_path.exists(),
                    "targets": targets,
                    "max_rows_default": MAX_ROWS_DEFAULT,
                    "max_rows_hard_limit": MAX_ROWS_HARD_LIMIT,
                    "target_aliases": TARGET_ALIASES,
                },
            }
        ],
    )


def run_query(args: argparse.Namespace) -> Dict[str, Any]:
    target = _normalize_target(args.target)
    max_rows = _limit_rows(args.max_rows)
    query = {
        "target": target or args.target,
        "max_rows": max_rows,
        "sql_source": "file" if args.file else "argument",
        "params_count": len(args.param or []),
        "env_path": str(args.env_path),
    }
    response = _base_response("query", query)
    if target is None:
        return _error_response("query", query, "invalid_target", args.target)
    alias_warning = _target_alias_warning(args.target, target)
    if alias_warning:
        response["warnings"].append(alias_warning)

    sql, read_warning = _read_sql(args)
    if read_warning:
        return _error_response("query", query, read_warning)

    validation_warning = _validate_readonly_sql(sql)
    if validation_warning:
        return _error_response("query", query, validation_warning)

    env_values = _load_env_file(Path(args.env_path))
    config = _target_config(target, env_values)
    missing = _missing_config(config)
    if missing:
        return _error_response("query", query, "target_config_incomplete", ",".join(missing))

    conn = None
    try:
        conn = _connect(config)
        cursor = conn.cursor()
        cursor.execute(sql, *(args.param or []))
        description = cursor.description or []
        fetched = cursor.fetchmany(max_rows + 1)
        truncated = len(fetched) > max_rows
        rows = fetched[:max_rows]
        if truncated:
            response["warnings"].append("rows_truncated")
        return _finalize(
            response,
            [
                {
                    "id": f"{target}-query",
                    "source": SOURCE_NAME,
                    "title": f"Consulta SQL Server {target}",
                    "target": target,
                    "target_role": TARGET_ROLES[target],
                    "database": config["database"],
                    "columns": _columns_from_description(description),
                    "rows": _rows_to_dicts(rows, description),
                    "row_count": len(rows),
                    "truncated": truncated,
                    "max_rows": max_rows,
                    "preview": f"{len(rows)} filas devueltas en {target}",
                }
            ],
        )
    except Exception as exc:
        return _error_response("query", query, "query_failed", _clean_text(exc))
    finally:
        if conn is not None:
            _close_connection(conn)


def _validate_object_name(value: str) -> Optional[str]:
    parts = [part for part in str(value or "").split(".") if part]
    if not parts or len(parts) > 3:
        return None
    for part in parts:
        if not re.fullmatch(r"[A-Za-z_ÁÉÍÓÚÜÑáéíóúüñ][\wÁÉÍÓÚÜÑáéíóúüñ@$#]*", part):
            return None
    if len(parts) == 1:
        return f"dbo.{parts[0]}"
    return ".".join(parts)


def _describe_sql(object_name: str) -> str:
    return """
select
    c.name as column_name,
    t.name as data_type,
    c.max_length,
    c.precision,
    c.scale,
    c.is_nullable,
    c.column_id
from sys.columns c
join sys.types t on c.user_type_id = t.user_type_id
where c.object_id = object_id(?)
order by c.column_id
""".strip()


def run_describe(args: argparse.Namespace) -> Dict[str, Any]:
    target = _normalize_target(args.target)
    object_name = _validate_object_name(args.object)
    query = {"target": target or args.target, "object": args.object, "env_path": str(args.env_path)}
    response = _base_response("describe", query)
    if target is None:
        return _error_response("describe", query, "invalid_target", args.target)
    alias_warning = _target_alias_warning(args.target, target)
    if alias_warning:
        response["warnings"].append(alias_warning)
    if object_name is None:
        return _error_response("describe", query, "invalid_object_name", args.object)

    env_values = _load_env_file(Path(args.env_path))
    config = _target_config(target, env_values)
    missing = _missing_config(config)
    if missing:
        return _error_response("describe", query, "target_config_incomplete", ",".join(missing))

    conn = None
    try:
        conn = _connect(config)
        cursor = conn.cursor()
        cursor.execute(_describe_sql(object_name), object_name)
        description = cursor.description or []
        rows = cursor.fetchmany(MAX_ROWS_HARD_LIMIT)
        row_dicts = _rows_to_dicts(rows, description)
        if not row_dicts:
            response["warnings"].append("object_not_found_or_no_columns")
        return _finalize(
            response,
            [
                {
                    "id": f"{target}-{object_name}",
                    "source": SOURCE_NAME,
                    "title": object_name,
                    "target": target,
                    "target_role": TARGET_ROLES[target],
                    "database": config["database"],
                    "object": object_name,
                    "columns": row_dicts,
                    "row_count": len(row_dicts),
                    "preview": f"{len(row_dicts)} columnas en {object_name}",
                }
            ],
        )
    except Exception as exc:
        return _error_response("describe", query, "describe_failed", _clean_text(exc))
    finally:
        if conn is not None:
            _close_connection(conn)


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description="Wrapper JSON SQL Server read-only")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info", help="Diagnostico de configuracion SQL Server")
    info.add_argument("--env-path", default=str(DEFAULT_ENV_PATH))
    info.set_defaults(func=run_info)

    query = subparsers.add_parser("query", help="Ejecuta SELECT/CTE de solo lectura")
    query.add_argument("--env-path", default=str(DEFAULT_ENV_PATH))
    query.add_argument("--target", required=True, help="general|semanal. Compatibilidad: sqlserver, produccion, pruebas")
    source = query.add_mutually_exclusive_group(required=True)
    source.add_argument("--sql", default=None)
    source.add_argument("--file", default=None)
    query.add_argument("--param", action="append", default=[])
    query.add_argument("--max-rows", type=int, default=MAX_ROWS_DEFAULT)
    query.set_defaults(func=run_query)

    describe = subparsers.add_parser("describe", help="Describe columnas de tabla o vista")
    describe.add_argument("--env-path", default=str(DEFAULT_ENV_PATH))
    describe.add_argument("--target", required=True, help="general|semanal. Compatibilidad: sqlserver, produccion, pruebas")
    describe.add_argument("--object", required=True)
    describe.set_defaults(func=run_describe)

    return parser


def main(argv: Optional[List[str]] = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        response = args.func(args)
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - defensive CLI boundary
        response = _error_response(getattr(args, "command", None), {}, "wrapper_exception", _clean_text(exc))
    print(_json_dumps(response))
    raise SystemExit(0 if response.get("ok") else 1)


if __name__ == "__main__":
    main()
