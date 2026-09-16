"""
CLI comun para consultar dominios LLM locales de empresa.

El orquestador enruta a wrappers independientes y normaliza la salida JSON.
No contiene logica de busqueda de catalogo ni de conocimiento.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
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
    "personal": TOOLS_ROOT / "personal_llm" / "personal_wrapper.py",
    "registro": TOOLS_ROOT / "registro_actividad" / "registro_wrapper.py",
    "sesiones": REPO_ROOT.parent / "VisorCodex" / "sessions_wrapper.py",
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

CONTEXT_DOMAINS = ("inventario-operativo", "conocimiento", "registro")
MAX_CONTEXT_ANCHORS = 5
CONTEXT_EXPANSION_LIMIT = 3
MAX_RESPONSE_BYTES = 128 * 1024
BUDGETED_COMMANDS = {"search", "latest", "context"}

CONTEXT_ANCHOR_FIELDS = {
    "inventario-operativo": (
        ("name", "asset", 100, False),
        ("source_project", "project", 95, False),
        ("host", "host", 70, False),
        ("dependencies", "dependency", 60, True),
    ),
    "conocimiento": (("title", "knowledge_title", 80, False),),
    "registro": (
        ("project", "project", 95, False),
        ("db_targets", "db_target", 60, True),
        ("sql_objects", "sql_object", 55, True),
    ),
}

UNUSABLE_ANCHOR_VALUES = {"n/a", "na", "none", "null", "unknown", "desconocido", "-"}


def _json_dumps(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _response_size(payload: Dict[str, Any]) -> int:
    return len(_json_dumps(payload).encode("utf-8"))


def _append_warning(payload: Dict[str, Any], warning: str) -> None:
    warnings = payload.setdefault("warnings", [])
    if warning not in warnings:
        warnings.append(warning)


def _prepare_response(
    payload: Dict[str, Any],
    started_at: float,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> Dict[str, Any]:
    results = payload.get("results")
    if not isinstance(results, list):
        results = []
        payload["results"] = results

    execution = dict(payload.get("execution") or {})
    existing_total = execution.get("total_count")
    total_count = existing_total if isinstance(existing_total, int) else len(results)
    elapsed_ms = max(0, round((time.perf_counter() - started_at) * 1000))
    execution.setdefault("duration_ms", elapsed_ms)
    execution["orchestrator_duration_ms"] = elapsed_ms
    execution["total_count"] = total_count
    execution["returned_count"] = len(results)
    execution["truncated"] = bool(execution.get("truncated"))
    payload["execution"] = execution

    if payload.get("command") in BUDGETED_COMMANDS and max_bytes > 0:
        original_count = len(results)
        while len(results) > 1 and _response_size(payload) > max_bytes:
            results.pop()
        if len(results) < original_count:
            execution["truncated"] = True
            _append_warning(payload, f"response_truncated:max_bytes={max_bytes}:use_compact_or_reduce_limit")
            while len(results) > 1 and _response_size(payload) > max_bytes:
                results.pop()
            payload["count"] = len(results)
            execution["returned_count"] = len(results)
        elif _response_size(payload) > max_bytes:
            _append_warning(payload, f"response_budget_exceeded:max_bytes={max_bytes}:narrow_query")

    for _ in range(2):
        execution["output_bytes"] = _response_size(payload)
    return payload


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
    def __init__(
        self,
        *args: Any,
        response_command: str = "search",
        response_domain: str = "multi",
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.response_command = response_command
        self.response_domain = response_domain

    def error(self, message: str) -> None:  # pragma: no cover - argparse integration
        _emit(
            _error_response(self.response_command, self.response_domain, f"argument_error:{message}"),
            exit_code=2,
        )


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
    if domain == "personal":
        return str(result.get("title") or result.get("summary") or result.get("id") or "")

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
    if domain == "personal":
        return str(result.get("id") or "")
    return str(result.get("doc_key") or result.get("source_idml") or "")


def _pick_preview(domain: str, result: Dict[str, Any]) -> str:
    if domain == "conocimiento":
        return str(result.get("summary") or result.get("preview") or "")
    if domain == "registro":
        return str(result.get("preview") or result.get("detail") or result.get("summary") or "")
    if domain == "inventario-operativo":
        return str(result.get("preview") or result.get("description") or result.get("location") or "")
    if domain == "personal":
        return str(result.get("preview") or result.get("summary") or result.get("detail") or "")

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


def _clean_context_value(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()


def _is_usable_anchor(value: str) -> bool:
    if len(value) < 3 or len(value) > 80:
        return False
    folded = value.casefold()
    if folded in UNUSABLE_ANCHOR_VALUES:
        return False
    if not any(character.isalnum() for character in value):
        return False
    if re.match(r"^[a-z][a-z0-9+.-]*://", value, flags=re.IGNORECASE) or folded.startswith("www."):
        return False
    if re.match(r"^[a-z]:[\\/]", value, flags=re.IGNORECASE):
        return False
    if value.startswith(("\\\\", "/", "~/", "~\\")) or "/" in value or "\\" in value:
        return False
    return True


def _fallback_record_id(domain: str, result: Dict[str, Any]) -> str:
    fields_by_domain = {
        "conocimiento": ("path", "title"),
        "inventario-operativo": ("name", "host", "location", "entrypoint"),
        "registro": ("timestamp", "project", "summary"),
    }
    fields = fields_by_domain.get(domain, ("source", "title", "path"))
    values = [_clean_context_value(result.get(field)) for field in fields]
    stable_part = "|".join(value for value in values if value)
    return f"fallback:{domain}:{stable_part}"


def _record_id(domain: str, result: Dict[str, Any]) -> str:
    record_id = _clean_context_value(result.get("id"))
    return record_id or _fallback_record_id(domain, result)


def _record_key(domain: str, result: Dict[str, Any]) -> Tuple[str, str]:
    return domain.casefold(), _record_id(domain, result).casefold()


def _extract_context_anchors(seed_results: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    candidates: List[Tuple[int, int, Dict[str, Any]]] = []
    appearance = 0
    for domain in CONTEXT_DOMAINS:
        for result in seed_results.get(domain, []):
            for field, kind, priority, is_list in CONTEXT_ANCHOR_FIELDS[domain]:
                raw_values = result.get(field) if is_list else [result.get(field)]
                if not isinstance(raw_values, list):
                    raw_values = []
                for raw_value in raw_values:
                    value = _clean_context_value(raw_value)
                    current_appearance = appearance
                    appearance += 1
                    if not _is_usable_anchor(value):
                        continue
                    candidates.append(
                        (
                            -priority,
                            current_appearance,
                            {
                                "value": value,
                                "kind": kind,
                                "priority": priority,
                                "origin_domain": domain,
                                "origin_id": _record_id(domain, result),
                            },
                        )
                    )

    selected: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for _, _, anchor in sorted(candidates, key=lambda candidate: (candidate[0], candidate[1])):
        key = anchor["value"].casefold()
        if key in seen:
            continue
        selected.append(anchor)
        seen.add(key)
        if len(selected) >= MAX_CONTEXT_ANCHORS:
            break
    return selected


def _append_unique(values: List[str], value: Any) -> None:
    text = _clean_context_value(value)
    if text and text not in values:
        values.append(text)


def _collect_context_response(
    response: Dict[str, Any],
    domain: str,
    domain_response: Dict[str, Any],
    ok_states: List[bool],
) -> None:
    ok_states.append(bool(domain_response.get("ok")))
    for warning in domain_response.get("warnings") or []:
        response["warnings"].append(f"{domain}:{warning}")
    for source in domain_response.get("sources_used") or []:
        _append_unique(response["sources_used"], source)
    for result in domain_response.get("results") or []:
        if isinstance(result, dict):
            _append_unique(response["sources_used"], result.get("source"))


def _append_matched_anchor(result: Dict[str, Any], anchor: str) -> None:
    folded = anchor.casefold()
    if not any(str(existing).casefold() == folded for existing in result["matched_anchors"]):
        result["matched_anchors"].append(anchor)


def _merge_context_results(
    seed_results: Dict[str, List[Dict[str, Any]]],
    expansion_results: Dict[str, List[Tuple[str, Dict[str, Any]]]],
) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for domain in CONTEXT_DOMAINS:
        for item in seed_results.get(domain, []):
            key = _record_key(domain, item)
            if key in by_key:
                continue
            flattened = _flatten_result(domain, item)
            flattened.update({"stage": "seed", "matched_anchors": []})
            merged.append(flattened)
            by_key[key] = flattened

    for domain in CONTEXT_DOMAINS:
        for anchor, item in expansion_results.get(domain, []):
            key = _record_key(domain, item)
            existing = by_key.get(key)
            if existing is not None:
                _append_matched_anchor(existing, anchor)
                continue
            flattened = _flatten_result(domain, item)
            flattened.update({"stage": "expansion", "matched_anchors": [anchor]})
            merged.append(flattened)
            by_key[key] = flattened

    return merged


def _add_relation(
    relations: List[Dict[str, Any]],
    seen: set[Tuple[str, str, str]],
    source: Any,
    relation: str,
    target: Any,
    evidence_domain: str,
    evidence_id: str,
) -> None:
    clean_source = _clean_context_value(source)
    clean_target = _clean_context_value(target)
    if not clean_source or not clean_target:
        return
    key = (clean_source.casefold(), relation.casefold(), clean_target.casefold())
    if key in seen:
        return
    seen.add(key)
    relations.append(
        {
            "source": clean_source,
            "relation": relation,
            "target": clean_target,
            "evidence_domain": evidence_domain,
            "evidence_id": evidence_id,
        }
    )


def _extract_context_relations(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    relations: List[Dict[str, Any]] = []
    seen: set[Tuple[str, str, str]] = set()
    for result in results:
        domain = str(result.get("domain") or "")
        record = result.get("record")
        if not isinstance(record, dict):
            continue
        evidence_id = _record_id(domain, record)
        if domain == "inventario-operativo":
            name = record.get("name")
            _add_relation(relations, seen, record.get("source_project"), "has_asset", name, domain, evidence_id)
            _add_relation(relations, seen, name, "runs_on", record.get("host"), domain, evidence_id)
            dependencies = record.get("dependencies")
            if isinstance(dependencies, list):
                for dependency in dependencies:
                    _add_relation(relations, seen, name, "depends_on", dependency, domain, evidence_id)
        elif domain == "registro":
            project = record.get("project")
            db_targets = record.get("db_targets")
            if isinstance(db_targets, list):
                for db_target in db_targets:
                    _add_relation(relations, seen, project, "uses_db_target", db_target, domain, evidence_id)
            sql_objects = record.get("sql_objects")
            if isinstance(sql_objects, list):
                for sql_object in sql_objects:
                    _add_relation(relations, seen, project, "touches_sql_object", sql_object, domain, evidence_id)
    return relations


def _parse_aggregate(argv: List[str]) -> argparse.Namespace:
    parser = JsonArgumentParser(description="Busqueda multidominio")
    parser.add_argument("command", choices=["search"])
    parser.add_argument("--text", required=True)
    parser.add_argument("--domains", default="conocimiento,catalogo")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--root", default=None, help="Root alternativo para el dominio conocimiento")
    parser.add_argument("--registro-db-path", default=None, help="SQLite alternativo para el dominio registro")
    parser.add_argument("--inventario-db-path", default=None, help="SQLite alternativo para inventario-operativo")
    parser.add_argument("--personal-db-path", default=None, help="SQLite alternativo para el dominio personal")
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
            if args.compact:
                domain_args.append("--compact")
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
        elif domain == "personal":
            domain_args = ["search", "--text", args.text, "--limit", str(limit)]
            if args.personal_db_path:
                domain_args.extend(["--db-path", args.personal_db_path])
            for option_name in ("category", "tag", "status", "since", "until"):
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


def _parse_context(argv: List[str]) -> argparse.Namespace:
    parser = JsonArgumentParser(
        description="Contexto transversal determinista",
        response_command="context",
        response_domain="multi",
    )
    parser.add_argument("command", choices=["context"])
    parser.add_argument("--text", required=True)
    parser.add_argument("--limit", type=int, default=5)
    return parser.parse_args(argv)


def _run_context(argv: List[str]) -> Dict[str, Any]:
    args = _parse_context(argv)
    limit = max(0, args.limit)
    response = _base_response("context", "multi", {"text": args.text, "limit": limit})
    response["source_order"] = list(CONTEXT_DOMAINS)
    response["sources_used"] = []
    response["results"] = []
    response["warnings"] = []
    response["context"] = {"anchors": [], "relations": []}

    ok_states: List[bool] = []
    seed_results: Dict[str, List[Dict[str, Any]]] = {domain: [] for domain in CONTEXT_DOMAINS}
    for domain in CONTEXT_DOMAINS:
        domain_response = _run_domain(
            domain,
            ["search", "--text", args.text, "--limit", str(limit), "--compact"],
        )
        _collect_context_response(response, domain, domain_response, ok_states)
        seed_results[domain] = [
            item for item in domain_response.get("results") or [] if isinstance(item, dict)
        ]

    anchors = _extract_context_anchors(seed_results)
    expansion_results: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {
        domain: [] for domain in CONTEXT_DOMAINS
    }
    for anchor in anchors:
        anchor_value = anchor["value"]
        for domain in CONTEXT_DOMAINS:
            domain_response = _run_domain(
                domain,
                [
                    "search",
                    "--text",
                    anchor_value,
                    "--limit",
                    str(CONTEXT_EXPANSION_LIMIT),
                    "--compact",
                ],
            )
            _collect_context_response(response, domain, domain_response, ok_states)
            for item in domain_response.get("results") or []:
                if isinstance(item, dict):
                    expansion_results[domain].append((anchor_value, item))

    results = _merge_context_results(seed_results, expansion_results)
    response["results"] = results
    response["count"] = len(results)
    response["context"] = {
        "anchors": anchors,
        "relations": _extract_context_relations(results),
    }
    response["ok"] = any(ok_states) if ok_states else False
    return response


def main(argv: Optional[List[str]] = None) -> None:
    global OUTPUT_MODE

    started_at = time.perf_counter()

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
    if first in {"search", "context"}:
        response = _run_aggregate_search(args) if first == "search" else _run_context(args)
        response = _prepare_response(response, started_at)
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
    response = _prepare_response(response, started_at)
    _print_response(response, output)
    raise SystemExit(0 if response.get("ok") else 1)


if __name__ == "__main__":
    main()
