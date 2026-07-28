from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path


TOOLS_ROOT = Path(__file__).resolve().parents[1]
REGISTRO_WRAPPER = TOOLS_ROOT / "registro_actividad" / "registro_wrapper.py"
EMPRESA_CLI = TOOLS_ROOT / "empresa_llm" / "empresa_cli.py"


def _run(command: list[str]) -> dict:
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert completed.stdout, completed.stderr
    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    return payload


def _create_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute(
        """
        create table activities (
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
            notion_status text not null default 'pending',
            notion_page_id text,
            notion_last_error text,
            notion_attempts integer not null default 0,
            notion_synced_at text,
            created_at text not null,
            updated_at text not null
        )
        """
    )
    rows = [
        {
            "id": "a1",
            "timestamp": "2026-06-25T09:00:00+02:00",
            "project": "procesaCatalogo",
            "category": "code",
            "summary": "Creado wrapper de registro",
            "detail": "Se expone el registro de actividad por JSON para consultas LLM.",
            "validation": "Tests de wrapper pasados.",
            "result": "ok",
            "files_json": json.dumps(["tools/registro_actividad/registro_wrapper.py"]),
            "sql_objects_json": json.dumps([]),
            "db_targets_json": json.dumps([]),
            "pending_json": json.dumps([]),
            "tags_json": json.dumps(["llm-wrapper", "registro"]),
            "origin": "codex",
            "context_root": "D:/repo",
            "notion_status": "pending",
            "notion_page_id": "hidden-page",
            "notion_last_error": "hidden-error",
            "notion_attempts": 2,
            "notion_synced_at": None,
            "created_at": "2026-06-25T09:00:00+02:00",
            "updated_at": "2026-06-25T09:00:00+02:00",
        },
        {
            "id": "a2",
            "timestamp": "2026-06-24T10:00:00+02:00",
            "project": "webInterna",
            "category": "sql",
            "summary": "Validado montaje por puesto",
            "detail": "La consulta usa RegistroMueblesPrensas y puesto FotoP1.",
            "validation": "Consulta SQL real revisada.",
            "result": "warning",
            "files_json": json.dumps(["Default.aspx.cs"]),
            "sql_objects_json": json.dumps(["dbo.RegistroMueblesPrensas"]),
            "db_targets_json": json.dumps(["Totales"]),
            "pending_json": json.dumps(["Validacion visual"]),
            "tags_json": json.dumps(["gestion-montaje"]),
            "origin": "codex",
            "context_root": "C:/webInterna",
            "notion_status": "synced",
            "notion_page_id": "hidden-page-2",
            "notion_last_error": None,
            "notion_attempts": 0,
            "notion_synced_at": "2026-06-24T10:05:00+02:00",
            "created_at": "2026-06-24T10:00:00+02:00",
            "updated_at": "2026-06-24T10:00:00+02:00",
        },
    ]
    columns = list(rows[0])
    placeholders = ",".join("?" for _ in columns)
    conn.executemany(
        f"insert into activities ({','.join(columns)}) values ({placeholders})",
        [[row[column] for column in columns] for row in rows],
    )
    conn.commit()
    conn.close()


def test_registro_info_latest_search_and_get(tmp_path: Path) -> None:
    db_path = tmp_path / "registro.sqlite3"
    _create_db(db_path)

    info = _run([sys.executable, str(REGISTRO_WRAPPER), "info", "--db-path", str(db_path)])
    assert info["ok"] is True
    assert info["domain"] == "registro"
    assert info["count"] == 1
    assert info["results"][0]["record"]["activities_count"] == 2
    assert info["results"][0]["record"]["categories"] == {"code": 1, "sql": 1}

    latest = _run([sys.executable, str(REGISTRO_WRAPPER), "latest", "--db-path", str(db_path), "--limit", "2"])
    assert latest["count"] == 2
    assert [item["id"] for item in latest["results"]] == ["a1", "a2"]
    assert latest["results"][0]["tags"] == ["llm-wrapper", "registro"]
    assert latest["overview"]["projects"] == {"procesaCatalogo": 1, "webInterna": 1}
    assert latest["overview"]["pending_count"] == 1
    assert "notion_status" not in latest["results"][0]
    assert "notion_page_id" not in latest["results"][0]
    assert "notion_last_error" not in latest["results"][0]

    search = _run(
        [
            sys.executable,
            str(REGISTRO_WRAPPER),
            "search",
            "--db-path",
            str(db_path),
            "--text",
            "RegistroMueblesPrensas",
            "--limit",
            "5",
        ]
    )
    assert search["count"] == 1
    assert search["results"][0]["id"] == "a2"
    assert search["results"][0]["sql_objects"] == ["dbo.RegistroMueblesPrensas"]

    get_response = _run([sys.executable, str(REGISTRO_WRAPPER), "get", "--db-path", str(db_path), "--id", "a1"])
    assert get_response["count"] == 1
    assert get_response["results"][0]["summary"] == "Creado wrapper de registro"


def test_registro_filters_and_compact_output(tmp_path: Path) -> None:
    db_path = tmp_path / "registro.sqlite3"
    _create_db(db_path)

    filtered = _run(
        [
            sys.executable,
            str(REGISTRO_WRAPPER),
            "latest",
            "--db-path",
            str(db_path),
            "--project",
            "webInterna",
            "--category",
            "sql",
            "--result",
            "warning",
            "--tag",
            "gestion-montaje",
            "--pending",
            "visual",
            "--since",
            "2026-06-01",
            "--until",
            "2026-06-30",
            "--limit",
            "10",
            "--compact",
        ]
    )
    assert filtered["count"] == 1
    assert filtered["query"]["filters"]["project"] == "webInterna"
    assert filtered["results"][0]["id"] == "a2"
    assert filtered["results"][0]["pending"] == ["Validacion visual"]
    assert "detail" not in filtered["results"][0]
    assert "record" not in filtered["results"][0]


def test_registro_add_creates_local_entry_without_notion_fields(tmp_path: Path) -> None:
    db_path = tmp_path / "registro.sqlite3"

    added = _run(
        [
            sys.executable,
            str(REGISTRO_WRAPPER),
            "add",
            "--db-path",
            str(db_path),
            "--project",
            "procesaCatalogo",
            "--project-path",
            str(TOOLS_ROOT),
            "--category",
            "documentation",
            "--summary",
            "Registrada actividad desde wrapper",
            "--detail",
            "Alta local con contrato JSON.",
            "--validation",
            "Prueba unitaria.",
            "--result",
            "ok",
            "--file",
            "tools/registro_actividad/registro_wrapper.py",
            "--sql-object",
            "dbo.Tabla",
            "--db-target",
            "Totales",
            "--pending",
            "Revisar documentacion",
            "--tag",
            "registro",
        ]
    )

    assert added["ok"] is True
    assert added["command"] == "add"
    assert added["domain"] == "registro"
    assert added["count"] == 1
    item = added["results"][0]
    assert item["project"] == "procesaCatalogo"
    assert item["category"] == "documentation"
    assert item["summary"] == "Registrada actividad desde wrapper"
    assert item["files"] == ["tools/registro_actividad/registro_wrapper.py"]
    assert item["sql_objects"] == ["dbo.Tabla"]
    assert item["db_targets"] == ["Totales"]
    assert item["pending"] == ["Revisar documentacion"]
    assert item["tags"] == ["registro"]
    assert "notion_status" not in item
    assert "notion_attempts" not in item["record"]

    fetched = _run([sys.executable, str(REGISTRO_WRAPPER), "get", "--db-path", str(db_path), "--id", item["id"]])
    assert fetched["count"] == 1
    assert fetched["results"][0]["summary"] == "Registrada actividad desde wrapper"


def test_registro_add_rejects_invalid_values(tmp_path: Path) -> None:
    db_path = tmp_path / "registro.sqlite3"
    completed = subprocess.run(
        [
            sys.executable,
            str(REGISTRO_WRAPPER),
            "add",
            "--db-path",
            str(db_path),
            "--category",
            "mala",
            "--summary",
            "No se crea",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    payload = json.loads(completed.stdout)
    assert completed.returncode != 0
    assert payload["ok"] is False
    assert "argument_error" in payload["error"]


def test_registro_missing_db_is_success(tmp_path: Path) -> None:
    missing = tmp_path / "missing.sqlite3"
    payload = _run([sys.executable, str(REGISTRO_WRAPPER), "latest", "--db-path", str(missing)])
    assert payload["ok"] is True
    assert payload["count"] == 0
    assert payload["results"] == []
    assert payload["warnings"] == ["missing_db"]


def test_empresa_cli_routes_registro_and_aggregate(tmp_path: Path) -> None:
    db_path = tmp_path / "registro.sqlite3"
    _create_db(db_path)

    routed = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "registro",
            "latest",
            "--db-path",
            str(db_path),
            "--limit",
            "1",
        ]
    )
    assert routed["ok"] is True
    assert routed["domain"] == "registro"
    assert routed["count"] == 1

    added = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "registro",
            "add",
            "--db-path",
            str(db_path),
            "--project",
            "procesaCatalogo",
            "--category",
            "documentation",
            "--summary",
            "Alta desde empresa_cli",
        ]
    )
    assert added["ok"] is True
    assert added["domain"] == "registro"
    assert added["command"] == "add"
    assert added["results"][0]["summary"] == "Alta desde empresa_cli"
    assert "notion_status" not in added["results"][0]

    aggregate = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "search",
            "--text",
            "llm-wrapper",
            "--domains",
            "registro",
            "--limit",
            "5",
            "--registro-db-path",
            str(db_path),
            "--project",
            "procesaCatalogo",
            "--compact",
        ]
    )
    assert aggregate["ok"] is True
    assert aggregate["domain"] == "multi"
    assert aggregate["count"] == 1
    assert aggregate["results"][0]["domain"] == "registro"
