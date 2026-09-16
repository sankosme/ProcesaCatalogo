from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path


TOOLS_ROOT = Path(__file__).resolve().parents[1]
PERSONAL_WRAPPER = TOOLS_ROOT / "personal_llm" / "personal_wrapper.py"
EMPRESA_CLI = TOOLS_ROOT / "empresa_llm" / "empresa_cli.py"


def _run_any(command: list[str]) -> tuple[int, dict]:
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert completed.stdout, completed.stderr
    return completed.returncode, json.loads(completed.stdout)


def _run(command: list[str]) -> dict:
    code, payload = _run_any(command)
    assert code == 0, payload
    return payload


def _add(
    db_path: Path,
    *,
    item_id: str,
    title: str,
    timestamp: str,
    data: dict | None = None,
    tags: list[str] | None = None,
) -> dict:
    command = [
        sys.executable,
        str(PERSONAL_WRAPPER),
        "add",
        "--db-path",
        str(db_path),
        "--id",
        item_id,
        "--category",
        "recetas",
        "--title",
        title,
        "--summary",
        "Receta probada",
        "--data-json",
        json.dumps(data or {}, ensure_ascii=False),
        "--source",
        "test",
        "--timestamp",
        timestamp,
    ]
    for tag in tags or []:
        command.extend(["--tag", tag])
    return _run(command)


def test_info_missing_db_does_not_create_it(tmp_path: Path) -> None:
    db_path = tmp_path / "missing" / "personal.sqlite3"

    payload = _run(
        [sys.executable, str(PERSONAL_WRAPPER), "info", "--db-path", str(db_path)]
    )

    assert payload["ok"] is True
    assert payload["domain"] == "personal"
    assert payload["warnings"] == ["missing_db"]
    assert payload["results"][0]["record"]["exists"] is False
    assert payload["results"][0]["record"]["entries_count"] == 0
    assert not db_path.exists()


def test_add_creates_sync_friendly_sqlite_and_returns_structured_data(tmp_path: Path) -> None:
    db_path = tmp_path / "personal.sqlite3"
    added = _add(
        db_path,
        item_id="recipe-1",
        title="Papilla de patata y pollo",
        timestamp="2026-09-01",
        data={"ingredientes": {"pechuga_pollo_g": 70}},
        tags=["papilla", "pollo", "papilla"],
    )

    assert added["action"] == "created"
    assert added["results"][0]["id"] == "recipe-1"
    assert added["results"][0]["source"] == "personal"
    assert added["results"][0]["origin"] == "test"
    assert added["results"][0]["data"]["ingredientes"]["pechuga_pollo_g"] == 70
    assert added["results"][0]["tags"] == ["papilla", "pollo"]
    assert not db_path.with_name(db_path.name + "-wal").exists()
    conn = sqlite3.connect(db_path)
    assert conn.execute("pragma journal_mode").fetchone()[0] == "delete"
    assert conn.execute("select count(*) from personal_entries").fetchone()[0] == 1
    conn.close()


def test_add_rejects_invalid_json_duplicate_and_secret_like_data(tmp_path: Path) -> None:
    db_path = tmp_path / "personal.sqlite3"

    code, invalid = _run_any(
        [
            sys.executable,
            str(PERSONAL_WRAPPER),
            "add",
            "--db-path",
            str(db_path),
            "--category",
            "notas",
            "--title",
            "Invalido",
            "--data-json",
            "[]",
        ]
    )
    assert code == 1
    assert invalid["warnings"] == ["data_json_must_be_object"]

    _add(db_path, item_id="same-id", title="Valida", timestamp="2026-09-01")
    code, duplicate = _run_any(
        [
            sys.executable,
            str(PERSONAL_WRAPPER),
            "add",
            "--db-path",
            str(db_path),
            "--id",
            "same-id",
            "--category",
            "notas",
            "--title",
            "Duplicada",
        ]
    )
    assert code == 1
    assert duplicate["warnings"] == ["already_exists"]

    code, secret = _run_any(
        [
            sys.executable,
            str(PERSONAL_WRAPPER),
            "add",
            "--db-path",
            str(db_path),
            "--category",
            "notas",
            "--title",
            "No guardar",
            "--data-json",
            json.dumps({"token": "abc123"}),
        ]
    )
    assert code == 1
    assert secret["warnings"] == ["secret_like_value_detected"]
    assert "abc123" not in json.dumps(secret)


def test_latest_search_filters_compact_and_get(tmp_path: Path) -> None:
    db_path = tmp_path / "personal.sqlite3"
    _add(
        db_path,
        item_id="older",
        title="Papilla de patata",
        timestamp="2026-09-01",
        data={"ingredientes": {"pollo": 70, "pimiento_rojo": 100}},
        tags=["papilla", "verduras"],
    )
    _add(
        db_path,
        item_id="newer",
        title="Arroz con verduras",
        timestamp="2026-09-02T12:00:00+02:00",
        data={"ingredientes": {"arroz": 200}},
        tags=["arroz"],
    )

    latest = _run(
        [
            sys.executable,
            str(PERSONAL_WRAPPER),
            "latest",
            "--db-path",
            str(db_path),
            "--limit",
            "2",
        ]
    )
    assert [item["id"] for item in latest["results"]] == ["newer", "older"]

    search = _run(
        [
            sys.executable,
            str(PERSONAL_WRAPPER),
            "search",
            "--db-path",
            str(db_path),
            "--text",
            "papilla pollo",
            "--category",
            "recetas",
            "--tag",
            "verduras",
            "--since",
            "2026-09-01",
            "--until",
            "2026-09-01",
            "--compact",
        ]
    )
    assert search["count"] == 1
    assert search["results"][0]["id"] == "older"
    assert search["results"][0]["score"] > 0
    assert "data" not in search["results"][0]

    fetched = _run(
        [sys.executable, str(PERSONAL_WRAPPER), "get", "--db-path", str(db_path), "--id", "older"]
    )
    assert fetched["results"][0]["data"]["ingredientes"]["pimiento_rojo"] == 100


def test_empresa_cli_routes_personal_and_aggregate(tmp_path: Path) -> None:
    db_path = tmp_path / "personal.sqlite3"
    _add(
        db_path,
        item_id="recipe-cli",
        title="Papilla con pollo",
        timestamp="2026-09-01",
        data={"resultado": "espectacular"},
    )

    routed = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "personal",
            "get",
            "--db-path",
            str(db_path),
            "--id",
            "recipe-cli",
        ]
    )
    assert routed["domain"] == "personal"
    assert routed["results"][0]["title"] == "Papilla con pollo"

    aggregate = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "search",
            "--text",
            "papilla espectacular",
            "--domains",
            "personal",
            "--personal-db-path",
            str(db_path),
            "--limit",
            "5",
        ]
    )
    assert aggregate["ok"] is True
    assert aggregate["count"] == 1
    assert aggregate["results"][0]["domain"] == "personal"
    assert aggregate["results"][0]["path"] == "recipe-cli"
