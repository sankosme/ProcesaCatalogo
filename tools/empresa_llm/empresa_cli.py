"""
CLI comun para consultar dominios LLM locales de empresa.

El orquestador enruta a wrappers independientes y normaliza la salida JSON.
No contiene logica de busqueda de catalogo ni de conocimiento.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


TOOLS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = TOOLS_ROOT.parent
if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

DOMAINS = {
    "archivos": TOOLS_ROOT / "archivos_llm" / "archivos_wrapper.py",
    "catalogo": TOOLS_ROOT / "catalogo_llm" / "catalogo_wrapper.py",
    "conocimiento": TOOLS_ROOT / "conocimiento_empresa" / "conocimiento_wrapper.py",
    "inventario-operativo": TOOLS_ROOT / "inventario_operativo" / "inventario_wrapper.py",
    "registro": TOOLS_ROOT / "registro_actividad" / "registro_wrapper.py",
    "sqlserver": TOOLS_ROOT / "sqlserver_llm" / "sqlserver_wrapper.py",
}

COMMON_KEYS = {
    "ok": True,
    "command": None,
    "domain": None,
    "query": {},
    "source_order": [],
    "sources_used": [],
    "count": 0,
    "results": [],
    "warnings": [],
}

OUTPUT_MODE = "json"


def _json_dumps(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _emit(payload: Dict[str, Any], exit_code: int = 0) -> None:
    _print_response(payload, OUTPUT_MODE)
    raise SystemExit(exit_code)


def _print_response(payload: Dict[str, Any], output: str) -> None:
    if output == "rich-inline":
        from console_render import render_response

        render_response(payload)
        return
    if output in {"rich", "rich-window"}:
        from console_render.window_launcher import open_rich_window

        payload_path = open_rich_window(payload, TOOLS_ROOT)
        print(f"rich_window_opened payload={payload_path}")
        return
    print(_json_dumps(payload))


def _base_response(command: Optional[str], domain: Optional[str], query: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    response = dict(COMMON_KEYS)
    response["command"] = command
    response["domain"] = domain
    response["query"] = query or {}
    return response


def _error_response(command: Optional[str], domain: Optional[str], warning: str, error: Optional[str] = None) -> Dict[str, Any]:
    response = _base_response(command, domain, {})
    response["ok"] = False
    response["warnings"] = [warning]
    if error:
        response["error"] = error
    return response


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # pragma: no cover - argparse integration
        _emit(_error_response("search", "multi", f"argument_error:{message}"), exit_code=2)


def _truncate(value: str, limit: int = 1000) -> str:
    if len(value) <= limit:
        return value
    return value[:limit].rstrip() + "..."


def _extract_output(args: List[str]) -> Tuple[str, List[str], Optional[str]]:
    output = "json"
    cleaned: List[str] = []
    index = 0
    while index < len(args):
        value = args[index]
        if value == "--output":
            if index + 1 >= len(args):
                return output, cleaned, "missing_output_value"
            output = args[index + 1]
            index += 2
            continue
        if value.startswith("--output="):
            output = value.split("=", 1)[1]
            index += 1
            continue
        cleaned.append(value)
        index += 1

    if output not in {"json", "rich", "rich-window", "rich-inline"}:
        return output, cleaned, f"invalid_output:{output}"
    return output, cleaned, None


def _normalize_response(payload: Dict[str, Any], domain: str, command: Optional[str]) -> Dict[str, Any]:
    response = dict(COMMON_KEYS)
    response.update(payload)
    response["domain"] = domain
    response["command"] = response.get("command") or command
    response["query"] = response.get("query") or {}
    response["sources_used"] = response.get("sources_used") or []
    response["results"] = response.get("results") or []
    response["warnings"] = response.get("warnings") or []
    response["count"] = len(response["results"])
    return response


def _run_domain(domain: str, wrapper_args: List[str]) -> Dict[str, Any]:
    command = wrapper_args[0] if wrapper_args else None
    wrapper_path = DOMAINS.get(domain)
    if wrapper_path is None:
        return _error_response(command, "desconocido", "unknown_domain")
    if not wrapper_path.exists():
        return _error_response(command, domain, "missing_wrapper", str(wrapper_path))

    completed = subprocess.run(
        [sys.executable, str(wrapper_path), *wrapper_args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    stdout = completed.stdout.strip()
    stderr = completed.stderr.strip()
    if not stdout:
        return _error_response(command, domain, "wrapper_failed", _truncate(stderr))

    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return _error_response(command, domain, "invalid_wrapper_json", _truncate(stdout or stderr))

    response = _normalize_response(payload, domain, command)
    if completed.returncode != 0 and response.get("ok") is not False:
        response["ok"] = False
        response["warnings"].append("wrapper_failed")
        if stderr:
            response["error"] = _truncate(stderr)
    return response


def _pick_title(domain: str, result: Dict[str, Any]) -> str:
    if domain == "conocimiento":
        return str(result.get("title") or result.get("path") or result.get("id") or "")
    if domain == "registro":
        return str(result.get("summary") or result.get("title") or result.get("id") or "")
    if domain == "inventario-operativo":
        return str(result.get("name") or result.get("title") or result.get("id") or "")

    record = result.get("record") or {}
    for key in ("titulo_seccion", "titulo", "resumen_constructivo", "codigo", "referencia"):
        value = record.get(key)
        if value:
            return str(value)
    return str(result.get("doc_key") or result.get("dataset") or "")


def _pick_path(domain: str, result: Dict[str, Any]) -> str:
    if domain == "conocimiento":
        return str(result.get("path") or result.get("id") or "")
    if domain == "registro":
        return str(result.get("id") or "")
    if domain == "inventario-operativo":
        return str(result.get("location") or result.get("id") or "")
    return str(result.get("doc_key") or result.get("source_idml") or "")


def _pick_preview(domain: str, result: Dict[str, Any]) -> str:
    if domain == "conocimiento":
        return str(result.get("summary") or result.get("preview") or "")
    if domain == "registro":
        return str(result.get("preview") or result.get("detail") or result.get("summary") or "")
    if domain == "inventario-operativo":
        return str(result.get("preview") or result.get("description") or result.get("location") or "")

    record = result.get("record") or {}
    for key in ("preview", "resumen_constructivo", "search_text", "descripcion", "texto"):
        value = record.get(key)
        if value:
            return str(value)
    return str(result.get("doc_key") or "")


def _flatten_result(domain: str, result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "domain": domain,
        "source": result.get("source"),
        "title": _pick_title(domain, result),
        "path": _pick_path(domain, result),
        "preview": _pick_preview(domain, result),
        "record": result,
    }


def _parse_aggregate(argv: List[str]) -> argparse.Namespace:
    parser = JsonArgumentParser(description="Busqueda multidominio")
    parser.add_argument("command", choices=["search"])
    parser.add_argument("--text", required=True)
    parser.add_argument("--domains", default="conocimiento,catalogo")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--root", default=None, help="Root alternativo para el dominio conocimiento")
    parser.add_argument("--registro-db-path", default=None, help="SQLite alternativo para el dominio registro")
    parser.add_argument("--inventario-db-path", default=None, help="SQLite alternativo para inventario-operativo")
    parser.add_argument("--project", default=None, help="Filtro de proyecto para registro")
    parser.add_argument("--category", default=None, help="Filtro de categoria para registro")
    parser.add_argument("--result", default=None, help="Filtro de resultado para registro")
    parser.add_argument("--tag", default=None, help="Filtro de tag para registro")
    parser.add_argument("--pending", default=None, help="Filtro de pendiente para registro")
    parser.add_argument("--since", default=None, help="Filtro timestamp desde para registro")
    parser.add_argument("--until", default=None, help="Filtro timestamp hasta para registro")
    parser.add_argument("--kind", default=None, help="Filtro de tipo para inventario-operativo")
    parser.add_argument("--host", default=None, help="Filtro de host para inventario-operativo")
    parser.add_argument("--status", default=None, help="Filtro de estado para inventario-operativo")
    parser.add_argument("--compact", action="store_true", help="Salida compacta para dominios que la soporten")
    return parser.parse_args(argv)


def _run_aggregate_search(argv: List[str]) -> Dict[str, Any]:
    args = _parse_aggregate(argv)
    domains = [item.strip() for item in args.domains.split(",") if item.strip()]
    limit = max(0, args.limit)
    response = _base_response(
        "search",
        "multi",
        {"text": args.text, "domains": domains, "limit": limit},
    )
    response["source_order"] = domains

    results: List[Dict[str, Any]] = []
    ok_states: List[bool] = []
    for domain in domains:
        if domain == "conocimiento":
            domain_args = ["search", "--text", args.text, "--limit", str(limit)]
            if args.root:
                domain_args.extend(["--root", args.root])
            domain_response = _run_domain(domain, domain_args)
        elif domain == "registro":
            domain_args = ["search", "--text", args.text, "--limit", str(limit)]
            if args.registro_db_path:
                domain_args.extend(["--db-path", args.registro_db_path])
            for option_name in ("project", "category", "result", "tag", "pending", "since", "until"):
                value = getattr(args, option_name)
                if value:
                    domain_args.extend([f"--{option_name.replace('_', '-')}", value])
            if args.compact:
                domain_args.append("--compact")
            domain_response = _run_domain(domain, domain_args)
        elif domain == "catalogo":
            domain_response = _run_domain(
                domain,
                ["search", "--dataset", "auto", "--text", args.text, "--limit", str(limit)],
            )
        elif domain == "inventario-operativo":
            domain_args = ["search", "--text", args.text, "--limit", str(limit)]
            if args.inventario_db_path:
                domain_args.extend(["--db-path", args.inventario_db_path])
            for option_name in ("kind", "host", "status", "tag"):
                value = getattr(args, option_name)
                if value:
                    domain_args.extend([f"--{option_name}", value])
            if args.compact:
                domain_args.append("--compact")
            domain_response = _run_domain(domain, domain_args)
        else:
            response["warnings"].append(f"unknown_domain:{domain}")
            ok_states.append(False)
            continue

        ok_states.append(bool(domain_response.get("ok")))
        for warning in domain_response.get("warnings") or []:
            response["warnings"].append(f"{domain}:{warning}")
        for item in domain_response.get("results") or []:
            results.append(_flatten_result(domain, item))

    response["results"] = results
    response["count"] = len(results)
    response["sources_used"] = sorted({str(item.get("source")) for item in results if item.get("source")})
    response["ok"] = any(ok_states) if ok_states else False
    return response


def main(argv: Optional[List[str]] = None) -> None:
    global OUTPUT_MODE

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    raw_args = list(sys.argv[1:] if argv is None else argv)
    output, args, output_error = _extract_output(raw_args)
    if output_error:
        _emit(_error_response(None, None, output_error), exit_code=2)
    OUTPUT_MODE = output

    if not args:
        _emit(_error_response(None, None, "missing_domain_or_command"), exit_code=2)

    first = args[0]
    if first == "search":
        response = _run_aggregate_search(args)
        _print_response(response, output)
        raise SystemExit(0 if response.get("ok") else 1)

    domain = first
    wrapper_args = args[1:]
    if domain not in DOMAINS:
        command = wrapper_args[0] if wrapper_args else None
        _emit(_error_response(command, "desconocido", "unknown_domain"), exit_code=1)
    if not wrapper_args:
        _emit(_error_response(None, domain, "missing_command"), exit_code=2)

    response = _run_domain(domain, wrapper_args)
    _print_response(response, output)
    raise SystemExit(0 if response.get("ok") else 1)


if __name__ == "__main__":
    main()
