from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest


TOOLS_ROOT = Path(__file__).resolve().parents[1]
if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

from empresa_llm import empresa_cli as cli


SOURCES = {
    "inventario-operativo": "inventario_operativo",
    "conocimiento": "conocimiento_empresa",
    "registro": "registro_actividad",
}


def _response(domain: str, results=None, *, ok: bool = True, warnings=None) -> dict:
    items = list(results or [])
    source = SOURCES[domain]
    return {
        "ok": ok,
        "command": "search",
        "domain": domain,
        "query": {},
        "source_order": [source],
        "sources_used": [source] if items else [],
        "count": len(items),
        "results": items,
        "warnings": list(warnings or []),
    }


def test_context_builds_structured_anchors_and_explicit_relations(monkeypatch) -> None:
    inventory = {
        "id": "asset-1",
        "source": SOURCES["inventario-operativo"],
        "name": "ApiTotales",
        "source_project": "webInterna",
        "host": "servidor02",
        "dependencies": ["redis"],
    }
    knowledge = {
        "id": "sistemas/api.md",
        "source": SOURCES["conocimiento"],
        "title": "Conocimiento ApiTotales",
        "path": "sistemas/api.md",
    }
    activity = {
        "id": "activity-1",
        "source": SOURCES["registro"],
        "project": "webInterna",
        "summary": "Cambio SQL",
        "timestamp": "2026-09-02T10:00:00+02:00",
        "db_targets": ["Totales"],
        "sql_objects": ["dbo.Tabla"],
    }
    calls: list[tuple[str, tuple[str, ...]]] = []

    def fake_run_domain(domain: str, args: list[str]) -> dict:
        calls.append((domain, tuple(args)))
        if args[2] == "seed":
            results = {
                "inventario-operativo": [inventory],
                "conocimiento": [knowledge],
                "registro": [activity],
            }[domain]
            return _response(domain, results)
        return _response(domain)

    monkeypatch.setattr(cli, "_run_domain", fake_run_domain)
    payload = cli._run_context(["context", "--text", "seed", "--limit", "5"])

    assert payload["ok"] is True
    assert payload["query"] == {"text": "seed", "limit": 5}
    assert payload["source_order"] == list(cli.CONTEXT_DOMAINS)
    assert payload["sources_used"] == ["inventario_operativo", "conocimiento_empresa", "registro_actividad"]
    assert [(item["value"], item["kind"], item["priority"]) for item in payload["context"]["anchors"]] == [
        ("ApiTotales", "asset", 100),
        ("webInterna", "project", 95),
        ("Conocimiento ApiTotales", "knowledge_title", 80),
        ("servidor02", "host", 70),
        ("redis", "dependency", 60),
    ]
    assert {
        (item["source"], item["relation"], item["target"])
        for item in payload["context"]["relations"]
    } == {
        ("webInterna", "has_asset", "ApiTotales"),
        ("ApiTotales", "runs_on", "servidor02"),
        ("ApiTotales", "depends_on", "redis"),
        ("webInterna", "uses_db_target", "Totales"),
        ("webInterna", "touches_sql_object", "dbo.Tabla"),
    }
    assert len(calls) == 3 + cli.MAX_CONTEXT_ANCHORS * 3
    assert all(call[0] in cli.CONTEXT_DOMAINS for call in calls)
    assert all(call[1][-3:-1] == ("--limit", "5") for call in calls[:3])
    assert all(
        call[1][-3:-1] == ("--limit", str(cli.CONTEXT_EXPANSION_LIMIT))
        for call in calls[3:]
    )
    assert all(call[1][-1] == "--compact" for call in calls)
    assert all(
        {"source", "relation", "target", "evidence_domain", "evidence_id"} == set(relation)
        for relation in payload["context"]["relations"]
    )


def test_context_deduplicates_seed_and_multi_anchor_expansion_without_recursing(monkeypatch) -> None:
    inventory = {
        "id": "asset-1",
        "source": SOURCES["inventario-operativo"],
        "name": "AnchorA",
        "source_project": "AnchorB",
        "host": "",
        "dependencies": [],
    }
    seed_activity = {
        "id": "activity-seed",
        "source": SOURCES["registro"],
        "project": "AnchorB",
        "summary": "Seed",
        "db_targets": [],
        "sql_objects": [],
    }
    expanded_activity = {
        "id": "activity-expanded",
        "source": SOURCES["registro"],
        "project": "NeverSearch",
        "summary": "Expansion",
        "db_targets": [],
        "sql_objects": [],
    }
    searched_texts: list[str] = []
    called_domains: list[str] = []

    def fake_run_domain(domain: str, args: list[str]) -> dict:
        text = args[2]
        searched_texts.append(text)
        called_domains.append(domain)
        if text == "seed":
            results = {
                "inventario-operativo": [inventory],
                "conocimiento": [],
                "registro": [seed_activity],
            }[domain]
            return _response(domain, results)
        if domain == "registro" and text in {"AnchorA", "AnchorB"}:
            return _response(domain, [seed_activity, expanded_activity])
        return _response(domain)

    monkeypatch.setattr(cli, "_run_domain", fake_run_domain)
    payload = cli._run_context(["context", "--text", "seed"])

    by_id = {item["record"]["id"]: item for item in payload["results"]}
    assert list(by_id) == ["asset-1", "activity-seed", "activity-expanded"]
    assert by_id["activity-seed"]["stage"] == "seed"
    assert by_id["activity-seed"]["matched_anchors"] == ["AnchorA", "AnchorB"]
    assert by_id["activity-expanded"]["stage"] == "expansion"
    assert by_id["activity-expanded"]["matched_anchors"] == ["AnchorA", "AnchorB"]
    assert searched_texts.count("seed") == 3
    assert "NeverSearch" not in searched_texts
    assert set(called_domains) == set(cli.CONTEXT_DOMAINS)
    assert not ({"catalogo", "archivos", "sqlserver"} & set(called_domains))


def test_context_tolerates_one_failed_domain(monkeypatch) -> None:
    def fake_run_domain(domain: str, args: list[str]) -> dict:
        if domain == "inventario-operativo":
            return _response(domain, ok=False, warnings=["db_unavailable"])
        return _response(domain)

    monkeypatch.setattr(cli, "_run_domain", fake_run_domain)
    payload = cli._run_context(["context", "--text", "seed"])

    assert payload["ok"] is True
    assert payload["count"] == 0
    assert payload["warnings"] == ["inventario-operativo:db_unavailable"]


def test_context_is_false_when_all_domains_fail(monkeypatch) -> None:
    monkeypatch.setattr(
        cli,
        "_run_domain",
        lambda domain, args: _response(domain, ok=False, warnings=["unavailable"]),
    )

    payload = cli._run_context(["context", "--text", "seed"])

    assert payload["ok"] is False
    assert payload["count"] == 0
    assert payload["context"] == {"anchors": [], "relations": []}
    assert payload["warnings"] == [
        "inventario-operativo:unavailable",
        "conocimiento:unavailable",
        "registro:unavailable",
    ]


def test_context_is_exactly_deterministic_for_equal_inputs(monkeypatch) -> None:
    inventory = {
        "id": "asset-1",
        "source": SOURCES["inventario-operativo"],
        "name": "ApiTotales",
        "source_project": "webInterna",
        "host": "server02",
        "dependencies": ["redis"],
    }

    def fake_run_domain(domain: str, args: list[str]) -> dict:
        results = [inventory] if domain == "inventario-operativo" and args[2] == "seed" else []
        return copy.deepcopy(_response(domain, results))

    monkeypatch.setattr(cli, "_run_domain", fake_run_domain)
    first = cli._run_context(["context", "--text", "seed", "--limit", "2"])
    second = cli._run_context(["context", "--text", "seed", "--limit", "2"])

    assert first == second


def test_response_budget_truncates_large_multi_result_payload() -> None:
    payload = cli._base_response("search", "conocimiento", {})
    payload["results"] = [
        {"id": str(index), "summary": "x" * 900}
        for index in range(5)
    ]
    payload["count"] = len(payload["results"])

    prepared = cli._prepare_response(payload, cli.time.perf_counter(), max_bytes=1800)

    assert prepared["count"] < 5
    assert prepared["execution"]["total_count"] == 5
    assert prepared["execution"]["returned_count"] == prepared["count"]
    assert prepared["execution"]["truncated"] is True
    assert prepared["execution"]["output_bytes"] > 0
    assert prepared["execution"]["output_bytes"] <= 1800
    assert any(warning.startswith("response_truncated:") for warning in prepared["warnings"])


def test_context_argument_error_reports_context_contract(capsys) -> None:
    cli.OUTPUT_MODE = "json"
    with pytest.raises(SystemExit) as exc_info:
        cli._parse_context(["context"])

    payload = json.loads(capsys.readouterr().out)
    assert exc_info.value.code == 2
    assert payload["ok"] is False
    assert payload["command"] == "context"
    assert payload["domain"] == "multi"
    assert payload["warnings"][0].startswith("argument_error:")


def test_context_anchor_filter_rejects_urls_paths_and_placeholders() -> None:
    assert cli._is_usable_anchor("ApiTotales") is True
    assert cli._is_usable_anchor("dbo.Tabla") is True
    assert cli._is_usable_anchor("https://internal.example") is False
    assert cli._is_usable_anchor(r"C:\repo\file.cs") is False
    assert cli._is_usable_anchor("folder/file.cs") is False
    assert cli._is_usable_anchor("unknown") is False
    assert cli._is_usable_anchor("ab") is False


def test_context_fallback_identity_uses_documented_stable_fields() -> None:
    knowledge = {"path": "sistemas/test.md", "title": "Test"}
    inventory = {"name": "Api", "host": "server", "location": "path", "entrypoint": "run"}
    activity = {"timestamp": "2026-09-02", "project": "web", "summary": "Change"}

    assert cli._record_id("conocimiento", knowledge) == "fallback:conocimiento:sistemas/test.md|Test"
    assert cli._record_id("inventario-operativo", inventory) == (
        "fallback:inventario-operativo:Api|server|path|run"
    )
    assert cli._record_id("registro", activity) == "fallback:registro:2026-09-02|web|Change"


def test_existing_aggregate_search_contract_is_unchanged(monkeypatch) -> None:
    knowledge = {
        "id": "sistemas/test.md",
        "source": SOURCES["conocimiento"],
        "title": "Test",
        "path": "sistemas/test.md",
        "preview": "Preview",
    }
    monkeypatch.setattr(cli, "_run_domain", lambda domain, args: _response(domain, [knowledge]))

    payload = cli._run_aggregate_search(
        ["search", "--text", "test", "--domains", "conocimiento", "--limit", "1"]
    )

    assert payload["ok"] is True
    assert payload["command"] == "search"
    assert payload["domain"] == "multi"
    assert payload["count"] == 1
    assert payload["results"][0]["domain"] == "conocimiento"
    assert "stage" not in payload["results"][0]
    assert "context" not in payload
