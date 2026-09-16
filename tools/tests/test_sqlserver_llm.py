from __future__ import annotations

import json
import subprocess
import sys
import types
from pathlib import Path


TOOLS_ROOT = Path(__file__).resolve().parents[1]
SQLSERVER_WRAPPER = TOOLS_ROOT / "sqlserver_llm" / "sqlserver_wrapper.py"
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


def _write_env(path: Path) -> None:
    path.write_text(
        "\n".join(
            [
                "SQLSERVER_PRODUCCION_SERVER=prod-server",
                "SQLSERVER_PRODUCCION_DATABASE=Totales",
                "SQLSERVER_PRODUCCION_USER=reader",
                "SQLSERVER_PRODUCCION_PASSWORD=secret",
                "SQLSERVER_PRODUCCION_ENCRYPT=true",
                "SQLSERVER_PRODUCCION_TRUST_SERVER_CERTIFICATE=true",
                "SQLSERVER_PRUEBAS_SERVER=test-server",
                "SQLSERVER_PRUEBAS_DATABASE=Totales",
                "SQLSERVER_PRUEBAS_USER=reader",
                "SQLSERVER_PRUEBAS_PASSWORD=secret",
                "SQLSERVER_PRUEBAS_ENCRYPT=true",
                "SQLSERVER_PRUEBAS_TRUST_SERVER_CERTIFICATE=true",
            ]
        ),
        encoding="utf-8",
    )


def test_sqlserver_info_reports_config_without_secrets(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    _write_env(env_path)

    payload = _run([sys.executable, str(SQLSERVER_WRAPPER), "info", "--env-path", str(env_path)])

    assert payload["ok"] is True
    assert payload["domain"] == "sqlserver"
    assert payload["count"] == 1
    targets = payload["results"][0]["record"]["targets"]
    assert targets["general"]["configured"] is True
    assert targets["general"]["database"] == "Totales"
    assert targets["general"]["password_configured"] is True
    assert targets["semanal"]["configured"] is True
    assert "proceso semanal" in targets["semanal"]["role"]
    assert "secret" not in json.dumps(payload)


def test_sqlserver_info_missing_env_is_success_with_warnings(tmp_path: Path) -> None:
    payload = _run([sys.executable, str(SQLSERVER_WRAPPER), "info", "--env-path", str(tmp_path / "missing.env")])

    assert payload["ok"] is True
    assert payload["count"] == 1
    assert any(warning.startswith("target_incomplete:general") for warning in payload["warnings"])
    assert any(warning.startswith("target_incomplete:semanal") for warning in payload["warnings"])


def test_sqlserver_query_rejects_non_readonly_sql(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    _write_env(env_path)
    blocked = [
        ("update dbo.Tabla set a = 1", "only_select_or_cte_allowed"),
        ("select * into dbo.Copia from dbo.Tabla", "select_into_not_allowed"),
        ("select 1; select 2", "multiple_statements_not_allowed"),
        ("with x as (select 1 as a) delete from dbo.Tabla", "blocked_token:delete"),
        ("exec dbo.Proceso", "only_select_or_cte_allowed"),
    ]

    for sql, warning in blocked:
        code, payload = _run_any(
            [
                sys.executable,
                str(SQLSERVER_WRAPPER),
                "query",
                "--env-path",
                str(env_path),
                "--target",
                "produccion",
                "--sql",
                sql,
            ]
        )
        assert code != 0
        assert payload["ok"] is False
        assert payload["warnings"] == [warning]


def test_sqlserver_query_rejects_incomplete_target_config(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("SQLSERVER_PRODUCCION_SERVER=prod-server\n", encoding="utf-8")

    code, payload = _run_any(
        [
            sys.executable,
            str(SQLSERVER_WRAPPER),
            "query",
            "--env-path",
            str(env_path),
            "--target",
            "produccion",
            "--sql",
            "select 1",
        ]
    )

    assert code != 0
    assert payload["ok"] is False
    assert payload["warnings"] == ["target_config_incomplete"]
    assert payload["error"] == "database,user,password"


def test_empresa_cli_routes_sqlserver_info(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    _write_env(env_path)

    payload = _run(
        [
            sys.executable,
            str(EMPRESA_CLI),
            "sqlserver",
            "info",
            "--env-path",
            str(env_path),
        ]
    )

    assert payload["ok"] is True
    assert payload["domain"] == "sqlserver"
    assert payload["command"] == "info"


def test_sqlserver_query_serializes_rows_and_truncation(monkeypatch, tmp_path: Path) -> None:
    import sqlserver_llm.sqlserver_wrapper as wrapper

    env_path = tmp_path / ".env"
    _write_env(env_path)
    calls: dict[str, object] = {}

    class FakeCursor:
        description = [
            ("id", int, None, 4, 4, 0, False),
            ("nombre", str, None, 50, 50, 0, True),
        ]

        def execute(self, sql: str, *params: str) -> None:
            calls["sql"] = sql
            calls["params"] = params

        def fetchmany(self, size: int):
            calls["fetch_size"] = size
            return [(1, "uno"), (2, "dos"), (3, "tres")]

    class FakeConnection:
        def cursor(self) -> FakeCursor:
            return FakeCursor()

        def rollback(self) -> None:
            calls["rollback"] = True

        def close(self) -> None:
            calls["close"] = True

    def fake_connect(**kwargs):
        calls["connect_kwargs"] = kwargs
        return FakeConnection()

    fake_module = types.SimpleNamespace(connect=fake_connect)
    monkeypatch.setitem(sys.modules, "mssql_python", fake_module)

    args = wrapper.build_parser().parse_args(
        [
            "query",
            "--env-path",
            str(env_path),
            "--target",
            "prod",
            "--sql",
            "select ? as id",
            "--param",
            "1",
            "--max-rows",
            "2",
        ]
    )
    payload = args.func(args)

    assert payload["ok"] is True
    assert payload["warnings"] == ["target_alias_produccion_maps_to_general_tracking", "rows_truncated"]
    assert payload["results"][0]["target"] == "general"
    assert "tracking" in payload["results"][0]["target_role"]
    assert payload["results"][0]["row_count"] == 2
    assert payload["results"][0]["truncated"] is True
    assert payload["results"][0]["rows"] == [{"id": 1, "nombre": "uno"}, {"id": 2, "nombre": "dos"}]
    assert calls["params"] == ("1",)
    assert calls["fetch_size"] == 3
    assert calls["rollback"] is True
    assert calls["close"] is True
    assert calls["connect_kwargs"]["server"] == "prod-server"  # type: ignore[index]
    assert calls["connect_kwargs"]["uid"] == "reader"  # type: ignore[index]
    assert calls["connect_kwargs"]["pwd"] == "secret"  # type: ignore[index]
    assert "user" not in calls["connect_kwargs"]  # type: ignore[operator]
    assert "password" not in calls["connect_kwargs"]  # type: ignore[operator]


def test_sqlserver_describe_uses_metadata_query(monkeypatch, tmp_path: Path) -> None:
    import sqlserver_llm.sqlserver_wrapper as wrapper

    env_path = tmp_path / ".env"
    _write_env(env_path)
    calls: dict[str, object] = {}

    class FakeCursor:
        description = [("column_name", str, None, 50, 50, 0, False)]

        def execute(self, sql: str, *params: str) -> None:
            calls["sql"] = sql
            calls["params"] = params

        def fetchmany(self, size: int):
            return [("id",), ("año",)]

    class FakeConnection:
        def cursor(self) -> FakeCursor:
            return FakeCursor()

        def rollback(self) -> None:
            pass

        def close(self) -> None:
            pass

    fake_module = types.SimpleNamespace(connect=lambda **kwargs: FakeConnection())
    monkeypatch.setitem(sys.modules, "mssql_python", fake_module)

    args = wrapper.build_parser().parse_args(
        [
            "describe",
            "--env-path",
            str(env_path),
            "--target",
            "semanal",
            "--object",
            "RegistroMueblesPrensas",
        ]
    )
    payload = args.func(args)

    assert payload["ok"] is True
    assert payload["results"][0]["object"] == "dbo.RegistroMueblesPrensas"
    assert payload["results"][0]["target"] == "semanal"
    assert payload["results"][0]["columns"] == [{"column_name": "id"}, {"column_name": "año"}]
    assert calls["params"] == ("dbo.RegistroMueblesPrensas",)


def test_sqlserver_pruebas_alias_warns_it_is_weekly_production(monkeypatch, tmp_path: Path) -> None:
    import sqlserver_llm.sqlserver_wrapper as wrapper

    env_path = tmp_path / ".env"
    _write_env(env_path)

    class FakeCursor:
        description = [("ok", int, None, 4, 4, 0, False)]

        def execute(self, sql: str, *params: str) -> None:
            pass

        def fetchmany(self, size: int):
            return [(1,)]

    class FakeConnection:
        def cursor(self) -> FakeCursor:
            return FakeCursor()

        def rollback(self) -> None:
            pass

        def close(self) -> None:
            pass

    monkeypatch.setitem(sys.modules, "mssql_python", types.SimpleNamespace(connect=lambda **kwargs: FakeConnection()))
    args = wrapper.build_parser().parse_args(
        [
            "query",
            "--env-path",
            str(env_path),
            "--target",
            "pruebas",
            "--sql",
            "select 1 as ok",
        ]
    )
    payload = args.func(args)

    assert payload["ok"] is True
    assert payload["warnings"] == ["target_alias_pruebas_maps_to_weekly_production"]
    assert payload["results"][0]["target"] == "semanal"
