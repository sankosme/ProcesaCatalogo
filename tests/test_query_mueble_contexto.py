"""
Tests para query_mueble_contexto.py.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_module():
    module_path = Path(__file__).parent.parent / "query_mueble_contexto.py"
    spec = importlib.util.spec_from_file_location("query_mueble_contexto_module", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_parse_sqlserver_profile_and_summary(tmp_path):
    module = _load_module()

    config_path = tmp_path / "config.toml"
    config_path.write_text(
        """
[mcp_servers.mcp_sqlserverPruebas]
args = ["--sqlserver", "--server", "demo\\\\pruebas", "--database", "Totales", "--user", "user1", "--password", "secret1"]
""".strip(),
        encoding="utf-8",
    )

    profile = module._parse_sqlserver_profile(config_path, "mcp_sqlserverPruebas")
    assert profile == {
        "server": "demo\\pruebas",
        "database": "Totales",
        "user": "user1",
        "password": "secret1",
    }

    phase3_payload = {
        "semantic_rows": [
            {
                "tipo_principal": "escamoteable",
                "titulo_seccion": "Sistema de puertas escamoteables",
                "lote": "Lote Demo",
                "resumen_constructivo": "escamoteable: demo",
                "limitaciones": ["Obligatorio V-22 (CIC)"],
            }
        ],
        "full_rows": [
            {
                "doc_key": "demo::module::2970",
                "id_modulo": 2970,
            }
        ],
    }
    sql_rows = [
        {
            "Serie": "A",
            "TipoModulo": "COL",
            "TipoModulo2": "ESC",
            "ClaseModulo": "COLUMNA",
            "Mano": "I/D",
            "Alto": "222-250",
            "Ancho": "120-140",
            "Prof": "70",
            "PA": True,
            "PB": False,
            "PC": False,
            "PD": False,
            "PE": True,
            "PF": False,
            "PS": False,
            "PV": False,
            "Abatible": False,
            "Plegable_aba": False,
            "Plegable_Lat": False,
            "Basculante": False,
            "Elevable": False,
            "CarroExtr": False,
            "Rincon": False,
            "Esquina": False,
            "Cajones": False,
            "Cajones_Int": False,
            "Lateral": False,
            "PortaBombonas": False,
            "Portafregadero2Cajones": False,
            "CampanaIntegrada": False,
            "Activo": True,
            "Modulo": 2970,
            "CombinaCon": None,
            "V22": 22,
            "VIGENTE": 1,
        }
    ]

    summary = module._build_summary(phase3_payload, sql_rows, 2970)
    assert "Modulo 2970" in summary
    assert "escamoteable" in summary
    assert "SQL ModulosColeccion: 1 fila(s)" in summary
    assert "Plataformas SQL: A, E" in summary

    combined = module.build_combined_output(phase3_payload, sql_rows, 2970)
    assert combined["id_modulo"] == 2970
    assert combined["sql_modulos_coleccion"]["platforms"] == ["A", "E"]
    assert combined["sql_modulos_coleccion"]["active_flags"] == []
