"""
Consulta hibrida de contexto de mueble:
- contexto semantico desde Fase 3
- estructura manual desde SQL Server (ModulosColeccion)

Ejemplos:
    python query_mueble_contexto.py --id-modulo 2970
    python query_mueble_contexto.py --id-modulo 2970 --format json
    python query_mueble_contexto.py --id-modulo 2970 --mcp-profile mcp_sqlserverPruebas
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import query_fase3

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None


SQL_COLUMNS = [
    "Modulo",
    "Serie",
    "Catalogo",
    "TipoModulo",
    "TipoModulo2",
    "ClaseModulo",
    "Mano",
    "Alto",
    "Ancho",
    "Prof",
    "Activo",
    "VIGENTE",
    "PA",
    "PB",
    "PC",
    "PD",
    "PE",
    "PF",
    "PS",
    "PV",
    "Abatible",
    "Plegable_aba",
    "Plegable_Lat",
    "Basculante",
    "Elevable",
    "CarroExtr",
    "Rincon",
    "Esquina",
    "Cajones",
    "Cajones_Int",
    "Lateral",
    "PortaBombonas",
    "Portafregadero2Cajones",
    "CampanaIntegrada",
    "CombinaCon",
    "V22",
]

BOOLEAN_SQL_COLUMNS = {
    "Activo",
    "PA",
    "PB",
    "PC",
    "PD",
    "PE",
    "PF",
    "PS",
    "PV",
    "Abatible",
    "Plegable_aba",
    "Plegable_Lat",
    "Basculante",
    "Elevable",
    "CarroExtr",
    "Rincon",
    "Esquina",
    "Cajones",
    "Cajones_Int",
    "Lateral",
    "PortaBombonas",
    "Portafregadero2Cajones",
    "CampanaIntegrada",
}

FLAG_LABELS = {
    "Abatible": "abatible",
    "Plegable_aba": "plegable_abatible",
    "Plegable_Lat": "plegable_lateral",
    "Basculante": "basculante",
    "Elevable": "elevable",
    "CarroExtr": "carro_extraible",
    "Rincon": "rincon",
    "Esquina": "esquina",
    "Cajones": "cajones",
    "Cajones_Int": "cajones_interiores",
    "Lateral": "lateral",
    "PortaBombonas": "porta_bombonas",
    "Portafregadero2Cajones": "portafregadero_2_cajones",
    "CampanaIntegrada": "campana_integrada",
}


def _default_config_path() -> Path:
    return Path.home() / ".codex" / "config.toml"


def _read_toml(path: Path) -> Dict[str, Any]:
    if tomllib is None:
        raise RuntimeError("Python sin soporte tomllib; usa Python 3.11+")
    with open(path, "rb") as f:
        return tomllib.load(f)


def _parse_sqlserver_profile(config_path: Path, profile_name: str) -> Dict[str, str]:
    data = _read_toml(config_path)
    servers = data.get("mcp_servers", {}) or {}
    profile = servers.get(profile_name)
    if not isinstance(profile, dict):
        raise KeyError(f"No existe perfil MCP: {profile_name}")

    args = profile.get("args", []) or []
    recognized_flags = {"--server", "--database", "--user", "--password"}
    parsed: Dict[str, str] = {}
    index = 0
    while index < len(args):
        token = str(args[index])
        if (
            token in recognized_flags
            and index + 1 < len(args)
            and not str(args[index + 1]).startswith("--")
        ):
            parsed[token] = str(args[index + 1])
            index += 2
            continue
        index += 1

    required = {
        "--server": "server",
        "--database": "database",
        "--user": "user",
        "--password": "password",
    }
    missing = [flag for flag in required if flag not in parsed]
    if missing:
        raise ValueError(f"Perfil MCP incompleto, faltan: {', '.join(missing)}")

    return {
        "server": parsed["--server"],
        "database": parsed["--database"],
        "user": parsed["--user"],
        "password": parsed["--password"],
    }


def _coerce_value(column: str, value: str) -> Any:
    text = str(value or "").strip()
    if text == "":
        return None

    if column in BOOLEAN_SQL_COLUMNS:
        return text in {"1", "-1", "True", "true"}

    if column in {"Modulo", "CombinaCon", "V22", "VIGENTE"}:
        try:
            return int(float(text))
        except ValueError:
            return text

    return text


def _run_sqlcmd_query(connection: Dict[str, str], sql: str) -> List[Dict[str, Any]]:
    cmd = [
        "sqlcmd",
        "-S",
        connection["server"],
        "-d",
        connection["database"],
        "-U",
        connection["user"],
        "-P",
        connection["password"],
        "-W",
        "-s",
        "|",
        "-h",
        "-1",
        "-Q",
        sql,
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        error_text = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"sqlcmd fallo: {error_text or f'exit={result.returncode}'}")

    rows: List[Dict[str, Any]] = []
    for raw_line in (result.stdout or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("(") and line.endswith("rows affected)"):
            continue

        parts = [part.strip() for part in line.split("|")]
        if len(parts) != len(SQL_COLUMNS):
            continue

        row = {
            column: _coerce_value(column, parts[idx])
            for idx, column in enumerate(SQL_COLUMNS)
        }
        rows.append(row)
    return rows


def load_sql_module_rows(
    modulo_id: int,
    config_path: Path,
    profile_name: str,
    table_name: str = "ModulosColeccion",
) -> List[Dict[str, Any]]:
    connection = _parse_sqlserver_profile(config_path, profile_name)
    sql = (
        "SET NOCOUNT ON; "
        "SELECT "
        + ", ".join(f"[{column}]" for column in SQL_COLUMNS)
        + f" FROM [{table_name}] WHERE [Modulo] = {int(modulo_id)} "
        "ORDER BY [Serie];"
    )
    return _run_sqlcmd_query(connection, sql)


def load_phase3_module(root_dir: str, modulo_id: int) -> Dict[str, Any]:
    data = query_fase3.load_phase3_data(root_dir)
    args = argparse.Namespace(
        doc_key=None,
        id_modulo=modulo_id,
        tipo=None,
        tag=None,
        mecanismo=None,
        height_family=None,
        lote=None,
        source_idml=None,
        page=None,
        text=None,
        limit=50,
        format="json",
    )
    semantic_rows = query_fase3.query_semantic_modules(data, args)
    full_rows = query_fase3.build_output(semantic_rows, argparse.Namespace(format="full"), data)
    return {
        "semantic_rows": semantic_rows,
        "full_rows": full_rows,
    }


def _extract_active_flags(sql_rows: List[Dict[str, Any]]) -> List[str]:
    labels: List[str] = []
    if not sql_rows:
        return labels
    for column, label in FLAG_LABELS.items():
        if any(bool(row.get(column)) for row in sql_rows):
            labels.append(label)
    return labels


def _extract_platforms(sql_rows: List[Dict[str, Any]]) -> List[str]:
    platforms = []
    for platform in ["PA", "PB", "PC", "PD", "PE", "PF", "PS", "PV"]:
        if any(bool(row.get(platform)) for row in sql_rows):
            platforms.append(platform.replace("P", ""))
    return platforms


def _build_summary(phase3_payload: Dict[str, Any], sql_rows: List[Dict[str, Any]], modulo_id: int) -> str:
    semantic_rows = phase3_payload.get("semantic_rows", []) or []
    full_rows = phase3_payload.get("full_rows", []) or []
    first_semantic = semantic_rows[0] if semantic_rows else None
    first_full = full_rows[0] if full_rows else None

    lines: List[str] = [f"Modulo {modulo_id}"]

    if first_semantic:
        lines.append(
            f"Fase3: tipo={first_semantic.get('tipo_principal')} | "
            f"seccion={first_semantic.get('titulo_seccion')} | "
            f"lote={first_semantic.get('lote')}"
        )
        lines.append(f"Resumen: {first_semantic.get('resumen_constructivo')}")
        limitaciones = first_semantic.get("limitaciones", []) or []
        if limitaciones:
            lines.append("Limitaciones: " + " | ".join(limitaciones[:4]))

    if sql_rows:
        series = [str(row.get("Serie")).strip() for row in sql_rows if str(row.get("Serie") or "").strip()]
        tipo_modulos = sorted({str(row.get("TipoModulo") or "").strip() for row in sql_rows if str(row.get("TipoModulo") or "").strip()})
        tipo_modulos_2 = sorted({str(row.get("TipoModulo2") or "").strip() for row in sql_rows if str(row.get("TipoModulo2") or "").strip()})
        clases = sorted({str(row.get("ClaseModulo") or "").strip() for row in sql_rows if str(row.get("ClaseModulo") or "").strip()})
        manos = sorted({str(row.get("Mano") or "").strip() for row in sql_rows if str(row.get("Mano") or "").strip()})
        altos = sorted({str(row.get("Alto") or "").strip() for row in sql_rows if str(row.get("Alto") or "").strip()})
        anchos = sorted({str(row.get("Ancho") or "").strip() for row in sql_rows if str(row.get("Ancho") or "").strip()})
        profs = sorted({str(row.get("Prof") or "").strip() for row in sql_rows if str(row.get("Prof") or "").strip()})
        platforms = _extract_platforms(sql_rows)
        flags = _extract_active_flags(sql_rows)

        lines.append(
            f"SQL ModulosColeccion: {len(sql_rows)} fila(s)"
            + (f" | series={', '.join(series)}" if series else "")
        )
        if tipo_modulos:
            lines.append("TipoModulo: " + " | ".join(tipo_modulos))
        if tipo_modulos_2:
            lines.append("TipoModulo2: " + " | ".join(tipo_modulos_2))
        if clases:
            lines.append("ClaseModulo: " + " | ".join(clases))
        if altos or anchos or profs:
            lines.append(
                "Medidas SQL: "
                f"alto={', '.join(altos) or '-'} | "
                f"ancho={', '.join(anchos) or '-'} | "
                f"prof={', '.join(profs) or '-'}"
            )
        if manos:
            lines.append("Mano SQL: " + " | ".join(manos))
        if platforms:
            lines.append("Plataformas SQL: " + ", ".join(platforms))
        if flags:
            lines.append("Flags SQL: " + ", ".join(flags))
    else:
        lines.append("SQL ModulosColeccion: sin filas para este modulo.")

    if not first_semantic and not sql_rows and not first_full:
        lines.append("Sin informacion en Fase3 ni en ModulosColeccion.")

    return "\n".join(lines)


def build_combined_output(phase3_payload: Dict[str, Any], sql_rows: List[Dict[str, Any]], modulo_id: int) -> Dict[str, Any]:
    return {
        "id_modulo": modulo_id,
        "phase3": {
            "semantic_rows": phase3_payload.get("semantic_rows", []) or [],
            "full_rows": phase3_payload.get("full_rows", []) or [],
        },
        "sql_modulos_coleccion": {
            "row_count": len(sql_rows),
            "rows": sql_rows,
            "platforms": _extract_platforms(sql_rows),
            "active_flags": _extract_active_flags(sql_rows),
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Consulta hibrida Fase3 + ModulosColeccion")
    parser.add_argument("--id-modulo", type=int, required=True, help="ID de modulo a consultar")
    parser.add_argument("--root", default="output/fase3", help="Carpeta raiz de Fase 3")
    parser.add_argument(
        "--config-toml",
        default=str(_default_config_path()),
        help="Ruta a config.toml con perfiles MCP SQL",
    )
    parser.add_argument(
        "--mcp-profile",
        default="mcp_sqlserverPruebas",
        help="Perfil MCP en config.toml a reutilizar para SQL",
    )
    parser.add_argument(
        "--format",
        choices=["summary", "json"],
        default="summary",
        help="Formato de salida (default: summary)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        phase3_payload = load_phase3_module(args.root, args.id_modulo)
        sql_rows = load_sql_module_rows(
            modulo_id=args.id_modulo,
            config_path=Path(args.config_toml).expanduser(),
            profile_name=args.mcp_profile,
        )
    except Exception as exc:
        print(f"ERROR: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    if args.format == "summary":
        print(_build_summary(phase3_payload, sql_rows, args.id_modulo))
        return

    print(
        json.dumps(
            build_combined_output(phase3_payload, sql_rows, args.id_modulo),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
