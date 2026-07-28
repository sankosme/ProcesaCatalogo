from __future__ import annotations

import pytest

from console_render import detect_profile, render_response


def test_detect_profile_uses_domain() -> None:
    assert detect_profile({"domain": "tinyrss_mariadb"}) == "tinyrss"
    assert detect_profile({"domain": "sqlserver"}) == "sqlserver"
    assert detect_profile({"domain": "catalogo"}) == "catalogo"
    assert detect_profile({"domain": "conocimiento"}) == "conocimiento"
    assert detect_profile({"domain": "registro"}) == "registro"
    assert detect_profile({"domain": "gastos"}) == "gastos"
    assert detect_profile({"domain": "otro"}) == "common"


def test_render_response_with_results_and_nested_values(capsys: pytest.CaptureFixture[str]) -> None:
    payload = {
        "ok": True,
        "domain": "catalogo",
        "command": "search",
        "query": {"text": "portafregadero"},
        "sources_used": ["catalogo_llm"],
        "count": 1,
        "results": [
            {
                "dataset": "fase3",
                "doc_key": "doc-1",
                "score": 9,
                "record": {"titulo": "Titulo", "componentes": [{"id": 1}]},
                "preview": "texto largo " * 40,
            }
        ],
        "warnings": ["sample_warning"],
    }

    render_response(payload)

    output = capsys.readouterr().out
    assert "catalogo" in output
    assert "Resultados" in output
    assert "sample_warning" in output
    assert "catalogo_llm" in output
    assert "..." in output


def test_render_response_without_results(capsys: pytest.CaptureFixture[str]) -> None:
    render_response(
        {
            "ok": True,
            "domain": "common",
            "command": "search",
            "query": {},
            "sources_used": [],
            "count": 0,
            "results": [],
            "warnings": [],
        }
    )

    assert "Sin resultados" in capsys.readouterr().out


def test_render_response_error_shows_error_and_warnings(capsys: pytest.CaptureFixture[str]) -> None:
    render_response(
        {
            "ok": False,
            "domain": "desconocido",
            "command": None,
            "query": {"domain": "x"},
            "sources_used": [],
            "count": 0,
            "results": [],
            "warnings": ["unknown_domain"],
            "error": "detalle",
        }
    )

    output = capsys.readouterr().out
    assert "ERROR" in output
    assert "unknown_domain" in output
    assert "detalle" in output


def test_render_response_rich_report_uses_structured_layout(capsys: pytest.CaptureFixture[str]) -> None:
    render_response(
        {
            "ok": True,
            "domain": "sqlserver",
            "command": "query",
            "query": {"target": "semanal"},
            "sources_used": ["sqlserver_llm"],
            "count": 78,
            "results": [],
            "warnings": ["canal_null_textual_filter"],
            "rich_report": {
                "title": "Costados V42 con canal",
                "subtitle": "Ano 26 · SQLSERVER\\PRUEVAS · Totales.dbo.despiece",
                "indicators": [
                    {"label": "Piezas", "value": 78},
                    {"label": "Lineas agrupadas", "value": 38},
                ],
                "summary": {
                    "title": "Resumen por semana",
                    "columns": [
                        {"key": "semana", "label": "Semana", "align": "right"},
                        {"key": "piezas", "label": "Piezas", "align": "right"},
                    ],
                    "rows": [
                        {"semana": 2, "piezas": 2},
                        {"semana": 4, "piezas": 6},
                    ],
                },
                "sections": [
                    {
                        "title": "Semana 2",
                        "columns": [
                            {"key": "ref2", "label": "Ref2", "align": "right"},
                            {"key": "linea", "label": "Linea", "align": "right"},
                            {"key": "medida", "label": "Medida", "align": "right"},
                        ],
                        "rows": [{"ref2": 804, "linea": 11, "medida": "780x350"}],
                    }
                ],
                "trace": [
                    {"label": "server", "value": "SQLSERVER\\PRUEVAS"},
                    {"label": "table", "value": "dbo.despiece"},
                ],
            },
        }
    )

    output = capsys.readouterr().out
    assert "Costados V42 con canal" in output
    assert "Indicadores" in output
    assert "Resumen por semana" in output
    assert "Semana 2" in output
    assert "780x350" in output
    assert "canal_null_textual_filter" in output
    assert "Trazabilidad" in output
    assert "sqlserver_llm" in output


def test_render_response_sqlserver_financial_report_uses_report_layout(capsys: pytest.CaptureFixture[str]) -> None:
    render_response(
        {
            "ok": True,
            "domain": "sqlserver",
            "command": "query",
            "query": {"target": "general"},
            "sources_used": ["sqlserver_llm"],
            "count": 1,
            "results": [
                {
                    "row_count": 3,
                    "rows": [
                        {
                            "bloque": "TOTAL",
                            "serie": "GENERAL",
                            "factura": "2 facturas",
                            "fecha": "2026",
                            "portes": "11.38",
                            "bruto": "1000.00",
                            "base": "1011.38",
                            "iva": "212.39",
                            "total": "1223.77",
                            "forma_pago": "Cliente 23059",
                            "vencimientos": "SCB + ASCB",
                        },
                        {
                            "bloque": "RESUMEN",
                            "serie": "SCB",
                            "factura": "1 factura",
                            "fecha": "2026",
                            "portes": "11.38",
                            "bruto": "1000.00",
                            "base": "1011.38",
                            "iva": "212.39",
                            "total": "1223.77",
                            "forma_pago": "Subtotal por serie",
                            "vencimientos": "Agrupado en grano factura",
                        },
                        {
                            "bloque": "DETALLE",
                            "serie": "SCB",
                            "factura": "SCB 52",
                            "fecha": "16/01/2026",
                            "portes": "11.38",
                            "bruto": "1000.00",
                            "base": "1011.38",
                            "iva": "212.39",
                            "total": "1223.77",
                            "forma_pago": "GIRO A 30 DÍAS",
                            "vencimientos": "15/02/2026 1.223,77",
                        },
                    ],
                }
            ],
            "warnings": [],
        }
    )

    output = capsys.readouterr().out
    assert "TOTALES" in output
    assert "Facturas SCB" in output
    assert "GIRO A" in output
    assert "15/02/2026" in output
    assert "1.223,77" in output
