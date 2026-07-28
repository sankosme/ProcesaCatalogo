from __future__ import annotations

import pytest

from console_render import build_grouped_report, render_response


def test_build_grouped_report_creates_summary_and_sections() -> None:
    rows = [
        {"semana": 2, "ref2": 804, "linea": 11, "medida": "780x350", "piezas": 2},
        {"semana": 4, "ref2": 607, "linea": 18, "medida": "840x350", "piezas": 2},
        {"semana": 4, "ref2": 607, "linea": 19, "medida": "840x350", "piezas": 2},
    ]

    report = build_grouped_report(
        title="Costados V42 con canal",
        subtitle="Ano 26",
        rows=rows,
        group_key="semana",
        indicators=[{"label": "Piezas", "value": 6}],
        summary_columns=[
            {"key": "semana", "label": "Semana", "source": "semana", "align": "right"},
            {"key": "piezas", "label": "Piezas", "source": "piezas", "aggregate": "sum", "align": "right"},
            {"key": "lineas", "label": "Lineas", "aggregate": "count", "align": "right"},
            {"key": "refs", "label": "Refs", "source": "ref2", "aggregate": "count_distinct", "align": "right"},
            {"key": "medidas", "label": "Medidas", "source": "medida", "aggregate": "join_distinct"},
        ],
        detail_columns=[
            {"key": "ref2", "label": "Ref2", "align": "right"},
            {"key": "linea", "label": "Linea", "align": "right"},
            {"key": "medida", "label": "Medida", "align": "right", "style": "green", "max_width": 12},
        ],
        trace=[{"label": "table", "value": "dbo.despiece"}],
        section_title_template="Semana {group_value}",
    )

    assert report["title"] == "Costados V42 con canal"
    assert report["indicators"] == [{"label": "Piezas", "value": 6}]
    assert report["summary"]["rows"] == [
        {"semana": 2, "piezas": 2, "lineas": 1, "refs": 1, "medidas": "780x350"},
        {"semana": 4, "piezas": 4, "lineas": 2, "refs": 1, "medidas": "840x350"},
    ]
    assert report["sections"][0]["title"] == "Semana 2"
    assert report["sections"][0]["border_style"] == "magenta"
    assert report["sections"][0]["columns"][2]["style"] == "green"
    assert report["sections"][0]["columns"][2]["max_width"] == 12
    assert report["sections"][1]["rows"] == [
        {"ref2": 607, "linea": 18, "medida": "840x350"},
        {"ref2": 607, "linea": 19, "medida": "840x350"},
    ]
    assert report["trace"] == [{"label": "table", "value": "dbo.despiece"}]


def test_build_grouped_report_supports_min_max_and_decimal_sum() -> None:
    report = build_grouped_report(
        title="Informe",
        subtitle="Test",
        rows=[
            {"grupo": "B", "importe": "1.50", "fecha": "2026-01-02"},
            {"grupo": "B", "importe": "2,25", "fecha": "2026-01-01"},
        ],
        group_key="grupo",
        summary_columns=[
            {"key": "grupo", "source": "grupo"},
            {"key": "total", "source": "importe", "aggregate": "sum"},
            {"key": "desde", "source": "fecha", "aggregate": "min"},
            {"key": "hasta", "source": "fecha", "aggregate": "max"},
        ],
        detail_columns=[{"key": "importe"}],
    )

    assert report["summary"]["rows"] == [
        {"grupo": "B", "total": "3.75", "desde": "2026-01-01", "hasta": "2026-01-02"}
    ]


def test_build_grouped_report_rejects_unknown_aggregate() -> None:
    with pytest.raises(ValueError, match="unsupported_aggregate:avg"):
        build_grouped_report(
            title="Informe",
            subtitle="Test",
            rows=[{"grupo": 1, "valor": 2}],
            group_key="grupo",
            summary_columns=[{"key": "valor", "aggregate": "avg"}],
            detail_columns=[{"key": "valor"}],
        )


def test_build_grouped_report_output_renders_as_rich_report(capsys: pytest.CaptureFixture[str]) -> None:
    report = build_grouped_report(
        title="Costados V42 con canal",
        subtitle="Ano 26",
        rows=[{"semana": 2, "ref2": 804, "linea": 11, "medida": "780x350", "piezas": 2}],
        group_key="semana",
        summary_columns=[
            {"key": "semana", "source": "semana", "align": "right"},
            {"key": "piezas", "source": "piezas", "aggregate": "sum", "align": "right"},
        ],
        detail_columns=[
            {"key": "ref2", "align": "right"},
            {"key": "linea", "align": "right"},
            {"key": "medida", "align": "right"},
        ],
        section_title_template="Semana {group_value}",
    )

    render_response(
        {
            "ok": True,
            "domain": "sqlserver",
            "command": "query",
            "query": {"target": "semanal"},
            "sources_used": ["sqlserver_llm"],
            "count": 2,
            "results": [],
            "warnings": [],
            "rich_report": report,
        }
    )

    output = capsys.readouterr().out
    assert "Costados V42 con canal" in output
    assert "Semana 2" in output
    assert "780x350" in output
    assert "sqlserver_llm" in output
