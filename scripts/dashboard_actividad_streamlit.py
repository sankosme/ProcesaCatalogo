r"""
Vista minimalista del registro local de actividad de Codex.

Uso:
    .\.venv\Scripts\python.exe -m streamlit run scripts/dashboard_actividad_streamlit.py
    .\.venv\Scripts\python.exe -m streamlit run scripts/dashboard_actividad_streamlit.py -- --db-path C:\ruta\registro.sqlite3
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from st_keyup import st_keyup
from st_aggrid import AgGrid, GridOptionsBuilder
from streamlit_sortables import sort_items


@dataclass(frozen=True)
class FieldDef:
    label: str
    data_key: str
    width: str = "medium"
    description: str = ""


APP_TITLE = "Registro actividad Codex"
APP_SUBTITLE = (
    "Vista de tabla simple sobre SQLite local. Filtro en tiempo real, rango de fechas y hasta dos agrupaciones."
)
DEFAULT_ACTIVITY_HOME = Path.home() / ".codex" / "data" / "registro-actividad"
DEFAULT_DB_PATH = DEFAULT_ACTIVITY_HOME / "registro.sqlite3"
COLUMN_WIDTH_PRESETS = {
    "small": 132,
    "medium": 196,
    "large": 320,
}
GRID_INTERNAL_ROW_ID = "__row_id__"
FIELD_DEFS: dict[str, FieldDef] = {
    "activity": FieldDef("Actividad", "summary_display", "large", "Resumen corto de la intervencion."),
    "category": FieldDef("Categoria", "category_display", "small", "Area tecnica o tipo de trabajo."),
    "detail": FieldDef("Detalle", "detail_display", "large", "Descripcion compacta del contenido tecnico."),
    "date": FieldDef("Fecha", "timestamp_display", "small", "Fecha local del registro."),
    "project": FieldDef("Proyecto", "project_display", "medium", "Proyecto o aplicacion afectada."),
    "result": FieldDef("Resultado", "result_display", "small", "Estado funcional o tecnico."),
    "sync": FieldDef("Sync", "sync_display", "small", "Estado de sincronizacion con Notion."),
    "origin": FieldDef("Origen", "origin_display", "small", "Origen del registro."),
    "tags": FieldDef("Tags", "tags_display", "medium", "Etiquetas asociadas."),
    "sql": FieldDef("Objetos SQL", "sql_objects_display", "large", "Objetos SQL implicados."),
    "pending": FieldDef("Pendientes", "pending_display", "large", "Pendientes abiertos."),
    "files": FieldDef("Ficheros", "files_display", "large", "Ficheros relevantes."),
    "validation": FieldDef("Validacion", "validation_display", "large", "Notas de validacion."),
}
DEFAULT_VISIBLE_FIELDS = ["activity", "category", "detail", "date", "project", "result", "sync"]
GROUP_OPTIONS: list[tuple[str, str]] = [
    ("Sin agrupar", ""),
    ("Fecha", "date"),
    ("Proyecto", "project"),
    ("Categoria", "category"),
    ("Resultado", "result"),
    ("Sync", "sync"),
    ("Origen", "origin"),
]
GROUP_ICONS = {
    "date": "📅",
    "project": "🗂️",
    "category": "🏷️",
    "result": "📌",
    "sync": "🔄",
    "origin": "🧭",
    "": "•",
}
GROUP_TONES = {
    "date": "group-tone-date",
    "project": "group-tone-project",
    "category": "group-tone-category",
    "result": "group-tone-result",
    "sync": "group-tone-sync",
    "origin": "group-tone-origin",
    "": "group-tone-neutral",
}
SORTABLE_STYLE = """
.sortable-component {
  background: transparent;
  padding: 0;
  gap: 0.75rem;
}

.sortable-container {
  background: #ffffff;
  border: 1px solid #dbe4ef;
  border-radius: 16px;
  min-height: 84px;
  padding: 0.8rem 0.85rem 0.75rem 0.85rem;
  box-shadow: 0 10px 24px rgba(37, 54, 92, 0.04);
}

.sortable-container-header {
  font-family: "Instrument Sans", sans-serif;
  color: #5f6f86;
  font-size: 0.8rem;
  font-weight: 700;
  letter-spacing: 0.02em;
  margin-bottom: 0.5rem;
}

.sortable-container-body {
  background: #f4f8fc;
  border-radius: 12px;
  padding: 0.35rem;
}

.sortable-item {
  font-family: "Instrument Sans", sans-serif;
  font-size: 0.84rem;
  font-weight: 600;
  color: #24324a;
  background: #ffffff;
  border: 1px solid #d7e0ea;
  border-radius: 999px;
  padding: 0.35rem 0.72rem;
  margin: 0.15rem;
  box-shadow: 0 2px 8px rgba(40, 61, 96, 0.05);
}

.sortable-item:hover {
  border-color: #9eb9da;
  background: #fdfefe;
}
"""
APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');

:root {
  --page-bg: #fbfcfd;
  --surface: #ffffff;
  --surface-soft: #f5f8fc;
  --line: #e2eaf2;
  --text: #233048;
  --muted: #64748b;
  --accent: #4c7ff0;
  --accent-soft: #edf4ff;
  --green-soft: #e9f8ef;
  --amber-soft: #fff1df;
  --violet-soft: #f0ebff;
  --rose-soft: #ffe9ee;
  --sky-soft: #eaf7ff;
}

.stApp {
  background:
    radial-gradient(circle at top left, rgba(76, 127, 240, 0.08), transparent 24%),
    linear-gradient(180deg, #ffffff 0%, var(--page-bg) 100%);
  color: var(--text);
}

html, body, [class*="css"] {
  font-family: "Instrument Sans", "Segoe UI", sans-serif;
}

header[data-testid="stHeader"] {
  background: rgba(251, 252, 253, 0.9);
}

[data-testid="stSidebar"] {
  background: #eef3f8;
  border-right: 1px solid #dde6ef;
}

[data-testid="stSidebar"] .block-container {
  padding-top: 1.2rem;
}

.block-container {
  max-width: none;
  padding-top: 1.8rem;
  padding-bottom: 2rem;
  padding-left: 1.4rem;
  padding-right: 1.55rem;
}

.page-head {
  margin-bottom: 1rem;
}

.page-head h1 {
  margin: 0 0 0.35rem 0;
  color: var(--text);
  font-size: 2.35rem;
  line-height: 1.02;
  letter-spacing: -0.04em;
  font-weight: 700;
}

.page-head p {
  margin: 0;
  max-width: 74rem;
  color: var(--muted);
  font-size: 1rem;
  line-height: 1.55;
}

.view-meta {
  margin-top: 0.7rem;
  color: var(--muted);
  font-size: 0.92rem;
}

.sidebar-note {
  margin: 0 0 0.8rem 0;
  color: var(--muted);
  font-size: 0.88rem;
  line-height: 1.45;
}

.sidebar-grouping-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin: 0.2rem 0 0.9rem 0;
}

.sidebar-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.42rem;
  border-radius: 999px;
  padding: 0.34rem 0.7rem;
  background: #ffffff;
  border: 1px solid #dbe4ef;
  color: var(--text);
  font-size: 0.82rem;
  font-weight: 600;
  box-shadow: 0 6px 16px rgba(37, 54, 92, 0.05);
}

.sidebar-pill-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.2rem;
  height: 1.2rem;
  border-radius: 999px;
  background: var(--surface-soft);
  font-size: 0.72rem;
}

.field-picker-help {
  margin: 0.3rem 0 0.85rem 0;
  color: var(--muted);
  font-size: 0.84rem;
}

.group-card {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  margin: 1.15rem 0 0.55rem 0;
  padding: 0.7rem 0.9rem;
  border-radius: 16px;
  border: 1px solid transparent;
}

.group-level-0 {
  margin-top: 1.4rem;
}

.group-level-1 {
  margin-left: 0;
  padding: 0.58rem 0.78rem;
}

.group-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.78);
  font-size: 1rem;
}

.group-copy {
  display: flex;
  flex-direction: column;
  gap: 0.08rem;
}

.group-title {
  color: var(--text);
  font-size: 1rem;
  font-weight: 700;
  line-height: 1.1;
}

.group-level-1 .group-title {
  font-size: 0.95rem;
}

.group-subtitle {
  color: var(--muted);
  font-size: 0.84rem;
}

.group-badge {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 0.26rem 0.64rem;
  background: rgba(255, 255, 255, 0.86);
  color: var(--text);
  font-size: 0.78rem;
  font-weight: 700;
}

.group-tone-date {
  background: var(--accent-soft);
  border-color: #cfe0ff;
}

.group-tone-project {
  background: var(--green-soft);
  border-color: #d0ecd9;
}

.group-tone-category {
  background: var(--amber-soft);
  border-color: #f4d4a4;
}

.group-tone-result {
  background: var(--rose-soft);
  border-color: #f1c0cd;
}

.group-tone-sync {
  background: var(--sky-soft);
  border-color: #cbe8fb;
}

.group-tone-origin {
  background: var(--violet-soft);
  border-color: #d9ceff;
}

.group-tone-neutral {
  background: #f2f4f7;
  border-color: #e3e8ef;
}

.mono {
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
}

div[data-testid="stDataFrame"] {
  border: 1px solid var(--line);
  border-radius: 18px;
  overflow: hidden;
  background: var(--surface);
  box-shadow: 0 18px 40px rgba(36, 50, 74, 0.04);
}

.group-indent {
  border-left: 1px solid rgba(160, 179, 201, 0.26);
  padding-left: 0.35rem;
}

.record-sheet {
  padding-top: 0.15rem;
}

.record-sheet h2 {
  margin: 0;
  color: var(--text);
  font-size: 2rem;
  line-height: 1.08;
  letter-spacing: -0.03em;
}

.record-meta {
  margin: 0.5rem 0 1.15rem 0;
  color: var(--muted);
  font-size: 0.95rem;
}

.record-grid {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr);
  gap: 0.85rem 1rem;
}

.record-label {
  color: #728197;
  font-size: 0.95rem;
  font-weight: 600;
}

.record-value {
  color: var(--text);
  font-size: 1rem;
  line-height: 1.55;
  min-width: 0;
}

.record-block {
  white-space: pre-wrap;
}

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.chip {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 0.22rem 0.58rem;
  font-size: 0.84rem;
  font-weight: 600;
  line-height: 1.2;
  background: #eef3f8;
  color: var(--text);
}

.chip-soft-green {
  background: var(--green-soft);
}

.chip-soft-amber {
  background: var(--amber-soft);
}

.chip-soft-blue {
  background: var(--accent-soft);
}

.chip-soft-violet {
  background: var(--violet-soft);
}

.chip-soft-rose {
  background: var(--rose-soft);
}
</style>
"""


def parse_runtime_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--db-path", dest="db_path", help="Ruta al fichero SQLite del registro.")
    return parser.parse_known_args(argv)[0]


RUNTIME_ARGS = parse_runtime_args(sys.argv[1:])


def resolve_db_path() -> Path:
    if RUNTIME_ARGS.db_path:
        return Path(RUNTIME_ARGS.db_path).expanduser().resolve()
    activity_home = os.getenv("CODEX_ACTIVITY_HOME")
    if activity_home:
        return Path(activity_home).expanduser().resolve() / "registro.sqlite3"
    return DEFAULT_DB_PATH.resolve()


def resolve_prefs_path(db_path: Path) -> Path:
    return db_path.with_name("dashboard_prefs.json")


def read_preferences(prefs_path: Path) -> dict[str, object]:
    if not prefs_path.exists():
        return {}
    try:
        return json.loads(prefs_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def write_preferences(
    prefs_path: Path,
    *,
    visible_fields: list[str],
    available_fields: list[str],
    column_widths: dict[str, int],
    primary_group: str,
    secondary_group: str,
) -> None:
    payload = {
        "visible_fields": visible_fields,
        "available_fields": available_fields,
        "column_widths": column_widths,
        "primary_group": primary_group,
        "secondary_group": secondary_group,
    }
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    prefs_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def sanitize_visible_fields(value: object) -> list[str]:
    if not isinstance(value, list):
        return list(DEFAULT_VISIBLE_FIELDS)
    fields = [field_id for field_id in value if field_id in FIELD_DEFS]
    return fields or list(DEFAULT_VISIBLE_FIELDS)


def sanitize_available_fields(value: object, visible_fields: list[str]) -> list[str]:
    baseline = [field_id for field_id in FIELD_DEFS if field_id not in visible_fields]
    if not isinstance(value, list):
        return baseline

    available = [field_id for field_id in value if field_id in FIELD_DEFS and field_id not in visible_fields]
    for field_id in baseline:
        if field_id not in available:
            available.append(field_id)
    return available


def sanitize_column_widths(value: object) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, int] = {}
    for field_id, width in value.items():
        if field_id not in FIELD_DEFS:
            continue
        if isinstance(width, int) and width >= 80:
            result[field_id] = width
            continue
        if isinstance(width, str) and width in COLUMN_WIDTH_PRESETS:
            result[field_id] = COLUMN_WIDTH_PRESETS[width]
    return result


def normalize_group_label(label: object) -> str:
    valid_labels = [item[0] for item in GROUP_OPTIONS]
    label_text = str(label or "")
    if label_text in valid_labels:
        return label_text
    return "Sin agrupar"


def init_preferences(prefs_path: Path) -> None:
    prefs_state_key = "dashboard_prefs_loaded_path"
    if st.session_state.get(prefs_state_key) == str(prefs_path):
        return

    prefs = read_preferences(prefs_path)
    visible_fields = sanitize_visible_fields(prefs.get("visible_fields"))
    available_fields = sanitize_available_fields(prefs.get("available_fields"), visible_fields)
    column_widths = sanitize_column_widths(prefs.get("column_widths"))
    primary_group = normalize_group_label(prefs.get("primary_group") or "Fecha")
    primary_field = dict(GROUP_OPTIONS).get(primary_group, "")
    secondary_options = group_options_for_secondary(primary_field)
    secondary_labels = [label for label, _ in secondary_options]
    preferred_secondary = str(prefs.get("secondary_group") or "Proyecto")
    secondary_group = preferred_secondary if preferred_secondary in secondary_labels else secondary_labels[0]

    st.session_state["dashboard_visible_fields"] = visible_fields
    st.session_state["dashboard_available_fields"] = available_fields
    st.session_state["dashboard_column_widths"] = column_widths
    st.session_state["dashboard_primary_group"] = primary_group
    st.session_state["dashboard_secondary_group"] = secondary_group
    st.session_state[prefs_state_key] = str(prefs_path)


def safe_json_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    text = str(value).strip()
    if not text:
        return []

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return [text]

    if not isinstance(parsed, list):
        return [text]

    return [str(item).strip() for item in parsed if str(item).strip()]


def normalize_text(value: object) -> str:
    return " ".join(str(value or "").split()).strip()


def escape_html(value: object) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def default_column_width(field_id: str) -> int:
    return COLUMN_WIDTH_PRESETS.get(FIELD_DEFS[field_id].width, COLUMN_WIDTH_PRESETS["medium"])


def init_column_widths() -> dict[str, int]:
    widths = sanitize_column_widths(st.session_state.get("dashboard_column_widths"))
    st.session_state["dashboard_column_widths"] = widths
    return widths


def compute_sorter_key(visible_fields: list[str], hidden_fields: list[str]) -> str:
    payload = "|".join(visible_fields + ["--"] + hidden_fields)
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:10]
    return f"dashboard_field_sorter_{digest}"


def truncate_text(value: object, max_length: int) -> str:
    text = normalize_text(value)
    if len(text) <= max_length:
        return text
    return text[: max_length - 3].rstrip() + "..."


def first_non_empty(*values: object) -> str:
    for value in values:
        text = normalize_text(value)
        if text:
            return text
    return ""


def compact_list(values: Iterable[str], *, max_items: int = 2, limit: int = 140) -> str:
    cleaned = [normalize_text(value) for value in values if normalize_text(value)]
    if not cleaned:
        return ""
    if len(cleaned) > max_items:
        text = ", ".join(cleaned[:max_items]) + f" (+{len(cleaned) - max_items})"
    else:
        text = ", ".join(cleaned)
    return truncate_text(text, limit)


def build_search_blob(row: pd.Series) -> str:
    values: list[str] = [
        str(row.get("project", "")),
        str(row.get("category", "")),
        str(row.get("summary", "")),
        str(row.get("detail", "")),
        str(row.get("validation", "")),
        str(row.get("result", "")),
        str(row.get("notion_status", "")),
        str(row.get("origin", "")),
        " ".join(row.get("files", [])),
        " ".join(row.get("sql_objects", [])),
        " ".join(row.get("db_targets", [])),
        " ".join(row.get("pending_items", [])),
        " ".join(row.get("tags", [])),
    ]
    return " ".join(values).lower()


@st.cache_data(ttl=20, show_spinner=False)
def load_activities(db_path_str: str) -> pd.DataFrame:
    db_path = Path(db_path_str)
    if not db_path.exists():
        return pd.DataFrame()

    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        dataframe = pd.read_sql_query(
            """
            SELECT *
            FROM activities
            ORDER BY datetime(timestamp) DESC, datetime(created_at) DESC
            """,
            conn,
        )

    if dataframe.empty:
        return dataframe

    defaults = {
        "detail": "",
        "validation": "",
        "files_json": "[]",
        "sql_objects_json": "[]",
        "db_targets_json": "[]",
        "pending_json": "[]",
        "tags_json": "[]",
        "origin": "",
        "context_root": "",
        "notion_status": "pending",
        "notion_page_id": "",
        "notion_last_error": "",
        "created_at": "",
    }
    for column_name, default_value in defaults.items():
        if column_name not in dataframe.columns:
            dataframe[column_name] = default_value

    list_columns = {
        "files": "files_json",
        "sql_objects": "sql_objects_json",
        "db_targets": "db_targets_json",
        "pending_items": "pending_json",
        "tags": "tags_json",
    }
    for target_column, source_column in list_columns.items():
        dataframe[target_column] = dataframe[source_column].apply(safe_json_list)

    dataframe["summary"] = dataframe["summary"].fillna("").astype(str).str.strip()
    dataframe["detail"] = dataframe["detail"].fillna("").astype(str).str.strip()
    dataframe["validation"] = dataframe["validation"].fillna("").astype(str).str.strip()
    dataframe["timestamp_dt"] = (
        pd.to_datetime(dataframe["timestamp"], errors="coerce", utc=True).dt.tz_convert("Europe/Berlin")
    )
    dataframe["timestamp_day"] = dataframe["timestamp_dt"].dt.date
    dataframe["timestamp_display"] = dataframe["timestamp_dt"].dt.strftime("%d/%m/%Y").fillna("Sin fecha")
    dataframe["summary_display"] = dataframe["summary"].apply(lambda value: truncate_text(value, 92) or "Sin resumen")
    dataframe["detail_preview"] = dataframe.apply(
        lambda row: first_non_empty(
            row.get("detail", ""),
            row.get("validation", ""),
            compact_list(row.get("sql_objects", []), max_items=1),
            compact_list(row.get("pending_items", []), max_items=1),
        ),
        axis=1,
    )
    dataframe["detail_display"] = dataframe["detail_preview"].apply(lambda value: normalize_text(value) or "-")
    dataframe["project_display"] = dataframe["project"].apply(lambda value: normalize_text(value) or "-")
    dataframe["category_display"] = dataframe["category"].apply(lambda value: normalize_text(value) or "-")
    dataframe["result_display"] = dataframe["result"].apply(lambda value: normalize_text(value) or "-")
    dataframe["sync_display"] = dataframe["notion_status"].apply(lambda value: normalize_text(value) or "-")
    dataframe["origin_display"] = dataframe["origin"].apply(lambda value: normalize_text(value) or "-")
    dataframe["tags_display"] = dataframe["tags"].apply(lambda values: compact_list(values, max_items=3, limit=120) or "-")
    dataframe["sql_objects_display"] = dataframe["sql_objects"].apply(
        lambda values: compact_list(values, max_items=2, limit=140) or "-"
    )
    dataframe["pending_display"] = dataframe["pending_items"].apply(
        lambda values: compact_list(values, max_items=2, limit=140) or "-"
    )
    dataframe["files_display"] = dataframe["files"].apply(lambda values: compact_list(values, max_items=2, limit=140) or "-")
    dataframe["validation_display"] = dataframe["validation"].apply(lambda value: truncate_text(value, 120) or "-")
    dataframe["search_blob"] = dataframe.apply(build_search_blob, axis=1)
    return dataframe


def init_visible_fields() -> list[str]:
    visible_fields = sanitize_visible_fields(st.session_state.get("dashboard_visible_fields"))
    st.session_state["dashboard_visible_fields"] = visible_fields
    return visible_fields


def init_available_fields(visible_fields: list[str]) -> list[str]:
    available_fields = sanitize_available_fields(st.session_state.get("dashboard_available_fields"), visible_fields)
    st.session_state["dashboard_available_fields"] = available_fields
    return available_fields


def build_field_tooltips(dataframe: pd.DataFrame) -> dict[str, str]:
    tooltip_map: dict[str, str] = {}
    for field_id, definition in FIELD_DEFS.items():
        sample = ""
        if definition.data_key in dataframe.columns:
            for value in dataframe[definition.data_key].tolist():
                normalized = normalize_text(value)
                if normalized and normalized != "-":
                    sample = truncate_text(normalized, 120)
                    break
        tooltip = definition.description
        if sample:
            tooltip = f"{tooltip}\nEjemplo: {sample}" if tooltip else f"Ejemplo: {sample}"
        tooltip_map[definition.label] = tooltip or definition.label
    return tooltip_map


def inject_sortable_tooltips(tooltip_map: dict[str, str]) -> None:
    payload = json.dumps(tooltip_map, ensure_ascii=False)
    components.html(
        f"""
        <script>
        const tooltipMap = {payload};
        function applyTooltips() {{
          const root = window.parent.document;
          const frames = root.querySelectorAll("iframe[src*='streamlit_sortables.sortable_items']");
          frames.forEach((frame) => {{
            try {{
              const doc = frame.contentDocument || frame.contentWindow.document;
              if (!doc) return;
              doc.querySelectorAll(".sortable-item").forEach((item) => {{
                const label = (item.textContent || "").trim();
                const tip = tooltipMap[label];
                if (tip) {{
                  item.setAttribute("title", tip);
                }}
              }});
            }} catch (error) {{}}
          }});
        }}
        applyTooltips();
        const timer = window.setInterval(applyTooltips, 900);
        window.addEventListener("beforeunload", () => window.clearInterval(timer));
        </script>
        """,
        height=0,
        width=0,
    )


def inject_aggrid_reflow_fix() -> None:
    components.html(
        """
        <script>
        function triggerGridReflow() {
          const root = window.parent;
          const doc = root?.document;
          if (!doc) return;

          root.dispatchEvent(new Event("resize"));

          doc.querySelectorAll("iframe[title='st_aggrid.AgGrid.agGrid']").forEach((frame) => {
            try {
              frame.contentWindow?.dispatchEvent(new Event("resize"));
            } catch (error) {}
          });
        }

        [120, 360, 900, 1800].forEach((delay) => {
          window.setTimeout(triggerGridReflow, delay);
        });
        </script>
        """,
        height=0,
        width=0,
    )


def render_field_picker(dataframe: pd.DataFrame, visible_fields: list[str]) -> tuple[list[str], list[str]]:
    hidden_fields = init_available_fields(visible_fields)
    label_by_id = {field_id: definition.label for field_id, definition in FIELD_DEFS.items()}
    id_by_label = {definition.label: field_id for field_id, definition in FIELD_DEFS.items()}

    sortable_input = [
        {"header": "Columnas visibles", "items": [label_by_id[field_id] for field_id in visible_fields]},
        {"header": "Disponibles", "items": [label_by_id[field_id] for field_id in hidden_fields]},
    ]

    st.markdown(
        '<p class="field-picker-help">Arrastra campos entre visibles y disponibles. El orden visible y el tooltip se respetan en la tabla.</p>',
        unsafe_allow_html=True,
    )
    sortable_output = sort_items(
        sortable_input,
        multi_containers=True,
        direction="horizontal",
        custom_style=SORTABLE_STYLE,
        key=compute_sorter_key(visible_fields, hidden_fields),
    )
    inject_sortable_tooltips(build_field_tooltips(dataframe))

    if not sortable_output or len(sortable_output) != 2:
        return visible_fields, hidden_fields

    next_visible = [id_by_label[label] for label in sortable_output[0]["items"] if label in id_by_label]
    if not next_visible:
        next_visible = list(DEFAULT_VISIBLE_FIELDS)
    next_available = [id_by_label[label] for label in sortable_output[1]["items"] if label in id_by_label]
    next_available = sanitize_available_fields(next_available, next_visible)

    st.session_state["dashboard_visible_fields"] = next_visible
    st.session_state["dashboard_available_fields"] = next_available
    return next_visible, next_available


def normalize_date_bounds(
    start_date: object,
    end_date: object,
    min_date: object,
    max_date: object,
) -> tuple[object, object]:
    if start_date is None:
        start_date = min_date
    if end_date is None:
        end_date = max_date
    if start_date > end_date:
        start_date, end_date = end_date, start_date
    return start_date, end_date


def apply_filters(
    dataframe: pd.DataFrame,
    *,
    search_text: str,
    start_date: object,
    end_date: object,
) -> pd.DataFrame:
    filtered = dataframe.copy()

    term = search_text.strip().lower()
    if term:
        filtered = filtered[filtered["search_blob"].str.contains(term, na=False, regex=False)]

    if start_date and end_date:
        filtered = filtered[filtered["timestamp_day"].between(start_date, end_date, inclusive="both")]

    return filtered.reset_index(drop=True)


def build_table_frame(dataframe: pd.DataFrame, visible_fields: list[str]) -> pd.DataFrame:
    table_data: dict[str, pd.Series] = {
        GRID_INTERNAL_ROW_ID: dataframe["id"],
    }
    for field_id in visible_fields:
        definition = FIELD_DEFS[field_id]
        table_data[field_id] = dataframe[definition.data_key].fillna("")
    return pd.DataFrame(table_data)


def build_grid_state(
    visible_fields: list[str],
    available_fields: list[str],
    column_widths: dict[str, int],
) -> list[dict[str, object]]:
    ordered_fields = visible_fields + available_fields
    return [
        {
            "colId": field_id,
            "hide": field_id in available_fields,
            "width": column_widths.get(field_id, default_column_width(field_id)),
        }
        for field_id in ordered_fields
    ]


def sync_session_from_grid_state(columns_state: object) -> None:
    if not isinstance(columns_state, list):
        return

    visible_fields: list[str] = []
    available_fields: list[str] = []
    column_widths = init_column_widths()

    for item in columns_state:
        if not isinstance(item, dict):
            continue
        field_id = item.get("colId")
        if field_id not in FIELD_DEFS:
            continue
        if isinstance(item.get("width"), int) and item["width"] >= 80:
            column_widths[field_id] = int(item["width"])
        if item.get("hide"):
            available_fields.append(field_id)
        else:
            visible_fields.append(field_id)

    if not visible_fields:
        visible_fields = list(DEFAULT_VISIBLE_FIELDS)

    available_fields = sanitize_available_fields(available_fields, visible_fields)
    st.session_state["dashboard_visible_fields"] = visible_fields
    st.session_state["dashboard_available_fields"] = available_fields
    st.session_state["dashboard_column_widths"] = column_widths


def render_record_value(value: str, *, class_name: str = "") -> str:
    if not value:
        return '<div class="record-value">-</div>'
    classes = "record-value"
    if class_name:
        classes = f"{classes} {class_name}"
    return f'<div class="{classes}">{escape_html(value)}</div>'


def render_chip_row(values: list[str], *, tone: str = "") -> str:
    cleaned = [normalize_text(value) for value in values if normalize_text(value)]
    if not cleaned:
        return render_record_value("-")
    tone_class = f" {tone}" if tone else ""
    chips = "".join(f'<span class="chip{tone_class}">{escape_html(value)}</span>' for value in cleaned)
    return f'<div class="record-value"><div class="chip-row">{chips}</div></div>'


def format_detail_date(record: pd.Series) -> str:
    timestamp_dt = record.get("timestamp_dt")
    if pd.isna(timestamp_dt):
        return "Sin fecha"
    return pd.Timestamp(timestamp_dt).strftime("%d/%m/%Y %H:%M")


def build_record_rows(record: pd.Series) -> list[tuple[str, str]]:
    return [
        ("Fecha", render_record_value(format_detail_date(record))),
        ("Proyecto", render_chip_row([record.get("project_display", "-")], tone="chip-soft-rose")),
        ("Categoria", render_chip_row([record.get("category_display", "-")], tone="chip-soft-green")),
        ("Resultado", render_chip_row([record.get("result_display", "-")], tone="chip-soft-blue")),
        ("Sync", render_chip_row([record.get("sync_display", "-")], tone="chip-soft-violet")),
        ("Origen", render_record_value(normalize_text(record.get("origin_display", "-")) or "-")),
        ("Resumen", render_record_value(normalize_text(record.get("summary", "")) or "Sin resumen", class_name="record-block")),
        ("Detalle", render_record_value(normalize_text(record.get("detail", "")) or "Sin detalle", class_name="record-block")),
        ("Objetos SQL", render_record_value("\n".join(record.get("sql_objects", [])) or "-", class_name="record-block")),
        ("BDs", render_record_value("\n".join(record.get("db_targets", [])) or "-", class_name="record-block")),
        ("Ficheros", render_record_value("\n".join(record.get("files", [])) or "-", class_name="record-block")),
        ("Pendientes", render_record_value("\n".join(record.get("pending_items", [])) or "-", class_name="record-block")),
        ("Tags", render_chip_row(record.get("tags", []), tone="chip-soft-amber")),
        ("Validacion", render_record_value(normalize_text(record.get("validation", "")) or "-", class_name="record-block")),
    ]


def close_record_dialog() -> None:
    st.session_state["dashboard_detail_record_id"] = None


@st.dialog("Ficha del registro", width="large", on_dismiss=close_record_dialog)
def render_record_dialog(record: pd.Series) -> None:
    subtitle_bits = [
        normalize_text(record.get("project_display", "")),
        normalize_text(record.get("category_display", "")),
        format_detail_date(record),
    ]
    subtitle = " · ".join(bit for bit in subtitle_bits if bit and bit != "-")
    rows_html = "".join(
        f'<div class="record-label">{escape_html(label)}</div>{value_html}'
        for label, value_html in build_record_rows(record)
    )
    st.markdown(
        f"""
        <div class="record-sheet">
            <h2>{escape_html(normalize_text(record.get("summary", "")) or "Registro de actividad")}</h2>
            <div class="record-meta">{escape_html(subtitle)}</div>
            <div class="record-grid">{rows_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Cerrar", use_container_width=False):
        close_record_dialog()
        st.rerun()


def render_table(
    dataframe: pd.DataFrame,
    visible_fields: list[str],
    available_fields: list[str],
    table_key: str,
) -> None:
    table_frame = build_table_frame(dataframe, visible_fields)
    column_widths = init_column_widths()
    has_saved_widths = any(field_id in column_widths for field_id in visible_fields)
    grid_epoch = int(st.session_state.get("dashboard_grid_epoch", 0))

    builder = GridOptionsBuilder.from_dataframe(table_frame)
    builder.configure_selection("single", use_checkbox=False, suppressRowDeselection=True)
    builder.configure_grid_options(
        headerHeight=40,
        suppressMenuHide=False,
        suppressFieldDotNotation=True,
        ensureDomOrder=True,
        animateRows=False,
        suppressColumnVirtualisation=False,
    )
    builder.configure_column(GRID_INTERNAL_ROW_ID, hide=True, suppressColumnsToolPanel=True)
    for field_id in visible_fields:
        builder.configure_column(
            field=field_id,
            header_name=FIELD_DEFS[field_id].label,
            wrapText=True,
            autoHeight=True,
            resizable=True,
            sortable=False,
            filter=False,
            tooltipField=field_id,
            width=column_widths.get(field_id, default_column_width(field_id)),
            cellStyle={
                "whiteSpace": "normal",
                "lineHeight": "1.45",
                "wordBreak": "break-word",
                "overflowWrap": "anywhere",
            },
        )

    grid_options = builder.build()
    if has_saved_widths:
        grid_options.pop("autoSizeStrategy", None)

    response = AgGrid(
        table_frame,
        gridOptions=grid_options,
        key=f"{table_key}_v{grid_epoch}",
        height=None,
        allow_unsafe_jscode=False,
        data_return_mode="AS_INPUT",
        update_on=["rowDoubleClicked", "columnMoved", "columnVisible", "dragStopped"],
        theme="streamlit",
        custom_css={
            ".ag-root-wrapper": {"border": "none", "border-radius": "18px"},
            ".ag-header": {"border-bottom": "1px solid #e2eaf2"},
            ".ag-row": {"transition": "background-color 120ms ease, box-shadow 120ms ease"},
            ".ag-cell": {
                "line-height": "1.45",
                "padding-top": "8px",
                "padding-bottom": "8px",
                "overflow": "hidden !important",
            },
            ".ag-cell-wrapper": {"align-items": "flex-start", "overflow": "hidden !important"},
            ".ag-cell-value": {
                "white-space": "normal !important",
                "overflow": "hidden !important",
                "overflow-wrap": "anywhere !important",
                "word-break": "break-word !important",
                "text-overflow": "unset !important",
            },
            ".ag-row-hover .ag-cell": {
                "background-color": "#f8fbff !important",
            },
            ".ag-row-selected .ag-cell": {
                "background-color": "#eaf3ff !important",
                "border-top": "1px solid #c9ddff !important",
                "border-bottom": "1px solid #c9ddff !important",
            },
            ".ag-row-selected .ag-cell:first-child": {
                "border-left": "1px solid #c9ddff !important",
            },
            ".ag-row-selected .ag-cell:last-child": {
                "border-right": "1px solid #c9ddff !important",
            },
            ".ag-row-selected.ag-row-hover .ag-cell": {
                "background-color": "#e1eeff !important",
            },
            ".ag-cell-focus, .ag-cell-focus:not(.ag-cell-range-selected)": {
                "border": "1px solid transparent !important",
                "box-shadow": "none !important",
                "outline": "none !important",
            },
        },
    )

    if response.columns_state:
        sync_session_from_grid_state(response.columns_state)

    if response.event_data and response.event_data.get("type") == "rowDoubleClicked":
        event_data = response.event_data.get("data") or {}
        row_id = event_data.get(GRID_INTERNAL_ROW_ID)
        if row_id is None and hasattr(response, "selected_rows") and not response.selected_rows.empty:
            row_id = response.selected_rows.iloc[0].get(GRID_INTERNAL_ROW_ID)
        if row_id is not None:
            st.session_state["dashboard_detail_record_id"] = row_id


def group_options_for_secondary(primary_field: str) -> list[tuple[str, str]]:
    return [option for option in GROUP_OPTIONS if option[1] != primary_field]


def resolve_group_fields(primary_label: str, secondary_label: str) -> list[str]:
    primary_field = dict(GROUP_OPTIONS)[primary_label]
    secondary_field = dict(group_options_for_secondary(primary_field))[secondary_label]
    return [primary_field, secondary_field]


def render_grouping_preview(primary_label: str, secondary_label: str) -> None:
    labels = [label for label in [primary_label, secondary_label] if label != "Sin agrupar"]
    if not labels:
        st.markdown(
            '<div class="sidebar-grouping-preview"><span class="sidebar-pill">Sin agrupaciones</span></div>',
            unsafe_allow_html=True,
        )
        return

    parts: list[str] = []
    for label in labels:
        field_id = dict(GROUP_OPTIONS)[label]
        parts.append(
            f'<span class="sidebar-pill"><span class="sidebar-pill-icon">{escape_html(GROUP_ICONS.get(field_id, "•"))}</span>{escape_html(label)}</span>'
        )
    st.markdown(
        f'<div class="sidebar-grouping-preview">{"".join(parts)}</div>',
        unsafe_allow_html=True,
    )


def render_sidebar(
    dataframe: pd.DataFrame,
) -> tuple[list[str], list[str], str, str, str, object, object]:
    min_date = dataframe["timestamp_day"].min()
    max_date = dataframe["timestamp_day"].max()
    visible_fields = init_visible_fields()
    init_column_widths()
    current_start = st.session_state.get("dashboard_start_date", min_date)
    current_end = st.session_state.get("dashboard_end_date", max_date)
    current_start, current_end = normalize_date_bounds(current_start, current_end, min_date, max_date)
    st.session_state["dashboard_start_date"] = current_start
    st.session_state["dashboard_end_date"] = current_end
    if "dashboard_search_text" not in st.session_state:
        st.session_state["dashboard_search_text"] = ""

    primary_labels = [label for label, _ in GROUP_OPTIONS]
    secondary_label = "Sin agrupar"

    with st.sidebar:
        st.title("Vista")

        primary_label = st.selectbox(
            "Agrupar 1",
            options=primary_labels,
            key="dashboard_primary_group",
        )
        primary_field = dict(GROUP_OPTIONS)[primary_label]
        secondary_options = group_options_for_secondary(primary_field)
        secondary_labels = [label for label, _ in secondary_options]
        if st.session_state.get("dashboard_secondary_group") not in secondary_labels:
            st.session_state["dashboard_secondary_group"] = secondary_labels[0]
        secondary_label = st.selectbox(
            "Agrupar 2",
            options=secondary_labels,
            key="dashboard_secondary_group",
        )
        render_grouping_preview(primary_label, secondary_label)

        search_text = st_keyup(
            "Buscar",
            key="dashboard_search_text",
            debounce=120,
            placeholder="actividad, proyecto, detalle, SQL...",
        )
        start_date = st.date_input(
            "Desde",
            key="dashboard_start_date",
            format="DD/MM/YYYY",
        )
        end_date = st.date_input(
            "Hasta",
            key="dashboard_end_date",
            format="DD/MM/YYYY",
        )
        start_date, end_date = normalize_date_bounds(start_date, end_date, min_date, max_date)

        action_cols = st.columns(2)
        refresh_pressed = action_cols[0].button("Refrescar", use_container_width=True)
        reset_pressed = action_cols[1].button("Reset vista", use_container_width=True)

        if refresh_pressed:
            st.cache_data.clear()
            st.rerun()

        if reset_pressed:
            st.session_state["dashboard_visible_fields"] = list(DEFAULT_VISIBLE_FIELDS)
            st.session_state["dashboard_available_fields"] = sanitize_available_fields([], DEFAULT_VISIBLE_FIELDS)
            st.session_state["dashboard_column_widths"] = {}
            st.session_state["dashboard_primary_group"] = "Fecha"
            st.session_state["dashboard_secondary_group"] = "Proyecto"
            st.session_state["dashboard_search_text"] = ""
            st.session_state["dashboard_start_date"] = min_date
            st.session_state["dashboard_end_date"] = max_date
            st.session_state["dashboard_detail_record_id"] = None
            st.rerun()

        st.markdown("---")
        st.caption("Columnas")
        visible_fields, available_fields = render_field_picker(dataframe, visible_fields)

    return visible_fields, available_fields, primary_label, secondary_label, search_text, start_date, end_date


def render_page_header(
    total_records: int,
    visible_records: int,
    primary_label: str,
    secondary_label: str,
    visible_fields: list[str],
) -> None:
    grouping_parts = [label.lower() for label in [primary_label, secondary_label] if label != "Sin agrupar"]
    grouping_text = " > ".join(grouping_parts) if grouping_parts else "sin agrupar"
    st.markdown(
        f"""
        <div class="page-head">
            <h1>{APP_TITLE}</h1>
            <p>{APP_SUBTITLE}</p>
            <p class="view-meta">{visible_records} visibles de {total_records} · agrupado por {grouping_text} · {len(visible_fields)} columnas visibles</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def normalize_group_value(value: object) -> str:
    text = normalize_text(value)
    return text or "Sin valor"


def iter_group_slices(dataframe: pd.DataFrame, field_id: str):
    if field_id == "date":
        ordered_days = sorted(
            [day for day in dataframe["timestamp_day"].dropna().unique().tolist()],
            reverse=True,
        )
        for day in ordered_days:
            group_frame = dataframe[dataframe["timestamp_day"] == day].reset_index(drop=True)
            label = group_frame["timestamp_display"].iloc[0] if not group_frame.empty else "Sin fecha"
            yield label, group_frame
        missing = dataframe[dataframe["timestamp_day"].isna()].reset_index(drop=True)
        if not missing.empty:
            yield "Sin fecha", missing
        return

    data_key = FIELD_DEFS[field_id].data_key
    temp = dataframe.assign(_group_label=dataframe[data_key].apply(normalize_group_value))
    for label in sorted(temp["_group_label"].unique().tolist(), key=str.casefold):
        yield label, temp[temp["_group_label"] == label].drop(columns=["_group_label"]).reset_index(drop=True)


def render_group_header(label: str, count: int, field_id: str, level: int) -> None:
    icon = GROUP_ICONS.get(field_id, "•")
    tone_class = GROUP_TONES.get(field_id, "group-tone-neutral")
    level_class = "group-level-0" if level == 0 else "group-level-1"
    subtitle = FIELD_DEFS[field_id].label if field_id in FIELD_DEFS else "Grupo"
    st.markdown(
        f"""
        <div class="group-card {tone_class} {level_class}">
            <div class="group-icon">{icon}</div>
            <div class="group-copy">
                <div class="group-title">{escape_html(label)}</div>
                <div class="group-subtitle">{escape_html(subtitle)}</div>
            </div>
            <div class="group-badge">{count} registro(s)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_grouped_table(
    dataframe: pd.DataFrame,
    group_fields: list[str],
    visible_fields: list[str],
    available_fields: list[str],
    level: int = 0,
    path: tuple[str, ...] = (),
) -> None:
    active_fields = [field_id for field_id in group_fields if field_id]
    if dataframe.empty:
        st.info("No hay registros para los filtros actuales.")
        return

    if not active_fields:
        render_table(dataframe, visible_fields, available_fields, table_key=f"dashboard_grid_{'_'.join(path) or 'root'}")
        return

    current_field = active_fields[0]
    next_fields = active_fields[1:]

    for group_index, (label, group_frame) in enumerate(iter_group_slices(dataframe, current_field)):
        branch_path = path + (f"{current_field}_{group_index}",)
        if level > 0:
            indent_col, content_col = st.columns([0.32 + (level * 0.34), 9.68 - (level * 0.34)])
            with indent_col:
                st.markdown('<div class="group-indent"></div>', unsafe_allow_html=True)
            with content_col:
                render_group_header(label, len(group_frame), current_field, level)
                if next_fields:
                    render_grouped_table(
                        group_frame,
                        next_fields,
                        visible_fields,
                        available_fields,
                        level + 1,
                        branch_path,
                    )
                else:
                    render_table(
                        group_frame,
                        visible_fields,
                        available_fields,
                        table_key=f"dashboard_grid_{'_'.join(branch_path)}",
                    )
        else:
            render_group_header(label, len(group_frame), current_field, level)
            if next_fields:
                render_grouped_table(
                    group_frame,
                    next_fields,
                    visible_fields,
                    available_fields,
                    level + 1,
                    branch_path,
                )
            else:
                render_table(
                    group_frame,
                    visible_fields,
                    available_fields,
                    table_key=f"dashboard_grid_{'_'.join(branch_path)}",
                )


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide", initial_sidebar_state="expanded")
    st.markdown(APP_CSS, unsafe_allow_html=True)

    db_path = resolve_db_path()
    prefs_path = resolve_prefs_path(db_path)
    init_preferences(prefs_path)
    dataframe = load_activities(str(db_path))

    if not db_path.exists():
        st.error("No existe la base SQLite configurada.")
        st.info("Revisa CODEX_ACTIVITY_HOME o lanza el dashboard con -- --db-path <ruta>.")
        return

    if dataframe.empty:
        st.warning("La base existe pero todavia no tiene actividades registradas.")
        return

    (
        visible_fields,
        available_fields,
        primary_label,
        secondary_label,
        search_text,
        start_date,
        end_date,
    ) = render_sidebar(dataframe)
    filtered = apply_filters(dataframe, search_text=search_text, start_date=start_date, end_date=end_date)
    render_page_header(len(dataframe), len(filtered), primary_label, secondary_label, visible_fields)
    group_fields = resolve_group_fields(primary_label, secondary_label)
    render_grouped_table(filtered, group_fields, visible_fields, available_fields)
    inject_aggrid_reflow_fix()
    write_preferences(
        prefs_path,
        visible_fields=st.session_state.get("dashboard_visible_fields", visible_fields),
        available_fields=st.session_state.get("dashboard_available_fields", available_fields),
        column_widths=st.session_state.get("dashboard_column_widths", {}),
        primary_group=primary_label,
        secondary_group=secondary_label,
    )

    detail_record_id = st.session_state.get("dashboard_detail_record_id")
    if detail_record_id is not None:
        detail_match = dataframe[dataframe["id"] == detail_record_id]
        if detail_match.empty:
            clear_record_dialog()
        else:
            render_record_dialog(detail_match.iloc[0])


if __name__ == "__main__":
    main()
