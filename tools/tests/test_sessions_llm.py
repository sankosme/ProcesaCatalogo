from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


TOOLS_ROOT = Path(__file__).resolve().parents[1]
EMPRESA_CLI = TOOLS_ROOT / "empresa_llm" / "empresa_cli.py"


def _write_fixture(root: Path) -> Path:
    session_id = "session-domain-1"
    turn_id = "turn-domain-1"
    rollout = root / "rollout-domain.jsonl"
    rows = [
        {
            "timestamp": "2026-09-10T08:00:00.000Z",
            "type": "session_meta",
            "payload": {"id": session_id, "cwd": "C:\\repo"},
        },
        {
            "timestamp": "2026-09-10T08:01:00.000Z",
            "type": "event_msg",
            "payload": {
                "type": "item_completed",
                "turn_id": turn_id,
                "item": {
                    "type": "UserMessage",
                    "content": [{"type": "text", "text": "evidencia literal de sesiones"}],
                },
            },
        },
    ]
    rollout.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    manifest = root / "sessions-manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "sessions": [
                    {
                        "account": "principal",
                        "session_id": session_id,
                        "rollout_path": str(rollout),
                        "cwd": "C:\\repo",
                        "status": "ready",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return manifest


def test_empresa_cli_routes_sessions_domain(tmp_path: Path) -> None:
    manifest = _write_fixture(tmp_path)
    completed = subprocess.run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "sesiones",
            "search",
            "--text",
            "evidencia literal",
            "--manifest",
            str(manifest),
            "--limit",
            "5",
            "--compact",
        ],
        cwd=EMPRESA_CLI.parents[2],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["ok"] is True
    assert payload["domain"] == "sesiones"
    assert payload["command"] == "search"
    assert payload["sources_used"] == ["codex_sessions"]
    assert payload["count"] == 1
    assert payload["results"][0]["session_id"] == "session-domain-1"
    assert "preview" not in payload["results"][0]
    assert "rollout_path" not in payload["results"][0]


def test_empresa_cli_routes_compact_session_turn(tmp_path: Path) -> None:
    manifest = _write_fixture(tmp_path)
    completed = subprocess.run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "sesiones",
            "get",
            "--id",
            "session-domain-1",
            "--manifest",
            str(manifest),
            "--turn",
            "1",
            "--compact",
        ],
        cwd=EMPRESA_CLI.parents[2],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["ok"] is True
    result = payload["results"][0]
    assert "rollout_path" not in result
    conversation = result["conversation"]
    assert conversation["turns"][0]["turn_index"] == 1
    assert {entry["type"] for entry in conversation["turns"][0]["entries"]} == {"message"}
