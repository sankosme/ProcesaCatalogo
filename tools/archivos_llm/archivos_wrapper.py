"""
Wrapper JSON de solo lectura para localizar rutas, buscar contenido y leer fragmentos.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


TOOLS_ROOT = Path(__file__).resolve().parents[1]
if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

from archivos_llm.archivos_adapters import (  # noqa: E402
    EverythingAdapter,
    RipgrepAdapter,
    discover_es,
    discover_everything,
    discover_rg,
    get_windows_file_version,
)
from archivos_llm.archivos_core import (  # noqa: E402
    ArchivosConfig,
    ArchivosError,
    DOMAIN,
    MAX_FRAGMENT_BYTES,
    MAX_FRAGMENT_LINES,
    PathGuard,
    PROFILE_DEVELOPMENT,
    SOURCE_EVERYTHING,
    SOURCE_FILESYSTEM,
    SOURCE_RIPGREP,
    SUPPORTED_PROFILES,
    add_warning,
    normalize_extensions,
    read_text_fragment,
    validate_iso_datetime,
)


MAX_ROUTE_RESULTS = 200
MAX_CONTENT_RESULTS = 500
MAX_SEARCH_PATHS = 20
MAX_CONTEXT_LINES = 10
MAX_LINE_CHARS = 4000
MAX_TIMEOUT_SECONDS = 60


def _json_dumps(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _emit(payload: Dict[str, Any], exit_code: int = 0) -> None:
    print(_json_dumps(payload))
    raise SystemExit(exit_code)


def _execution(
    *,
    tool: str,
    duration_ms: int = 0,
    returned_count: int = 0,
    total_count: Optional[int] = 0,
    truncated: bool = False,
    target: str = "local",
) -> Dict[str, Any]:
    return {
        "target": target,
        "tool": tool,
        "duration_ms": duration_ms,
        "returned_count": returned_count,
        "total_count": total_count,
        "truncated": truncated,
    }


def _base_response(command: str, query: Dict[str, Any], *, tool: str = "python") -> Dict[str, Any]:
    return {
        "ok": True,
        "command": command,
        "domain": DOMAIN,
        "query": query,
        "source_order": [],
        "sources_used": [],
        "count": 0,
        "results": [],
        "warnings": [],
        "execution": _execution(tool=tool, target=str(query.get("target") or "local")),
    }


def _error_response(
    command: Optional[str],
    query: Optional[Dict[str, Any]],
    warning: str,
    error: str = "",
    *,
    tool: str = "python",
) -> Dict[str, Any]:
    response = _base_response(command or "", query or {}, tool=tool)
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


def _bounded_int(minimum: int, maximum: int):
    def parse(value: str) -> int:
        try:
            parsed = int(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"must_be_integer:{value}") from exc
        if parsed < minimum or parsed > maximum:
            raise argparse.ArgumentTypeError(f"must_be_between:{minimum}:{maximum}")
        return parsed

    return parse


def _nonempty(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("must_not_be_empty")
    return value


def _merge_warnings(response: Dict[str, Any], warnings: Sequence[str]) -> None:
    for warning in warnings:
        add_warning(response["warnings"], warning)


def _apply_config_metadata(
    response: Dict[str, Any],
    config: ArchivosConfig,
) -> None:
    response["coverage"] = {
        "complete": config.coverage_complete,
        "root_source": config.root_source,
        "roots": [dict(item) for item in config.coverage],
    }


def _require_local(target: str) -> None:
    if target != "local":
        raise ArchivosError(f"unsupported_target:{target}")


def _config_and_guard(args: argparse.Namespace) -> tuple[ArchivosConfig, PathGuard]:
    config = ArchivosConfig.from_env(
        profile=args.profile,
        case_id=args.case_id,
    )
    return config, PathGuard(config.allowed_roots)


def run_estado(args: argparse.Namespace) -> Dict[str, Any]:
    query = {
        "target": args.target,
        "profile": args.profile,
        "case_id": args.case_id,
        "timeout_seconds": args.timeout_seconds,
    }
    response = _base_response("estado", query, tool="diagnostics")
    started = time.perf_counter()
    try:
        _require_local(args.target)
    except ArchivosError as exc:
        return _error_response("estado", query, exc.warning, exc.error, tool="diagnostics")

    config, _ = _config_and_guard(args)
    _merge_warnings(response, config.warnings)
    _apply_config_metadata(response, config)
    es_path, es_warnings = discover_es(config.es_path_override)
    everything_path, everything_warnings = discover_everything(config.everything_path_override)
    rg_path, rg_warnings = discover_rg(config.rg_path_override)
    _merge_warnings(response, [*es_warnings, *everything_warnings, *rg_warnings])

    es_item: Dict[str, Any] = {
        "name": "es.exe",
        "available": False,
        "path": None,
        "version": None,
        "everything_ipc_available": None,
        "everything_version": None,
    }
    es_duration = 0
    if es_path:
        try:
            es_item, status_warnings, es_duration = EverythingAdapter(es_path).status(args.timeout_seconds)
            _merge_warnings(response, status_warnings)
            response["sources_used"].append(SOURCE_EVERYTHING)
        except ArchivosError as exc:
            add_warning(response["warnings"], exc.warning)
            if exc.error:
                es_item["error"] = exc.error
    else:
        add_warning(response["warnings"], "es_not_found")

    everything_item = {
        "name": "Everything",
        "available": everything_path is not None,
        "path": str(everything_path) if everything_path else None,
        "version": es_item.get("everything_version")
        or (get_windows_file_version(everything_path) if everything_path else None),
        "ipc_available": es_item.get("everything_ipc_available"),
    }
    if not everything_path:
        add_warning(response["warnings"], "everything_not_found")

    rg_item: Dict[str, Any] = {
        "name": "ripgrep",
        "available": False,
        "path": None,
        "version": None,
    }
    rg_duration = 0
    if rg_path:
        try:
            rg_item, status_warnings, rg_duration = RipgrepAdapter(rg_path).status(args.timeout_seconds)
            _merge_warnings(response, status_warnings)
            if rg_item["available"]:
                response["sources_used"].append(SOURCE_RIPGREP)
        except ArchivosError as exc:
            add_warning(response["warnings"], exc.warning)
            if exc.error:
                rg_item["error"] = exc.error
    else:
        add_warning(response["warnings"], "rg_not_found")

    config_item = {
        "name": "configuration",
        "available": bool(config.allowed_roots)
        and (config.profile == PROFILE_DEVELOPMENT or config.is_administrator),
        "profile": config.profile,
        "case_id": config.case_id,
        "is_administrator": config.is_administrator,
        "root_source": config.root_source,
        "allowed_roots": [str(root) for root in config.allowed_roots],
        "coverage_complete": config.coverage_complete,
        "coverage": [dict(item) for item in config.coverage],
        "excluded_dirs": list(config.excluded_dirs),
        "include_hidden": config.include_hidden,
        "respect_ignore_files": config.respect_ignore_files,
        "protect_sensitive_content": config.protect_sensitive_content,
        "read_only": True,
    }
    response["results"] = [everything_item, es_item, rg_item, config_item]
    response["count"] = len(response["results"])
    response["source_order"] = [SOURCE_EVERYTHING, SOURCE_RIPGREP, SOURCE_FILESYSTEM]
    response["execution"] = _execution(
        tool="diagnostics",
        duration_ms=max(es_duration + rg_duration, round((time.perf_counter() - started) * 1000)),
        returned_count=response["count"],
        total_count=response["count"],
        target=args.target,
    )
    return response


def _postvalidate_results(
    items: Sequence[Dict[str, Any]],
    guard: PathGuard,
    warnings: List[str],
    *,
    reject_sensitive: bool,
) -> List[Dict[str, Any]]:
    validated: List[Dict[str, Any]] = []
    for item in items:
        try:
            resolved = guard.resolve_allowed(
                str(item.get("path") or ""),
                reject_sensitive=reject_sensitive,
            )
        except ArchivosError as exc:
            add_warning(warnings, f"result_rejected:{exc.warning}")
            continue
        item = dict(item)
        item["path"] = str(resolved)
        validated.append(item)
    return validated


def run_buscar_rutas(args: argparse.Namespace) -> Dict[str, Any]:
    query = {
        "target": args.target,
        "profile": args.profile,
        "case_id": args.case_id,
        "text": args.text,
        "root": args.root,
        "extensions": args.extension or [],
        "kind": args.kind,
        "match_scope": args.match_scope,
        "modified_from": args.modified_from,
        "modified_to": args.modified_to,
        "limit": args.limit,
        "timeout_seconds": args.timeout_seconds,
    }
    response = _base_response("buscar-rutas", query, tool="everything-es")
    try:
        _require_local(args.target)
        config, guard = _config_and_guard(args)
        _merge_warnings(response, config.warnings)
        _apply_config_metadata(response, config)
        config.require_operation_access()
        roots = guard.roots_for_search(args.root)
        extensions = normalize_extensions(args.extension)
        modified_from = validate_iso_datetime(args.modified_from)
        modified_to = validate_iso_datetime(args.modified_to)
        es_path, discovery_warnings = discover_es(config.es_path_override)
        _merge_warnings(response, discovery_warnings)
        if not es_path:
            raise ArchivosError("es_not_found")

        outcome = EverythingAdapter(es_path).search(
            text=args.text,
            roots=roots,
            extensions=extensions,
            kind=args.kind,
            match_scope=args.match_scope,
            modified_from=modified_from,
            modified_to=modified_to,
            limit=args.limit,
            timeout_seconds=args.timeout_seconds,
        )
        _merge_warnings(response, outcome.warnings)
        results = _postvalidate_results(
            outcome.results,
            guard,
            response["warnings"],
            reject_sensitive=False,
        )
        response["results"] = results
        response["count"] = len(results)
        response["sources_used"] = [SOURCE_EVERYTHING] if results else []
        response["source_order"] = [SOURCE_EVERYTHING]
        response["execution"] = _execution(
            tool="everything-es",
            duration_ms=outcome.duration_ms,
            returned_count=len(results),
            total_count=outcome.total_count,
            truncated=outcome.truncated or len(results) < len(outcome.results),
            target=args.target,
        )
        return response
    except ArchivosError as exc:
        failed = _error_response(
            "buscar-rutas",
            query,
            exc.warning,
            exc.error,
            tool="everything-es",
        )
        _merge_warnings(failed, response["warnings"])
        if "coverage" in response:
            failed["coverage"] = response["coverage"]
        return failed


def run_buscar_contenido(args: argparse.Namespace) -> Dict[str, Any]:
    query = {
        "target": args.target,
        "profile": args.profile,
        "case_id": args.case_id,
        "text": args.text,
        "root": args.root,
        "paths": args.path or [],
        "regex": bool(args.regex),
        "extensions": args.extension or [],
        "ignore_case": bool(args.ignore_case),
        "before_context": args.before_context,
        "after_context": args.after_context,
        "limit": args.limit,
        "max_line_chars": args.max_line_chars,
        "timeout_seconds": args.timeout_seconds,
    }
    response = _base_response("buscar-contenido", query, tool="ripgrep")
    try:
        _require_local(args.target)
        config, guard = _config_and_guard(args)
        _merge_warnings(response, config.warnings)
        _apply_config_metadata(response, config)
        config.require_operation_access()
        extensions = normalize_extensions(args.extension)
        if args.root:
            search_paths = [
                guard.resolve_allowed(
                    args.root,
                    require_directory=True,
                    reject_sensitive=True,
                )
            ]
        else:
            search_paths = [
                guard.resolve_allowed(path, reject_sensitive=True)
                for path in args.path
            ]

        rg_path, discovery_warnings = discover_rg(config.rg_path_override)
        _merge_warnings(response, discovery_warnings)
        if not rg_path:
            raise ArchivosError("rg_not_found")

        outcome = RipgrepAdapter(rg_path).search(
            text=args.text,
            paths=search_paths,
            regex=args.regex,
            extensions=extensions,
            ignore_case=args.ignore_case,
            before_context=args.before_context,
            after_context=args.after_context,
            max_line_chars=args.max_line_chars,
            excluded_dirs=config.excluded_dirs,
            include_hidden=config.include_hidden,
            respect_ignore_files=config.respect_ignore_files,
            protect_sensitive_content=config.protect_sensitive_content,
            limit=args.limit,
            timeout_seconds=args.timeout_seconds,
        )
        _merge_warnings(response, outcome.warnings)
        results = _postvalidate_results(
            outcome.results,
            guard,
            response["warnings"],
            reject_sensitive=config.protect_sensitive_content,
        )
        response["results"] = results
        response["count"] = len(results)
        response["sources_used"] = [SOURCE_RIPGREP] if results else []
        response["source_order"] = [SOURCE_RIPGREP]
        response["execution"] = _execution(
            tool="ripgrep",
            duration_ms=outcome.duration_ms,
            returned_count=len(results),
            total_count=outcome.total_count,
            truncated=outcome.truncated or len(results) < len(outcome.results),
            target=args.target,
        )
        if outcome.timed_out:
            response["ok"] = False
        return response
    except ArchivosError as exc:
        failed = _error_response(
            "buscar-contenido",
            query,
            exc.warning,
            exc.error,
            tool="ripgrep",
        )
        _merge_warnings(failed, response["warnings"])
        if "coverage" in response:
            failed["coverage"] = response["coverage"]
        return failed


def run_leer_fragmento(args: argparse.Namespace) -> Dict[str, Any]:
    query = {
        "target": args.target,
        "profile": args.profile,
        "case_id": args.case_id,
        "path": args.path,
        "start_line": args.start_line,
        "max_lines": args.max_lines,
        "max_bytes": args.max_bytes,
        "encoding": args.encoding,
    }
    response = _base_response("leer-fragmento", query, tool="python")
    started = time.perf_counter()
    try:
        _require_local(args.target)
        config, guard = _config_and_guard(args)
        _merge_warnings(response, config.warnings)
        _apply_config_metadata(response, config)
        config.require_operation_access()
        path = guard.resolve_allowed(
            args.path,
            require_file=True,
            reject_sensitive=config.protect_sensitive_content,
        )
        result, warnings = read_text_fragment(
            path,
            start_line=args.start_line,
            max_lines=args.max_lines,
            max_bytes=args.max_bytes,
            requested_encoding=args.encoding,
        )
        _merge_warnings(response, warnings)
        response["results"] = [result]
        response["count"] = 1
        response["sources_used"] = [SOURCE_FILESYSTEM]
        response["source_order"] = [SOURCE_FILESYSTEM]
        response["execution"] = _execution(
            tool="python",
            duration_ms=round((time.perf_counter() - started) * 1000),
            returned_count=1,
            total_count=1,
            truncated=bool(result["truncated"]),
            target=args.target,
        )
        return response
    except ArchivosError as exc:
        failed = _error_response(
            "leer-fragmento",
            query,
            exc.warning,
            exc.error,
            tool="python",
        )
        _merge_warnings(failed, response["warnings"])
        if "coverage" in response:
            failed["coverage"] = response["coverage"]
        failed["execution"]["duration_ms"] = round((time.perf_counter() - started) * 1000)
        return failed


def _add_target(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target", default="local")


def _add_profile(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--profile",
        choices=SUPPORTED_PROFILES,
        default=PROFILE_DEVELOPMENT,
    )
    parser.add_argument("--case-id", default=None, type=_nonempty)


def _add_timeout(parser: argparse.ArgumentParser, default: int = 10) -> None:
    parser.add_argument(
        "--timeout-seconds",
        type=_bounded_int(1, MAX_TIMEOUT_SECONDS),
        default=default,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description="Wrapper JSON de archivos de solo lectura")
    subparsers = parser.add_subparsers(dest="command", required=True)

    estado = subparsers.add_parser("estado", help="Comprueba herramientas y configuracion")
    _add_target(estado)
    _add_profile(estado)
    _add_timeout(estado, default=5)
    estado.set_defaults(func=run_estado)

    buscar_rutas = subparsers.add_parser("buscar-rutas", help="Localiza rutas mediante Everything")
    _add_target(buscar_rutas)
    _add_profile(buscar_rutas)
    _add_timeout(buscar_rutas)
    buscar_rutas.add_argument("--text", required=True, type=_nonempty)
    buscar_rutas.add_argument("--root", default=None)
    buscar_rutas.add_argument("--extension", action="append")
    buscar_rutas.add_argument("--kind", choices=["all", "file", "directory"], default="all")
    buscar_rutas.add_argument(
        "--match-scope",
        choices=["name", "path"],
        default="name",
        help="Busca por nombre de forma predeterminada o por ruta completa",
    )
    buscar_rutas.add_argument("--modified-from", default=None)
    buscar_rutas.add_argument("--modified-to", default=None)
    buscar_rutas.add_argument("--limit", type=_bounded_int(1, MAX_ROUTE_RESULTS), default=50)
    buscar_rutas.set_defaults(func=run_buscar_rutas)

    buscar_contenido = subparsers.add_parser("buscar-contenido", help="Busca texto mediante ripgrep")
    _add_target(buscar_contenido)
    _add_profile(buscar_contenido)
    _add_timeout(buscar_contenido)
    buscar_contenido.add_argument("--text", required=True, type=_nonempty)
    source_group = buscar_contenido.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--root")
    source_group.add_argument("--path", action="append")
    buscar_contenido.add_argument("--regex", action="store_true")
    buscar_contenido.add_argument("--extension", action="append")
    buscar_contenido.add_argument("--ignore-case", action="store_true")
    buscar_contenido.add_argument(
        "--before-context",
        type=_bounded_int(0, MAX_CONTEXT_LINES),
        default=0,
    )
    buscar_contenido.add_argument(
        "--after-context",
        type=_bounded_int(0, MAX_CONTEXT_LINES),
        default=0,
    )
    buscar_contenido.add_argument("--limit", type=_bounded_int(1, MAX_CONTENT_RESULTS), default=100)
    buscar_contenido.add_argument(
        "--max-line-chars",
        type=_bounded_int(1, MAX_LINE_CHARS),
        default=500,
    )
    buscar_contenido.set_defaults(func=run_buscar_contenido)

    leer_fragmento = subparsers.add_parser("leer-fragmento", help="Lee un fragmento textual acotado")
    _add_target(leer_fragmento)
    _add_profile(leer_fragmento)
    leer_fragmento.add_argument("--path", required=True)
    leer_fragmento.add_argument("--start-line", type=_bounded_int(1, 2_147_483_647), required=True)
    leer_fragmento.add_argument(
        "--max-lines",
        type=_bounded_int(1, MAX_FRAGMENT_LINES),
        required=True,
    )
    leer_fragmento.add_argument(
        "--max-bytes",
        type=_bounded_int(1, MAX_FRAGMENT_BYTES),
        default=MAX_FRAGMENT_BYTES,
    )
    leer_fragmento.add_argument("--encoding", default="auto")
    leer_fragmento.set_defaults(func=run_leer_fragmento)

    return parser


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    args = build_parser().parse_args(argv)
    if args.command == "buscar-contenido" and args.path and len(args.path) > MAX_SEARCH_PATHS:
        parser = build_parser()
        parser.error(f"too_many_paths:max_{MAX_SEARCH_PATHS}")
    return args


def main(argv: Optional[List[str]] = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    payload = args.func(args)
    _emit(payload, exit_code=0 if payload.get("ok") else 1)


if __name__ == "__main__":
    main()
