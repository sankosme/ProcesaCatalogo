from __future__ import annotations

import json
import subprocess
import sys
import types
from datetime import datetime
from pathlib import Path


TOOLS_ROOT = Path(__file__).resolve().parents[1]
CONOCIMIENTO_WRAPPER = TOOLS_ROOT / "conocimiento_empresa" / "conocimiento_wrapper.py"
EMPRESA_CLI = TOOLS_ROOT / "empresa_llm" / "empresa_cli.py"


def _run(command: list[str]) -> dict:
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert completed.stdout, completed.stderr
    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    return payload


def _run_failed(command: list[str]) -> dict:
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert completed.stdout, completed.stderr
    payload = json.loads(completed.stdout)
    assert completed.returncode != 0, payload
    assert payload["ok"] is False
    return payload


def _build_kb(root: Path) -> None:
    (root / "sistemas").mkdir(parents=True)
    (root / "procesos").mkdir(parents=True)
    (root / "plantillas").mkdir(parents=True)
    (root / "catalogo").mkdir(parents=True)
    (root / ".git").mkdir(parents=True)

    (root / "INDICE.txt").write_text("# Indice\n\norden salida indice", encoding="utf-8")
    (root / "plantillas" / "base.txt").write_text("# Plantilla\n\norden salida plantilla", encoding="utf-8")
    (root / "sistemas" / "gestion-palets.txt").write_text(
        "\n".join(
            [
                "# GestionPalets",
                "",
                "Tipo: sistema",
                "Estado: validado",
                "Fecha: 14-05-2026",
                "Fuente: usuario + codigo",
                "",
                "## Contexto",
                "",
                "Sistema interno con orden salida y palets.",
                "",
                "## Conocimiento persistente",
                "",
                "- El pedido suele repetirse entre lineas del mismo palet.",
                "- La pantalla debe consultar detalle antes de anadir lineas.",
                "",
                "## Evidencia",
                "",
                "- PgDetallePalet",
            ]
        ),
        encoding="utf-8",
    )
    (root / "procesos" / "montaje.md").write_text(
        "# Lineas de montaje\n\nTipo: proceso\nEstado: validado\nFecha: 15-05-2026\n\n## Contexto\n\nProceso de test operativo.",
        encoding="utf-8",
    )
    (root / "catalogo" / "catalogo.txt").write_text(
        "portafregadero catalogo tecnico",
        encoding="utf-8",
    )
    (root / ".env").write_text("TOKEN=secret", encoding="utf-8")
    (root / ".git" / "ignored.txt").write_text("orden salida ignorado", encoding="utf-8")


def test_conocimiento_info_and_latest(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    info = _run([sys.executable, str(CONOCIMIENTO_WRAPPER), "info", "--root", str(tmp_path)])
    assert info["ok"] is True
    assert info["domain"] == "conocimiento"
    assert info["count"] == 1
    assert info["results"][0]["record"]["indexable_files_approx"] == 2
    assert info["results"][0]["record"]["index_excluded_by_default"] is True
    assert info["results"][0]["record"]["templates_excluded_by_default"] is True

    latest = _run([sys.executable, str(CONOCIMIENTO_WRAPPER), "latest", "--root", str(tmp_path), "--limit", "1"])
    assert latest["ok"] is True
    assert latest["count"] == 1
    assert latest["results"][0]["source"] == "conocimiento_empresa"
    assert latest["results"][0]["id"] != "INDICE.txt"
    assert latest["results"][0]["summary"]

    compact = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "latest",
            "--root",
            str(tmp_path),
            "--limit",
            "2",
            "--compact",
        ]
    )
    assert compact["query"]["compact"] is True
    assert compact["count"] == 2
    assert "summary" in compact["results"][0]
    assert "record" not in compact["results"][0]
    assert "key_points" not in compact["results"][0]
    assert "evidence" not in compact["results"][0]


def test_conocimiento_search_get_and_catalogo_exclusion(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    search = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "search",
            "--root",
            str(tmp_path),
            "--text",
            "orden salida",
            "--limit",
            "5",
        ]
    )
    assert search["count"] == 1
    assert search["results"][0]["id"] == "sistemas/gestion-palets.txt"
    assert search["results"][0]["category"] == "sistemas"
    assert search["results"][0]["kind"] == "sistema"
    assert search["results"][0]["status"] == "validado"
    assert search["results"][0]["knowledge_date"] == "2026-05-14"
    assert search["results"][0]["matched_section"] == "contexto"
    assert search["results"][0]["key_points"] == [
        "El pedido suele repetirse entre lineas del mismo palet.",
        "La pantalla debe consultar detalle antes de anadir lineas.",
    ]
    assert search["results"][0]["evidence"] == ["PgDetallePalet"]

    excluded = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "search",
            "--root",
            str(tmp_path),
            "--text",
            "portafregadero",
            "--limit",
            "5",
        ]
    )
    assert excluded["count"] == 0

    included = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "search",
            "--root",
            str(tmp_path),
            "--text",
            "portafregadero",
            "--limit",
            "5",
            "--include-catalogo",
        ]
    )
    assert included["count"] == 1
    assert included["results"][0]["id"] == "catalogo/catalogo.txt"

    get_response = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "get",
            "--root",
            str(tmp_path),
            "--id",
            "sistemas/gestion-palets.txt",
        ]
    )
    assert get_response["count"] == 1
    assert "orden salida" in get_response["results"][0]["content"]
    assert get_response["results"][0]["summary"] == "Sistema interno con orden salida y palets."


def test_conocimiento_can_include_index_and_templates_explicitly(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    default_search = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "search",
            "--root",
            str(tmp_path),
            "--text",
            "indice",
            "--limit",
            "5",
        ]
    )
    assert default_search["count"] == 0

    with_index = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "search",
            "--root",
            str(tmp_path),
            "--text",
            "indice",
            "--limit",
            "5",
            "--include-index",
        ]
    )
    assert with_index["count"] == 1
    assert with_index["results"][0]["id"] == "INDICE.txt"

    with_templates = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "search",
            "--root",
            str(tmp_path),
            "--text",
            "plantilla",
            "--limit",
            "5",
            "--include-templates",
        ]
    )
    assert with_templates["count"] == 1
    assert with_templates["results"][0]["id"] == "plantillas/base.txt"


def test_conocimiento_add_creates_entry_and_updates_indexes(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    payload = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "add",
            "--root",
            str(tmp_path),
            "--category",
            "sistemas",
            "--title",
            "Sistema Nuevo",
            "--type",
            "sistema",
            "--status",
            "validado",
            "--source",
            "usuario + test",
            "--context",
            "Sistema interno para validar altas.",
            "--knowledge",
            "Debe registrarse desde empresa_llm.",
            "--evidence",
            "tests/test_conocimiento_empresa.py",
            "--implications",
            "Mantener contrato JSON.",
            "--pending",
            "Validacion manual no requerida en test.",
            "--date",
            "26-06-2026",
            "--slug",
            "sistema-nuevo",
            "--featured",
        ]
    )

    target = tmp_path / "sistemas" / "sistema-nuevo.txt"
    assert target.exists()
    content = target.read_text(encoding="utf-8")
    assert "# Sistema Nuevo" in content
    assert "Tipo: sistema" in content
    assert "Estado: validado" in content
    assert "Fecha: 26-06-2026" in content
    assert "- Debe registrarse desde empresa_llm." in content
    assert "- [Sistema Nuevo](sistema-nuevo.txt)" in (tmp_path / "sistemas" / "INDICE.txt").read_text(encoding="utf-8")
    assert "- [Sistema Nuevo](sistemas/sistema-nuevo.txt)" in (tmp_path / "INDICE.txt").read_text(encoding="utf-8")
    assert payload["count"] == 1
    assert payload["results"][0]["id"] == "sistemas/sistema-nuevo.txt"
    assert payload["results"][0]["knowledge_date"] == "2026-06-26"
    assert payload["results"][0]["key_points"] == ["Debe registrarse desde empresa_llm."]
    assert payload["results"][0]["evidence"] == ["tests/test_conocimiento_empresa.py"]
    assert payload["results"][0]["record"]["index_updates"] == {
        "category_index": True,
        "root_index": True,
    }


def test_conocimiento_add_default_date_and_no_root_index_without_featured(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    payload = _run(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "add",
            "--root",
            str(tmp_path),
            "--category",
            "procesos",
            "--title",
            "Proceso Temporal",
            "--type",
            "proceso",
            "--status",
            "parcial",
            "--source",
            "test",
            "--context",
            "Proceso de prueba.",
            "--knowledge",
            "El alta admite fecha por defecto.",
            "--evidence",
            "tmp_path",
        ]
    )

    today = datetime.now().strftime("%Y-%m-%d")
    assert payload["results"][0]["knowledge_date"] == today
    assert payload["results"][0]["id"] == "procesos/proceso-temporal.txt"
    assert "- [Proceso Temporal](proceso-temporal.txt)" in (tmp_path / "procesos" / "INDICE.txt").read_text(
        encoding="utf-8"
    )
    assert "Proceso Temporal" not in (tmp_path / "INDICE.txt").read_text(encoding="utf-8")
    assert payload["results"][0]["record"]["index_updates"] == {
        "category_index": True,
        "root_index": False,
    }


def test_conocimiento_add_rejects_duplicate_and_invalid_category(tmp_path: Path) -> None:
    _build_kb(tmp_path)
    command = [
        sys.executable,
        str(CONOCIMIENTO_WRAPPER),
        "add",
        "--root",
        str(tmp_path),
        "--category",
        "sistemas",
        "--title",
        "Duplicado",
        "--type",
        "sistema",
        "--status",
        "validado",
        "--source",
        "test",
        "--context",
        "Contexto.",
        "--knowledge",
        "Conocimiento.",
        "--evidence",
        "Evidencia.",
        "--slug",
        "gestion-palets",
    ]

    duplicate = _run_failed(command)
    assert duplicate["warnings"] == ["already_exists"]
    assert duplicate["error"] == "sistemas/gestion-palets.txt"

    invalid_category = _run_failed(
        [
            sys.executable,
            str(CONOCIMIENTO_WRAPPER),
            "add",
            "--root",
            str(tmp_path),
            "--category",
            "catalogo",
            "--title",
            "Catalogo",
            "--type",
            "sistema",
            "--status",
            "validado",
            "--source",
            "test",
            "--context",
            "Contexto.",
            "--knowledge",
            "Conocimiento.",
            "--evidence",
            "Evidencia.",
        ]
    )
    assert invalid_category["warnings"] == ["invalid_category"]


def test_empresa_cli_routes_conocimiento_and_unknown_domain(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    routed = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "conocimiento",
            "latest",
            "--root",
            str(tmp_path),
            "--limit",
            "2",
        ]
    )
    assert routed["ok"] is True
    assert routed["domain"] == "conocimiento"
    assert routed["count"] == 2
    assert all(result["id"] != "INDICE.txt" for result in routed["results"])
    assert routed["execution"]["returned_count"] == 2
    assert routed["execution"]["output_bytes"] > 0

    compact = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "conocimiento",
            "latest",
            "--root",
            str(tmp_path),
            "--limit",
            "2",
            "--compact",
        ]
    )
    assert compact["query"]["compact"] is True
    assert "record" not in compact["results"][0]

    completed = subprocess.run(
        [sys.executable, str(EMPRESA_CLI), "noexiste", "search"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    payload = json.loads(completed.stdout)
    assert completed.returncode != 0
    assert payload["ok"] is False
    assert payload["domain"] == "desconocido"
    assert payload["warnings"] == ["unknown_domain"]


def test_empresa_cli_output_json_and_rich_modes(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    base_command = [
        sys.executable,
        str(EMPRESA_CLI),
        "conocimiento",
        "latest",
        "--root",
        str(tmp_path),
        "--limit",
        "1",
    ]

    json_completed = subprocess.run(
        [*base_command, "--output", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    json_payload = json.loads(json_completed.stdout)
    assert json_completed.returncode == 0
    assert json_payload["ok"] is True
    assert json_payload["domain"] == "conocimiento"

    rich_completed = subprocess.run(
        [*base_command, "--output", "rich-inline"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert rich_completed.returncode == 0
    assert not rich_completed.stdout.lstrip().startswith("{")
    assert "conocimiento" in rich_completed.stdout
    assert "Fuentes" in rich_completed.stdout


def test_empresa_cli_output_rich_does_not_reach_wrapper(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    completed = subprocess.run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "conocimiento",
            "latest",
            "--root",
            str(tmp_path),
            "--limit",
            "1",
            "--output",
            "rich-inline",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert completed.returncode == 0
    assert "unrecognized arguments" not in completed.stdout
    assert "unrecognized arguments" not in completed.stderr


def test_empresa_cli_output_rich_window_uses_launcher(monkeypatch, capsys) -> None:
    import empresa_llm.empresa_cli as cli

    calls: dict[str, object] = {}

    def fake_open_rich_window(payload, tools_root):
        calls["payload"] = payload
        calls["tools_root"] = tools_root
        return Path("C:/Temp/payload.json")

    monkeypatch.setitem(sys.modules, "console_render.window_launcher", types.SimpleNamespace(open_rich_window=fake_open_rich_window))

    cli._print_response({"ok": True, "domain": "sqlserver", "command": "query"}, "rich-window")

    output = capsys.readouterr().out
    assert "rich_window_opened" in output
    assert calls["payload"]["domain"] == "sqlserver"  # type: ignore[index]
    assert calls["tools_root"] == TOOLS_ROOT


def test_empresa_cli_output_rich_uses_launcher(monkeypatch, capsys) -> None:
    import empresa_llm.empresa_cli as cli

    calls: dict[str, object] = {}

    def fake_open_rich_window(payload, tools_root):
        calls["payload"] = payload
        calls["tools_root"] = tools_root
        return Path("C:/Temp/payload.json")

    monkeypatch.setitem(sys.modules, "console_render.window_launcher", types.SimpleNamespace(open_rich_window=fake_open_rich_window))

    cli._print_response({"ok": True, "domain": "sqlserver", "command": "query"}, "rich")

    output = capsys.readouterr().out
    assert "rich_window_opened" in output
    assert calls["payload"]["domain"] == "sqlserver"  # type: ignore[index]
    assert calls["tools_root"] == TOOLS_ROOT


def test_empresa_cli_unknown_domain_rich_inline_is_visual() -> None:
    completed = subprocess.run(
        [sys.executable, str(EMPRESA_CLI), "noexiste", "search", "--output", "rich-inline"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert completed.returncode != 0
    assert not completed.stdout.lstrip().startswith("{")
    assert "unknown_domain" in completed.stdout


def test_empresa_cli_aggregate_search_output_rich_inline(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    completed = subprocess.run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "search",
            "--text",
            "orden salida",
            "--domains",
            "conocimiento",
            "--limit",
            "1",
            "--root",
            str(tmp_path),
            "--output",
            "rich-inline",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert completed.returncode == 0
    assert not completed.stdout.lstrip().startswith("{")
    assert "multi" in completed.stdout
    assert "Resultados" in completed.stdout


def test_empresa_cli_aggregate_search(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    payload = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "search",
            "--text",
            "orden salida",
            "--domains",
            "conocimiento",
            "--limit",
            "3",
            "--root",
            str(tmp_path),
            "--compact",
        ]
    )
    assert payload["ok"] is True
    assert payload["domain"] == "multi"
    assert payload["count"] == 1
    assert payload["results"][0]["domain"] == "conocimiento"
    assert "key_points" not in payload["results"][0]["record"]
    assert "record" not in payload["results"][0]["record"]


def test_empresa_cli_routes_conocimiento_add(tmp_path: Path) -> None:
    _build_kb(tmp_path)

    payload = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "conocimiento",
            "add",
            "--root",
            str(tmp_path),
            "--category",
            "incidencias",
            "--title",
            "Incidencia desde empresa",
            "--type",
            "incidencia",
            "--status",
            "validado",
            "--source",
            "test empresa_cli",
            "--context",
            "Enrutado desde empresa_llm.",
            "--knowledge",
            "empresa_cli debe delegar add al wrapper.",
            "--evidence",
            "empresa_llm/empresa_cli.py",
            "--date",
            "2026-06-26",
        ]
    )

    assert payload["ok"] is True
    assert payload["domain"] == "conocimiento"
    assert payload["command"] == "add"
    assert payload["results"][0]["id"] == "incidencias/incidencia-desde-empresa.txt"
    assert (tmp_path / "incidencias" / "incidencia-desde-empresa.txt").exists()
