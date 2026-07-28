from __future__ import annotations

from typing import Any, Mapping, Sequence

from rich import box
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


MAX_CELL_LENGTH = 80


def is_rich_report(payload: Mapping[str, Any]) -> bool:
    return isinstance(payload.get("rich_report"), Mapping)


def render_rich_report(payload: Mapping[str, Any]) -> Group:
    report = payload.get("rich_report")
    if not isinstance(report, Mapping):
        return Group(Panel("Payload rich_report no valido", title="ERROR", border_style="red"))

    parts: list[Any] = [_header(report)]

    indicators = report.get("indicators")
    if isinstance(indicators, Sequence) and not isinstance(indicators, (str, bytes)):
        indicator_table = _indicators_table(indicators)
        if indicator_table is not None:
            parts.append(Panel(indicator_table, title="Indicadores", border_style="green"))

    summary = report.get("summary")
    if isinstance(summary, Mapping):
        table = _report_table(
            summary,
            default_title="Resumen",
            default_border_style="cyan",
            default_header_style="bold cyan",
            default_title_style="bold cyan",
        )
        if table is not None:
            parts.append(table)

    sections = report.get("sections")
    if isinstance(sections, Sequence) and not isinstance(sections, (str, bytes)):
        for section in sections:
            if isinstance(section, Mapping):
                table = _report_table(
                    section,
                    default_title="Detalle",
                    default_border_style="magenta",
                    default_header_style="bold magenta",
                    default_title_style="bold magenta",
                )
                if table is not None:
                    parts.append(table)

    trace = report.get("trace")
    if isinstance(trace, Sequence) and not isinstance(trace, (str, bytes)):
        trace_table = _trace_table(trace)
        if trace_table is not None:
            parts.append(Panel(trace_table, title="Trazabilidad", border_style="cyan"))

    return Group(*parts)


def _header(report: Mapping[str, Any]) -> Panel:
    title = _text_value(report.get("title"), 160) or "Informe Rich"
    subtitle = _text_value(report.get("subtitle"), 500)
    text = Text()
    text.append(title, style="bold white")
    if subtitle:
        text.append("\n")
        text.append(subtitle, style="cyan")
    return Panel(text, border_style="cyan", box=box.ROUNDED)


def _indicators_table(indicators: Sequence[Any]) -> Table | None:
    rows = [item for item in indicators if isinstance(item, Mapping)]
    if not rows:
        return None

    table = Table(box=box.SIMPLE, show_header=False, expand=False)
    table.add_column("Metrica", style="bold")
    table.add_column("Valor", justify="right", style="cyan")
    for item in rows:
        label = _text_value(item.get("label"), 60)
        value = _text_value(item.get("value"), 80)
        if label or value:
            table.add_row(label, value)
    return table


def _report_table(
    section: Mapping[str, Any],
    default_title: str,
    default_border_style: str,
    default_header_style: str,
    default_title_style: str,
) -> Table | None:
    columns = section.get("columns")
    rows = section.get("rows")
    if not isinstance(columns, Sequence) or isinstance(columns, (str, bytes)):
        return None
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return None

    column_defs = [column for column in columns if isinstance(column, Mapping) and column.get("key")]
    row_defs = [row for row in rows if isinstance(row, Mapping)]
    if not column_defs:
        return None

    title = _text_value(section.get("title"), 120) or default_title
    table = Table(
        title=title,
        box=box.SIMPLE_HEAVY,
        show_lines=False,
        border_style=_text_value(section.get("border_style"), 40) or default_border_style,
        header_style=_text_value(section.get("header_style"), 60) or default_header_style,
        title_style=_text_value(section.get("title_style"), 60) or default_title_style,
    )
    for column in column_defs:
        key = str(column.get("key"))
        label = _text_value(column.get("label"), 40) or key
        align = str(column.get("align") or "").lower()
        justify = "right" if align == "right" else "center" if align == "center" else "left"
        no_wrap = bool(column.get("no_wrap"))
        max_width = _optional_int(column.get("max_width"))
        overflow = _text_value(column.get("overflow"), 20) or "fold"
        style = _text_value(column.get("style"), 60)
        header_style = _text_value(column.get("header_style"), 60)
        table.add_column(
            label,
            justify=justify,
            overflow=overflow,
            no_wrap=no_wrap,
            max_width=max_width,
            style=style,
            header_style=header_style,
        )

    for row in row_defs:
        cells = [_text_value(row.get(str(column.get("key"))), MAX_CELL_LENGTH) for column in column_defs]
        table.add_row(*cells)
    return table


def _trace_table(trace: Sequence[Any]) -> Table | None:
    rows = [item for item in trace if isinstance(item, Mapping)]
    if not rows:
        return None

    table = Table(box=box.SIMPLE, show_header=False, expand=False)
    table.add_column("Campo", style="bold cyan")
    table.add_column("Valor", overflow="fold")
    for item in rows:
        label = _text_value(item.get("label"), 60)
        value = _text_value(item.get("value"), 200)
        if label or value:
            table.add_row(label, value)
    return table


def _text_value(value: Any, limit: int) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r", " ").replace("\n", " ")
    return _truncate(text, limit)


def _optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _truncate(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 3)].rstrip() + "..."
