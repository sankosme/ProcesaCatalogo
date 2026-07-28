from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from archivos_llm.archivos_adapters import (
    CommandResult,
    EverythingAdapter,
    LocalProcessRunner,
    RipgrepAdapter,
)
from archivos_llm.archivos_core import (
    ArchivosConfig,
    ArchivosError,
    PROFILE_AUDIT,
    PROFILE_DEVELOPMENT,
)


TOOLS_ROOT = Path(__file__).resolve().parents[1]
ARCHIVOS_WRAPPER = TOOLS_ROOT / "archivos_llm" / "archivos_wrapper.py"
EMPRESA_CLI = TOOLS_ROOT / "empresa_llm" / "empresa_cli.py"
COMMON_KEYS = {
    "ok",
    "domain",
    "command",
    "query",
    "source_order",
    "sources_used",
    "count",
    "results",
    "warnings",
}


def _run_any(
    command: list[str],
    *,
    allowed_roots: list[Path] | None = None,
    extra_env: dict[str, str] | None = None,
) -> tuple[int, dict]:
    env = os.environ.copy()
    if allowed_roots is not None:
        env["ARCHIVOS_ALLOWED_ROOTS"] = os.pathsep.join(str(path) for path in allowed_roots)
    if extra_env:
        env.update(extra_env)
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )
    assert completed.stdout, completed.stderr
    return completed.returncode, json.loads(completed.stdout)


def _run(
    command: list[str],
    *,
    allowed_roots: list[Path] | None = None,
    extra_env: dict[str, str] | None = None,
) -> dict:
    code, payload = _run_any(
        command,
        allowed_roots=allowed_roots,
        extra_env=extra_env,
    )
    assert code == 0, payload
    return payload


def test_estado_reports_missing_tools_without_failing(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing.exe")
    payload = _run(
        [sys.executable, str(ARCHIVOS_WRAPPER), "estado"],
        allowed_roots=[tmp_path],
        extra_env={
            "ARCHIVOS_ES_PATH": missing,
            "ARCHIVOS_EVERYTHING_PATH": missing,
            "ARCHIVOS_RG_PATH": missing,
        },
    )

    assert payload["ok"] is True
    assert payload["domain"] == "archivos"
    assert payload["count"] == 4
    assert payload["execution"]["tool"] == "diagnostics"
    assert "es_not_found" in payload["warnings"]
    assert "everything_not_found" in payload["warnings"]
    assert "rg_not_found" in payload["warnings"]
    assert COMMON_KEYS.issubset(payload)


def test_operations_fail_closed_without_allowed_roots(tmp_path: Path) -> None:
    env = {
        "ARCHIVOS_ALLOWED_ROOTS": "",
        "ARCHIVOS_RG_PATH": shutil.which("rg") or str(tmp_path / "missing-rg.exe"),
    }
    code, payload = _run_any(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-contenido",
            "--text",
            "x",
            "--root",
            str(tmp_path),
        ],
        extra_env=env,
    )

    assert code != 0
    assert payload["ok"] is False
    assert payload["warnings"] == ["allowed_roots_not_configured"]


def test_development_profile_uses_configured_roots_and_exclusions(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    root.mkdir()

    config = ArchivosConfig.from_env(
        {
            "ARCHIVOS_ALLOWED_ROOTS": str(root),
            "ARCHIVOS_EXCLUDED_DIRS": "packages,dist",
        },
        profile=PROFILE_DEVELOPMENT,
        administrator=False,
    )

    assert config.profile == PROFILE_DEVELOPMENT
    assert config.root_source == "environment"
    assert config.allowed_roots == (root.resolve(),)
    assert "bin" in config.excluded_dirs
    assert "packages" in config.excluded_dirs
    assert config.include_hidden is False
    assert config.respect_ignore_files is True
    assert config.protect_sensitive_content is True


def test_audit_profile_uses_fixed_roots_and_ignores_development_exclusions(
    tmp_path: Path,
) -> None:
    configured_root = tmp_path / "configured"
    audit_root = tmp_path / "audit-volume"
    configured_root.mkdir()
    audit_root.mkdir()

    config = ArchivosConfig.from_env(
        {
            "ARCHIVOS_ALLOWED_ROOTS": str(configured_root),
            "ARCHIVOS_EXCLUDED_DIRS": "packages,dist",
        },
        profile=PROFILE_AUDIT,
        case_id="IR-20260728-01",
        administrator=True,
        fixed_roots=[audit_root],
    )

    assert config.profile == PROFILE_AUDIT
    assert config.case_id == "IR-20260728-01"
    assert config.root_source == "fixed_volumes"
    assert config.allowed_roots == (audit_root.resolve(),)
    assert config.excluded_dirs == ()
    assert config.include_hidden is True
    assert config.respect_ignore_files is False
    assert config.coverage_complete is True
    assert config.coverage == (
        {
            "root": str(audit_root.resolve()),
            "accessible": True,
            "error": None,
        },
    )
    assert "audit_sensitive_content_protection_enabled" in config.warnings
    config.require_operation_access()


def test_audit_profile_requires_case_id_and_administrator(tmp_path: Path) -> None:
    audit_root = tmp_path / "audit-volume"
    audit_root.mkdir()

    without_case = ArchivosConfig.from_env(
        {},
        profile=PROFILE_AUDIT,
        administrator=True,
        fixed_roots=[audit_root],
    )
    with pytest.raises(ArchivosError) as missing_case:
        without_case.require_operation_access()
    assert missing_case.value.warning == "audit_case_id_required"

    without_admin = ArchivosConfig.from_env(
        {},
        profile=PROFILE_AUDIT,
        case_id="IR-20260728-01",
        administrator=False,
        fixed_roots=[audit_root],
    )
    with pytest.raises(ArchivosError) as missing_admin:
        without_admin.require_operation_access()
    assert missing_admin.value.warning == "audit_requires_administrator"


def test_ripgrep_arguments_change_with_audit_policy(tmp_path: Path) -> None:
    adapter = RipgrepAdapter(Path("rg.exe"))

    args = adapter._build_args(
        text="ioc",
        paths=[tmp_path],
        regex=False,
        extensions=[],
        ignore_case=False,
        before_context=0,
        after_context=0,
        max_line_chars=500,
        excluded_dirs=[],
        include_hidden=True,
        respect_ignore_files=False,
        protect_sensitive_content=True,
    )

    assert "--hidden" in args
    assert "--no-ignore" in args
    assert "!**/bin/**" not in args
    assert "!**/.env" in args


def test_estado_exposes_profile_policy() -> None:
    payload = _run(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "estado",
            "--profile",
            "auditoria",
            "--case-id",
            "IR-20260728-01",
        ]
    )

    config = next(item for item in payload["results"] if item["name"] == "configuration")
    assert payload["query"]["profile"] == PROFILE_AUDIT
    assert payload["query"]["case_id"] == "IR-20260728-01"
    assert config["profile"] == PROFILE_AUDIT
    assert config["root_source"] == "fixed_volumes"
    assert config["excluded_dirs"] == []
    assert config["include_hidden"] is True
    assert config["respect_ignore_files"] is False
    assert config["protect_sensitive_content"] is True
    assert payload["coverage"]["root_source"] == "fixed_volumes"
    assert payload["coverage"]["roots"]


def test_audit_operation_fails_without_case_id() -> None:
    code, payload = _run_any(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-rutas",
            "--profile",
            "auditoria",
            "--text",
            "*.exe",
        ]
    )

    assert code != 0
    assert payload["query"]["profile"] == PROFILE_AUDIT
    assert "audit_case_id_required" in payload["warnings"]
    assert "coverage" in payload


def test_leer_fragmento_reads_unicode_range_and_reports_truncation(tmp_path: Path) -> None:
    source = tmp_path / "carpeta con espacio" / "código.txt"
    source.parent.mkdir()
    source.write_text("uno\nlínea dos\ntres\ncuatro\n", encoding="utf-8")

    payload = _run(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "leer-fragmento",
            "--path",
            str(source),
            "--start-line",
            "2",
            "--max-lines",
            "2",
        ],
        allowed_roots=[tmp_path],
    )

    result = payload["results"][0]
    assert result["content"].replace("\r\n", "\n") == "línea dos\ntres\n"
    assert result["start_line"] == 2
    assert result["end_line"] == 3
    assert result["truncated"] is True
    assert payload["warnings"] == ["fragment_truncated"]
    assert payload["execution"]["truncated"] is True


def test_leer_fragmento_enforces_byte_limit_and_cp1252_fallback(tmp_path: Path) -> None:
    source = tmp_path / "legacy.txt"
    source.write_bytes(("á" * 100_000 + "\n").encode("cp1252"))

    payload = _run(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "leer-fragmento",
            "--path",
            str(source),
            "--start-line",
            "1",
            "--max-lines",
            "5",
            "--max-bytes",
            "20",
        ],
        allowed_roots=[tmp_path],
    )

    result = payload["results"][0]
    assert result["encoding"] == "cp1252"
    assert result["returned_bytes"] <= 20
    assert "encoding_fallback:cp1252" in payload["warnings"]
    assert "fragment_truncated" in payload["warnings"]


def test_leer_fragmento_rejects_binary_sensitive_and_outside_paths(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    binary = allowed / "binary.bin"
    binary.write_bytes(b"\x00\x01\x02binary")
    sensitive = allowed / ".env"
    sensitive.write_text("PASSWORD=secret", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")

    for path, warning in (
        (binary, "binary_file_rejected"),
        (sensitive, "sensitive_path_rejected"),
        (outside, "path_outside_allowed_roots"),
    ):
        code, payload = _run_any(
            [
                sys.executable,
                str(ARCHIVOS_WRAPPER),
                "leer-fragmento",
                "--path",
                str(path),
                "--start-line",
                "1",
                "--max-lines",
                "10",
            ],
            allowed_roots=[allowed],
        )
        assert code != 0
        assert payload["warnings"] == [warning]


def test_link_cannot_escape_allowed_root(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    link = allowed / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")

    code, payload = _run_any(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "leer-fragmento",
            "--path",
            str(link),
            "--start-line",
            "1",
            "--max-lines",
            "2",
        ],
        allowed_roots=[allowed],
    )

    assert code != 0
    assert payload["warnings"] == ["path_escape_via_link"]


@pytest.mark.skipif(shutil.which("rg") is None, reason="ripgrep is not installed")
def test_buscar_contenido_real_rg_respects_limits_context_and_exclusions(tmp_path: Path) -> None:
    source_dir = tmp_path / "src con tilde á"
    source_dir.mkdir()
    first = source_dir / "Uno.cs"
    first.write_text("antes\nNeedle aquí\ndespues\n", encoding="utf-8")
    second = source_dir / "Dos.cs"
    second.write_text("Needle segunda\n", encoding="utf-8")
    ignored_dir = tmp_path / "bin"
    ignored_dir.mkdir()
    (ignored_dir / "Ignorado.cs").write_text("Needle ignorada\n", encoding="utf-8")
    (tmp_path / ".env").write_text("Needle secreta\n", encoding="utf-8")

    payload = _run(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-contenido",
            "--text",
            "Needle",
            "--root",
            str(tmp_path),
            "--extension",
            "cs",
            "--before-context",
            "1",
            "--after-context",
            "1",
            "--limit",
            "1",
        ],
        allowed_roots=[tmp_path],
    )

    assert payload["count"] == 1
    assert payload["execution"]["total_count"] == 2
    assert payload["execution"]["truncated"] is True
    assert "results_truncated:use_root_or_extension" in payload["warnings"]
    result = payload["results"][0]
    assert result["line_number"] in (1, 2)
    assert "Needle" in result["text"]
    assert "bin" not in result["path"]
    if Path(result["path"]).name == "Uno.cs":
        assert result["context_before"] == [{"line_number": 1, "text": "antes"}]
        assert result["context_after"] == [{"line_number": 3, "text": "despues"}]


@pytest.mark.skipif(shutil.which("rg") is None, reason="ripgrep is not installed")
def test_buscar_contenido_supports_regex_case_and_multiple_paths(tmp_path: Path) -> None:
    first = tmp_path / "one.txt"
    second = tmp_path / "two.txt"
    first.write_text("ABC-123\n", encoding="utf-8")
    second.write_text("abc-456\n", encoding="utf-8")

    payload = _run(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-contenido",
            "--text",
            r"abc-\d+",
            "--path",
            str(first),
            "--path",
            str(second),
            "--regex",
            "--ignore-case",
        ],
        allowed_roots=[tmp_path],
    )

    assert payload["count"] == 2
    assert payload["execution"]["total_count"] == 2


@pytest.mark.skipif(shutil.which("rg") is None, reason="ripgrep is not installed")
def test_buscar_contenido_handles_no_results_binary_and_long_lines(tmp_path: Path) -> None:
    text_file = tmp_path / "long.txt"
    text_file.write_text("Needle " + ("x" * 500) + "\n", encoding="utf-8")
    binary_file = tmp_path / "binary.dat"
    binary_file.write_bytes(b"\x00Needle\x01")

    no_results = _run(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-contenido",
            "--text",
            "no-existe",
            "--root",
            str(tmp_path),
        ],
        allowed_roots=[tmp_path],
    )
    assert no_results["count"] == 0
    assert no_results["execution"]["total_count"] == 0

    long_line = _run(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-contenido",
            "--text",
            "Needle",
            "--root",
            str(tmp_path),
            "--max-line-chars",
            "40",
        ],
        allowed_roots=[tmp_path],
    )
    assert long_line["count"] == 1
    assert len(long_line["results"][0]["text"]) <= 40
    assert "line_truncated" in long_line["warnings"]


def test_buscar_contenido_reports_missing_rg(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing-rg.exe")
    code, payload = _run_any(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-contenido",
            "--text",
            "Needle",
            "--root",
            str(tmp_path),
        ],
        allowed_roots=[tmp_path],
        extra_env={"ARCHIVOS_RG_PATH": missing},
    )

    assert code != 0
    assert "rg_not_found" in payload["warnings"]


def test_buscar_rutas_reports_missing_es_and_validates_dates(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing-es.exe")
    code, missing_payload = _run_any(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-rutas",
            "--text",
            "proyecto",
        ],
        allowed_roots=[tmp_path],
        extra_env={"ARCHIVOS_ES_PATH": missing},
    )
    assert code != 0
    assert "es_not_found" in missing_payload["warnings"]
    assert missing_payload["query"]["match_scope"] == "name"

    code, date_payload = _run_any(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "buscar-rutas",
            "--text",
            "proyecto",
            "--modified-from",
            "no-es-fecha",
        ],
        allowed_roots=[tmp_path],
        extra_env={"ARCHIVOS_ES_PATH": missing},
    )
    assert code != 0
    assert date_payload["warnings"] == ["invalid_datetime"]


class FakeEverythingRunner:
    def __init__(self, *, ipc_returncode: int = 0) -> None:
        self.ipc_returncode = ipc_returncode
        self.calls: list[list[str]] = []

    def run(self, args, *, timeout_seconds: float) -> CommandResult:
        command = [str(item) for item in args]
        self.calls.append(command)
        if "-version" in command:
            return CommandResult(command, 0, "1.1.0.27\n", "", 1)
        if "-get-everything-version" in command:
            return CommandResult(
                command,
                self.ipc_returncode,
                "1.4.1.1032\n" if self.ipc_returncode == 0 else "",
                "",
                1,
            )
        if "-get-result-count" in command:
            return CommandResult(command, 0, "2\n", "", 2)
        if "-csv" in command:
            csv_output = (
                '"C:\\Código Uno.cs","Código Uno.cs","cs","12","2026-07-28T10:00:00","A"\n'
                '"C:\\Carpeta","Carpeta","","","2026-07-27T09:00:00","D"\n'
            )
            return CommandResult(command, 0, csv_output, "", 3)
        raise AssertionError(command)


def test_everything_adapter_parses_compact_metadata_and_status() -> None:
    runner = FakeEverythingRunner()
    adapter = EverythingAdapter(Path("C:/Everything/es.exe"), runner=runner)  # type: ignore[arg-type]

    status, warnings, _ = adapter.status(5)
    outcome = adapter.search(
        text="Código",
        roots=[Path("C:/")],
        extensions=["cs"],
        kind="all",
        modified_from=None,
        modified_to=None,
        limit=2,
        timeout_seconds=5,
    )

    assert warnings == []
    assert status["everything_ipc_available"] is True
    assert status["everything_version"] == "1.4.1.1032"
    assert outcome.total_count == 2
    assert outcome.results[0]["name"] == "Código Uno.cs"
    assert outcome.results[0]["size_bytes"] == 12
    assert outcome.results[1]["type"] == "directory"
    assert all(isinstance(call, list) for call in runner.calls)
    search_calls = [
        call for call in runner.calls if "-get-result-count" in call or "-csv" in call
    ]
    assert all("-match-path" not in call for call in search_calls)


def test_everything_adapter_enables_full_path_matching_explicitly() -> None:
    runner = FakeEverythingRunner()
    adapter = EverythingAdapter(Path("C:/Everything/es.exe"), runner=runner)  # type: ignore[arg-type]

    adapter.search(
        text="Código",
        roots=[Path("C:/")],
        extensions=["cs"],
        kind="all",
        match_scope="path",
        modified_from=None,
        modified_to=None,
        limit=2,
        timeout_seconds=5,
    )

    search_calls = [
        call for call in runner.calls if "-get-result-count" in call or "-csv" in call
    ]
    assert all("-match-path" in call for call in search_calls)


def test_everything_adapter_maps_missing_ipc() -> None:
    runner = FakeEverythingRunner(ipc_returncode=8)
    adapter = EverythingAdapter(Path("C:/Everything/es.exe"), runner=runner)  # type: ignore[arg-type]

    status, warnings, _ = adapter.status(5)

    assert status["everything_ipc_available"] is False
    assert warnings == ["everything_not_running"]


def test_local_process_runner_enforces_timeout() -> None:
    with pytest.raises(ArchivosError) as exc_info:
        LocalProcessRunner().run(
            [sys.executable, "-c", "import time; time.sleep(2)"],
            timeout_seconds=0.05,
        )

    assert exc_info.value.warning == "timeout"


def test_empresa_cli_routes_archivos_and_preserves_execution(tmp_path: Path) -> None:
    source = tmp_path / "sample.txt"
    source.write_text("uno\ndos\n", encoding="utf-8")

    payload = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "archivos",
            "leer-fragmento",
            "--path",
            str(source),
            "--start-line",
            "1",
            "--max-lines",
            "1",
        ],
        allowed_roots=[tmp_path],
    )

    assert payload["domain"] == "archivos"
    assert payload["command"] == "leer-fragmento"
    assert payload["count"] == 1
    assert payload["execution"]["tool"] == "python"
    assert COMMON_KEYS.issubset(payload)


def test_unsupported_target_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "sample.txt"
    source.write_text("test", encoding="utf-8")

    code, payload = _run_any(
        [
            sys.executable,
            str(ARCHIVOS_WRAPPER),
            "leer-fragmento",
            "--target",
            "equipo-remoto",
            "--path",
            str(source),
            "--start-line",
            "1",
            "--max-lines",
            "1",
        ],
        allowed_roots=[tmp_path],
    )

    assert code != 0
    assert payload["warnings"] == ["unsupported_target:equipo-remoto"]
