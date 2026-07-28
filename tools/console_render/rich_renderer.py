from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .rich_report import is_rich_report, render_rich_report


MAX_COLUMNS = 8
MAX_CELL_LENGTH = 120
MAX_PANEL_LENGTH = 1200

COMMON_PRIORITY = (
    "id",
    "title",
    "name",
    "summary",
    "path",
    "updated",
    "created_at",
    "count",
    "status",
    "source",
)

PROFILE_COLUMNS = {
    "tinyrss": ("id", "title", "feed_title", "feed", "updated", "date_entered", "author", "unread", "link"),
    "sqlserver": (),
    "catalogo": ("dataset", "doc_key", "score", "titulo", "codigo", "referencia", "preview"),
    "conocimiento": ("title", "category", "kind", "status", "knowledge_date", "path", "summary"),
    "registro": ("timestamp", "project", "category", "result", "summary", "pending", "tags"),
    "gastos": ("fecha", "descripcion", "proveedor", "importe", "anio_mes", "emparejado", "ticket_id"),
    "common": COMMON_PRIORITY,
}

HIDDEN_FIELDS = {
    "content",
    "cached_content",
    "detail",
    "record",
    "rows",
}

FINANCIAL_REPORT_COLUMNS = {
    "bloque",
    "serie",
    "factura",
    "fecha",
    "portes",
    "bruto",
    "base",
    "iva",
    "total",
}


def render_response(payload: dict[str, Any], profile: str = "auto") -> None:
    """Print a human terminal view for an already-built JSON response."""
    console = Console(force_terminal=True, color_system="truecolor", legacy_windows=False)
    if not isinstance(payload, dict):
        console.print(Panel("Payload no valido: se esperaba un diccionario", title="ERROR", border_style="red"))
        return

    selected_profile = detect_profile(payload) if profile == "auto" else profile
    console.print(_build_view(payload, selected_profile))


def detect_profile(payload: dict[str, Any]) -> str:
    domain = str(payload.get("domain") or "").lower()
    if "tinyrss" in domain:
        return "tinyrss"
    if domain == "sqlserver":
        return "sqlserver"
    if domain == "catalogo":
        return "catalogo"
    if domain == "conocimiento":
        return "conocimiento"
    if domain == "registro":
        return "registro"
    if "gastos" in domain:
        return "gastos"
    return "common"


def _build_view(payload: dict[str, Any], profile: str) -> Group:
    parts: list[Any] = [_header(payload, profile)]
    warnings = _collect_warnings(payload, profile)

    if payload.get("ok") is False:
        error = payload.get("error")
        if error:
            parts.append(Panel(_format_value(error, MAX_PANEL_LENGTH), title="Error", border_style="red"))
        if warnings:
            parts.append(_list_panel("Warnings", warnings, "yellow"))
        parts.append(_sources_panel(payload))
        return Group(*[part for part in parts if part is not None])

    if is_rich_report(payload):
        parts.append(render_rich_report(payload))
    elif profile == "sqlserver":
        parts.append(_sqlserver_results(payload))
    elif profile == "conocimiento" and len(payload.get("results") or []) <= 5:
        parts.append(_knowledge_cards(payload))
    else:
        parts.append(_query_panel(payload))
        parts.append(_results_table(payload, profile))

    if warnings:
        parts.append(_list_panel("Warnings", warnings, "yellow"))
    parts.append(_sources_panel(payload))
    return Group(*[part for part in parts if part is not None])


def _header(payload: dict[str, Any], profile: str) -> Panel:
    ok = bool(payload.get("ok"))
    status = "OK" if ok else "ERROR"
    style = "green" if ok else "red"
    domain = str(payload.get("domain") or "-")
    command = str(payload.get("command") or "-")
    count_label = "count"
    count = payload.get("count", 0)
    if profile == "sqlserver" and command == "query":
        results = payload.get("results") or []
        if len(results) == 1 and isinstance(results[0], dict) and "row_count" in results[0]:
            count_label = "rows"
            count = results[0].get("row_count", count)
    query = payload.get("query") if isinstance(payload.get("query"), dict) else {}
    extra: list[str] = []
    if profile == "tinyrss" and query.get("label"):
        extra.append(f"label={query['label']}")
    if profile == "sqlserver" and query.get("target"):
        extra.append(f"target={query['target']}")
    if profile == "catalogo" and query.get("dataset"):
        extra.append(f"dataset={query['dataset']}")

    text = Text()
    text.append(status, style=f"bold {style}")
    text.append(f"  domain={domain}  command={command}  {count_label}={count}")
    if extra:
        text.append("  " + "  ".join(extra))
    return Panel(text, title=f"{domain} - {command}", border_style=style, box=box.ROUNDED)


def _query_panel(payload: dict[str, Any]) -> Panel:
    return Panel(_format_value(payload.get("query") or {}, MAX_PANEL_LENGTH), title="Query", border_style="blue")


def _sources_panel(payload: dict[str, Any]) -> Panel | None:
    sources = payload.get("sources_used") or []
    if not sources:
        return None
    return _list_panel("Fuentes", [str(source) for source in sources], "cyan")


def _list_panel(title: str, values: Sequence[str], style: str) -> Panel:
    body = "\n".join(f"- {value}" for value in values)
    return Panel(_truncate(body, MAX_PANEL_LENGTH), title=title, border_style=style)


def _results_table(payload: dict[str, Any], profile: str) -> Panel | Table:
    rows = _normalize_rows(payload.get("results") or [], profile)
    if not rows:
        return Panel(f"Sin resultados\ncount = {payload.get('count', 0)}", title="Resultados", border_style="dim")

    columns = _select_columns(rows, profile)
    table = Table(title="Resultados", box=box.SIMPLE_HEAVY, show_lines=False)
    for column in columns:
        justify = "right" if column in {"importe", "count", "score", "row_count"} else "left"
        table.add_column(column, overflow="fold", justify=justify)

    truncated = False
    for row in rows:
        cells: list[str] = []
        for column in columns:
            value = _format_value(row.get(column), MAX_CELL_LENGTH)
            truncated = truncated or _was_truncated(row.get(column), value)
            cells.append(value)
        table.add_row(*cells)
    if truncated:
        table.caption = "WARN: algunos valores se han truncado para consola."
    return table


def _sqlserver_results(payload: dict[str, Any]) -> Panel | Table:
    results = payload.get("results") or []
    if len(results) == 1 and isinstance(results[0], dict):
        result = results[0]
        rows = result.get("rows")
        if isinstance(rows, list):
            if _is_financial_report(rows):
                return _financial_report(rows)
            sql_payload = dict(payload)
            sql_payload["results"] = rows
            sql_payload["count"] = result.get("row_count", len(rows))
            return _results_table(sql_payload, "sqlserver")
        record = result.get("record")
        if isinstance(record, dict) and isinstance(record.get("targets"), dict):
            target_rows = [{"target": name, **value} for name, value in record["targets"].items() if isinstance(value, dict)]
            sql_payload = dict(payload)
            sql_payload["results"] = target_rows
            sql_payload["count"] = len(target_rows)
            return _results_table(sql_payload, "sqlserver")
    return _results_table(payload, "sqlserver")


def _is_financial_report(rows: Sequence[Any]) -> bool:
    if not rows:
        return False
    dict_rows = [row for row in rows if isinstance(row, dict)]
    if not dict_rows:
        return False
    keys = {str(key).lower() for row in dict_rows for key in row}
    return FINANCIAL_REPORT_COLUMNS.issubset(keys)


def _financial_report(rows: Sequence[Any]) -> Group:
    dict_rows = [row for row in rows if isinstance(row, dict)]
    totals = [
        row
        for row in dict_rows
        if str(row.get("bloque") or "").upper() in {"TOTAL", "RESUMEN"}
    ]
    details = [
        row
        for row in dict_rows
        if str(row.get("bloque") or "").upper() not in {"TOTAL", "RESUMEN"}
    ]

    parts: list[Any] = []
    if totals:
        parts.append(_financial_totals_table(totals))
    if details:
        for serie in _ordered_values(details, "serie"):
            serie_rows = [row for row in details if str(row.get("serie") or "") == serie]
            parts.append(_financial_detail_table(serie, serie_rows))
    if not parts:
        return Group(Panel("Sin filas financieras renderizables", title="Resultados", border_style="dim"))
    return Group(*parts)


def _financial_totals_table(rows: Sequence[dict[str, Any]]) -> Table:
    table = Table(title="TOTALES", box=box.SIMPLE_HEAVY, show_lines=False)
    table.add_column("Serie", style="bold cyan")
    table.add_column("Facturas", justify="right")
    for column in ("portes", "bruto", "base", "iva", "total"):
        table.add_column(column.upper(), justify="right")

    for row in rows:
        bloque = str(row.get("bloque") or "").upper()
        serie = str(row.get("serie") or "")
        label = "TOTAL" if bloque == "TOTAL" else serie
        style = "bold green" if bloque == "TOTAL" else "cyan"
        table.add_row(
            label,
            _format_value(row.get("factura"), 40),
            _format_number(row.get("portes")),
            _format_number(row.get("bruto")),
            _format_number(row.get("base")),
            _format_number(row.get("iva")),
            _format_number(row.get("total")),
            style=style,
        )
    return table


def _financial_detail_table(serie: str, rows: Sequence[dict[str, Any]]) -> Group:
    table = Table(title=f"Facturas {serie}", box=box.SIMPLE_HEAVY, show_lines=False)
    table.add_column("Serie", style="cyan", no_wrap=True)
    table.add_column("Factura", justify="right", no_wrap=True)
    table.add_column("Fecha", no_wrap=True)
    table.add_column("Portes", justify="right")
    table.add_column("Bruto", justify="right")
    table.add_column("Base", justify="right")
    table.add_column("Cuota IVA", justify="right")
    table.add_column("Total", justify="right", style="bold")

    payment_table = Table(title=f"Pagos y vencimientos {serie}", box=box.SIMPLE, show_lines=False)
    payment_table.add_column("Factura", justify="right", no_wrap=True)
    payment_table.add_column("Forma Pago", overflow="fold", max_width=24)
    payment_table.add_column("Vencimientos", overflow="fold", max_width=80)

    for row in rows:
        factura = str(row.get("factura") or "")
        factura_number = factura.replace(str(row.get("serie") or ""), "", 1).strip() or factura
        table.add_row(
            str(row.get("serie") or ""),
            factura_number,
            _format_value(row.get("fecha"), 20),
            _format_number(row.get("portes")),
            _format_number(row.get("bruto")),
            _format_number(row.get("base")),
            _format_number(row.get("iva")),
            _format_number(row.get("total")),
        )
        payment_table.add_row(
            factura_number,
            _format_value(row.get("forma_pago"), 60),
            _format_value(row.get("vencimientos"), 120),
        )
    return Group(table, payment_table)


def _ordered_values(rows: Sequence[dict[str, Any]], key: str) -> list[str]:
    values: list[str] = []
    for row in rows:
        value = str(row.get(key) or "")
        if value and value not in values:
            values.append(value)
    return values


def _knowledge_cards(payload: dict[str, Any]) -> Panel | Group:
    results = payload.get("results") or []
    if not results:
        return Panel(f"Sin resultados\ncount = {payload.get('count', 0)}", title="Resultados", border_style="dim")

    cards: list[Panel] = []
    for item in results:
        if not isinstance(item, dict):
            cards.append(Panel(_format_value(item, MAX_PANEL_LENGTH), title="Resultado", border_style="green"))
            continue
        title = str(item.get("title") or item.get("id") or item.get("path") or "Resultado")
        lines = []
        for key in PROFILE_COLUMNS["conocimiento"]:
            if key in item and item.get(key) not in (None, ""):
                lines.append(f"{key}: {_format_value(item.get(key), MAX_CELL_LENGTH)}")
        cards.append(Panel("\n".join(lines) or _format_value(item, MAX_PANEL_LENGTH), title=title, border_style="green"))
    return Group(*cards)


def _normalize_rows(results: Iterable[Any], profile: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in results:
        if isinstance(item, dict):
            base = _flatten_record(item, profile)
            rows.append(base)
        else:
            rows.append({"value": item})
    return rows


def _flatten_record(item: dict[str, Any], profile: str) -> dict[str, Any]:
    if profile == "sqlserver" and isinstance(item.get("record"), dict):
        return {key: value for key, value in item["record"].items() if key not in HIDDEN_FIELDS}

    flattened = {key: value for key, value in item.items() if key not in HIDDEN_FIELDS}
    record = item.get("record")
    if isinstance(record, Mapping):
        for key, value in record.items():
            flattened.setdefault(str(key), value)
    return flattened


def _select_columns(rows: Sequence[dict[str, Any]], profile: str) -> list[str]:
    counter: Counter[str] = Counter()
    for row in rows:
        counter.update(key for key, value in row.items() if value not in (None, "", [], {}))

    priority = PROFILE_COLUMNS.get(profile) or COMMON_PRIORITY
    columns = [column for column in priority if counter.get(column)]
    for column, _ in counter.most_common():
        if column not in columns:
            columns.append(column)
        if len(columns) >= MAX_COLUMNS:
            break
    return columns[:MAX_COLUMNS] or ["value"]


def _collect_warnings(payload: dict[str, Any], profile: str) -> list[str]:
    warnings = [str(warning) for warning in payload.get("warnings") or []]
    if profile == "tinyrss":
        for item in payload.get("results") or []:
            if isinstance(item, dict) and item.get("ingesta_last_error"):
                warnings.append(str(item["ingesta_last_error"]))
    return warnings


def _format_value(value: Any, limit: int) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    return _truncate(text, limit)


def _format_number(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        number = Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        return _format_value(value, 40)
    formatted = f"{number:,.2f}"
    return formatted.replace(",", "_").replace(".", ",").replace("_", ".")


def _truncate(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 3)].rstrip() + "..."


def _was_truncated(original: Any, rendered: str) -> bool:
    if original is None:
        return False
    if isinstance(original, (dict, list, tuple)):
        raw = json.dumps(original, ensure_ascii=False, separators=(",", ":"))
    else:
        raw = str(original)
    return len(raw.replace("\r", " ").replace("\n", " ")) > len(rendered)
