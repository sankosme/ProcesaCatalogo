from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


TOOLS_ROOT = Path(__file__).resolve().parents[1]
INVENTARIO_WRAPPER = TOOLS_ROOT / "inventario_operativo" / "inventario_wrapper.py"
EMPRESA_CLI = TOOLS_ROOT / "empresa_llm" / "empresa_cli.py"


def _run(command: list[str]) -> dict:
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert completed.stdout, completed.stderr
    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    return payload


def _run_any(command: list[str]) -> tuple[int, dict]:
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert completed.stdout, completed.stderr
    return completed.returncode, json.loads(completed.stdout)


def _add_sample(db_path: Path, *, name: str = "youtube-audio-api", host: str = "nas") -> dict:
    return _run(
        [
            sys.executable,
            str(INVENTARIO_WRAPPER),
            "add",
            "--db-path",
            str(db_path),
            "--name",
            name,
            "--kind",
            "api",
            "--host",
            host,
            "--location",
            "/volume1/docker/youtube-audio-api",
            "--entrypoint",
            "docker compose service youtube_audio_api",
            "--url",
            "http://nas:8780",
            "--port",
            "8780",
            "--status",
            "activo",
            "--dependency",
            "yt-dlp",
            "--tag",
            "audio",
            "--tag",
            "docker",
            "--notes",
            "Alta manual validada para test.",
            "--source-project",
            "tests",
            "--context-root",
            str(TOOLS_ROOT),
            "--evidence",
            "tests/test_inventario_operativo.py",
        ]
    )


def test_inventario_info_missing_db_is_success(tmp_path: Path) -> None:
    missing = tmp_path / "missing.sqlite3"
    payload = _run([sys.executable, str(INVENTARIO_WRAPPER), "info", "--db-path", str(missing)])

    assert payload["ok"] is True
    assert payload["domain"] == "inventario-operativo"
    assert payload["count"] == 0
    assert payload["warnings"] == ["missing_db"]


def test_inventario_add_latest_search_and_get(tmp_path: Path) -> None:
    db_path = tmp_path / "inventario.sqlite3"

    added = _add_sample(db_path)
    assert added["ok"] is True
    assert added["count"] == 1
    assert added["results"][0]["id"] == "nas-api-youtube-audio-api"
    assert added["results"][0]["dependencies"] == ["yt-dlp"]
    assert added["results"][0]["tags"] == ["audio", "docker"]
    assert added["results"][0]["source_project"] == "tests"
    assert added["results"][0]["context_root"] == str(TOOLS_ROOT)

    latest = _run(
        [
            sys.executable,
            str(INVENTARIO_WRAPPER),
            "latest",
            "--db-path",
            str(db_path),
            "--kind",
            "api",
            "--host",
            "nas",
            "--status",
            "activo",
            "--tag",
            "audio",
            "--limit",
            "5",
        ]
    )
    assert latest["count"] == 1
    assert latest["overview"]["hosts"] == {"nas": 1}
    assert latest["results"][0]["location"] == "/volume1/docker/youtube-audio-api"

    search = _run(
        [
            sys.executable,
            str(INVENTARIO_WRAPPER),
            "search",
            "--db-path",
            str(db_path),
            "--text",
            "yt-dlp",
            "--limit",
            "5",
        ]
    )
    assert search["count"] == 1
    assert search["results"][0]["id"] == "nas-api-youtube-audio-api"
    assert search["results"][0]["score"] > 0

    get_response = _run(
        [sys.executable, str(INVENTARIO_WRAPPER), "get", "--db-path", str(db_path), "--id", "nas-api-youtube-audio-api"]
    )
    assert get_response["count"] == 1
    assert get_response["results"][0]["evidence"] == "tests/test_inventario_operativo.py"


def test_inventario_add_detects_related_and_allows_update_or_force_new(tmp_path: Path) -> None:
    db_path = tmp_path / "inventario.sqlite3"
    _add_sample(db_path)

    duplicate_command = [
        sys.executable,
        str(INVENTARIO_WRAPPER),
        "add",
        "--db-path",
        str(db_path),
        "--name",
        "youtube-audio-api",
        "--kind",
        "api",
        "--host",
        "nas2",
        "--location",
        "/volume1/docker/youtube-audio-api",
        "--entrypoint",
        "docker compose service youtube_audio_api",
        "--status",
        "parcial",
        "--evidence",
        "tests/test_inventario_operativo.py",
    ]

    duplicate_code, duplicate = _run_any(duplicate_command)
    assert duplicate_code == 1
    assert duplicate["ok"] is False
    assert duplicate["warnings"] == ["related_records_found"]
    assert duplicate["results"][0]["id"] == "nas-api-youtube-audio-api"

    updated = _run([*duplicate_command, "--update-id", "nas-api-youtube-audio-api"])
    assert updated["ok"] is True
    assert updated["action"] == "updated"
    assert updated["results"][0]["host"] == "nas2"
    assert updated["results"][0]["status"] == "parcial"

    forced = _run(
        [
            *duplicate_command,
            "--id",
            "nas3-api-youtube-audio-api",
            "--host",
            "nas3",
            "--force-new",
        ]
    )
    assert forced["ok"] is True
    assert forced["action"] == "created"
    assert forced["results"][0]["id"] == "nas3-api-youtube-audio-api"


def test_inventario_add_rejects_secret_like_values(tmp_path: Path) -> None:
    db_path = tmp_path / "inventario.sqlite3"
    code, payload = _run_any(
        [
            sys.executable,
            str(INVENTARIO_WRAPPER),
            "add",
            "--db-path",
            str(db_path),
            "--name",
            "bad-api",
            "--kind",
            "api",
            "--host",
            "nas",
            "--location",
            "/volume1/docker/bad-api",
            "--entrypoint",
            "python app.py",
            "--status",
            "activo",
            "--notes",
            "token=abc123",
            "--evidence",
            "test",
        ]
    )

    assert code == 1
    assert payload["ok"] is False
    assert payload["warnings"] == ["secret_like_value_detected"]


def test_empresa_cli_routes_inventario_and_aggregate(tmp_path: Path) -> None:
    db_path = tmp_path / "inventario.sqlite3"
    _add_sample(db_path, name="whisper-api", host="gpu-host")

    routed = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "inventario-operativo",
            "latest",
            "--db-path",
            str(db_path),
            "--limit",
            "1",
        ]
    )
    assert routed["ok"] is True
    assert routed["domain"] == "inventario-operativo"
    assert routed["count"] == 1

    aggregate = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "search",
            "--text",
            "whisper",
            "--domains",
            "inventario-operativo",
            "--limit",
            "5",
            "--inventario-db-path",
            str(db_path),
            "--host",
            "gpu-host",
            "--compact",
        ]
    )
    assert aggregate["ok"] is True
    assert aggregate["domain"] == "multi"
    assert aggregate["count"] == 1
    assert aggregate["results"][0]["domain"] == "inventario-operativo"
    assert aggregate["results"][0]["title"] == "whisper-api"
