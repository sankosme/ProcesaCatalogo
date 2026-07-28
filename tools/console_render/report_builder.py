from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence


SUPPORTED_AGGREGATES = {"count", "sum", "count_distinct", "join_distinct", "min", "max"}


def build_grouped_report(
    *,
    title: str,
    subtitle: str,
    rows: Sequence[Mapping[str, Any]],
    group_key: str,
    summary_columns: Sequence[Mapping[str, Any]],
    detail_columns: Sequence[Mapping[str, Any]],
    indicators: Sequence[Mapping[str, Any]] | None = None,
    trace: Sequence[Mapping[str, Any]] | None = None,
    section_title_template: str = "{group_label} {group_value}",
) -> dict[str, Any]:
    groups = _group_rows(rows, group_key)
    summary_rows: list[dict[str, Any]] = []
    sections: list[dict[str, Any]] = []

    summary_defs = [_normalize_column(column) for column in summary_columns]
    detail_defs = [_normalize_column(column) for column in detail_columns]

    for group_value, group_rows in groups:
        summary_rows.append(_build_summary_row(group_value, group_rows, summary_defs, group_key))
        sections.append(
            {
                "title": section_title_template.format(
                    group_label=_column_label(group_key),
                    group_key=group_key,
                    group_value=group_value,
                ),
                "border_style": "magenta",
                "header_style": "bold magenta",
                "title_style": "bold magenta",
                "columns": [_public_column(column) for column in detail_defs],
                "rows": [_detail_row(row, detail_defs) for row in group_rows],
            }
        )

    return {
        "title": title,
        "subtitle": subtitle,
        "indicators": [dict(item) for item in (indicators or [])],
        "summary": {
            "title": "Resumen",
            "border_style": "cyan",
            "header_style": "bold cyan",
            "title_style": "bold cyan",
            "columns": [_public_column(column) for column in summary_defs],
            "rows": summary_rows,
        },
        "sections": sections,
        "trace": [dict(item) for item in (trace or [])],
    }


def _group_rows(rows: Sequence[Mapping[str, Any]], group_key: str) -> list[tuple[Any, list[Mapping[str, Any]]]]:
    grouped: dict[Any, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row.get(group_key)].append(row)
    return sorted(grouped.items(), key=lambda item: _sort_key(item[0]))


def _sort_key(value: Any) -> tuple[int, Any]:
    if value is None:
        return (2, "")
    try:
        return (0, Decimal(str(value)))
    except (InvalidOperation, ValueError):
        return (1, str(value))


def _normalize_column(column: Mapping[str, Any]) -> dict[str, Any]:
    if not column.get("key"):
        raise ValueError("report_column_missing_key")
    normalized = dict(column)
    aggregate = normalized.get("aggregate")
    if aggregate is not None and str(aggregate) not in SUPPORTED_AGGREGATES:
        raise ValueError(f"unsupported_aggregate:{aggregate}")
    normalized["key"] = str(normalized["key"])
    if normalized.get("source") is not None:
        normalized["source"] = str(normalized["source"])
    return normalized


def _public_column(column: Mapping[str, Any]) -> dict[str, Any]:
    result = {
        "key": column["key"],
        "label": column.get("label") or _column_label(str(column["key"])),
    }
    for optional in ("align", "no_wrap", "style", "header_style", "max_width", "overflow"):
        if optional in column:
            result[optional] = column[optional]
    return result


def _build_summary_row(
    group_value: Any,
    rows: Sequence[Mapping[str, Any]],
    columns: Sequence[Mapping[str, Any]],
    group_key: str,
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for column in columns:
        key = str(column["key"])
        aggregate = column.get("aggregate")
        source = str(column.get("source") or key)
        if aggregate is None:
            result[key] = group_value if source == group_key or key == group_key else _first_value(rows, source)
        else:
            result[key] = _aggregate(rows, str(aggregate), source)
    return result


def _aggregate(rows: Sequence[Mapping[str, Any]], aggregate: str, source: str) -> Any:
    values = [row.get(source) for row in rows]
    non_empty = [value for value in values if value not in (None, "")]

    if aggregate == "count":
        return len(rows)
    if aggregate == "sum":
        return _format_decimal(sum((_to_decimal(value) for value in non_empty), Decimal("0")))
    if aggregate == "count_distinct":
        return len({_value_key(value) for value in non_empty})
    if aggregate == "join_distinct":
        return ", ".join(str(value) for value in sorted({_value_key(value) for value in non_empty}, key=str))
    if aggregate == "min":
        return min(non_empty, key=_sort_key) if non_empty else ""
    if aggregate == "max":
        return max(non_empty, key=_sort_key) if non_empty else ""
    raise ValueError(f"unsupported_aggregate:{aggregate}")


def _detail_row(row: Mapping[str, Any], columns: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {str(column["key"]): row.get(str(column.get("source") or column["key"]), "") for column in columns}


def _first_value(rows: Sequence[Mapping[str, Any]], source: str) -> Any:
    for row in rows:
        value = row.get(source)
        if value not in (None, ""):
            return value
    return ""


def _to_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _format_decimal(value: Decimal) -> int | str:
    if value == value.to_integral_value():
        return int(value)
    return str(value.normalize())


def _value_key(value: Any) -> str:
    return str(value)


def _column_label(key: str) -> str:
    return str(key).replace("_", " ").strip().title()
