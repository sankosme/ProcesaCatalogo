"""
Dashboard rapido en Gradio para explorar modulos de catalogo Fase2.

Uso:
    .\\.venv\\Scripts\\python.exe scripts/dashboard_gradio.py
    .\\.venv\\Scripts\\python.exe scripts/dashboard_gradio.py --root output/fase2 --port 7860
"""

from __future__ import annotations

import argparse
import base64
import html
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote, urlparse

import gradio as gr
from PIL import Image


TABLE_HEADERS = [
    "ID",
    "Lote",
    "Seccion",
    "Plataformas",
    "Configs",
    "Variantes",
    "Paginas",
]
TRACKING_HEADERS = [
    "Fecha",
    "Maquina / Puesto",
    "Usuario",
    "Optimizacion",
    "SubMaquina",
    "Seccion",
    "Espesor",
]
PRENSAS_HEADERS = [
    "Puesto",
    "Fecha",
    "Prensa",
    "Orden",
]
BARCODE_CLI_PROJECT = Path(__file__).resolve().parent / "apisantos_barcode_cli" / "ApiSantosBarcodeCli.csproj"
SQLCMD_SEPARATOR = "\x1f"
SQLSERVER_ENV_PATH = Path(__file__).resolve().parents[1] / "tools" / "sqlserver_llm" / ".env"
SQL_TARGET_PREFIXES = {
    "mcp_sqlserver": "SQLSERVER_PRODUCCION",
    "mcp_sqlserverPruebas": "SQLSERVER_PRUEBAS",
}
PRICE_GROUPS = [str(i) for i in range(1, 10)]
TRACKING_REFERENCE_RE = re.compile(r"^\s*(\d{2})\s*-\s*(\d+)\s*-\s*(\d+)\s*-\s*(\d+)\s*$")
TRACKING_REFERENCE_SHORT_RE = re.compile(r"^\s*(\d+)\s*(?:-\s*|\s+)(\d+)\s*$")
TRACKING_REFERENCE_HINT = (
    "Usa YY-ref1-ref2-linea, por ejemplo 26-11-415-2. "
    "Despues puedes usar ref2-linea o ref2 linea."
)
TRACKING_HEAD_JS = """
<script>
(() => {
  if (window.__trackingReferenceBridgeInstalled) {
    return;
  }
  window.__trackingReferenceBridgeInstalled = true;

  function trackingInput() {
    return document.querySelector("#tracking-piece-input textarea, #tracking-piece-input input");
  }

  function trackingSearchButton() {
    return document.querySelector("#tracking-piece-search, #tracking-piece-search button");
  }

  function reopenButton() {
    return document.querySelector("#tracking-reference-reopen, #tracking-reference-reopen button");
  }

  function photoLoadButton() {
    return document.querySelector("#tracking-photo-load-trigger, #tracking-photo-load-trigger button");
  }

  function referencePhotoLoadButton() {
    return document.querySelector("#tracking-reference-photo-load-trigger, #tracking-reference-photo-load-trigger button");
  }

  function photoModal() {
    return document.getElementById("tracking-photo-modal");
  }

  function photoZoomScale(modal) {
    const value = Number.parseFloat((modal && modal.dataset.zoomScale) || "1");
    return Number.isFinite(value) ? value : 1;
  }

  function applyPhotoZoom(modal, scale, offsetX, offsetY) {
    const image = modal && modal.querySelector("#tracking-photo-modal-image");
    const viewport = modal && modal.querySelector(".tracking-photo-modal-body");
    if (!image || !viewport) {
      return;
    }

    const nextScale = Math.min(4, Math.max(1, scale));
    const scaledWidth = image.offsetWidth * nextScale;
    const scaledHeight = image.offsetHeight * nextScale;
    const maxOffsetX = Math.max(0, (scaledWidth - viewport.clientWidth) / 2);
    const maxOffsetY = Math.max(0, (scaledHeight - viewport.clientHeight) / 2);
    const nextOffsetX = nextScale === 1 ? 0 : Math.min(maxOffsetX, Math.max(-maxOffsetX, offsetX));
    const nextOffsetY = nextScale === 1 ? 0 : Math.min(maxOffsetY, Math.max(-maxOffsetY, offsetY));

    modal.dataset.zoomScale = String(nextScale);
    modal.dataset.zoomX = String(nextOffsetX);
    modal.dataset.zoomY = String(nextOffsetY);
    image.style.transform = `translate(${nextOffsetX}px, ${nextOffsetY}px) scale(${nextScale})`;
    viewport.classList.toggle("is-zoomed", nextScale > 1);

    const percentage = modal.querySelector(".tracking-photo-zoom-value");
    if (percentage) {
      percentage.textContent = `${Math.round(nextScale * 100)}%`;
    }
    const zoomOut = modal.querySelector("[data-zoom-action='out']");
    const zoomIn = modal.querySelector("[data-zoom-action='in']");
    if (zoomOut) {
      zoomOut.disabled = nextScale <= 1;
    }
    if (zoomIn) {
      zoomIn.disabled = nextScale >= 4;
    }
  }

  window.__trackingResetPhotoZoom = function () {
    const modal = photoModal();
    applyPhotoZoom(modal, 1, 0, 0);
    return false;
  };

  window.__trackingAdjustPhotoZoom = function (delta, clientX, clientY) {
    const modal = photoModal();
    const viewport = modal && modal.querySelector(".tracking-photo-modal-body");
    if (!modal || !viewport) {
      return false;
    }

    const previousScale = photoZoomScale(modal);
    const nextScale = Math.min(4, Math.max(1, previousScale + Number(delta || 0)));
    const viewportRect = viewport.getBoundingClientRect();
    const focalX = Number.isFinite(clientX) ? clientX : viewportRect.left + viewportRect.width / 2;
    const focalY = Number.isFinite(clientY) ? clientY : viewportRect.top + viewportRect.height / 2;
    const currentX = Number.parseFloat(modal.dataset.zoomX || "0") || 0;
    const currentY = Number.parseFloat(modal.dataset.zoomY || "0") || 0;
    const nextX = currentX + (focalX - viewportRect.left - viewportRect.width / 2 - currentX)
      * (1 - nextScale / previousScale);
    const nextY = currentY + (focalY - viewportRect.top - viewportRect.height / 2 - currentY)
      * (1 - nextScale / previousScale);
    applyPhotoZoom(modal, nextScale, nextX, nextY);
    return false;
  };

  window.__trackingSelectPhoto = function (button, url, label) {
    const modal = photoModal();
    const image = modal && modal.querySelector("#tracking-photo-modal-image");
    if (!modal || !image) {
      return false;
    }
    image.src = url;
    image.alt = label;
    modal.querySelectorAll(".tracking-photo-thumb").forEach((node) => node.classList.remove("active"));
    if (button) {
      button.classList.add("active");
    }
    window.__trackingResetPhotoZoom();
    return false;
  };

  function setControlValue(node, value) {
    if (!node) {
      return;
    }
    const proto =
      node instanceof HTMLTextAreaElement
        ? HTMLTextAreaElement.prototype
        : HTMLInputElement.prototype;
    const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
    if (descriptor && descriptor.set) {
      descriptor.set.call(node, value);
    } else {
      node.value = value;
    }
    node.dispatchEvent(new Event("input", { bubbles: true }));
    node.dispatchEvent(new Event("change", { bubbles: true }));
  }

  window.__trackingCloseReferenceModal = function () {
    const modal = document.getElementById("tracking-reference-modal");
    if (modal) {
      modal.classList.remove("open");
    }
    return false;
  };

  window.__trackingOpenReferenceModal = function () {
    const modal = document.getElementById("tracking-reference-modal");
    if (modal) {
      modal.classList.add("open");
      return true;
    }
    return false;
  };

  window.__trackingSubmitBarcodeFromModal = function (barcode) {
    const cleanBarcode = String(barcode || "").trim();
    const input = trackingInput();
    const search = trackingSearchButton();
    if (!cleanBarcode || !input || !search) {
      return false;
    }
    window.__trackingCloseReferenceModal();
    input.focus();
    setControlValue(input, cleanBarcode);
    search.click();
    return false;
  };

  window.__trackingLoadPhotoModal = function () {
    if (window.__trackingOpenPhotoModal()) {
      return false;
    }
    const button = photoLoadButton();
    if (!button || button.disabled) {
      return false;
    }
    button.click();
    return false;
  };

  window.__trackingLoadReferencePhotoModal = function () {
    if (window.__trackingOpenPhotoModal()) {
      return false;
    }
    const button = referencePhotoLoadButton();
    if (!button || button.disabled) {
      return false;
    }
    button.click();
    return false;
  };

  window.__trackingClosePhotoModal = function () {
    const modal = photoModal();
    if (modal) {
      window.__trackingResetPhotoZoom();
      modal.classList.remove("open");
    }
    return false;
  };

  window.__trackingOpenPhotoModal = function () {
    const modal = photoModal();
    if (!modal || modal.dataset.loaded !== "true") {
      return false;
    }
    modal.classList.add("open");
    return true;
  };

  const referenceCollator = new Intl.Collator("es", { numeric: true, sensitivity: "base" });

  window.__trackingSortReferenceTable = function (button, columnIndex, sortType) {
    const table = button && button.closest("table");
    const tbody = table && table.tBodies ? table.tBodies[0] : null;
    if (!table || !tbody) {
      return false;
    }

    const currentDirection = button.dataset.sortDirection || "";
    const direction = currentDirection === "asc" ? "desc" : "asc";
    table.querySelectorAll(".tracking-reference-sort").forEach((node) => {
      node.dataset.sortDirection = "";
      node.closest("th").setAttribute("aria-sort", "none");
    });
    button.dataset.sortDirection = direction;
    button.closest("th").setAttribute("aria-sort", direction === "asc" ? "ascending" : "descending");

    const rows = Array.from(tbody.rows).map((row, originalIndex) => ({ row, originalIndex }));
    rows.sort((left, right) => {
      const leftCell = left.row.cells[columnIndex];
      const rightCell = right.row.cells[columnIndex];
      const leftValue = String((leftCell && leftCell.dataset.sortValue) || "").trim();
      const rightValue = String((rightCell && rightCell.dataset.sortValue) || "").trim();
      const leftEmpty = leftValue === "";
      const rightEmpty = rightValue === "";

      if (leftEmpty !== rightEmpty) {
        return leftEmpty ? 1 : -1;
      }

      let comparison = 0;
      if (!leftEmpty) {
        if (sortType === "number") {
          const leftNumber = Number(leftValue.replace(",", "."));
          const rightNumber = Number(rightValue.replace(",", "."));
          comparison = Number.isNaN(leftNumber) || Number.isNaN(rightNumber)
            ? referenceCollator.compare(leftValue, rightValue)
            : leftNumber - rightNumber;
        } else {
          comparison = referenceCollator.compare(leftValue, rightValue);
        }
      }

      if (comparison === 0) {
        return left.originalIndex - right.originalIndex;
      }
      return direction === "asc" ? comparison : -comparison;
    });
    rows.forEach(({ row }) => tbody.appendChild(row));
    return false;
  };

  function normalizeReferenceFilterText(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLocaleLowerCase("es");
  }

  window.__trackingFilterReferenceRows = function (input) {
    const modal = input && input.closest(".tracking-reference-modal");
    if (!modal) {
      return false;
    }

    const normalizedQuery = normalizeReferenceFilterText(input.value).trim();
    const terms = normalizedQuery ? normalizedQuery.split(/\\s+/) : [];

    modal.querySelectorAll(".tracking-reference-section").forEach((section) => {
      const rows = Array.from(section.querySelectorAll(".tracking-reference-table tbody tr"));
      let visibleCount = 0;
      let pendingCount = 0;

      rows.forEach((row) => {
        const rowText = normalizeReferenceFilterText(row.textContent);
        const visible = terms.every((term) => rowText.includes(term));
        row.hidden = !visible;
        if (visible) {
          visibleCount += 1;
          if (row.classList.contains("pending-internal")) {
            pendingCount += 1;
          }
        }
      });

      const counter = section.querySelector(".tracking-reference-section-counter");
      if (!counter) {
        return;
      }
      const totalCount = Number.parseInt(counter.dataset.totalCount || String(rows.length), 10);
      const countText = terms.length
        ? `${visibleCount} de ${totalCount} etiqueta(s)`
        : `${totalCount} etiqueta(s)`;
      counter.textContent = pendingCount ? `${countText} · ${pendingCount} PI pendiente(s)` : countText;
      counter.classList.toggle("has-warning", pendingCount > 0);
    });
    return false;
  };

  document.addEventListener("keydown", (event) => {
    const key = String(event.key || "").toLowerCase();
    if (!(event.ctrlKey && event.altKey) || event.shiftKey || key !== "r") {
      return;
    }
    const button = reopenButton();
    if (!button || button.disabled || button.offsetParent === null) {
      return;
    }
    event.preventDefault();
    if (!window.__trackingOpenReferenceModal()) {
      button.click();
    }
  });

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("#tracking-reference-reopen, #tracking-reference-reopen button");
    if (!trigger) {
      return;
    }
    window.__trackingOpenReferenceModal();
  });

  document.addEventListener("input", (event) => {
    const input = event.target.closest && event.target.closest(".tracking-reference-filter-input");
    if (input) {
      window.__trackingFilterReferenceRows(input);
    }
  });

  document.addEventListener("wheel", (event) => {
    const viewport = event.target.closest && event.target.closest(".tracking-photo-modal-body");
    const modal = viewport && viewport.closest(".tracking-photo-modal.open");
    if (!modal || event.target.closest(".tracking-photo-zoom-controls")) {
      return;
    }
    event.preventDefault();
    window.__trackingAdjustPhotoZoom(event.deltaY < 0 ? 0.25 : -0.25, event.clientX, event.clientY);
  }, { passive: false });

  let photoDrag = null;
  document.addEventListener("pointerdown", (event) => {
    const image = event.target.closest && event.target.closest("#tracking-photo-modal-image");
    const modal = image && image.closest(".tracking-photo-modal.open");
    if (!modal || photoZoomScale(modal) <= 1 || (event.pointerType === "mouse" && event.button !== 0)) {
      return;
    }
    event.preventDefault();
    photoDrag = {
      modal,
      image,
      pointerId: event.pointerId,
      startClientX: event.clientX,
      startClientY: event.clientY,
      startOffsetX: Number.parseFloat(modal.dataset.zoomX || "0") || 0,
      startOffsetY: Number.parseFloat(modal.dataset.zoomY || "0") || 0,
    };
    image.setPointerCapture(event.pointerId);
    modal.querySelector(".tracking-photo-modal-body").classList.add("is-dragging");
  });

  document.addEventListener("pointermove", (event) => {
    if (!photoDrag || photoDrag.pointerId !== event.pointerId) {
      return;
    }
    applyPhotoZoom(
      photoDrag.modal,
      photoZoomScale(photoDrag.modal),
      photoDrag.startOffsetX + event.clientX - photoDrag.startClientX,
      photoDrag.startOffsetY + event.clientY - photoDrag.startClientY,
    );
  });

  function stopPhotoDrag(event) {
    if (!photoDrag || photoDrag.pointerId !== event.pointerId) {
      return;
    }
    const viewport = photoDrag.modal.querySelector(".tracking-photo-modal-body");
    if (viewport) {
      viewport.classList.remove("is-dragging");
    }
    photoDrag = null;
  }

  document.addEventListener("pointerup", stopPhotoDrag);
  document.addEventListener("pointercancel", stopPhotoDrag);
})();
</script>
"""
THEME = gr.themes.Base(
    primary_hue="cyan",
    secondary_hue="slate",
    neutral_hue="slate",
    font=[gr.themes.GoogleFont("Manrope"), "Avenir Next", "sans-serif"],
    font_mono=[gr.themes.GoogleFont("IBM Plex Mono"), "Menlo", "monospace"],
).set(
    body_background_fill="#f4f6f8",
    body_background_fill_dark="#f4f6f8",
    body_text_color="#0f172a",
    body_text_color_subdued="#334155",
    block_background_fill="#ffffff",
    block_border_color="#d7e0e8",
    block_shadow="0 6px 20px rgba(15, 23, 42, 0.05)",
    button_primary_background_fill="#0f766e",
    button_primary_background_fill_hover="#0b5e58",
    button_primary_text_color="#f8fafc",
    input_background_fill="#f9fbfd",
    input_border_color="#d6e0ea",
)
CSS = """
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Manrope:wght@400;500;700;800&display=swap');

:root {
  --ink: #0f172a;
  --muted: #334155;
  --line: #d7e0e8;
  --card-bg: #ffffff;
  --accent: #0f766e;
  --accent-soft: #e8f5f3;
  --warning-soft: #fff6cc;
  --warning-soft-strong: #ffefad;
  --warning-line: #e3b100;
  --warning-ink: #7a5b00;
  --desmontado-soft: #e8f4f2;
  --desmontado-soft-strong: #dceeea;
  --desmontado-pending-soft: #f2efcf;
  --desmontado-pending-soft-strong: #e9e4b7;
}

.gradio-container {
  max-width: none !important;
  width: 100% !important;
  margin: 0 auto !important;
  padding-left: 0 !important;
  padding-right: 0 !important;
  box-sizing: border-box !important;
}

.app-wrap {
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  font-family: "Manrope", "Avenir Next", "Gill Sans", sans-serif;
  color: var(--ink);
  box-sizing: border-box !important;
}

.gradio-container > .main,
.gradio-container .contain,
.gradio-container .wrap {
  max-width: none !important;
  width: 100% !important;
  margin: 0 !important;
  padding-left: 8px !important;
  padding-right: 8px !important;
  box-sizing: border-box !important;
}

.card {
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--card-bg);
  box-shadow: 0 4px 18px rgba(15, 23, 42, 0.04);
  padding: 14px 16px;
}

.card h2, .card h3 {
  letter-spacing: -0.01em;
}

.card code, .card pre {
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 0.9em;
}

.card table, .card th, .card td {
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 14px;
  line-height: 1.25;
}

.card th, .card td {
  padding: 6px 8px !important;
}

.gr-dataframe table {
  width: 100% !important;
  table-layout: auto !important;
}

#pedido-table table th:first-child,
#pedido-table table td:first-child {
  min-width: 190px !important;
  width: 190px !important;
  white-space: nowrap !important;
}

#pedido-table table th:nth-child(2),
#pedido-table table td:nth-child(2) {
  min-width: 320px !important;
  white-space: normal !important;
  word-break: break-word !important;
}

#tracking-photo-load-trigger,
#tracking-photo-load-trigger button,
#tracking-reference-photo-load-trigger,
#tracking-reference-photo-load-trigger button {
  display: none !important;
}

.inspect-wrap {
  align-items: stretch;
  gap: 12px;
}

.module-detail-card, .viewer-card {
  height: 100%;
  padding: 14px 16px;
}

.module-detail {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.module-title {
  margin: 0;
  font-size: 36px;
  font-weight: 800;
  line-height: 1.08;
  letter-spacing: -0.02em;
}

.module-meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(220px, 1fr));
  gap: 8px 16px;
}

.module-meta-item {
  border: 1px solid #e5edf3;
  border-radius: 9px;
  background: #f9fcff;
  padding: 8px 10px;
}

.module-meta-item span {
  display: block;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #4b6278;
  margin-bottom: 3px;
}

.module-meta-item strong {
  font-size: 16px;
}

.cfg-card {
  border: 1px solid #e2eaf1;
  border-radius: 11px;
  background: #ffffff;
  padding: 11px 12px;
}

.cfg-head {
  font-size: 13px;
  font-weight: 700;
  color: #335165;
  margin-bottom: 7px;
  text-transform: uppercase;
  letter-spacing: 0.07em;
}

.cfg-title-pill {
  display: inline-block;
  border-radius: 10px;
  background: linear-gradient(110deg, var(--accent-soft), #f6fcfb);
  border: 1px solid #c8e9e4;
  color: #0a4f4b;
  font-weight: 800;
  font-size: 20px;
  line-height: 1.2;
  padding: 10px 13px;
  margin-bottom: 9px;
}

.cfg-line {
  display: grid;
  grid-template-columns: 155px 1fr;
  gap: 10px;
  align-items: start;
  margin-top: 3px;
}

.cfg-line span {
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: #4a6278;
}

.cfg-line p {
  margin: 0;
  font-size: 16px;
  line-height: 1.35;
  color: #1f3447;
}

.gp-table-wrap {
  display: grid;
  gap: 8px;
}

.gp-group {
  border: 1px solid #e2eaf1;
  border-radius: 10px;
  overflow: hidden;
  background: #fbfdff;
}

.gp-group-title {
  padding: 7px 10px;
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #355067;
  background: #eef4f8;
}

.gp-table {
  width: 100%;
  border-collapse: collapse;
}

.gp-table th,
.gp-table td {
  padding: 6px 10px;
  border-top: 1px solid #e6edf3;
  font-size: 14px;
  line-height: 1.25;
  text-align: left;
}

.gp-table th {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #5a7388;
  background: #f8fbfd;
}

.viewer-status {
  margin: 0 0 8px 0;
}

.viewer-status h3 {
  margin: 0 0 6px 0;
  font-size: 28px;
  font-weight: 800;
  letter-spacing: -0.01em;
}

.viewer-status p {
  margin: 0 0 4px 0;
  font-size: 18px;
  line-height: 1.3;
  color: #2a4961;
}

.viewer-card img {
  object-fit: contain !important;
}

.summary-compact h3 {
  margin: 0 0 4px 0;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.01em;
  color: #274156;
}

.summary-compact ul {
  margin: 0;
  padding-left: 14px;
  font-size: 12px;
  line-height: 1.25;
  color: #4c6275;
}

.summary-compact li {
  margin: 1px 0;
}

.tabs-shell {
  margin-top: 8px;
  width: 100% !important;
}

.tabs-shell button {
  font-weight: 700 !important;
}

.section-head {
  margin: 0 0 10px 0;
}

.section-head h3 {
  margin: 0;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: -0.02em;
}

.section-head p {
  margin: 4px 0 0 0;
  color: var(--muted);
}

.toolbar-card {
  padding: 12px 14px;
}

.toolbar-card .gradio-button,
.toolbar-card button {
  min-width: 150px !important;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(140px, 1fr));
  gap: 10px;
}

.stat-card {
  border: 1px solid #dfe8ef;
  border-radius: 11px;
  background: linear-gradient(180deg, #ffffff 0%, #f9fbfd 100%);
  padding: 12px 13px;
}

.stat-card span {
  display: block;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #587083;
  margin-bottom: 6px;
}

.stat-card strong {
  display: block;
  font-size: 22px;
  line-height: 1.1;
  color: #0f172a;
}

.tracking-status {
  border: 1px solid #d7e0e8;
  border-radius: 12px;
  padding: 14px 16px;
  background:
    radial-gradient(120% 100% at 0% 0%, #edf7f6 0%, transparent 52%),
    linear-gradient(120deg, #ffffff 0%, #f8fbfc 100%);
}

.tracking-status h3 {
  margin: 0;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: -0.02em;
}

.tracking-status p {
  margin: 6px 0 0 0;
  color: #355166;
}

.tracking-note {
  margin-top: 8px;
  font-size: 13px;
  color: #4f6477;
}

.tracking-ref-chip {
  display: inline-block;
  margin: 2px 0 10px 0;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid #cfe1ee;
  background: linear-gradient(120deg, #eef7fb 0%, #f8fbfd 100%);
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 18px;
  font-weight: 700;
  color: #12344b;
}

.tracking-desc-chip {
  display: inline-block;
  margin: 0 0 10px 0;
  padding: 9px 12px;
  border-radius: 10px;
  border: 1px solid #dbe7cf;
  background: linear-gradient(120deg, #f3f8ec 0%, #fafcf6 100%);
  font-size: 15px;
  font-weight: 700;
  color: #28422f;
}

.tracking-topbar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 12px;
  align-items: stretch;
}

.pedido-topbar {
  margin-top: 8px;
}

.tracking-type-card,
.tracking-info-card {
  flex: 0 1 auto;
  min-width: 140px;
  width: fit-content;
  max-width: min(100%, 22rem);
  border: 1px solid #9db3c8;
  border-radius: 4px;
  overflow: hidden;
  background: #ffffff;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
}

.tracking-type-card {
  min-width: 220px;
}

.tracking-type-card strong,
.tracking-info-card strong {
  display: block;
  padding: 8px 14px 7px 14px;
  background: #9fb6cf;
  border-bottom: 1px solid #8ea6be;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.11em;
  text-transform: uppercase;
  color: #10293f;
}

.tracking-type-card span,
.tracking-info-card span {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px 14px;
  min-height: 54px;
  font-size: 26px;
  font-weight: 800;
  line-height: 1.05;
  color: #0f172a;
  text-align: center;
  word-break: break-word;
  overflow-wrap: anywhere;
  white-space: nowrap;
}

.tracking-type-card span {
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.variant-field {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  justify-content: center;
  width: 100%;
  font-style: normal;
  white-space: normal;
}

.tracking-info-card.textual .variant-field {
  justify-content: flex-start;
}

.variant-chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 30px;
  padding: 4px 9px;
  border-radius: 999px;
  border: 1px solid #c7d4e2;
  background: linear-gradient(180deg, #f8fbfe 0%, #eef4f9 100%);
  color: #12344b;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 16px;
  font-style: normal;
  font-weight: 700;
  line-height: 1;
  letter-spacing: 0.04em;
}

.variant-chip.missing {
  border-color: #d7e0e8;
  background: #f8fafc;
  color: #475569;
}

.variant-chip.invalid {
  border-color: #e6b38a;
  background: #fff7ed;
  color: #9a3412;
}

.tracking-info-card {
  min-width: 156px;
}

.tracking-info-card.wide {
  flex: 1 1 360px;
  min-width: 280px;
  max-width: none;
}

.tracking-info-card.wide span {
  font-size: 20px;
  line-height: 1.15;
  text-transform: none;
  white-space: normal;
}

.tracking-info-card.textual {
  flex: 1.7 1 320px;
  min-width: 280px;
  max-width: none;
}

.tracking-info-card.description-card {
  flex: 2.3 1 440px;
  min-width: 360px;
}

.tracking-info-card.notes-card {
  flex: 1.9 1 360px;
  min-width: 320px;
}

.tracking-info-card.full-row {
  flex: 1 0 100%;
  min-width: 100%;
}

.tracking-info-card.textual span {
  justify-content: flex-start;
  padding: 12px 16px;
  font-size: 18px;
  line-height: 1.12;
  text-align: left;
  text-transform: none;
  white-space: normal;
}

.tracking-info-card.compact span {
  min-height: 48px;
  font-size: 18px;
  line-height: 1.15;
  text-transform: none;
  white-space: normal;
}

.tracking-info-card.compact.textual {
  flex: 2.6 1 460px;
  min-width: 380px;
}

.tracking-info-card.compact.textual span {
  min-height: 52px;
  font-size: 15px;
  line-height: 1.13;
}

.tracking-type-card.dense span,
.tracking-info-card.dense span {
  font-size: 16px;
  line-height: 1.12;
}

.tracking-type-card.ultra-dense span,
.tracking-info-card.ultra-dense span {
  font-size: 14px;
  line-height: 1.08;
}

.tracking-info-card.textual.dense span {
  font-size: 16px;
}

.tracking-info-card.compact.textual.dense span {
  font-size: 14px;
}

.tracking-info-card.textual.ultra-dense span {
  font-size: 14px;
}

.tracking-info-card.compact.textual.ultra-dense span {
  font-size: 13px;
}

.pedido-topbar .tracking-info-card.wide {
  flex: 2.2 1 420px;
  min-width: 320px;
}

.tracking-action-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.tracking-action-pill,
.tracking-photo-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 36px;
  padding: 0 16px;
  border-radius: 999px;
  border: 1px solid #9db3c8;
  background: linear-gradient(180deg, #f7fbfe 0%, #edf4f9 100%);
  color: #12344b;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-decoration: none;
  white-space: nowrap;
}

.tracking-photo-trigger {
  cursor: pointer;
}

.tracking-photo-trigger:hover {
  background: linear-gradient(180deg, #edf6fc 0%, #dfeef8 100%);
}

.tracking-chip-trigger {
  padding-left: 14px;
  padding-right: 14px;
}

.tracking-chip-trigger.is-reference {
  background: linear-gradient(180deg, #f7fbfe 0%, #e8f1f8 100%);
  border-color: #b2c7da;
  color: #173f5d;
}

.tracking-chip-trigger.is-reference:hover {
  background: linear-gradient(180deg, #eef6fc 0%, #dcebf7 100%);
}

.tracking-chip-trigger.is-pending-internal {
  background: linear-gradient(180deg, #fff8dc 0%, #ffefb6 100%);
  border-color: #dfc35d;
  color: #6c5200;
}

.tracking-chip-trigger.is-pending-internal:hover {
  background: linear-gradient(180deg, #fff4cc 0%, #ffe792 100%);
}

.tracking-reference-context {
  display: inline-flex;
  align-items: center;
  min-height: 26px;
  margin-top: 4px;
  padding: 3px 10px;
  border: 1px solid #cad7e2;
  border-radius: 999px;
  background: #f4f8fb;
  color: #60758a;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 11px;
  font-weight: 700;
}

.tracking-reference-context.active {
  border-color: #9fc5be;
  background: var(--desmontado-soft);
  color: #245a52;
}

.tracking-action-pill {
  border-color: #b8c9d8;
  color: #274156;
}

.tracking-action-pill.is-palet {
  background: linear-gradient(180deg, #f8fbf3 0%, #edf6e4 100%);
  border-color: #b9d39a;
  color: #345124;
}

.tracking-action-pill.is-etiquetado {
  background: linear-gradient(180deg, #f7fbfe 0%, #e2f0fb 100%);
  border-color: #9fc2e3;
  color: #184667;
}

.tracking-action-pill.is-cargado {
  background: linear-gradient(180deg, #f5faf5 0%, #deefdd 100%);
  border-color: #8cbe8c;
  color: #1f5122;
}

.tracking-photo-trigger svg {
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
}

.tracking-photo-trigger em {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 22px;
  padding: 0 6px;
  border-radius: 999px;
  background: #12344b;
  color: #f8fbfd;
  font-style: normal;
  font-size: 11px;
  font-weight: 800;
}

.tracking-photo-modal {
  position: fixed;
  inset: 0;
  display: none;
  align-items: center;
  justify-content: center;
  background: rgba(15, 23, 42, 0.7);
  padding: 24px;
  z-index: 10040;
}

.tracking-photo-modal.open {
  display: flex;
}

.tracking-photo-modal-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  width: min(92vw, 1180px);
  height: 90vh;
  max-height: 90vh;
  border-radius: 16px;
  overflow: hidden;
  border: 1px solid rgba(151, 174, 194, 0.65);
  background: #f8fbfd;
  box-shadow: 0 20px 60px rgba(15, 23, 42, 0.35);
}

.tracking-photo-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex: 0 0 auto;
  gap: 12px;
  padding: 12px 16px;
  background: #dbe8f3;
  border-bottom: 1px solid #bfd1e0;
}

.tracking-photo-modal-head strong {
  display: block;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 14px;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: #10293f;
}

.tracking-photo-modal-head p {
  margin: 4px 0 0 0;
  font-size: 13px;
  color: #355166;
}

.tracking-photo-modal-close {
  min-width: 40px;
  height: 36px;
  border: 1px solid #9db3c8;
  border-radius: 9px;
  background: #ffffff;
  color: #12344b;
  font-size: 18px;
  font-weight: 800;
  cursor: pointer;
}

.tracking-photo-modal-body {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1 1 auto;
  min-height: 0;
  overflow: hidden;
  padding: 16px;
  background: linear-gradient(180deg, #fbfdff 0%, #eef4f9 100%);
}

.tracking-photo-modal-body img {
  display: block;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: 10px;
  background: #ffffff;
  cursor: zoom-in;
  user-select: none;
  touch-action: none;
  transform-origin: center center;
  transition: transform 120ms ease-out;
  will-change: transform;
}

.tracking-photo-modal-body.is-zoomed img {
  cursor: grab;
}

.tracking-photo-modal-body.is-dragging img {
  cursor: grabbing;
  transition: none;
}

.tracking-photo-zoom-controls {
  position: absolute;
  top: 26px;
  right: 26px;
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px;
  border: 1px solid rgba(148, 163, 184, 0.7);
  border-radius: 10px;
  background: rgba(15, 23, 42, 0.86);
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.22);
  z-index: 2;
}

.tracking-photo-zoom-controls button {
  min-width: 34px;
  height: 32px;
  padding: 0 9px;
  border: 1px solid #64748b;
  border-radius: 7px;
  background: #f8fafc;
  color: #0f172a;
  font-size: 15px;
  font-weight: 800;
  cursor: pointer;
}

.tracking-photo-zoom-controls button:disabled {
  cursor: default;
  opacity: 0.45;
}

.tracking-photo-zoom-controls .tracking-photo-zoom-reset {
  font-size: 12px;
}

.tracking-photo-zoom-value {
  min-width: 52px;
  color: #f8fafc;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 12px;
  font-weight: 700;
  text-align: center;
}

.tracking-photo-modal-thumbs {
  display: flex;
  flex: 0 0 auto;
  gap: 10px;
  padding: 12px 16px 16px 16px;
  overflow-x: auto;
  overflow-y: hidden;
  background: #101820;
}

.tracking-photo-thumb {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 86px;
  height: 86px;
  flex: 0 0 auto;
  padding: 0;
  border: 2px solid transparent;
  border-radius: 10px;
  background: #0f172a;
  cursor: pointer;
  overflow: hidden;
}

.tracking-photo-thumb.active {
  border-color: #7dd3fc;
}

.tracking-photo-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.tracking-reference-modal {
  position: fixed;
  inset: 0;
  display: none;
  align-items: flex-start;
  justify-content: center;
  background: rgba(15, 23, 42, 0.72);
  padding: 16px;
  overflow: auto;
  z-index: 10020;
}

.tracking-reference-modal.open {
  display: flex;
}

.tracking-reference-modal-panel {
  position: relative;
  width: min(98vw, 1900px);
  max-height: calc(100dvh - 32px);
  min-height: min(720px, calc(100dvh - 32px));
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 16px;
  border: 1px solid rgba(151, 174, 194, 0.65);
  background: #f8fbfd;
  box-shadow: 0 20px 60px rgba(15, 23, 42, 0.35);
}

.tracking-reference-modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex: 0 0 auto;
  padding: 14px 18px;
  background: linear-gradient(180deg, #eef5fb 0%, #dde8f2 100%);
  border-bottom: 1px solid #bfd1e0;
}

.tracking-reference-modal-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 0 0 auto;
}

.tracking-reference-modal-head strong {
  display: block;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 15px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: #10293f;
}

.tracking-reference-modal-head p {
  margin: 4px 0 0 0;
  font-size: 13px;
  color: #355166;
}

.tracking-reference-modal-close {
  min-width: 40px;
  height: 36px;
  border: 1px solid #9db3c8;
  border-radius: 9px;
  background: #ffffff;
  color: #12344b;
  font-size: 18px;
  font-weight: 800;
  cursor: pointer;
}

.tracking-reference-modal-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  flex: 1 1 auto;
  min-height: 0;
  padding: 16px 18px 18px 18px;
  overflow: hidden;
  background: linear-gradient(180deg, #fbfdff 0%, #eef4f9 100%);
}

.tracking-reference-summary {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 12px 16px;
  align-items: center;
  padding: 10px 14px;
  border: 1px solid #d7e2eb;
  border-radius: 14px;
  background:
    linear-gradient(135deg, rgba(232, 245, 243, 0.75) 0%, transparent 36%),
    linear-gradient(180deg, #ffffff 0%, #f8fbfd 100%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.7);
}

.tracking-reference-filter {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  padding: 8px 12px;
  border: 1px solid #d7e2eb;
  border-radius: 12px;
  background: #ffffff;
}

.tracking-reference-filter > span {
  flex: 0 0 auto;
  color: #355166;
  font-size: 13px;
  font-weight: 800;
}

.tracking-reference-filter-input {
  flex: 1 1 auto;
  min-width: 0;
  height: 36px;
  padding: 6px 10px;
  border: 1px solid #9db3c8;
  border-radius: 9px;
  background: #f8fbfd;
  color: #10293f;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 13px;
  outline: none;
}

.tracking-reference-filter-input:focus {
  border-color: #0f766e;
  box-shadow: 0 0 0 3px rgba(15, 118, 110, 0.12);
}

.tracking-reference-summary-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 12px;
  min-width: 0;
}

.tracking-reference-summary-ribbon {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 0;
  min-width: 0;
}

.tracking-reference-title {
  display: inline-flex;
  align-items: center;
  min-height: 34px;
  padding: 0 14px;
  border-radius: 999px;
  background: linear-gradient(180deg, #12344b 0%, #173d57 100%);
  color: #f8fbfd;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 15px;
  font-weight: 800;
  letter-spacing: 0.04em;
  white-space: nowrap;
}

.tracking-reference-name {
  display: inline-flex;
  align-items: center;
  min-height: 34px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid #d7e7cf;
  background: #f7fbf2;
  color: #3d5843;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.tracking-reference-meta {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  min-width: 0;
  padding: 0 12px 0 0;
  margin: 0 12px 0 0;
  border-right: 1px solid #d7e2eb;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 13px;
  line-height: 1.2;
  color: #294458;
}

.tracking-reference-summary-ribbon .tracking-reference-meta:last-child {
  margin-right: 0;
  padding-right: 0;
  border-right: 0;
}

.tracking-reference-meta strong {
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #5e778d;
}

.tracking-reference-meta span {
  font-size: 13px;
  font-weight: 700;
  color: #10293f;
  overflow-wrap: anywhere;
}

.tracking-reference-section {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid #d9e4ee;
  border-radius: 12px;
  background: #ffffff;
  overflow: hidden;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
}

.tracking-reference-sections {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  gap: 14px;
  min-height: 0;
  flex: 1 1 auto;
}

.tracking-reference-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  border-bottom: 1px solid #d7e0e8;
  background: linear-gradient(180deg, #f9fbfd 0%, #eef4f9 100%);
}

.tracking-reference-section-head h4 {
  margin: 0;
  font-size: 15px;
  font-weight: 800;
  letter-spacing: 0.03em;
  color: #12344b;
}

.tracking-reference-section-head span {
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 12px;
  font-weight: 700;
  color: #4b6278;
}

.tracking-reference-section-head span.has-warning {
  color: var(--warning-ink);
}

.tracking-reference-table-wrap {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
}

.tracking-reference-section.doors .tracking-reference-table-wrap {
  max-height: min(24dvh, 240px);
}

.tracking-reference-section.pieces .tracking-reference-table-wrap {
  max-height: none;
}

.tracking-reference-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: auto;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 13px;
  line-height: 1.2;
}

.tracking-reference-table th,
.tracking-reference-table td {
  padding: 6px 8px;
  border-bottom: 1px solid #e5edf3;
  text-align: left;
  vertical-align: top;
  white-space: nowrap;
}

.tracking-reference-table th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: #f4f8fb;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #4b6278;
}

.tracking-reference-sort {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  font-weight: inherit;
  letter-spacing: inherit;
  text-align: left;
  text-transform: inherit;
  cursor: pointer;
}

.tracking-reference-sort::after {
  content: "↕";
  color: #8aa0b3;
  font-size: 11px;
}

.tracking-reference-sort[data-sort-direction="asc"]::after {
  content: "↑";
  color: #0f766e;
}

.tracking-reference-sort[data-sort-direction="desc"]::after {
  content: "↓";
  color: #0f766e;
}

.tracking-reference-table tbody tr.pending-internal > td {
  background: var(--warning-soft);
}

.tracking-reference-table tbody tr[hidden] {
  display: none;
}

.tracking-reference-table tbody tr.pending-internal:hover > td {
  background: var(--warning-soft-strong);
}

.tracking-reference-table tbody tr.pending-internal > td:first-child {
  box-shadow: inset 4px 0 0 var(--warning-line);
}

.tracking-reference-table tbody tr.desmontado > td {
  background: var(--desmontado-soft);
}

.tracking-reference-table tbody tr.desmontado:hover > td {
  background: var(--desmontado-soft-strong);
}

.tracking-reference-table tbody tr.pending-internal.desmontado > td {
  background: var(--desmontado-pending-soft);
}

.tracking-reference-table tbody tr.pending-internal.desmontado:hover > td {
  background: var(--desmontado-pending-soft-strong);
}

.tracking-reference-table td.description-cell,
.tracking-reference-table th.description-cell {
  min-width: 320px;
  white-space: normal;
}

.tracking-reference-table td.observations-cell,
.tracking-reference-table th.observations-cell {
  min-width: 340px;
  white-space: normal;
}

.tracking-reference-table td.barcode-cell,
.tracking-reference-table th.barcode-cell {
  min-width: 132px;
}

.tracking-reference-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 32px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid #9db3c8;
  background: linear-gradient(180deg, #f7fbfe 0%, #edf4f9 100%);
  color: #12344b;
  font-family: "IBM Plex Mono", "Cascadia Mono", monospace;
  font-size: 13px;
  font-weight: 800;
  text-decoration: none;
  cursor: pointer;
}

.tracking-reference-link:hover {
  background: linear-gradient(180deg, #edf6fc 0%, #dfeef8 100%);
}

.tracking-reference-empty {
  padding: 18px 16px;
  font-size: 14px;
  color: #4b6278;
}

#tracking-table table,
#prensas-table table {
  table-layout: fixed !important;
}

#tracking-table table th,
#tracking-table table td,
#prensas-table table th,
#prensas-table table td {
  padding: 5px 8px !important;
  font-size: 13px !important;
  line-height: 1.2 !important;
}

#tracking-table table th:nth-child(1),
#tracking-table table td:nth-child(1) {
  width: 108px !important;
  min-width: 108px !important;
}

#tracking-table table th:nth-child(2),
#tracking-table table td:nth-child(2) {
  width: 134px !important;
  min-width: 134px !important;
}

#tracking-table table th:nth-child(3),
#tracking-table table td:nth-child(3) {
  width: 162px !important;
  min-width: 162px !important;
  overflow-wrap: anywhere !important;
}

#tracking-table table th:nth-child(4),
#tracking-table table td:nth-child(4) {
  width: 92px !important;
  min-width: 92px !important;
}

#tracking-table table th:nth-child(5),
#tracking-table table td:nth-child(5) {
  width: 92px !important;
  min-width: 92px !important;
}

#tracking-table table th:nth-child(6),
#tracking-table table td:nth-child(6) {
  width: 76px !important;
  min-width: 76px !important;
}

#tracking-table table th:nth-child(7),
#tracking-table table td:nth-child(7) {
  width: 68px !important;
  min-width: 68px !important;
}

#prensas-table table th:nth-child(1),
#prensas-table table td:nth-child(1) {
  width: 170px !important;
  min-width: 170px !important;
}

#prensas-table table th:nth-child(2),
#prensas-table table td:nth-child(2) {
  width: 150px !important;
  min-width: 150px !important;
}

#prensas-table table th:nth-child(3),
#prensas-table table td:nth-child(3),
#prensas-table table th:nth-child(4),
#prensas-table table td:nth-child(4) {
  width: 72px !important;
  min-width: 72px !important;
}

@media (max-width: 1180px) {
  .module-title {
    font-size: 30px;
  }
  .module-meta-grid {
    grid-template-columns: 1fr;
  }
  .cfg-line {
    grid-template-columns: 1fr;
    gap: 4px;
  }
  .stat-grid {
    grid-template-columns: repeat(2, minmax(140px, 1fr));
  }
  .tracking-reference-modal {
    padding: 10px;
  }
  .tracking-reference-modal-panel {
    width: min(98vw, 1580px);
    max-height: calc(100dvh - 20px);
    min-height: auto;
  }
  .tracking-reference-modal-body {
    padding: 12px;
  }
  .tracking-reference-summary {
    grid-template-columns: 1fr;
    gap: 10px;
  }
  .tracking-reference-filter {
    align-items: stretch;
    flex-direction: column;
    gap: 6px;
  }
  .tracking-reference-section.doors .tracking-reference-table-wrap {
    max-height: min(22dvh, 220px);
  }
  .tracking-reference-table th,
  .tracking-reference-table td {
    padding: 5px 6px;
    font-size: 12px;
  }
  .tracking-reference-table td.description-cell,
  .tracking-reference-table th.description-cell {
    min-width: 220px;
  }
}

@media (max-width: 760px) {
  .tracking-reference-modal {
    padding: 8px;
  }
  .tracking-reference-modal-panel {
    width: calc(100vw - 16px);
    max-height: calc(100dvh - 16px);
    border-radius: 12px;
  }
  .tracking-reference-modal-head {
    padding: 12px 14px;
  }
  .tracking-reference-modal-body {
    padding: 10px;
    gap: 10px;
  }
  .tracking-reference-summary,
  .tracking-reference-summary-main,
  .tracking-reference-summary-ribbon {
    gap: 8px 10px;
  }
  .tracking-reference-meta {
    font-size: 12px;
    padding-right: 10px;
    margin-right: 10px;
  }
  .tracking-reference-meta span {
    font-size: 12px;
  }
  .tracking-reference-title,
  .tracking-reference-name {
    min-height: 32px;
    padding: 0 12px;
    font-size: 13px;
  }
  .tracking-reference-sections {
    grid-template-rows: auto minmax(260px, 1fr);
    gap: 10px;
  }
  .tracking-reference-section.doors .tracking-reference-table-wrap {
    max-height: min(20dvh, 180px);
  }
  .stat-grid {
    grid-template-columns: 1fr;
  }
  .tracking-type-card,
  .tracking-info-card,
  .tracking-info-card.wide {
    width: 100%;
  }
  .tracking-type-card span,
  .tracking-info-card span,
  .tracking-info-card.wide span {
    font-size: 18px;
  }
}
"""
EPS_PREVIEW_DIR = Path("output/.cache/eps_previews")
MONTAJE_PHOTO_CACHE_DIR = Path("output/.cache/montaje_photos")
FOTOS_MONTAJE_ROOT = Path(r"\\172.16.11.11\web\fotos_montaje")
CROQUIS_RESOLVER = Path.home() / ".codex" / "skills" / "fotos-fabrica-croquis" / "scripts" / "resolve_fotos.ps1"
CROQUIS_RESOLVER_TIMEOUT_SECONDS = 15


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _discover_catalog_files(root_dir: Path) -> List[Path]:
    if not root_dir.exists():
        return []
    files = []
    for path in root_dir.glob("*/catalogo_fase2.json"):
        if "__backup_" in path.parent.name:
            continue
        files.append(path)
    return sorted(files)


def _collect_search_blob(module_data: Dict[str, Any], lote: str) -> str:
    source = module_data.get("source", {})
    module_code_full = str(source.get("module_code_full", "") or "").strip()

    tokens = [
        lote,
        str(module_data.get("id_modulo", "")),
        str(module_data.get("titulo_seccion", "")),
    ]
    if module_code_full:
        tokens.append(module_code_full)
    tokens.extend(str(p) for p in module_data.get("plataformas", []) or [])

    tokens.extend(str(page) for page in source.get("pages", []) or [])

    for config in module_data.get("configuraciones", []) or []:
        tokens.extend(config.get("componentes", []) or [])
        tokens.extend(config.get("contexto_compartido", []) or [])
        tokens.extend(config.get("codigos_numericos", []) or [])
        tokens.extend(_flatten_color_gp_table(config.get("tabla_colores_gp", {}) or {}))
        tokens.append(str(config.get("descripcion", "")))
        for variante in config.get("variantes", []) or []:
            tokens.append(str(variante.get("referencia", "")))
            tokens.append(str(_get_variant_dimension(variante)))

    return " ".join(tokens).lower()


def _count_variants(configs: List[Dict[str, Any]]) -> int:
    total = 0
    for config in configs or []:
        total += len(config.get("variantes", []) or [])
    return total


def _get_variant_dimension(variante: Dict[str, Any]) -> Any:
    for key in ("ancho_cm", "ancho_hasta_cm", "alto_hasta_cm", "pr_hasta_cm"):
        value = variante.get(key)
        if value is not None:
            return value
    return None


def _get_variant_dimension_label(variante: Dict[str, Any]) -> str:
    if variante.get("ancho_cm") is not None:
        return "Ancho"
    if variante.get("ancho_hasta_cm") is not None:
        return "Ancho hasta"
    if variante.get("alto_hasta_cm") is not None:
        return "Alto hasta"
    if variante.get("pr_hasta_cm") is not None:
        return "Pr hasta"
    return "Dimension"


def _format_variant_dimension(variante: Dict[str, Any]) -> str:
    value = _get_variant_dimension(variante)
    if value is None:
        return "-"
    return f"{_get_variant_dimension_label(variante)}: {value}"


def _module_to_entry(lote: str, module_data: Dict[str, Any]) -> Dict[str, Any]:
    configs = module_data.get("configuraciones", []) or []
    source = module_data.get("source", {})
    pages = ", ".join(str(page) for page in source.get("pages", []) or [])
    plataformas = [str(p) for p in module_data.get("plataformas", []) or []]

    return {
        "id_modulo": module_data.get("id_modulo"),
        "lote": lote,
        "titulo_seccion": str(module_data.get("titulo_seccion", "")).strip(),
        "plataformas": plataformas,
        "plataformas_text": ", ".join(plataformas),
        "config_count": len(configs),
        "variant_count": _count_variants(configs),
        "pages": pages,
        "module": module_data,
        "search_blob": _collect_search_blob(module_data, lote),
    }


def _build_table_rows(entries: List[Dict[str, Any]]) -> List[List[Any]]:
    rows = []
    for entry in entries:
        rows.append(
            [
                entry["id_modulo"],
                entry["lote"],
                entry["titulo_seccion"],
                entry["plataformas_text"],
                entry["config_count"],
                entry["variant_count"],
                entry["pages"],
            ]
        )
    return rows


def _filter_entries(
    entries: List[Dict[str, Any]],
    lote: str,
    plataforma: str,
    query: str,
) -> List[Dict[str, Any]]:
    lote = (lote or "Todos").strip()
    plataforma = (plataforma or "Todas").strip()
    query = (query or "").strip().lower()

    filtered = []
    for entry in entries:
        if lote != "Todos" and entry["lote"] != lote:
            continue
        if plataforma != "Todas" and plataforma not in entry["plataformas"]:
            continue
        if query and query not in entry["search_blob"]:
            continue
        filtered.append(entry)
    return filtered


def _summary_text(all_entries: List[Dict[str, Any]], filtered_entries: List[Dict[str, Any]]) -> str:
    total_variantes = sum(int(item["variant_count"]) for item in filtered_entries)
    total_configs = sum(int(item["config_count"]) for item in filtered_entries)
    return (
        "### Resumen\n"
        f"- Modulos visibles: **{len(filtered_entries)}** / {len(all_entries)}\n"
        f"- Configuraciones visibles: **{total_configs}**\n"
        f"- Variantes visibles: **{total_variantes}**"
    )


def load_data(root_dir: str) -> Tuple[Dict[str, Any], Any, Any, List[List[Any]], List[Dict[str, Any]], str]:
    root = Path(root_dir).expanduser()
    files = _discover_catalog_files(root)

    entries: List[Dict[str, Any]] = []
    plataformas = set()
    lotes = set()

    for catalog_path in files:
        lote = catalog_path.parent.name
        lotes.add(lote)
        data = _read_json(catalog_path)
        for module_data in data.get("modules", []) or []:
            entry = _module_to_entry(lote, module_data)
            entries.append(entry)
            for plataforma in entry["plataformas"]:
                plataformas.add(plataforma)

    entries.sort(key=lambda item: (str(item["lote"]), int(item["id_modulo"] or 0)))
    filtered_entries = list(entries)

    lotes_choices = ["Todos"] + sorted(lotes)
    plataformas_choices = ["Todas"] + sorted(plataformas)
    summary = _summary_text(entries, filtered_entries)
    table_rows = _build_table_rows(filtered_entries)

    return (
        {"entries": entries, "root_dir": str(root)},
        gr.update(choices=lotes_choices, value="Todos"),
        gr.update(choices=plataformas_choices, value="Todas"),
        table_rows,
        filtered_entries,
        summary,
    )


@lru_cache(maxsize=1)
def _load_mcp_sql_targets() -> Dict[str, Dict[str, str]]:
    env_values: Dict[str, str] = {}
    if SQLSERVER_ENV_PATH.exists():
        raw_lines = SQLSERVER_ENV_PATH.read_text(encoding="utf-8").splitlines()
    else:
        raw_lines = []

    for raw_line in raw_lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            env_values[key] = value

    return {
        alias: {
            key.lower(): os.environ.get(f"{prefix}_{key}", env_values.get(f"{prefix}_{key}", ""))
            for key in ("SERVER", "DATABASE", "USER", "PASSWORD")
        }
        for alias, prefix in SQL_TARGET_PREFIXES.items()
    }


def _sql_target(alias: str) -> Dict[str, str]:
    targets = _load_mcp_sql_targets()
    cfg = targets.get(alias, {})
    if not cfg:
        raise RuntimeError(f"No encontre configuracion SQL para {alias}.")
    missing = [key for key in ("server", "database", "user", "password") if not cfg.get(key)]
    if missing:
        raise RuntimeError(f"Configuracion SQL incompleta para {alias}: {', '.join(missing)}.")
    return cfg


def _sql_escape(text: str) -> str:
    return str(text or "").replace("'", "''")


@lru_cache(maxsize=1)
def _load_variant_descriptions() -> Dict[str, str]:
    sql = """
SELECT
    UPPER(LTRIM(RTRIM(variantes))) AS variante,
    LTRIM(RTRIM(des)) AS descripcion
FROM Variantes
WHERE NULLIF(LTRIM(RTRIM(variantes)), '') IS NOT NULL
ORDER BY CASE WHEN Vigente = 1 THEN 0 ELSE 1 END, variantes
"""
    try:
        rows = _run_sql_query("mcp_sqlserverPruebas", sql, ["variante", "descripcion"])
    except Exception:
        return {}

    mapping: Dict[str, str] = {}
    for row in rows:
        code = str(row.get("variante", "") or "").strip().upper()
        description = unicodedata.normalize("NFKC", str(row.get("descripcion", "") or "").strip())
        if len(code) != 2 or not description or code in mapping:
            continue
        mapping[code] = description
    return mapping


def _normalize_variant_value(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw or raw == "-":
        return ""
    return re.sub(r"[^0-9A-Za-z]+", "", raw).upper()


def _split_variant_codes(value: Any) -> List[str]:
    normalized = _normalize_variant_value(value)
    if not normalized:
        return []
    if len(normalized) % 2 != 0:
        return [normalized]
    return [normalized[idx:idx + 2] for idx in range(0, len(normalized), 2)]


def _format_variant_compact_text(value: Any, separator: str = " · ") -> str:
    normalized = _normalize_variant_value(value)
    if not normalized:
        return "-"
    if len(normalized) % 2 != 0:
        return normalized
    return separator.join(_split_variant_codes(normalized))


def _variant_tooltip_lines(value: Any) -> List[str]:
    normalized = _normalize_variant_value(value)
    if not normalized:
        return []
    if len(normalized) % 2 != 0:
        return [f"{normalized}: formato invalido, la longitud no es multiplo de 2."]

    descriptions = _load_variant_descriptions()
    lines: List[str] = []
    for code in _split_variant_codes(normalized):
        description = descriptions.get(code)
        if description:
            lines.append(f"{code}: {description}")
        else:
            lines.append(f"{code}: sin descripcion en tabla Variantes.")
    return lines


def _variant_title_attr(value: Any) -> str:
    lines = _variant_tooltip_lines(value)
    if not lines:
        return ""
    tooltip = "Variantes en bloques de 2 caracteres:\n" + "\n".join(lines)
    return html.escape(tooltip, quote=True).replace("\n", "&#10;")


def _render_variant_value_html(value: Any) -> str:
    normalized = _normalize_variant_value(value)
    if not normalized:
        return html.escape("-")

    title_attr = _variant_title_attr(normalized)
    if len(normalized) % 2 != 0:
        return (
            f"<em class='variant-field' title='{title_attr}'>"
            f"<code class='variant-chip invalid'>{html.escape(normalized)}</code>"
            "</em>"
        )

    descriptions = _load_variant_descriptions()
    parts = [f"<em class='variant-field' title='{title_attr}'>"]
    for code in _split_variant_codes(normalized):
        description = descriptions.get(code)
        chip_title = description or "Sin descripcion en tabla Variantes."
        chip_class = "variant-chip" if description else "variant-chip missing"
        chip_title_attr = html.escape(f"{code}: {chip_title}", quote=True).replace("\n", "&#10;")
        parts.append(
            f"<code class='{chip_class}' title='{chip_title_attr}'>"
            f"{html.escape(code)}"
            "</code>"
        )
    parts.append("</em>")
    return "".join(parts)


def _summary_value_html(label: str, value: str) -> str:
    if str(label or "").strip().lower() in {"variante", "variantes"}:
        return _render_variant_value_html(value)
    return html.escape(value)


def _run_sql_query(alias: str, query: str, columns: List[str]) -> List[Dict[str, str]]:
    cfg = _sql_target(alias)
    cmd = [
        "sqlcmd",
        "-S",
        cfg["server"],
        "-U",
        cfg["user"],
        "-d",
        cfg["database"],
        "-Q",
        "SET NOCOUNT ON; " + query,
        "-W",
        "-f",
        "65001",
        "-h",
        "-1",
        "-s",
        SQLCMD_SEPARATOR,
    ]
    sqlcmd_env = os.environ.copy()
    sqlcmd_env["SQLCMDPASSWORD"] = cfg["password"]
    result = subprocess.run(
        cmd,
        env=sqlcmd_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=25,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "sqlcmd error").strip())

    rows: List[Dict[str, str]] = []
    for raw_line in (result.stdout or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if set(line) == {"-"}:
            continue
        parts = [part.strip() for part in raw_line.split(SQLCMD_SEPARATOR)]
        if len(parts) < len(columns):
            continue
        rows.append({col: parts[idx] for idx, col in enumerate(columns)})
    return rows


@lru_cache(maxsize=128)
def _decode_piece_barcode(cbarras: str) -> Dict[str, Any]:
    cbarras = str(cbarras or "").strip()
    if not cbarras:
        raise RuntimeError("Codigo de barras vacio.")

    cmd = [
        "dotnet",
        "run",
        "--project",
        str(BARCODE_CLI_PROJECT),
        "--",
        cbarras,
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=40,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "Error ejecutando ApiSantosNS").strip())
    raw = result.stdout or ""
    start = raw.find("{")
    if start < 0:
        raise RuntimeError(raw.strip() or "ApiSantosNS no devolvio JSON.")
    return json.loads(raw[start:])


def _fmt_date_human(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) >= 16 and text[4:5] == "-" and text[7:8] == "-":
        return f"{text[8:10]}-{text[5:7]}-{text[0:4]} {text[11:16]}"
    return text or "-"


def _find_catalog_entry(data_state: Dict[str, Any], modulo: Any) -> Optional[Dict[str, Any]]:
    modulo_text = str(modulo or "").strip()
    for entry in (data_state or {}).get("entries", []) or []:
        if str(entry.get("id_modulo", "")).strip() == modulo_text:
            return entry
    return None


def _tracking_status_html(title: str, subtitle: str, note: str = "") -> str:
    parts = [
        "<div class='tracking-status'>",
        f"<h3>{html.escape(title)}</h3>",
        f"<p>{html.escape(subtitle)}</p>",
    ]
    if note:
        parts.append(f"<div class='tracking-note'>{html.escape(note)}</div>")
    parts.append("</div>")
    return "".join(parts)


def _stats_html(items: List[Tuple[str, Any]]) -> str:
    parts = ["<div class='stat-grid'>"]
    for label, value in items:
        parts.append(
            "<div class='stat-card'>"
            f"<span>{html.escape(str(label))}</span>"
            f"<strong>{html.escape(str(value if value not in (None, '') else '-'))}</strong>"
            "</div>"
        )
    parts.append("</div>")
    return "".join(parts)


def _summary_cards_html(items: List[Tuple[str, str]], compact: bool = False) -> str:
    visible_items = [(label, value) for label, value in items if _has_real_value(value)]
    if not visible_items:
        return ""

    parts = ["<div class='tracking-topbar pedido-topbar'>"]
    for label, value in visible_items:
        classes = _tracking_card_classes(value, label=label, compact=compact)
        parts.append(
            f"<div class='{' '.join(classes)}'>"
            f"<strong>{html.escape(label)}</strong>"
            f"<span>{_summary_value_html(label, value)}</span>"
            "</div>"
        )
    parts.append("</div>")
    return "".join(parts)


def _empty_photo_modal_html() -> str:
    return """
<div id="tracking-photo-modal" class="tracking-photo-modal" data-loaded="false" onclick="if (event.target === this) { return window.__trackingClosePhotoModal(); }">
  <div class="tracking-photo-modal-panel">
    <div class="tracking-photo-modal-head">
      <div>
        <strong id="tracking-photo-modal-title">Visor</strong>
        <p id="tracking-photo-modal-subtitle"></p>
      </div>
      <button
        type="button"
        class="tracking-photo-modal-close"
        onclick="return window.__trackingClosePhotoModal();"
      >
        ×
      </button>
    </div>
    <div class="tracking-photo-modal-body">
      <img id="tracking-photo-modal-image" src="" alt="Visual ampliado" draggable="false" />
      <div class="tracking-photo-zoom-controls" aria-label="Controles de zoom" onclick="event.stopPropagation();">
        <button type="button" data-zoom-action="out" aria-label="Alejar" disabled onclick="return window.__trackingAdjustPhotoZoom(-0.25);">−</button>
        <output class="tracking-photo-zoom-value" aria-live="polite">100%</output>
        <button type="button" data-zoom-action="in" aria-label="Acercar" onclick="return window.__trackingAdjustPhotoZoom(0.25);">+</button>
        <button type="button" class="tracking-photo-zoom-reset" onclick="return window.__trackingResetPhotoZoom();">Ajustar</button>
      </div>
    </div>
    <div class="tracking-photo-modal-thumbs"></div>
  </div>
</div>
"""


def _empty_reference_modal_html() -> str:
    return """
<div id="tracking-reference-modal" class="tracking-reference-modal" onclick="if (event.target === this) { this.classList.remove('open'); }">
  <div class="tracking-reference-modal-panel">
    <div class="tracking-reference-modal-head">
      <div>
        <strong>Desglose por referencia</strong>
        <p>Selecciona una referencia valida para consultar sus etiquetas asociadas.</p>
      </div>
      <button
        type="button"
        class="tracking-reference-modal-close"
        onclick="return window.__trackingCloseReferenceModal();"
      >
        ×
      </button>
    </div>
    <div class="tracking-reference-modal-body">
      <div class="tracking-reference-empty">Sin desglose cargado.</div>
    </div>
  </div>
</div>
"""


def _js_string_literal(value: str) -> str:
    return html.escape(json.dumps(str(value)), quote=True)


def _normalized_reference_context(value: Any) -> Dict[str, int]:
    if not isinstance(value, dict):
        return {}
    try:
        year = int(value["year"])
        ref1 = int(value["ref1"])
    except (KeyError, TypeError, ValueError):
        return {}
    return {"year": year, "ref1": ref1}


def _reference_context_html(value: Any) -> str:
    context = _normalized_reference_context(value)
    if not context:
        return (
            "<div class='tracking-reference-context'>"
            "Contexto: introduce una referencia completa"
            "</div>"
        )
    return (
        "<div class='tracking-reference-context active'>"
        f"Contexto: año {context['year']:02d} · semana {context['ref1']}"
        "</div>"
    )


def _parse_tracking_input(value: Any, reference_context: Any = None) -> Dict[str, Any]:
    text = str(value or "").strip()
    if not text:
        return {"kind": "barcode", "value": ""}

    compact = re.sub(r"\s+", " ", text)
    match = TRACKING_REFERENCE_RE.match(compact)
    if match:
        year, ref1, ref2, linea = [int(part) for part in match.groups()]
        return {
            "kind": "reference",
            "value": f"{year:02d}-{ref1}-{ref2}-{linea}",
            "year": year,
            "ref1": ref1,
            "ref2": ref2,
            "linea": linea,
            "reference_context": {"year": year, "ref1": ref1},
        }

    short_match = TRACKING_REFERENCE_SHORT_RE.match(compact)
    if short_match:
        context = _normalized_reference_context(reference_context)
        if not context:
            return {
                "kind": "invalid",
                "value": compact,
                "hint": "Introduce primero una referencia completa para fijar año y semana.",
            }
        ref2, linea = [int(part) for part in short_match.groups()]
        year = context["year"]
        ref1 = context["ref1"]
        return {
            "kind": "reference",
            "value": f"{year:02d}-{ref1}-{ref2}-{linea}",
            "year": year,
            "ref1": ref1,
            "ref2": ref2,
            "linea": linea,
            "reference_context": context,
            "abbreviated": True,
        }

    if re.fullmatch(r"[0-9\-\s]+", compact) and ("-" in compact or " " in compact):
        return {"kind": "invalid", "value": compact, "hint": TRACKING_REFERENCE_HINT}

    return {"kind": "barcode", "value": text}


def _reference_decoded(year: int, ref1: int, ref2: int, linea: int) -> Dict[str, Any]:
    return {
        "año": year,
        "ref1": ref1,
        "ref2": ref2,
        "linea": linea,
        "referencia": {
            "Año": str(year),
            "Ref1": str(ref1),
            "Ref2": str(ref2),
            "Linea": str(linea),
        },
    }


def _query_reference_breakdown(year: int, ref1: int, ref2: int, linea: int) -> Dict[str, Any]:
    piece_sql = f"""
SELECT
    LTRIM(RTRIM(CAST(etiqueta AS varchar(50)))) AS etiqueta,
    CAST(cantidad AS varchar(20)) AS cantidad,
    ISNULL(LTRIM(RTRIM(cod2)), '') AS cod2,
    CAST(al AS varchar(20)) AS m1,
    CAST(pro AS varchar(20)) AS m2,
    ISNULL(LTRIM(RTRIM(codpie)), '') AS codpie,
    ISNULL(LTRIM(RTRIM(descripcion)), '') AS descripcion,
    CAST(colorp AS varchar(20)) AS colorp,
    CAST(colora AS varchar(20)) AS colora,
    CAST(ColorC AS varchar(20)) AS colorc,
    CAST(cic AS varchar(20)) AS cic,
    CAST(cict AS varchar(20)) AS cit,
    CAST(cv AS varchar(20)) AS cv,
    ISNULL(LTRIM(RTRIM(Taladros)), '') AS taladros,
    ISNULL(LTRIM(RTRIM(Observaciones)), '') AS observaciones,
    CAST(mano AS varchar(20)) AS mano,
    ISNULL(LTRIM(RTRIM(variante)), '') AS variante,
    CAST(modulo AS varchar(20)) AS modulo,
    ISNULL(LTRIM(RTRIM(serie)), '') AS serie,
    CAST(orden AS varchar(20)) AS orden,
    CAST(npieza AS varchar(20)) AS npieza
FROM dbo.despiece
WHERE año = {year}
  AND ref1 = {ref1}
  AND ref2 = {ref2}
  AND linea = {linea}
  AND ISNULL(ANULADO, 0) = 0
ORDER BY
    CASE
        WHEN ISNULL(al, 0) <> 0 OR ISNULL(pro, 0) <> 0 THEN 0
        ELSE 1
    END ASC,
    LTRIM(RTRIM(descripcion)) ASC,
    al ASC,
    pro ASC,
    ISNULL(LTRIM(RTRIM(codpie)), '') ASC,
    LTRIM(RTRIM(CAST(etiqueta AS varchar(50)))) ASC,
    orden ASC,
    npieza ASC;
"""
    pieces = _run_sql_query(
        "mcp_sqlserverPruebas",
        piece_sql,
        [
            "etiqueta",
            "cantidad",
            "cod2",
            "m1",
            "m2",
            "codpie",
            "descripcion",
            "colorp",
            "colora",
            "colorc",
            "cic",
            "cit",
            "cv",
            "taladros",
            "observaciones",
            "mano",
            "variante",
            "modulo",
            "serie",
            "orden",
            "npieza",
        ],
    )

    door_sql = f"""
SELECT
    LTRIM(RTRIM(CAST(etiqueta AS varchar(50)))) AS etiqueta,
    CAST(cantidad AS varchar(20)) AS cantidad,
    ISNULL(LTRIM(RTRIM(codal)), '') AS codal,
    ISNULL(LTRIM(RTRIM(manoal)), '') AS manoal,
    ISNULL(LTRIM(RTRIM(codal3)), '') AS codal3,
    CAST(al AS varchar(20)) AS m1,
    CAST(pro AS varchar(20)) AS m2,
    ISNULL(LTRIM(RTRIM(serie)), '') AS serie,
    CAST(colorp AS varchar(20)) AS colorp,
    CAST(colora AS varchar(20)) AS colora,
    CAST(tirador AS varchar(20)) AS tirador,
    ISNULL(LTRIM(RTRIM(descripcion)), '') AS descripcion,
    CAST(modulo AS varchar(20)) AS modulo,
    CAST(orden AS varchar(20)) AS orden
FROM dbo.puertas
WHERE año = {year}
  AND ref1 = {ref1}
  AND ref2 = {ref2}
  AND linea = {linea}
  AND ISNULL(ANULADO, 0) = 0
ORDER BY orden;
"""
    doors = _run_sql_query(
        "mcp_sqlserverPruebas",
        door_sql,
        [
            "etiqueta",
            "cantidad",
            "codal",
            "manoal",
            "codal3",
            "m1",
            "m2",
            "serie",
            "colorp",
            "colora",
            "tirador",
            "descripcion",
            "modulo",
            "orden",
        ],
    )

    desmontados = _query_reference_desmontados(year, ref1, ref2, linea) if pieces else []
    _apply_desmontado_info(pieces, desmontados)

    pending_internal = _query_pending_internal_orders(
        [row.get("etiqueta", "") for row in pieces] + [row.get("etiqueta", "") for row in doors]
    )
    _apply_pending_internal_flags(pieces, pending_internal)
    _apply_pending_internal_flags(doors, pending_internal)

    reference_text = f"{year:02d}-{ref1}-{ref2}-{linea}"
    decoded = _reference_decoded(year, ref1, ref2, linea)
    pedido: Optional[Dict[str, str]] = None
    try:
        pedido = _query_piece_order(decoded)
    except Exception:
        pedido = None
    try:
        etiquetas_row = _query_etiquetas_row(decoded)
    except Exception:
        etiquetas_row = None

    summary_source = pieces[0] if pieces else doors[0] if doors else {}
    summary = {
        "reference_label": reference_text,
        "ref_chip": f"{year:02d}-{ref1}-{ref2}  L-{linea}",
        "subtitle": "Selecciona una etiqueta para cargar su tracking en la vista principal.",
        "modulo": summary_source.get("modulo", ""),
        "serie": summary_source.get("serie", ""),
        "mano": summary_source.get("mano") or summary_source.get("manoal") or "",
        "variantes": summary_source.get("variante", ""),
        "colorp": summary_source.get("colorp", ""),
        "colora": summary_source.get("colora", ""),
        "ancho": pedido.get("ancho", "") if pedido else "",
        "suref": pedido.get("suref", "") if pedido else "",
        "coleccion": pedido.get("coleccion", "") if pedido else "",
        "tipologia": pedido.get("tipologia", "") if pedido else "",
    }

    payload = {
        "reference": reference_text,
        "summary": summary,
        "doors": doors,
        "pieces": pieces,
        "photo_context": {
            **decoded,
            "_pedido": pedido or {},
            "_etiquetas": etiquetas_row or {},
        },
    }
    payload["html"] = _render_reference_modal_html(payload, open_modal=False)
    return payload


def _query_reference_desmontados(year: int, ref1: int, ref2: int, linea: int) -> List[Dict[str, str]]:
    sql = f"""
SELECT
    LTRIM(RTRIM(etiqueta)) AS etiqueta,
    ISNULL(NULLIF(LTRIM(RTRIM(TipoPiezas)), ''), '') AS tipo_piezas
FROM dbo.piezas_led_p9
WHERE año = {year}
  AND ref1 = {ref1}
  AND ref2 = {ref2}
  AND linea = {linea}
  AND NULLIF(LTRIM(RTRIM(etiqueta)), '') IS NOT NULL
ORDER BY etiqueta, codigo;
"""
    return _run_sql_query(
        "mcp_sqlserver",
        sql,
        ["etiqueta", "tipo_piezas"],
    )


def _apply_desmontado_info(rows: List[Dict[str, str]], desmontados: List[Dict[str, str]]) -> None:
    tipos_por_etiqueta: Dict[str, Dict[str, str]] = {}
    for desmontado in desmontados:
        etiqueta = str(desmontado.get("etiqueta") or "").strip()
        if not etiqueta:
            continue
        tipo = str(desmontado.get("tipo_piezas") or "").strip() or "SIN"
        tipos_por_etiqueta.setdefault(etiqueta, {}).setdefault(tipo.casefold(), tipo)

    for row in rows:
        etiqueta = str(row.get("etiqueta") or "").strip()
        tipos = tipos_por_etiqueta.get(etiqueta)
        if not tipos:
            row["tipo_piezas_p9"] = "SIN"
            row["es_desmontado"] = ""
            continue
        valores = sorted(tipos.values(), key=lambda value: (value.casefold() == "sin", value.casefold()))
        row["tipo_piezas_p9"] = " · ".join(valores)
        row["es_desmontado"] = "1"


def _query_pending_internal_orders(labels: List[str]) -> Dict[str, Dict[str, str]]:
    clean_labels = sorted({str(label or "").strip() for label in labels if str(label or "").strip()})
    if not clean_labels:
        return {}

    labels_sql = ", ".join(f"'{_sql_escape(label)}'" for label in clean_labels)
    # Fuente global para saber si una etiqueta sigue pendiente por pedido interno:
    # CI_totales. Si fechaAceptada esta vacia, la reposicion aun no esta cerrada.
    sql = f"""
WITH abiertas AS (
    SELECT
        LTRIM(RTRIM(etiqueta)) AS etiqueta,
        ISNULL(CONVERT(varchar(16), fechaIncidencia, 120), '') AS fecha_incidencia,
        ISNULL(CONVERT(varchar(16), fechaAceptada, 120), '') AS fecha_aceptada,
        ROW_NUMBER() OVER (
            PARTITION BY LTRIM(RTRIM(etiqueta))
            ORDER BY fechaIncidencia DESC, id DESC
        ) AS rn
    FROM dbo.CI_totales
    WHERE LTRIM(RTRIM(etiqueta)) IN ({labels_sql})
      AND fechaAceptada IS NULL
)
SELECT
    etiqueta,
    fecha_incidencia,
    fecha_aceptada
FROM abiertas
WHERE rn = 1;
"""
    rows = _run_sql_query(
        "mcp_sqlserver",
        sql,
        ["etiqueta", "fecha_incidencia", "fecha_aceptada"],
    )
    return {str(row.get("etiqueta", "")).strip(): row for row in rows if str(row.get("etiqueta", "")).strip()}


def _apply_pending_internal_flags(rows: List[Dict[str, str]], pending_internal: Dict[str, Dict[str, str]]) -> None:
    for row in rows:
        label = str(row.get("etiqueta", "")).strip()
        pending = pending_internal.get(label)
        row["pedido_interno_pendiente"] = "1" if pending else ""
        row["pedido_interno_fecha"] = pending.get("fecha_incidencia", "") if pending else ""


def _render_reference_barcode_link(barcode: Any) -> str:
    clean = str(barcode or "").strip()
    if not clean:
        return html.escape("-")
    return (
        "<button type='button' class='tracking-reference-link' "
        f"onclick='return window.__trackingSubmitBarcodeFromModal({_js_string_literal(clean)});'>"
        f"{html.escape(clean)}"
        "</button>"
    )


def _row_has_pending_internal_order(row: Dict[str, str]) -> bool:
    return str(row.get("pedido_interno_pendiente") or "").strip() not in {"", "0", "false", "False"}


def _row_is_desmontado(row: Dict[str, str]) -> bool:
    return str(row.get("es_desmontado") or "").strip() not in {"", "0", "false", "False"}


def _reference_section_counter(rows: List[Dict[str, str]]) -> Tuple[str, bool]:
    pending_count = sum(1 for row in rows if _row_has_pending_internal_order(row))
    text = f"{len(rows)} etiqueta(s)"
    if pending_count:
        text += f" · {pending_count} PI pendiente(s)"
    return text, pending_count > 0


def _reference_photo_count(payload: Dict[str, Any]) -> int:
    photo_context = payload.get("photo_context") if isinstance(payload, dict) else None
    etiquetas = photo_context.get("_etiquetas") if isinstance(photo_context, dict) else None
    try:
        return max(0, int((etiquetas or {}).get("foto") or 0)) if isinstance(etiquetas, dict) else 0
    except (TypeError, ValueError):
        return 0


def _render_reference_table_html(
    rows: List[Dict[str, str]],
    columns: List[Tuple[str, str, str, str]],
    empty_note: str,
    *,
    blank_zero: bool = False,
) -> str:
    if not rows:
        return f"<div class='tracking-reference-empty'>{html.escape(empty_note)}</div>"

    parts = ["<div class='tracking-reference-table-wrap'><table class='tracking-reference-table'><thead><tr>"]
    for column_index, (_, label, cell_class, sort_type) in enumerate(columns):
        class_attr = f" class='{cell_class}'" if cell_class else ""
        parts.append(
            f"<th{class_attr} aria-sort='none'>"
            f"<button type='button' class='tracking-reference-sort' data-sort-direction='' "
            f"onclick=\"return window.__trackingSortReferenceTable(this, {column_index}, '{sort_type}');\">"
            f"{html.escape(label)}</button></th>"
        )
    parts.append("</tr></thead><tbody>")

    for row in rows:
        row_classes: List[str] = []
        title_attr = ""
        if _row_has_pending_internal_order(row):
            row_classes.append("pending-internal")
            pending_since = str(row.get("pedido_interno_fecha") or "").strip()
            title_text = "Pedido interno pendiente"
            if pending_since:
                title_text += f" desde {pending_since}"
            title_attr = f" title='{html.escape(title_text, quote=True)}'"
        if _row_is_desmontado(row):
            row_classes.append("desmontado")
        class_attr = f" class='{' '.join(row_classes)}'" if row_classes else ""
        parts.append(f"<tr{class_attr}{title_attr}>")
        for key, _, cell_class, _ in columns:
            class_attr = f" class='{cell_class}'" if cell_class else ""
            raw_value = str(row.get(key, "") or "").strip()
            if key == "etiqueta":
                value_html = _render_reference_barcode_link(row.get(key))
                sort_value = raw_value
            else:
                value = row.get(key, "")
                if key == "variante":
                    value = _format_variant_compact_text(value)
                text_value = _display_value(value)
                if blank_zero and text_value in {"0", "0.0", "0,0"}:
                    text_value = ""
                value_html = html.escape(text_value)
                sort_value = text_value if text_value != "-" else ""
            parts.append(
                f"<td{class_attr} data-sort-value='{html.escape(sort_value, quote=True)}'>{value_html}</td>"
            )
        parts.append("</tr>")
    parts.append("</tbody></table></div>")
    return "".join(parts)


def _render_reference_modal_html(payload: Dict[str, Any], open_modal: bool = False) -> str:
    if not payload:
        return _empty_reference_modal_html()

    summary = payload.get("summary") or {}
    reference_text = str(payload.get("reference") or summary.get("reference_label") or "").strip()
    if not reference_text:
        return _empty_reference_modal_html()

    summary_items = [
        ("Modulo", _display_value(summary.get("modulo"))),
        ("Serie", _display_value(summary.get("serie"))),
        ("Mano", _display_value(summary.get("mano"))),
        ("Variantes", _display_value(summary.get("variantes"))),
        ("Color", _join_tracking_values(summary.get("colorp"), summary.get("colora"), separator=" / ")),
        ("Ancho", _display_value(summary.get("ancho"))),
        ("Coleccion", _display_value(summary.get("coleccion"))),
        ("Tipologia", _display_value(summary.get("tipologia"))),
    ]
    visible_summary_items = [(label, value) for label, value in summary_items if _has_real_value(value)]

    door_columns = [
        ("etiqueta", "Cbarras", "barcode-cell", "number"),
        ("cantidad", "Cant.", "", "number"),
        ("codal", "Codal", "", "text"),
        ("manoal", "Mano", "", "text"),
        ("codal3", "Codal3", "", "text"),
        ("m1", "M1", "", "number"),
        ("m2", "M2", "", "number"),
        ("serie", "Serie", "", "text"),
        ("colorp", "Color P.", "", "number"),
        ("colora", "Color A.", "", "number"),
        ("tirador", "Tirador", "", "number"),
        ("descripcion", "Descripcion", "description-cell", "text"),
    ]
    piece_columns = [
        ("etiqueta", "Cbarras", "barcode-cell", "number"),
        ("cantidad", "Cant.", "", "number"),
        ("cod2", "Cod.2", "", "text"),
        ("m1", "M1", "", "number"),
        ("m2", "M2", "", "number"),
        ("codpie", "Cod.Pieza", "", "text"),
        ("descripcion", "Descripcion", "description-cell", "text"),
        ("tipo_piezas_p9", "Desmontado", "", "text"),
        ("colorp", "Color P.", "", "number"),
        ("colora", "Color A.", "", "number"),
        ("colorc", "C.Canto", "", "number"),
        ("cic", "CIC", "", "number"),
        ("cit", "CIT", "", "number"),
        ("cv", "C.V.", "", "number"),
        ("taladros", "Taladros", "", "text"),
        ("observaciones", "Observaciones", "observations-cell", "text"),
    ]

    photo_count = _reference_photo_count(payload)
    photo_action_html = (
        _tracking_visual_action_html(
            "Fotos",
            photo_count,
            onclick="return window.__trackingLoadReferencePhotoModal();",
        )
        if photo_count > 0
        else ""
    )
    modal_class = "tracking-reference-modal open" if open_modal else "tracking-reference-modal"
    parts = [
        f"<div id='tracking-reference-modal' class='{modal_class}' "
        "onclick=\"if (event.target === this) { this.classList.remove('open'); }\">",
        "<div class='tracking-reference-modal-panel'>",
        "<div class='tracking-reference-modal-head'>",
        "<div>",
        "<strong>Desglose por referencia</strong>",
        f"<p>{html.escape(summary.get('subtitle') or 'Selecciona una etiqueta para lanzar la busqueda automatica.')}</p>",
        "</div>",
        "<div class='tracking-reference-modal-actions'>",
        photo_action_html,
        "<button type='button' class='tracking-reference-modal-close' "
        "onclick='return window.__trackingCloseReferenceModal();'>×</button>",
        "</div>",
        "</div>",
        "<div class='tracking-reference-modal-body'>",
        "<div class='tracking-reference-summary'>",
        "<div class='tracking-reference-summary-main'>",
        f"<div class='tracking-reference-title'>{html.escape(summary.get('ref_chip') or reference_text)}</div>",
    ]

    if _has_real_value(summary.get("suref")):
        parts.append(f"<div class='tracking-reference-name'>{html.escape(_display_value(summary.get('suref')))}</div>")
    parts.append("</div>")
    if visible_summary_items:
        parts.append("<div class='tracking-reference-summary-ribbon'>")
        for label, value in visible_summary_items:
            parts.append(
                "<span class='tracking-reference-meta'>"
                f"<strong>{html.escape(label)}</strong>"
                f"<span>{_summary_value_html(label, value)}</span>"
                "</span>"
            )
        parts.append("</div>")
    parts.append("</div>")

    parts.extend(
        [
            "<label class='tracking-reference-filter'>",
            "<span>Filtrar desglose</span>",
            "<input type='search' class='tracking-reference-filter-input' "
            "placeholder='Ej.: traseras 510' autocomplete='off' "
            "aria-label='Filtrar desglose por cualquier columna'>",
            "</label>",
        ]
    )

    doors = payload.get("doors") or []
    pieces = payload.get("pieces") or []
    doors_counter_text, doors_has_pending = _reference_section_counter(doors)
    pieces_counter_text, pieces_has_pending = _reference_section_counter(pieces)
    doors_counter_class = " has-warning" if doors_has_pending else ""
    pieces_counter_class = " has-warning" if pieces_has_pending else ""
    parts.extend(
        [
            "<div class='tracking-reference-sections'>",
            "<section class='tracking-reference-section doors'>",
            "<div class='tracking-reference-section-head'>",
            "<h4>Frentes / puertas</h4>",
            f"<span class='tracking-reference-section-counter{doors_counter_class}' "
            f"data-total-count='{len(doors)}'>{html.escape(doors_counter_text)}</span>",
            "</div>",
            _render_reference_table_html(
                doors,
                door_columns,
                "No encontre puertas asociadas a esta referencia.",
            ),
            "</section>",
            "<section class='tracking-reference-section pieces'>",
            "<div class='tracking-reference-section-head'>",
            "<h4>Piezas</h4>",
            f"<span class='tracking-reference-section-counter{pieces_counter_class}' "
            f"data-total-count='{len(pieces)}'>{html.escape(pieces_counter_text)}</span>",
            "</div>",
            _render_reference_table_html(
                pieces,
                piece_columns,
                "No encontre piezas asociadas a esta referencia.",
                blank_zero=True,
            ),
            "</section>",
            "</div>",
            "</div></div></div>",
        ]
    )
    return "".join(parts)


def _reopen_last_reference_modal(payload: Dict[str, Any]) -> str:
    if not payload:
        return _empty_reference_modal_html()
    return _render_reference_modal_html(payload, open_modal=True)


def _reference_reopen_button_update(payload: Dict[str, Any]) -> Dict[str, Any]:
    has_payload = bool(payload and (payload.get("pieces") or payload.get("doors")))
    return gr.update(visible=has_payload, interactive=has_payload)


def _reference_payload_from_decoded(decoded: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(decoded, dict) or not decoded:
        return {}

    ref = decoded.get("referencia") or {}
    try:
        year = int(ref.get("Año") or decoded.get("año") or 0)
        ref1 = int(ref.get("Ref1") or decoded.get("ref1") or 0)
        ref2 = int(ref.get("Ref2") or decoded.get("ref2") or 0)
        linea = int(ref.get("Linea") or decoded.get("linea") or 0)
    except Exception:
        return {}

    if not all([year, ref1, ref2, linea]):
        return {}

    try:
        payload = _query_reference_breakdown(year, ref1, ref2, linea)
    except Exception:
        return {}

    if not payload.get("pieces") and not payload.get("doors"):
        return {}
    return payload


def _tracking_visual_action_html(
    label: str,
    count: int,
    *,
    onclick: str = "return window.__trackingLoadPhotoModal();",
) -> str:
    if count <= 0:
        return ""
    return f"""
<button
  type="button"
  class="tracking-photo-trigger"
  onclick="{html.escape(onclick, quote=True)}"
>
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M8.5 5.5 10 4h4l1.5 1.5H19A2 2 0 0 1 21 7.5v9A2 2 0 0 1 19 18.5H5A2 2 0 0 1 3 16.5v-9A2 2 0 0 1 5 5.5h3.5Z" stroke="currentColor" stroke-width="1.6"/>
    <circle cx="12" cy="12" r="3.6" stroke="currentColor" stroke-width="1.6"/>
  </svg>
  <span>{html.escape(label)}</span>
  <em>{count}</em>
</button>
"""


def _tracking_action_bar_html(primary_action_html: str = "", extra_items: Optional[List[str]] = None) -> str:
    items = []
    if str(primary_action_html or "").strip():
        items.append(primary_action_html)
    items.extend(item for item in (extra_items or []) if str(item or "").strip())
    if not items:
        return ""
    return '<div class="tracking-action-bar">' + "".join(items) + "</div>"


def _tracking_action_pill_html(label: str, tooltip: str = "", pill_class: str = "") -> str:
    class_name = "tracking-action-pill"
    if pill_class:
        class_name += f" {pill_class}"
    title_attr = f" title='{html.escape(tooltip, quote=True)}'" if tooltip else ""
    return f"<span class='{class_name}'{title_attr}>{html.escape(label)}</span>"


def _build_tracking_visual_action_bar(decoded: Dict[str, Any]) -> str:
    if not isinstance(decoded, dict) or not decoded:
        return ""

    extra_action_items = _reference_breakdown_action_items(decoded.get("_reference_breakdown"))
    extra_action_items.extend(_palet_tracking_action_items(decoded.get("_palet_tracking")))

    etiquetas = decoded.get("_etiquetas") if isinstance(decoded, dict) else None
    foto_count_text = str((etiquetas or {}).get("foto") or "").strip() if isinstance(etiquetas, dict) else ""
    try:
        foto_count = int(foto_count_text) if foto_count_text else 0
    except Exception:
        foto_count = 0

    visual_label = "Fotos" if foto_count > 0 else "EPS"
    visual_count = foto_count if foto_count > 0 else 1
    return _tracking_action_bar_html(_tracking_visual_action_html(visual_label, visual_count), extra_action_items)


def _tracking_action_chip_button_html(
    label: str,
    *,
    count: Optional[int] = None,
    tooltip: str = "",
    chip_class: str = "",
    onclick: str = "return false;",
) -> str:
    class_name = "tracking-photo-trigger tracking-chip-trigger"
    if chip_class:
        class_name += f" {chip_class}"
    title_attr = f" title='{html.escape(tooltip, quote=True)}'" if tooltip else ""
    count_html = f"<em>{count}</em>" if count is not None else ""
    return (
        f"<button type='button' class='{class_name}' onclick=\"{onclick}\"{title_attr}>"
        f"<span>{html.escape(label)}</span>"
        f"{count_html}"
        "</button>"
    )


def _query_palet_tracking_status(etiquetas_row: Optional[Dict[str, str]]) -> Dict[str, str]:
    if not etiquetas_row:
        return {}

    paletref = str(etiquetas_row.get("paletref") or "").strip()
    paletnum = str(etiquetas_row.get("paletnum") or "").strip()
    foto = str(etiquetas_row.get("foto") or "").strip()
    status = {
        "paletref": paletref,
        "paletnum": paletnum,
        "foto": foto,
        "marcado_palet": "1" if paletref else "",
        "fecha_etiquetado": "",
        "fecha_cargado": "",
        "cerrado": "",
    }
    if not paletref or paletnum == "":
        return status

    try:
        paletnum_int = int(paletnum)
    except Exception:
        return status

    # Relacion operativa global:
    # etiquetas.PaletRef = año + ref1 + ref2, PaletNum = contador del palet.
    # etiquetas.foto != 0 indica que la linea tuvo foto al procesarse.
    # Cargas_Palets en mcp_sqlserver aporta el estado logístico real del palet.
    sql = f"""
SELECT TOP 1
    CASE WHEN ISNULL(Cerrado, 0) = 1 THEN '1' ELSE '0' END AS cerrado,
    ISNULL(CONVERT(varchar(16), FechaEtiquetado, 120), '') AS fecha_etiquetado,
    ISNULL(CONVERT(varchar(16), FechaCargado, 120), '') AS fecha_cargado
FROM dbo.Cargas_Palets
WHERE PaletRef = '{_sql_escape(paletref)}'
  AND PaletNum = {paletnum_int};
"""
    rows = _run_sql_query(
        "mcp_sqlserver",
        sql,
        ["cerrado", "fecha_etiquetado", "fecha_cargado"],
    )
    if rows:
        status.update(rows[0])
    return status


def _palet_tracking_action_items(status: Optional[Dict[str, str]]) -> List[str]:
    if not isinstance(status, dict) or not status:
        return []

    items: List[str] = []
    paletref = str(status.get("paletref") or "").strip()
    paletnum = str(status.get("paletnum") or "").strip()
    foto = str(status.get("foto") or "").strip()
    fecha_etiquetado = str(status.get("fecha_etiquetado") or "").strip()
    fecha_cargado = str(status.get("fecha_cargado") or "").strip()

    if paletref:
        tooltip_parts = [f"PaletRef: {paletref}"]
        if paletnum != "":
            tooltip_parts.append(f"PaletNum: {paletnum}")
        if foto not in {"", "0"}:
            tooltip_parts.append(f"Foto línea: {foto}")
        items.append(_tracking_action_pill_html("Marcado palet", " · ".join(tooltip_parts), "is-palet"))

    if fecha_etiquetado:
        items.append(
            _tracking_action_pill_html(
                "Etiquetado",
                f"FechaEtiquetado: {_fmt_date_human(fecha_etiquetado)}",
                "is-etiquetado",
            )
        )

    if fecha_cargado:
        items.append(
            _tracking_action_pill_html(
                "Cargado",
                f"FechaCargado: {_fmt_date_human(fecha_cargado)}",
                "is-cargado",
            )
        )

    return items


def _reference_breakdown_totals(payload: Optional[Dict[str, Any]]) -> Tuple[int, int]:
    if not isinstance(payload, dict) or not payload:
        return 0, 0

    doors = payload.get("doors") or []
    pieces = payload.get("pieces") or []
    total_labels = len(doors) + len(pieces)
    pending_count = sum(1 for row in doors if _row_has_pending_internal_order(row))
    pending_count += sum(1 for row in pieces if _row_has_pending_internal_order(row))
    return total_labels, pending_count


def _reference_breakdown_action_items(payload: Optional[Dict[str, Any]]) -> List[str]:
    total_labels, pending_count = _reference_breakdown_totals(payload)
    if total_labels <= 0 or pending_count <= 0:
        return []

    onclick = "window.__trackingOpenReferenceModal(); return false;"
    items = [
        _tracking_action_chip_button_html(
            "P.Interno",
            count=pending_count,
            tooltip="Pedidos internos pendientes dentro del despiece",
            chip_class="is-pending-internal",
            onclick=onclick,
        )
    ]
    return items


def _prepare_piece_photo_ui(decoded: Dict[str, Any]) -> Tuple[str, str]:
    return _build_tracking_visual_action_bar(decoded), _empty_photo_modal_html()


def _tracking_photo_modal_html(title: str, subtitle: str, items: List[Tuple[str, str]], *, open_modal: bool = False) -> str:
    if not items:
        return _empty_photo_modal_html()

    first_label, first_url = items[0]
    modal_class = "tracking-photo-modal open" if open_modal else "tracking-photo-modal"
    parts = [
        f"<div id='tracking-photo-modal' class='{modal_class}' data-loaded='true' "
        "onclick=\"if (event.target === this) { return window.__trackingClosePhotoModal(); }\">",
        "<div class='tracking-photo-modal-panel'>",
        "<div class='tracking-photo-modal-head'>",
        "<div>",
        f"<strong id='tracking-photo-modal-title'>{html.escape(title)}</strong>",
        f"<p id='tracking-photo-modal-subtitle'>{html.escape(subtitle)}</p>",
        "</div>",
        "<button type='button' class='tracking-photo-modal-close' "
        "onclick=\"return window.__trackingClosePhotoModal();\">×</button>",
        "</div>",
        "<div class='tracking-photo-modal-body'>",
        f"<img id='tracking-photo-modal-image' src='{html.escape(first_url, quote=True)}' "
        f"alt='{html.escape(first_label, quote=True)}' draggable='false' />",
        "<div class='tracking-photo-zoom-controls' aria-label='Controles de zoom' "
        "onclick='event.stopPropagation();'>",
        "<button type='button' data-zoom-action='out' aria-label='Alejar' disabled "
        "onclick='return window.__trackingAdjustPhotoZoom(-0.25);'>−</button>",
        "<output class='tracking-photo-zoom-value' aria-live='polite'>100%</output>",
        "<button type='button' data-zoom-action='in' aria-label='Acercar' "
        "onclick='return window.__trackingAdjustPhotoZoom(0.25);'>+</button>",
        "<button type='button' class='tracking-photo-zoom-reset' "
        "onclick='return window.__trackingResetPhotoZoom();'>Ajustar</button>",
        "</div>",
        "</div>",
        "<div class='tracking-photo-modal-thumbs'>",
    ]
    for idx, (label, url) in enumerate(items):
        active_class = " active" if idx == 0 else ""
        onclick = f"return window.__trackingSelectPhoto(this, {_js_string_literal(url)}, {_js_string_literal(label)});"
        parts.append(
            f"<button type='button' class='tracking-photo-thumb{active_class}' onclick=\"{onclick}\">"
            f"<img src='{html.escape(url, quote=True)}' alt='{html.escape(label, quote=True)}' />"
            "</button>"
        )
    parts.append("</div></div></div>")
    return "".join(parts)


def _pedido_head_html(
    title: str,
    ref_text: str = "",
    subtitle: str = "",
    desc_text: str = "",
    extra_fields: Optional[List[Tuple[str, str]]] = None,
) -> str:
    parts = [
        "<div class='section-head'>",
        f"<h3>{html.escape(title)}</h3>",
    ]
    if subtitle:
        parts.append(f"<p>{html.escape(subtitle)}</p>")
    parts.append("</div>")
    summary_items: List[Tuple[str, str]] = []
    if _has_real_value(ref_text):
        summary_items.append(("Referencia", ref_text))
    if _has_real_value(desc_text):
        summary_items.append(("Descripcion", desc_text))
    summary_items.extend(extra_fields or [])
    parts.append(_summary_cards_html(summary_items, compact=True))
    return "".join(parts)


def _tipo_pieza_topbar_info(tipo_pieza: str, detalle: Optional[Dict[str, str]]) -> Tuple[str, List[Tuple[str, str]]]:
    if not detalle or "error" in detalle:
        return "", []

    tipo_key = _piece_type_key(tipo_pieza)
    medidas = _join_tracking_values(detalle.get("al"), detalle.get("pro"), separator=" x ")
    color = _join_tracking_values(detalle.get("colorp"), detalle.get("colora"), separator=" / ")
    if tipo_key in {"pieza", "pieza urgente"}:
        description = _display_value(detalle.get("descripcion"))
        fields = [
            ("CodPie", _display_value(detalle.get("codpie"))),
            ("Bisagra", _display_value(detalle.get("bisagra"))),
            ("Variantes", _display_value(detalle.get("variantes"))),
            ("Medidas", medidas),
            ("Serie", _display_value(detalle.get("serie"))),
            ("Color", color),
            ("Palet", _display_value(detalle.get("palet"))),
            ("CIC", _display_value(detalle.get("cic"))),
            ("CIB", _display_value(detalle.get("cib"))),
            ("CIT", _display_value(detalle.get("cit"))),
            ("Taladros", _display_value(detalle.get("taladros"))),
            ("Obs.", _display_value(detalle.get("observaciones"))),
        ]
        return description, [(label, value) for label, value in fields if _has_real_value(value)]

    if tipo_key in {"puerta", "puerta urgente"}:
        description = _display_value(detalle.get("descripcion"))
        fields = [
            ("Medidas", medidas),
            ("Codal", _display_value(detalle.get("codal"))),
            ("Codal3", _display_value(detalle.get("codal3"))),
            ("Color", color),
            ("Serie", _display_value(detalle.get("serie"))),
            ("Palet", _display_value(detalle.get("palet"))),
        ]
        return description, [(label, value) for label, value in fields if _has_real_value(value)]

    if tipo_key == "encimera":
        description = _display_value(detalle.get("especial"))
        fields = [
            ("Serie", _display_value(detalle.get("serie"))),
            ("Color", color),
            ("Ancho", _display_value(detalle.get("ancho"))),
            ("PRO", _display_value(detalle.get("pro"))),
            ("Palet", _display_value(detalle.get("palet"))),
            ("Obs.", _display_value(detalle.get("observaciones"))),
        ]
        return description, [(label, value) for label, value in fields if _has_real_value(value)]

    if tipo_key == "mueble":
        description = _display_value(detalle.get("descripcion"))
        fields = [
            ("Modulo", _display_value(detalle.get("modulo"))),
            ("Serie", _display_value(detalle.get("serie"))),
            ("Ancho", _display_value(detalle.get("ancho"))),
            ("Variantes", _display_value(detalle.get("variantes"))),
            ("Color", color),
            ("Orden", _display_value(detalle.get("orden"))),
        ]
        return description, [(label, value) for label, value in fields if _has_real_value(value)]

    return "", []


def _tracking_topbar_html(tipo_pieza: str = "", detalle: Optional[Dict[str, str]] = None) -> str:
    if not tipo_pieza:
        return ""
    tipo_text = re.sub(r"(?<!^)([A-Z])", r" \1", str(tipo_pieza).strip()).replace("_", " ").strip().upper()
    parts = [
        "<div class='tracking-topbar'>"
        f"<div class='{' '.join(_tracking_card_classes(tipo_text, label='Tipo pieza', card_type='tracking-type-card'))}'>"
        "<strong>Tipo pieza</strong>"
        f"<span>{html.escape(tipo_text)}</span>"
        "</div>"
    ]

    description, fields = _tipo_pieza_topbar_info(tipo_pieza, detalle)
    if description or fields:
        if description:
            parts.append(
                f"<div class='{' '.join(_tracking_card_classes(description, label='Descripcion'))}'>"
                "<strong>Descripcion</strong>"
                f"<span>{html.escape(description)}</span>"
                "</div>"
            )
        for label, value in fields:
            parts.append(
                f"<div class='{' '.join(_tracking_card_classes(value, label=label))}'>"
                f"<strong>{html.escape(label)}</strong>"
                f"<span>{_summary_value_html(label, value)}</span>"
                "</div>"
            )

    if detalle and "error" in detalle:
        parts.append(
            f"<div class='{' '.join(_tracking_card_classes(_display_value(detalle.get('error')), label='Detalle pieza'))}'>"
            "<strong>Detalle pieza</strong>"
            f"<span>{html.escape(_display_value(detalle.get('error')))}</span>"
            "</div>"
        )

    parts.append("</div>")
    return "".join(parts)


def _piece_type_key(tipo_pieza: Any) -> str:
    text = re.sub(r"(?<!^)([A-Z])", r" \1", str(tipo_pieza or "").strip()).replace("_", " ")
    return " ".join(text.lower().split())


def _display_value(value: Any) -> str:
    text = str(value or "").strip()
    return text or "-"


def _file_uri_from_windows_path(path_text: str) -> str:
    raw = str(path_text or "").strip()
    if not raw:
        return ""
    if raw.startswith("\\\\"):
        normalized = raw.lstrip("\\").replace("\\", "/")
        return f"file://{quote(normalized, safe='/')}"
    normalized = raw.replace("\\", "/")
    return f"file:///{quote(normalized, safe='/:')}"


def _gradio_file_url(path_text: str) -> str:
    raw = str(path_text or "").strip()
    if not raw:
        return ""
    normalized = Path(raw).resolve().as_posix()
    return "/gradio_api/file=" + quote(normalized, safe="/:")


def _pil_image_data_uri(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    payload = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{payload}"


def _png_file_data_uri(path: Path) -> str:
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{payload}"


def _croquis_module(decoded: Dict[str, Any]) -> str:
    pedido = decoded.get("_pedido") if isinstance(decoded, dict) else None
    module = str((pedido or {}).get("modulo") or "").strip() if isinstance(pedido, dict) else ""
    return module if re.fullmatch(r"\d+", module) else ""


def _croquis_result_note(module: str, messages: List[str]) -> str:
    clean_messages = [str(message or "").strip() for message in messages if str(message or "").strip()]
    if not clean_messages:
        return ""
    return f"Croquis modulo {module}: " + " ".join(clean_messages)


def _resolve_croquis_paths(module: str) -> Tuple[List[Path], str]:
    if not module:
        return [], ""
    if not CROQUIS_RESOLVER.is_file():
        return [], _croquis_result_note(module, ["resolver no disponible."])

    cmd = [
        "pwsh.exe",
        "-NoProfile",
        "-File",
        str(CROQUIS_RESOLVER),
        "-Source",
        "croquis",
        "-Module",
        module,
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CROQUIS_RESOLVER_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return [], _croquis_result_note(module, ["el resolver supero el tiempo de espera."])
    except OSError as exc:
        return [], _croquis_result_note(module, [f"no se pudo ejecutar el resolver ({exc})."])

    raw_output = str(result.stdout or "").strip()
    if result.returncode != 0:
        detail = str(result.stderr or raw_output or f"salida {result.returncode}").strip()
        return [], _croquis_result_note(module, [f"fallo el resolver ({detail})."])

    try:
        payload = json.loads(raw_output)
    except (TypeError, json.JSONDecodeError):
        return [], _croquis_result_note(module, ["el resolver no devolvio JSON valido."])

    required_fields = {"ok", "source", "query", "searched_directories", "count", "paths", "warnings", "error"}
    if not isinstance(payload, dict) or not required_fields.issubset(payload):
        return [], _croquis_result_note(module, ["respuesta JSON incompleta."])

    query = payload.get("query") if isinstance(payload.get("query"), dict) else {}
    searched_directories = payload.get("searched_directories")
    raw_warnings = payload.get("warnings")
    if not isinstance(searched_directories, list) or not isinstance(raw_warnings, list):
        return [], _croquis_result_note(module, ["respuesta JSON con trazabilidad no valida."])
    warnings = [str(item).strip() for item in raw_warnings if str(item).strip()]
    if payload.get("source") != "croquis" or str(query.get("module") or "").strip() != module:
        return [], _croquis_result_note(module, warnings + ["la respuesta no corresponde a la consulta solicitada."])
    if payload.get("ok") is not True:
        error = str(payload.get("error") or "consulta no disponible").strip()
        return [], _croquis_result_note(module, warnings + [error])

    try:
        count = int(payload.get("count"))
    except (TypeError, ValueError):
        return [], _croquis_result_note(module, warnings + ["recuento no valido."])

    raw_paths = payload.get("paths")
    if not isinstance(raw_paths, list) or count != len(raw_paths):
        return [], _croquis_result_note(module, warnings + ["el recuento no coincide con las rutas devueltas."])
    if count == 0:
        return [], _croquis_result_note(module, warnings + ["sin coincidencias."])
    if count > 10:
        return [], _croquis_result_note(module, warnings + ["se supero el limite de 10 imagenes."])

    paths: List[Path] = []
    for raw_path in raw_paths:
        path = Path(str(raw_path or "").strip())
        try:
            if path.suffix.lower() != ".png" or not path.is_file():
                return [], _croquis_result_note(module, warnings + ["alguna ruta PNG no es accesible."])
        except OSError:
            return [], _croquis_result_note(module, warnings + ["alguna ruta PNG no es accesible."])
        paths.append(path)

    return paths, _croquis_result_note(module, warnings)


def _croquis_gallery_items(decoded: Dict[str, Any]) -> Tuple[List[Tuple[str, str]], str]:
    module = _croquis_module(decoded)
    paths, note = _resolve_croquis_paths(module)
    items: List[Tuple[str, str]] = []
    for idx, path in enumerate(paths, start=1):
        try:
            items.append((f"Croquis {idx}", _png_file_data_uri(path)))
        except OSError as exc:
            return [], _croquis_result_note(module, [f"no se pudo leer el PNG ({exc})."])
    return items, note


def _expected_montaje_photo_lookup(decoded: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], int]:
    ref = decoded.get("referencia") or {}
    año = str(ref.get("Año") or decoded.get("año") or "").strip()
    ref1 = str(ref.get("Ref1") or decoded.get("ref1") or "").strip()
    ref2 = str(ref.get("Ref2") or decoded.get("ref2") or "").strip()
    linea = str(ref.get("Linea") or decoded.get("linea") or "").strip()
    etiquetas = decoded.get("_etiquetas") if isinstance(decoded, dict) else None
    foto_count_text = str((etiquetas or {}).get("foto") or "").strip() if isinstance(etiquetas, dict) else ""

    try:
        foto_count = int(foto_count_text) if foto_count_text else 0
    except Exception:
        foto_count = 0

    if not all([año, ref1, ref2, linea]) or foto_count <= 0:
        return None, None, 0

    return año, ref1, foto_count


def _resolve_expected_montaje_photo_paths(
    base_dir: Path,
    prefix: str,
    photo_count: int,
    extensions: Tuple[str, ...],
) -> List[Path]:
    matches: List[Path] = []
    for idx in range(1, photo_count + 1):
        for extension in extensions:
            candidate = base_dir / f"{prefix}{idx}{extension}"
            try:
                if candidate.exists() and candidate.is_file():
                    matches.append(candidate)
                    break
            except Exception:
                return []
    return matches


def _find_montaje_photo_paths(decoded: Dict[str, Any]) -> List[Path]:
    año, ref1, photo_count = _expected_montaje_photo_lookup(decoded)
    if photo_count <= 0 or not año or not ref1:
        return []

    photo_dir = FOTOS_MONTAJE_ROOT / año / ref1
    ref = decoded.get("referencia") or {}
    ref2 = str(ref.get("Ref2") or decoded.get("ref2") or "").strip()
    linea = str(ref.get("Linea") or decoded.get("linea") or "").strip()
    prefix = f"{año}_{ref1}_{ref2}_{linea}_"
    return _resolve_expected_montaje_photo_paths(photo_dir, prefix, photo_count, (".jpg", ".jpeg", ".JPG", ".JPEG"))


def _cached_montaje_photo_paths(decoded: Dict[str, Any]) -> List[Path]:
    ref = decoded.get("referencia") or {}
    año = str(ref.get("Año") or decoded.get("año") or "na").strip()
    ref1 = str(ref.get("Ref1") or decoded.get("ref1") or "na").strip()
    ref2 = str(ref.get("Ref2") or decoded.get("ref2") or "na").strip()
    linea = str(ref.get("Linea") or decoded.get("linea") or "na").strip()
    _, _, photo_count = _expected_montaje_photo_lookup(decoded)
    cache_dir = MONTAJE_PHOTO_CACHE_DIR / f"{año}_{ref1}_{ref2}_{linea}"
    if not cache_dir.exists() or photo_count <= 0:
        return []

    prefix = f"{año}_{ref1}_{ref2}_{linea}_"
    return _resolve_expected_montaje_photo_paths(cache_dir, prefix, photo_count, (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG"))


def _cache_montaje_photo_paths(decoded: Dict[str, Any], photo_paths: List[Path]) -> List[Path]:
    if not photo_paths:
        return []

    ref = decoded.get("referencia") or {}
    año = str(ref.get("Año") or decoded.get("año") or "na").strip()
    ref1 = str(ref.get("Ref1") or decoded.get("ref1") or "na").strip()
    ref2 = str(ref.get("Ref2") or decoded.get("ref2") or "na").strip()
    linea = str(ref.get("Linea") or decoded.get("linea") or "na").strip()
    cache_dir = MONTAJE_PHOTO_CACHE_DIR / f"{año}_{ref1}_{ref2}_{linea}"
    cache_dir.mkdir(parents=True, exist_ok=True)

    cached_paths: List[Path] = []
    for source_path in photo_paths:
        target_path = cache_dir / source_path.name
        try:
            if (
                not target_path.exists()
                or target_path.stat().st_size != source_path.stat().st_size
                or int(target_path.stat().st_mtime) != int(source_path.stat().st_mtime)
            ):
                shutil.copy2(source_path, target_path)
            cached_paths.append(target_path)
        except Exception:
            continue
    return cached_paths


def _piece_reference_text(decoded: Dict[str, Any]) -> str:
    ref = decoded.get("referencia") or {}
    año = decoded.get("año") or ref.get("Año") or "-"
    ref1 = decoded.get("ref1") or ref.get("Ref1") or "-"
    ref2 = decoded.get("ref2") or ref.get("Ref2") or "-"
    linea = decoded.get("linea") or ref.get("Linea") or "-"
    return f"{año}-{ref1}-{ref2} L-{linea}"


def load_piece_photo_ui(data_state: Dict[str, Any], decoded: Dict[str, Any]) -> Tuple[str, str]:
    if not decoded:
        return "", _empty_photo_modal_html()

    action_bar_html = _build_tracking_visual_action_bar(decoded)
    etiquetas = decoded.get("_etiquetas") if isinstance(decoded, dict) else None
    foto_count = str((etiquetas or {}).get("foto") or "").strip() if isinstance(etiquetas, dict) else ""

    photos: List[Path] = []
    if foto_count not in {"0"}:
        source_photos = _find_montaje_photo_paths(decoded)
        photos = _cache_montaje_photo_paths(decoded, source_photos) if source_photos else _cached_montaje_photo_paths(decoded)
    croquis_items, croquis_note = _croquis_gallery_items(decoded)

    if photos:
        photo_items = [(f"Foto {idx}", _gradio_file_url(str(path))) for idx, path in enumerate(photos, start=1)]
        gallery_items = photo_items + croquis_items
        title = "Fotos montaje y croquis" if croquis_items else "Fotos montaje"
        subtitle = f"{len(photo_items)} foto(s) · {_piece_reference_text(decoded)}"
        if croquis_items:
            subtitle += f" · {len(croquis_items)} croquis"
        if croquis_note:
            subtitle += f" · {croquis_note}"
        return (
            action_bar_html,
            _tracking_photo_modal_html(title, subtitle, gallery_items, open_modal=True),
        )

    pedido = decoded.get("_pedido") if isinstance(decoded, dict) else None
    eps_status_html, eps_image = _build_piece_eps_preview(data_state, pedido) if isinstance(pedido, dict) else (
        "<div class='viewer-status'><p>Sin visual disponible.</p></div>",
        None,
    )
    eps_items = [("EPS", _pil_image_data_uri(eps_image))] if eps_image else []
    gallery_items = eps_items + croquis_items
    if not gallery_items:
        return action_bar_html, _empty_photo_modal_html()

    if eps_items and croquis_items:
        title = "Dibujo EPS y croquis"
    elif croquis_items:
        title = "Croquis del mueble"
    else:
        title = "Dibujo EPS"

    if eps_items:
        subtitle = re.sub(r"<[^>]+>", "", eps_status_html).strip() or "Sin foto real. Mostrando EPS del catalogo."
        if foto_count not in {"", "0"}:
            subtitle += f" SQL indica {foto_count} foto(s), pero no estan accesibles desde el dashboard."
    else:
        subtitle = f"{len(croquis_items)} croquis · {_piece_reference_text(decoded)}"
    if croquis_items and eps_items:
        subtitle += f" · {len(croquis_items)} croquis"
    if croquis_note:
        subtitle += f" · {croquis_note}"
    return (
        action_bar_html,
        _tracking_photo_modal_html(title, subtitle, gallery_items, open_modal=True),
    )


def load_reference_photo_ui(data_state: Dict[str, Any], payload: Dict[str, Any]) -> str:
    photo_context = payload.get("photo_context") if isinstance(payload, dict) else None
    if not isinstance(photo_context, dict) or not photo_context:
        return _empty_photo_modal_html()
    _, modal_html = load_piece_photo_ui(data_state, photo_context)
    return modal_html


def _tracking_card_classes(
    value: Any,
    label: str = "",
    compact: bool = False,
    card_type: str = "tracking-info-card",
) -> List[str]:
    text = str(value or "").strip()
    text_len = len(text)
    label_key = str(label or "").strip().lower()
    classes = [card_type]
    if compact:
        classes.append("compact")
    if card_type == "tracking-info-card":
        is_textual = label_key in {"descripcion", "detalle pieza", "obs.", "obs", "observaciones"}
        if not is_textual and text_len > 24 and any(token in text for token in (" ", "/", "\\")):
            is_textual = True
        if is_textual:
            classes.append("textual")
        if label_key in {"descripcion", "detalle pieza"}:
            classes.append("description-card")
        if label_key in {"obs.", "obs", "observaciones"}:
            classes.append("notes-card")
            classes.append("full-row")
        if text_len > 28 or "description-card" in classes or "notes-card" in classes:
            classes.append("wide")
    if text_len > 52:
        classes.append("dense")
    if text_len > 92:
        classes.append("ultra-dense")
    return classes


def _join_tracking_values(*values: Any, separator: str = " / ") -> str:
    visible_values = [str(value).strip() for value in values if _has_real_value(value)]
    return separator.join(visible_values)


def _has_real_value(value: Any) -> bool:
    return str(value or "").strip() not in {"", "-"}


def _query_tipo_pieza_row(cbarras: str, decoded: Dict[str, Any]) -> Tuple[str, Optional[Dict[str, str]]]:
    tipo_key = _piece_type_key(decoded.get("tipoPieza"))
    cbarras_sql = _sql_escape(cbarras)

    if tipo_key == "pieza":
        sql = f"""
SELECT TOP 1
    ISNULL(descripcion, '') AS descripcion,
    ISNULL(codpie, '') AS codpie,
    ISNULL(bisagra, '') AS bisagra,
    ISNULL(variante, '') AS variantes,
    ISNULL(CAST(al AS varchar(20)), '') AS al,
    ISNULL(CAST(pro AS varchar(20)), '') AS pro,
    ISNULL(serie, '') AS serie,
    ISNULL(CAST(colorp AS varchar(20)), '') AS colorp,
    ISNULL(CAST(colora AS varchar(20)), '') AS colora,
    ISNULL(CAST(cic AS varchar(20)), '') AS cic,
    ISNULL(CAST(cib AS varchar(20)), '') AS cib,
    ISNULL(CAST(cict AS varchar(20)), '') AS cit,
    ISNULL(Taladros, '') AS taladros,
    ISNULL(Observaciones, '') AS observaciones
FROM dbo.despiece
WHERE etiqueta = '{cbarras_sql}'
  AND ISNULL(ANULADO, 0) = 0;
"""
        columns = ["descripcion", "codpie", "bisagra", "variantes", "al", "pro", "serie", "colorp", "colora", "cic", "cib", "cit", "taladros", "observaciones"]
        rows = _run_sql_query("mcp_sqlserverPruebas", sql, columns)
        return "despiece", rows[0] if rows else None

    if tipo_key == "pieza urgente":
        sql = f"""
SELECT TOP 1
    ISNULL(descripcion, '') AS descripcion,
    ISNULL(codpie, '') AS codpie,
    ISNULL(bisagra, '') AS bisagra,
    ISNULL(variante, '') AS variantes,
    ISNULL(CAST(al AS varchar(20)), '') AS al,
    ISNULL(CAST(pro AS varchar(20)), '') AS pro,
    ISNULL(serie, '') AS serie,
    ISNULL(CAST(colorp AS varchar(20)), '') AS colorp,
    ISNULL(CAST(colora AS varchar(20)), '') AS colora,
    ISNULL(CAST(cic AS varchar(20)), '') AS cic,
    ISNULL(CAST(cib AS varchar(20)), '') AS cib,
    ISNULL(CAST(cict AS varchar(20)), '') AS cit,
    ISNULL(Taladros, '') AS taladros,
    ISNULL(Observaciones, '') AS observaciones
FROM dbo.despiece_ACUMULADO
WHERE etiqueta = '{cbarras_sql}'
  AND ISNULL(ANULADO, 0) = 0;
"""
        columns = ["descripcion", "codpie", "bisagra", "variantes", "al", "pro", "serie", "colorp", "colora", "cic", "cib", "cit", "taladros", "observaciones"]
        rows = _run_sql_query("mcp_sqlserverPruebas", sql, columns)
        return "despiece_ACUMULADO", rows[0] if rows else None

    if tipo_key == "puerta":
        sql = f"""
SELECT TOP 1
    ISNULL(descripcion, '') AS descripcion,
    ISNULL(CAST(al AS varchar(20)), '') AS al,
    ISNULL(CAST(pro AS varchar(20)), '') AS pro,
    ISNULL(codal, '') AS codal,
    ISNULL(codal3, '') AS codal3,
    ISNULL(CAST(colorp AS varchar(20)), '') AS colorp,
    ISNULL(CAST(colora AS varchar(20)), '') AS colora,
    ISNULL(serie, '') AS serie
FROM dbo.puertas
WHERE etiqueta = '{cbarras_sql}'
  AND ISNULL(ANULADO, 0) = 0;
"""
        columns = ["descripcion", "al", "pro", "codal", "codal3", "colorp", "colora", "serie"]
        rows = _run_sql_query("mcp_sqlserverPruebas", sql, columns)
        return "puertas", rows[0] if rows else None

    if tipo_key == "puerta urgente":
        sql = f"""
SELECT TOP 1
    ISNULL(descripcion, '') AS descripcion,
    ISNULL(CAST(al AS varchar(20)), '') AS al,
    ISNULL(CAST(pro AS varchar(20)), '') AS pro,
    ISNULL(codal, '') AS codal,
    ISNULL(codal3, '') AS codal3,
    ISNULL(CAST(colorp AS varchar(20)), '') AS colorp,
    ISNULL(CAST(colora AS varchar(20)), '') AS colora,
    ISNULL(serie, '') AS serie
FROM dbo.puertas_acumulado
WHERE etiqueta = '{cbarras_sql}'
  AND ISNULL(ANULADO, 0) = 0;
"""
        columns = ["descripcion", "al", "pro", "codal", "codal3", "colorp", "colora", "serie"]
        rows = _run_sql_query("mcp_sqlserverPruebas", sql, columns)
        return "puertas_acumulado", rows[0] if rows else None

    if tipo_key == "encimera":
        sql = f"""
SELECT TOP 1
    ISNULL(CAST(serie AS varchar(20)), '') AS serie,
    ISNULL(CAST(colorp AS varchar(20)), '') AS colorp,
    ISNULL(CAST(colora AS varchar(20)), '') AS colora,
    ISNULL(CAST(anchop AS varchar(20)), '') AS ancho,
    ISNULL(CAST(prof AS varchar(20)), '') AS pro,
    ISNULL(EspecialEnc, '') AS especial,
    ISNULL(ObservEnc, '') AS observaciones
FROM dbo.Lineas_encimera
WHERE Etiqueta = '{cbarras_sql}'
  AND ISNULL(anulado, 0) = 0;
"""
        columns = ["serie", "colorp", "colora", "ancho", "pro", "especial", "observaciones"]
        rows = _run_sql_query("mcp_sqlserverPruebas", sql, columns)
        return "Lineas_encimera", rows[0] if rows else None

    return "", None


def _query_piece_tracking(cbarras: str) -> List[Dict[str, str]]:
    cbarras_sql = _sql_escape(cbarras)
    sql = f"""
SELECT
    CONVERT(varchar(16), fechaleido, 120) AS fecha,
    ISNULL(maquina, '') AS maquina,
    ISNULL(usuario, '') AS usuario,
    ISNULL(Optimizacion, '') AS optimizacion,
    ISNULL(SubMaquina, '') AS submaquina,
    ISNULL(Seccion, '') AS seccion,
    ISNULL(CAST(Espesor AS varchar(20)), '') AS espesor
FROM dbo.vista_RegistroPiezasBremas
WHERE etiqueta = '{cbarras_sql}'
ORDER BY fechaleido;
"""
    return _run_sql_query(
        "mcp_sqlserver",
        sql,
        ["fecha", "maquina", "usuario", "optimizacion", "submaquina", "seccion", "espesor"],
    )


def _query_piece_order(decoded: Dict[str, Any]) -> Optional[Dict[str, str]]:
    ref = decoded.get("referencia") or {}
    año = int(ref.get("Año") or decoded.get("año") or 0)
    ref1 = int(ref.get("Ref1") or decoded.get("ref1") or 0)
    ref2 = int(ref.get("Ref2") or decoded.get("ref2") or 0)
    linea = int(ref.get("Linea") or decoded.get("linea") or 0)

    sql = f"""
SELECT TOP 1
    CAST(lp.año AS varchar(10)) AS año,
    CAST(lp.ref1 AS varchar(10)) AS ref1,
    CAST(lp.ref2 AS varchar(10)) AS ref2,
    CAST(lp.linea AS varchar(10)) AS linea,
    CAST(lp.modulo AS varchar(20)) AS modulo,
    ISNULL(lp.serie, '') AS serie,
    CAST(CAST(lp.ancho AS int) AS varchar(20)) AS ancho,
    ISNULL(lp.variante, '') AS variante,
    ISNULL(cp.suref, '') AS suref,
    ISNULL(CONVERT(varchar(16), cp.fp, 120), '') AS fecha_pedido,
    ISNULL(cp.Coleccion, '') AS coleccion,
    ISNULL(cp.Tipologia, '') AS tipologia
FROM dbo.Lineas_pedido lp
INNER JOIN dbo.Cabecera_pedidos cp
    ON cp.año = lp.año
   AND cp.ref1 = lp.ref1
   AND cp.ref2 = lp.ref2
WHERE lp.año = {año}
  AND lp.ref1 = {ref1}
  AND lp.ref2 = {ref2}
  AND lp.linea = {linea}
  AND ISNULL(lp.anulado, 0) = 0;
"""
    rows = _run_sql_query(
        "mcp_sqlserverPruebas",
        sql,
        [
            "año",
            "ref1",
            "ref2",
            "linea",
            "modulo",
            "serie",
            "ancho",
            "variante",
            "suref",
            "fecha_pedido",
            "coleccion",
            "tipologia",
        ],
    )
    return rows[0] if rows else None


def _query_mueble_label_row(cbarras: str) -> Optional[Dict[str, str]]:
    cbarras_sql = _sql_escape(cbarras)
    sql = f"""
SELECT TOP 1
    CAST(año AS varchar(10)) AS año,
    CAST(ref1 AS varchar(10)) AS ref1,
    CAST(ref2 AS varchar(10)) AS ref2,
    CAST(linea AS varchar(10)) AS linea,
    CAST(modulo AS varchar(20)) AS modulo,
    ISNULL(serie, '') AS serie,
    ISNULL(CAST(colorp AS varchar(20)), '') AS colorp,
    ISNULL(CAST(colora AS varchar(20)), '') AS colora,
    ISNULL(variante, '') AS variante,
    ISNULL(descripcion, '') AS descripcion,
    ISNULL(CAST(ancho AS varchar(20)), '') AS ancho,
    ISNULL(CAST(orden AS varchar(20)), '') AS orden,
    ISNULL(CAST(ci AS varchar(20)), '') AS ci,
    ISNULL(CAST(etiqueta AS varchar(50)), '') AS etiqueta
FROM dbo.vEtiquetasMin
WHERE CAST(etiqueta AS varchar(50)) = '{cbarras_sql}';
"""
    rows = _run_sql_query(
        "mcp_sqlserverPruebas",
        sql,
        [
            "año",
            "ref1",
            "ref2",
            "linea",
            "modulo",
            "serie",
            "colorp",
            "colora",
            "variante",
            "descripcion",
            "ancho",
            "orden",
            "ci",
            "etiqueta",
        ],
    )
    return rows[0] if rows else None


def _build_mueble_label_context(cbarras: str, row: Dict[str, str]) -> Dict[str, Any]:
    año = str(row.get("año", "") or "").strip()
    ref1 = str(row.get("ref1", "") or "").strip()
    ref2 = str(row.get("ref2", "") or "").strip()
    linea = str(row.get("linea", "") or "").strip()
    return {
        "cbarras": cbarras,
        "tipoPieza": "mueble",
        "esEtiquetaMueble": True,
        "año": año,
        "ref1": ref1,
        "ref2": ref2,
        "linea": linea,
        "referencia": {
            "Año": año,
            "Ref1": ref1,
            "Ref2": ref2,
            "Linea": linea,
        },
    }


def _query_registro_muebles_prensas(decoded: Dict[str, Any]) -> List[Dict[str, str]]:
    ref = decoded.get("referencia") or {}
    año = int(ref.get("Año") or decoded.get("año") or 0)
    ref1 = int(ref.get("Ref1") or decoded.get("ref1") or 0)
    ref2 = int(ref.get("Ref2") or decoded.get("ref2") or 0)
    linea = int(ref.get("Linea") or decoded.get("linea") or 0)

    sql = f"""
SELECT
    ISNULL(puesto, '') AS puesto,
    ISNULL(CONVERT(varchar(16), fecha, 120), '') AS fecha,
    ISNULL(CAST(prensa AS varchar(20)), '') AS prensa,
    ISNULL(CAST(orden AS varchar(20)), '') AS orden
FROM dbo.RegistroMueblesPrensas
WHERE año = {año}
  AND ref1 = {ref1}
  AND ref2 = {ref2}
  AND linea = {linea}
ORDER BY fecha DESC;
"""
    return _run_sql_query(
        "mcp_sqlserver",
        sql,
        ["puesto", "fecha", "prensa", "orden"],
    )


def _query_etiquetas_row(decoded: Dict[str, Any]) -> Optional[Dict[str, str]]:
    ref = decoded.get("referencia") or {}
    año = int(ref.get("Año") or decoded.get("año") or 0)
    ref1 = int(ref.get("Ref1") or decoded.get("ref1") or 0)
    ref2 = int(ref.get("Ref2") or decoded.get("ref2") or 0)
    linea = int(ref.get("Linea") or decoded.get("linea") or 0)

    sql = f"""
SELECT TOP 1
    ISNULL(etiqueta, '') AS etiqueta,
    ISNULL(CAST(prensa AS varchar(20)), '') AS prensa,
    ISNULL(CAST(orden AS varchar(20)), '') AS orden,
    ISNULL(CAST(colorp AS varchar(20)), '') AS colorp,
    ISNULL(CAST(m1 AS varchar(20)), '') AS m1,
    ISNULL(CAST(m2 AS varchar(20)), '') AS m2,
    ISNULL(PaletRef, '') AS paletref,
    ISNULL(CAST(PaletNum AS varchar(20)), '') AS paletnum,
    ISNULL(CAST(foto AS varchar(20)), '') AS foto,
    ISNULL(CarroMontaje, '') AS carromontaje,
    CASE WHEN ISNULL(etiquetaImpresa, 0) = 1 THEN 'Si' ELSE 'No' END AS etiquetaimpresa,
    ISNULL(CONVERT(varchar(16), fechaEmpaquetado, 120), '') AS fechaempaquetado,
    ISNULL(descripcion, '') AS descripcion,
    ISNULL(CAST(tirador AS varchar(20)), '') AS tirador
FROM dbo.etiquetas
WHERE año = {año}
  AND ref1 = {ref1}
  AND ref2 = {ref2}
  AND linea = {linea};
"""
    rows = _run_sql_query(
        "mcp_sqlserverPruebas",
        sql,
        [
            "etiqueta",
            "prensa",
            "orden",
            "colorp",
            "m1",
            "m2",
            "paletref",
            "paletnum",
            "foto",
            "carromontaje",
            "etiquetaimpresa",
            "fechaempaquetado",
            "descripcion",
            "tirador",
        ],
    )
    return rows[0] if rows else None


def _query_numpalet(cbarras: str) -> str:
    cbarras_sql = _sql_escape(cbarras)
    sql = f"""
SELECT TOP 1
    ISNULL(CAST(palet AS varchar(50)), '') AS palet,
    CASE WHEN ISNULL(FabricadoEnIma3, 0) = 1 THEN '1' ELSE '0' END AS fabricado_en_ima3
FROM dbo.numpalets
WHERE CAST(cbarras AS varchar(50)) = '{cbarras_sql}';
"""
    rows = _run_sql_query("mcp_sqlserver", sql, ["palet", "fabricado_en_ima3"])
    if not rows:
        return ""
    row = rows[0]
    if row.get("fabricado_en_ima3") == "1":
        return "IMA3"
    return row.get("palet", "")


def _module_eps_links(entry: Optional[Dict[str, Any]]) -> List[str]:
    if not entry:
        return []
    links: List[str] = []
    module_data = entry.get("module", {}) or {}
    for cfg in module_data.get("configuraciones", []) or []:
        eps = str(cfg.get("eps_vinculo", "") or "").strip()
        if eps and eps not in links:
            links.append(eps)
    return links


def _build_piece_eps_preview(data_state: Dict[str, Any], pedido: Optional[Dict[str, str]]) -> Tuple[str, Optional[Image.Image]]:
    if not pedido:
        return (
            "<div class='viewer-status'><p>Sin modulo asociado para mostrar dibujo.</p></div>",
            None,
        )

    entry = _find_catalog_entry(data_state, pedido.get("modulo"))
    if not entry:
        return (
            "<div class='viewer-status'><p>No encontre el modulo en el catalogo cargado.</p></div>",
            None,
        )

    links = _module_eps_links(entry)
    if not links:
        return (
            "<div class='viewer-status'><p>El modulo no tiene EPS vinculado.</p></div>",
            None,
        )

    preview_path, preview_error = _render_eps_preview(links[0])
    preview_image = _load_preview_image(preview_path)
    if preview_error or not preview_image:
        return (
            "<div class='viewer-status'>"
            f"<p>{html.escape(preview_error or 'No pude generar la preview del EPS.')}</p></div>",
            None,
        )

    title = f"Modulo {pedido.get('modulo', '-')} - {entry.get('titulo_seccion', '-')}"
    plataformas = entry.get("plataformas_text", "-")
    return (
        "<div class='viewer-status'>"
        f"<h3>{html.escape(title)}</h3>"
        f"<p>Plataformas: <strong>{html.escape(str(plataformas))}</strong></p></div>",
        preview_image,
    )


def search_piece_tracking(
    data_state: Dict[str, Any],
    cbarras: str,
) -> Tuple[str, str, str, List[List[Any]], List[List[Any]], List[List[Any]], Dict[str, Any]]:
    cbarras = str(cbarras or "").strip()
    if not cbarras:
        return (
            "",
            _pedido_head_html(
                "Pedido / mueble asociado",
                "",
                "Introduce una etiqueta para consultar tracking y enlazar con el pedido.",
            ),
            "",
            [],
            [],
            [],
            {},
        )

    mueble_label_row = None
    try:
        mueble_label_row = _query_mueble_label_row(cbarras)
    except Exception:
        mueble_label_row = None

    if mueble_label_row:
        decoded = _build_mueble_label_context(cbarras, mueble_label_row)
    else:
        try:
            decoded = _decode_piece_barcode(cbarras)
        except Exception as exc:
            return (
                "",
                _pedido_head_html("Pedido / mueble asociado", "", f"No pude desglosar la etiqueta {cbarras}."),
                "",
                [["Error", str(exc)]],
                [],
                [],
                {},
            )

    try:
        tracking = [] if mueble_label_row else _query_piece_tracking(cbarras)
    except Exception as exc:
        ref_chip = f"{decoded.get('año', '-')}-{decoded.get('ref1', '-')}-{decoded.get('ref2', '-')}  L-{decoded.get('linea', '-')}"
        return (
            _tracking_topbar_html(decoded.get("tipoPieza", "")),
            _pedido_head_html(
                "Pedido / mueble asociado",
                ref_chip,
                f"El barcode se desgloso, pero fallo la consulta de tracking para {cbarras}.",
            ),
            "",
            [["Error tracking", str(exc)]],
            [],
            [],
            decoded,
        )

    pedido = None
    etiquetas_row = None
    pedido_error = ""
    try:
        pedido = _query_piece_order(decoded)
    except Exception as exc:
        pedido_error = str(exc)

    try:
        etiquetas_row = _query_etiquetas_row(decoded)
    except Exception:
        etiquetas_row = None

    palet_tracking_status: Dict[str, str] = {}
    try:
        palet_tracking_status = _query_palet_tracking_status(etiquetas_row)
    except Exception:
        palet_tracking_status = {}

    reference_breakdown: Dict[str, Any] = {}
    try:
        reference_breakdown = _reference_payload_from_decoded(decoded)
    except Exception:
        reference_breakdown = {}

    numpalet = ""
    try:
        numpalet = _query_numpalet(cbarras)
    except Exception:
        numpalet = ""

    detalle_tipo_row = None
    if mueble_label_row:
        detalle_tipo_row = {
            "descripcion": mueble_label_row.get("descripcion", ""),
            "modulo": mueble_label_row.get("modulo", ""),
            "serie": mueble_label_row.get("serie", ""),
            "ancho": mueble_label_row.get("ancho", ""),
            "variantes": mueble_label_row.get("variante", ""),
            "colorp": mueble_label_row.get("colorp", ""),
            "colora": mueble_label_row.get("colora", ""),
            "orden": mueble_label_row.get("orden", ""),
        }
    else:
        try:
            _, detalle_tipo_row = _query_tipo_pieza_row(cbarras, decoded)
        except Exception as exc:
            detalle_tipo_row = {"error": str(exc)}
    if _has_real_value(numpalet):
        if not isinstance(detalle_tipo_row, dict):
            detalle_tipo_row = {}
        if "error" not in detalle_tipo_row:
            detalle_tipo_row["palet"] = numpalet

    prensas_rows: List[List[Any]] = []
    try:
        prensas = _query_registro_muebles_prensas(decoded)
        prensas_rows = [
            [
                row.get("puesto", "") or "-",
                _fmt_date_human(row.get("fecha", "")),
                row.get("prensa", "") or "-",
                row.get("orden", "") or "-",
            ]
            for row in prensas
        ]
    except Exception as exc:
        prensas_rows = [["Error", str(exc), "", ""]]

    pedido_rows: List[List[Any]] = []
    ref_chip = f"{decoded.get('año', '-')}-{decoded.get('ref1', '-')}-{decoded.get('ref2', '-')}  L-{decoded.get('linea', '-')}"
    pedido_subtitle = "Cruce del mueble con pedido y datos de etiqueta." if mueble_label_row else "Cruce de la pieza con pedido y mueble asociado."
    descripcion_chip = ""

    if pedido:
        pedido_rows = [
            ["Modulo", pedido.get("modulo", "-")],
            ["Serie modulo", pedido.get("serie", "-")],
            ["Ancho", pedido.get("ancho", "-")],
            ["Coleccion", pedido.get("coleccion", "-")],
            ["Tipologia", pedido.get("tipologia", "-")],
            ["Su referencia", pedido.get("suref", "-")],
            ["Fecha pedido", _fmt_date_human(pedido.get("fecha_pedido", "-"))],
        ]
        catalog_entry = _find_catalog_entry(data_state, pedido.get("modulo"))
        if catalog_entry:
            pedido_rows.extend(
                [
                    ["Seccion catalogo", catalog_entry.get("titulo_seccion", "-")],
                    ["Lote catalogo", catalog_entry.get("lote", "-")],
                    ["Plataformas", catalog_entry.get("plataformas_text", "-")],
                    ["Paginas", catalog_entry.get("pages", "-")],
                ]
            )
    elif mueble_label_row:
        pedido_rows = [
            ["Modulo", mueble_label_row.get("modulo", "-")],
            ["Serie modulo", mueble_label_row.get("serie", "-")],
            ["Ancho", mueble_label_row.get("ancho", "-")],
            ["Variante", _format_variant_compact_text(mueble_label_row.get("variante", "-"))],
            ["ColorP", mueble_label_row.get("colorp", "-")],
            ["ColorA", mueble_label_row.get("colora", "-")],
            ["Orden", mueble_label_row.get("orden", "-")],
        ]
        catalog_entry = _find_catalog_entry(data_state, mueble_label_row.get("modulo"))
        if catalog_entry:
            pedido_rows.extend(
                [
                    ["Seccion catalogo", catalog_entry.get("titulo_seccion", "-")],
                    ["Lote catalogo", catalog_entry.get("lote", "-")],
                    ["Plataformas", catalog_entry.get("plataformas_text", "-")],
                    ["Paginas", catalog_entry.get("pages", "-")],
                ]
            )
    elif pedido_error:
        pedido_subtitle = "No pude completar el cruce con pedido."
        pedido_rows = [["Error pedido", pedido_error]]
    else:
        pedido_subtitle = "No encontre linea asociada en Cabecera_pedidos / Lineas_pedido."
        pedido_rows = [["Pedido", "No encontre linea asociada en Cabecera_pedidos / Lineas_pedido"]]

    if etiquetas_row:
        descripcion_chip = str(etiquetas_row.get("descripcion", "") or "").strip()
        pedido_rows.extend(
            [
                ["Etiqueta", etiquetas_row.get("etiqueta", "-")],
                ["ColorP", etiquetas_row.get("colorp", "-")],
                ["M1", etiquetas_row.get("m1", "-")],
                ["M2", etiquetas_row.get("m2", "-")],
                ["PaletRef", etiquetas_row.get("paletref", "-")],
                ["PaletNum", etiquetas_row.get("paletnum", "-")],
                ["CarroMontaje", etiquetas_row.get("carromontaje", "-")],
                ["EtiquetaImpresa", etiquetas_row.get("etiquetaimpresa", "-")],
                ["FechaEmpaquetado", _fmt_date_human(etiquetas_row.get("fechaempaquetado", "-"))],
                ["Tirador", etiquetas_row.get("tirador", "-")],
            ]
        )
    elif mueble_label_row:
        descripcion_chip = str(mueble_label_row.get("descripcion", "") or "").strip()
    pedido_head_fields: List[Tuple[str, str]] = []
    if etiquetas_row:
        pedido_head_fields.extend(
            [
                ("Prensa", _display_value(etiquetas_row.get("prensa"))),
                ("Orden", _display_value(etiquetas_row.get("orden"))),
            ]
        )

    tracking_rows = [
        [
            _fmt_date_human(row.get("fecha", "")),
            row.get("maquina", "") or "-",
            row.get("usuario", "") or "-",
            row.get("optimizacion", "") or "-",
            row.get("submaquina", "") or "-",
            row.get("seccion", "") or "-",
            row.get("espesor", "") or "-",
        ]
        for row in tracking
    ]

    return (
        _tracking_topbar_html(decoded.get("tipoPieza", ""), detalle_tipo_row),
        _pedido_head_html(
            "Pedido / mueble asociado",
            ref_chip,
            pedido_subtitle,
            descripcion_chip,
            pedido_head_fields,
        ),
        "",
        pedido_rows,
        tracking_rows,
        prensas_rows,
        {
            **decoded,
            "_pedido": pedido or {},
            "_etiquetas": etiquetas_row or {},
            "_palet_tracking": palet_tracking_status,
            "_reference_breakdown": reference_breakdown,
        },
    )


def handle_tracking_search(
    data_state: Dict[str, Any],
    reference_state: Dict[str, Any],
    reference_context: Dict[str, Any],
    tracking_input: str,
) -> Tuple[Any, ...]:
    current_reference_state = reference_state if isinstance(reference_state, dict) else {}
    current_modal_html = _render_reference_modal_html(current_reference_state, open_modal=False)
    current_button_state = _reference_reopen_button_update(current_reference_state)
    current_context = _normalized_reference_context(reference_context)
    parsed = _parse_tracking_input(tracking_input, current_context)
    next_context = _normalized_reference_context(parsed.get("reference_context")) or current_context
    context_html = _reference_context_html(next_context)

    if parsed.get("kind") == "reference":
        try:
            payload = _query_reference_breakdown(
                int(parsed["year"]),
                int(parsed["ref1"]),
                int(parsed["ref2"]),
                int(parsed["linea"]),
            )
        except Exception as exc:
            return (
                _tracking_status_html(
                    "No pude consultar la referencia",
                    str(parsed.get("value") or "").strip(),
                    str(exc),
                ),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                current_modal_html,
                current_reference_state,
                current_button_state,
                next_context,
                context_html,
            )

        if not payload.get("pieces") and not payload.get("doors"):
            return (
                _tracking_status_html(
                    "Referencia sin etiquetas",
                    payload.get("reference", ""),
                    "No encontre piezas ni puertas asociadas en SQL operativo.",
                ),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                current_modal_html,
                current_reference_state,
                current_button_state,
                next_context,
                context_html,
            )

        return (
            _tracking_status_html(
                "Desglose por referencia",
                payload.get("reference", ""),
                "Pulsa cualquier etiqueta del modal para cargar el tracking automaticamente.",
            ),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            _render_reference_modal_html(payload, open_modal=True),
            payload,
            _reference_reopen_button_update(payload),
            next_context,
            context_html,
        )

    if parsed.get("kind") == "invalid":
        return (
            _tracking_status_html(
                "Referencia invalida",
                str(parsed.get("value") or "").strip(),
                str(parsed.get("hint") or TRACKING_REFERENCE_HINT),
            ),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            gr.skip(),
            current_modal_html,
            current_reference_state,
            current_button_state,
            next_context,
            context_html,
        )

    (
        tracking_topbar,
        pedido_head,
        pedido_photo_action,
        pedido_rows,
        tracking_rows,
        prensas_rows,
        photo_context,
    ) = search_piece_tracking(data_state, str(parsed.get("value") or ""))
    reference_payload = photo_context.get("_reference_breakdown") if isinstance(photo_context, dict) else {}
    reference_modal_html = (
        _render_reference_modal_html(reference_payload, open_modal=False)
        if reference_payload
        else _empty_reference_modal_html()
    )
    return (
        tracking_topbar,
        pedido_head,
        pedido_photo_action,
        pedido_rows,
        tracking_rows,
        prensas_rows,
        photo_context,
        reference_modal_html,
        reference_payload,
        _reference_reopen_button_update(reference_payload),
        next_context,
        context_html,
    )


def apply_filters(
    data_state: Dict[str, Any],
    lote: str,
    plataforma: str,
    query: str,
) -> Tuple[List[List[Any]], List[Dict[str, Any]], str]:
    all_entries = (data_state or {}).get("entries", []) or []
    filtered_entries = _filter_entries(all_entries, lote, plataforma, query)
    table_rows = _build_table_rows(filtered_entries)
    summary = _summary_text(all_entries, filtered_entries)
    return table_rows, filtered_entries, summary


def _fmt_price(value: Any) -> Any:
    if value is None:
        return "-"
    return value


def _as_clean_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    text = str(value).strip()
    return [text] if text else []


def _flatten_color_gp_table(table_data: Dict[str, Any]) -> List[str]:
    tokens: List[str] = []
    if not isinstance(table_data, dict):
        return tokens

    for group in table_data.get("grupos", []) or []:
        if not isinstance(group, dict):
            continue
        familia = str(group.get("familia", "") or "").strip()
        if familia:
            tokens.append(familia)
        for item in group.get("items", []) or []:
            if not isinstance(item, dict):
                continue
            codigo_color = str(item.get("codigo_color", "") or "").strip()
            color = str(item.get("color", "") or "").strip()
            gp = item.get("gp")
            if codigo_color:
                tokens.append(codigo_color)
            if color:
                tokens.append(color)
            if gp is not None:
                tokens.append(str(gp))
    return tokens


def _render_color_gp_table(table_data: Dict[str, Any]) -> str:
    if not isinstance(table_data, dict):
        return ""

    groups = [g for g in (table_data.get("grupos", []) or []) if isinstance(g, dict)]
    if not groups:
        return ""

    parts = ["<div class='cfg-line'>", "<span>Color principal / GP</span>", "<div class='gp-table-wrap'>"]
    for group in groups:
        familia = str(group.get("familia", "") or "").strip()
        items = [item for item in (group.get("items", []) or []) if isinstance(item, dict)]
        if not items:
            continue
        parts.append("<div class='gp-group'>")
        if familia:
            parts.append(f"<div class='gp-group-title'>{html.escape(familia)}</div>")
        parts.append("<table class='gp-table'><thead><tr><th>Color</th><th>GP</th></tr></thead><tbody>")
        for item in items:
            codigo_color = str(item.get("codigo_color", "") or "").strip()
            color = str(item.get("color", "") or "").strip()
            label = f"{codigo_color} {color}".strip()
            gp = item.get("gp")
            parts.append(
                "<tr>"
                f"<td>{html.escape(label)}</td>"
                f"<td>{html.escape(str(gp) if gp is not None else '')}</td>"
                "</tr>"
            )
        parts.append("</tbody></table></div>")
    parts.append("</div></div>")
    return "".join(parts)


def _eps_uri_to_windows_path(uri: str) -> str:
    """Convierte file:// URI a ruta Windows/UNC si aplica."""
    raw = str(uri or "").strip()
    if not raw:
        return ""
    if not raw.lower().startswith("file://"):
        return raw

    parsed = urlparse(raw)
    netloc = unquote(parsed.netloc or "")
    path_part = unquote(parsed.path or "").replace("/", "\\")
    path_part = path_part.lstrip("\\")

    if netloc:
        return f"\\\\{netloc}\\{path_part}" if path_part else f"\\\\{netloc}"
    return path_part


def _eps_access_status(path_text: str) -> str:
    """Valida si la ruta EPS es accesible desde el host del dashboard."""
    path_text = str(path_text or "").strip()
    if not path_text:
        return "sin ruta"
    try:
        return "accesible" if Path(path_text).exists() else "no accesible"
    except Exception:
        return "no accesible"


def _detect_ghostscript_bin() -> Optional[str]:
    env_bin = os.environ.get("GHOSTSCRIPT_BIN", "").strip()
    if env_bin and Path(env_bin).exists():
        return env_bin

    candidates = [
        "gswin64c",
        "gswin32c",
        "gs",
        "gswin64c.exe",
        "gswin32c.exe",
    ]
    for cmd in candidates:
        found = shutil.which(cmd)
        if found:
            return found

    # Fallback Windows: rutas tipicas de instalacion.
    win_candidates = []
    for base in [Path("C:/Program Files/gs"), Path("C:/Program Files (x86)/gs")]:
        if not base.exists():
            continue
        win_candidates.extend(sorted(base.glob("gs*/bin/gswin64c.exe"), reverse=True))
        win_candidates.extend(sorted(base.glob("gs*/bin/gswin32c.exe"), reverse=True))
    if win_candidates:
        return str(win_candidates[0])

    # Instalacion per-user (sin admin), usada en este proyecto.
    user_gs = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ghostscript" / "bin" / "gswin64c.exe"
    if user_gs.exists():
        return str(user_gs)

    return None


def _render_eps_preview(eps_uri: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Renderiza EPS a PNG y devuelve (png_path, mensaje_error).
    """
    eps_uri = str(eps_uri or "").strip()
    if not eps_uri:
        return None, "Sin EPS para previsualizar."

    eps_path_text = _eps_uri_to_windows_path(eps_uri)
    if not eps_path_text:
        return None, "No se pudo resolver la ruta del EPS."

    eps_path = Path(eps_path_text)
    if not eps_path.exists():
        return None, f"EPS no accesible: {eps_path_text}"

    gs_bin = _detect_ghostscript_bin()
    if not gs_bin:
        return None, "Ghostscript no disponible en PATH (instala gswin64c)."

    try:
        stat = eps_path.stat()
        key_src = f"{eps_path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}"
    except Exception:
        key_src = eps_path_text
    cache_key = hashlib.sha1(key_src.encode("utf-8")).hexdigest()[:20]

    EPS_PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    png_path = EPS_PREVIEW_DIR / f"{cache_key}.png"
    if png_path.exists():
        return str(png_path), None

    cmd = [
        gs_bin,
        "-dSAFER",
        "-dBATCH",
        "-dNOPAUSE",
        "-dEPSCrop",
        "-sDEVICE=pngalpha",
        "-r180",
        f"-sOutputFile={png_path}",
        str(eps_path),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
    except Exception as exc:
        return None, f"Error ejecutando Ghostscript: {exc}"

    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        stdout = (result.stdout or "").strip()
        reason = stderr or stdout or f"exit={result.returncode}"
        return None, f"Ghostscript fallo al renderizar EPS: {reason}"

    if not png_path.exists():
        return None, "Ghostscript no genero PNG de previsualizacion."

    return str(png_path), None


def _load_preview_image(preview_path: Optional[str]) -> Optional[Image.Image]:
    """Carga PNG preview en memoria para que los botones del visor funcionen correctamente."""
    if not preview_path:
        return None
    try:
        with Image.open(preview_path) as img:
            return img.convert("RGBA").copy()
    except Exception:
        return None


def _build_module_details(entry: Dict[str, Any]) -> Tuple[str, List[List[Any]], str, Optional[Image.Image], str]:
    module_data = entry["module"]
    source = module_data.get("source", {}) or {}
    configs = module_data.get("configuraciones", []) or []

    module_title = f"Modulo {module_data.get('id_modulo')} - {entry['titulo_seccion']}"
    meta_items = [
        ("Lote", entry["lote"]),
        ("Plataformas", entry["plataformas_text"] or "-"),
        ("Paginas", ", ".join(str(p) for p in source.get("pages", []) or []) or "-"),
        ("Source IDML", source.get("source_idml", "-")),
    ]
    parts = [
        "<div class='module-detail'>",
        f"<h2 class='module-title'>{html.escape(module_title)}</h2>",
        "<div class='module-meta-grid'>",
    ]
    for label, value in meta_items:
        parts.append(
            "<div class='module-meta-item'>"
            f"<span>{html.escape(str(label))}</span>"
            f"<strong>{html.escape(str(value))}</strong>"
            "</div>"
        )
    parts.append("</div>")

    for cfg in configs:
        cfg_idx = cfg.get("config_index")
        classified = cfg.get("texto_clasificado", {}) or {}
        base_desc = _as_clean_list(classified.get("descripcion_base"))
        semantic_components = _as_clean_list(classified.get("componentes"))
        front_lines = _as_clean_list(classified.get("frente_puerta"))
        observation_lines = _as_clean_list(classified.get("observaciones"))
        components_fallback = _as_clean_list(cfg.get("componentes", []) or [])

        restrictions = classified.get("restricciones", []) or []
        mounting = classified.get("montaje", []) or []
        desc = str(cfg.get("descripcion", "")).strip()

        # Fallbacks para lotes legacy sin clasificacion semantica completa.
        if not base_desc and components_fallback:
            base_desc = [components_fallback[0]]
        if not semantic_components and components_fallback:
            if base_desc and components_fallback and components_fallback[0] == base_desc[0]:
                semantic_components = components_fallback[1:]
            else:
                semantic_components = components_fallback

        parts.append("<div class='cfg-card'>")
        parts.append(f"<div class='cfg-head'>Config {html.escape(str(cfg_idx))}</div>")
        if base_desc:
            parts.append(f"<div class='cfg-title-pill'>{html.escape(' · '.join(base_desc))}</div>")
        if semantic_components:
            parts.append(
                "<div class='cfg-line'>"
                "<span>Componentes</span>"
                f"<p>{html.escape(' · '.join(semantic_components))}</p>"
                "</div>"
            )
        shared_context = _as_clean_list(cfg.get("contexto_compartido", []) or [])
        color_gp_table = cfg.get("tabla_colores_gp", {}) or {}
        raw_color_lines = {
            str(line).strip()
            for line in (color_gp_table.get("raw_lines", []) or [])
            if str(line).strip()
        } if isinstance(color_gp_table, dict) else set()
        if raw_color_lines:
            shared_context = [line for line in shared_context if line not in raw_color_lines]
        if shared_context:
            parts.append(
                "<div class='cfg-line'>"
                "<span>Contexto compartido</span>"
                f"<p>{html.escape(' · '.join(shared_context))}</p>"
                "</div>"
            )
        color_gp_html = _render_color_gp_table(color_gp_table)
        if color_gp_html:
            parts.append(color_gp_html)
        numeric_codes = _as_clean_list(cfg.get("codigos_numericos", []) or [])
        if numeric_codes:
            parts.append(
                "<div class='cfg-line'>"
                "<span>Codigos numericos</span>"
                f"<p>{html.escape(' · '.join(numeric_codes))}</p>"
                "</div>"
            )
        numeric_code_details = cfg.get("codigos_numericos_detalle", []) or []
        if numeric_code_details:
            series_parts = []
            for detail in numeric_code_details:
                if not isinstance(detail, dict):
                    continue
                serie = str(detail.get("serie", "") or "").strip()
                espesor = detail.get("espesor_cm")
                if not serie or espesor is None:
                    continue
                series_parts.append(f"{serie} -> {espesor:g} cm")
            if series_parts:
                parts.append(
                    "<div class='cfg-line'>"
                    "<span>Series / Espesor</span>"
                    f"<p>{html.escape(' · '.join(series_parts))}</p>"
                    "</div>"
                )
        front_observation_lines = []
        if front_lines:
            front_observation_lines.extend(front_lines)
        if observation_lines:
            for line in observation_lines:
                if line not in front_observation_lines:
                    front_observation_lines.append(line)

        if front_observation_lines:
            parts.append(
                "<div class='cfg-line'>"
                "<span>Frente / Observacion</span>"
                f"<p>{html.escape(' · '.join(front_observation_lines))}</p>"
                "</div>"
            )
        elif desc:
            parts.append(
                "<div class='cfg-line'>"
                "<span>Frente / Observacion</span>"
                f"<p>{html.escape(desc.replace(chr(10), ' / '))}</p>"
                "</div>"
            )
        if restrictions:
            parts.append(
                "<div class='cfg-line'>"
                "<span>Limitaciones</span>"
                f"<p>{html.escape(' · '.join(restrictions))}</p>"
                "</div>"
            )
        if mounting:
            parts.append(
                "<div class='cfg-line'>"
                "<span>Montaje</span>"
                f"<p>{html.escape(' · '.join(mounting))}</p>"
                "</div>"
            )
        parts.append("</div>")
    parts.append("</div>")

    variant_rows: List[List[Any]] = []
    for cfg in configs:
        cfg_idx = cfg.get("config_index")
        for variante in cfg.get("variantes", []) or []:
            prices = variante.get("precios", {}) or {}
            row = [
                cfg_idx,
                variante.get("referencia"),
                _format_variant_dimension(variante),
                variante.get("mano"),
            ]
            for group in PRICE_GROUPS:
                price = prices.get(group, prices.get(int(group)) if isinstance(prices, dict) else None)
                row.append(_fmt_price(price))
            variant_rows.append(row)

    eps_links = []
    for cfg in configs:
        eps = str(cfg.get("eps_vinculo", "")).strip()
        if eps and eps not in eps_links:
            eps_links.append(eps)

    if eps_links:
        eps_lines = ["### EPS vinculados (detalle tecnico)", ""]
        for idx, link in enumerate(eps_links, start=1):
            basename = link.split("/")[-1] if "/" in link else link
            win_path = _eps_uri_to_windows_path(link)
            access_state = _eps_access_status(win_path)

            eps_lines.append(f"{idx}. **{basename}**")
            eps_lines.append(f"   - URI: `{link}`")
            if win_path and win_path != link:
                eps_lines.append(f"   - Ruta Windows: `{win_path}`")
            eps_lines.append(f"   - Acceso desde servidor Gradio: **{access_state}**")
            if link.lower().startswith("file://"):
                eps_lines.append(f"   - Abrir enlace: [file URI]({link})")
            eps_lines.append("")
        eps_meta_md = "\n".join(eps_lines).rstrip()
    else:
        eps_meta_md = "### EPS vinculados (detalle tecnico)\n- Sin EPS"

    eps_preview_path: Optional[str] = None
    viewer_status_md = "<div class='viewer-status'><h3>Visor EPS</h3><p>Sin EPS</p></div>"
    if eps_links:
        eps_preview_path, preview_error = _render_eps_preview(eps_links[0])
        preview_name = eps_links[0].split("/")[-1] if "/" in eps_links[0] else eps_links[0]
        if preview_error:
            viewer_status_md = (
                "<div class='viewer-status'>"
                "<h3>Visor EPS</h3>"
                f"<p>{html.escape(preview_error)}</p>"
                "</div>"
            )
        elif eps_preview_path:
            viewer_status_md = (
                "<div class='viewer-status'>"
                "<h3>Visor EPS</h3>"
                f"<p>Preview: <strong>{html.escape(preview_name)}</strong></p>"
                "</div>"
            )
        else:
            viewer_status_md = "<div class='viewer-status'><h3>Visor EPS</h3><p>Sin preview disponible.</p></div>"

    preview_image = _load_preview_image(eps_preview_path)

    details_md = "".join(parts)
    return details_md, variant_rows, viewer_status_md, preview_image, eps_meta_md


def select_module(
    filtered_entries: List[Dict[str, Any]],
    evt: gr.SelectData
) -> Tuple[str, List[List[Any]], str, Optional[Image.Image], str]:
    if not filtered_entries:
        return (
            "<div class='module-detail'><h2 class='module-title'>Selecciona una fila</h2></div>",
            [],
            "<div class='viewer-status'><h3>Visor EPS</h3><p>Selecciona una fila.</p></div>",
            None,
            "### EPS vinculados (detalle tecnico)\n-",
        )

    if isinstance(evt.index, (list, tuple)):
        row_index = int(evt.index[0])
    else:
        row_index = int(evt.index)

    if row_index < 0 or row_index >= len(filtered_entries):
        return (
            "<div class='module-detail'><h2 class='module-title'>Seleccion fuera de rango</h2></div>",
            [],
            "<div class='viewer-status'><h3>Visor EPS</h3><p>Seleccion fuera de rango.</p></div>",
            None,
            "### EPS vinculados (detalle tecnico)\n-",
        )

    return _build_module_details(filtered_entries[row_index])


def build_dashboard(default_root: str) -> gr.Blocks:
    with gr.Blocks(title="Catalog Dashboard", theme=THEME, css=CSS, head=TRACKING_HEAD_JS) as demo:
        data_state = gr.State({"entries": [], "root_dir": default_root})
        filtered_state = gr.State([])
        photo_context_state = gr.State({})
        reference_modal_state = gr.State({})
        reference_context_state = gr.State({})

        with gr.Tabs(elem_classes=["app-wrap", "tabs-shell"]):
            with gr.Tab("Tracking pieza"):
                photo_modal_html = gr.HTML(_empty_photo_modal_html())
                reference_modal_html = gr.HTML(_empty_reference_modal_html())
                with gr.Group(elem_classes=["card", "toolbar-card"]):
                    gr.HTML(
                        """
                        <div class="section-head">
                          <h3>Tracking de pieza</h3>
                          <p>Consulta la cronologia de una etiqueta, desglosa el codigo de barras con ApiSantosNS y enlaza con pedido / mueble asociado.</p>
                        </div>
                        """
                    )
                    with gr.Row():
                        with gr.Column(scale=8):
                            pieza_box = gr.Textbox(
                                label="Etiqueta / codigo de barras",
                                placeholder="Ejemplo: 60710000101, 26-11-415-2 o 500-7",
                                elem_id="tracking-piece-input",
                            )
                            reference_context_html = gr.HTML(_reference_context_html({}))
                        with gr.Column(scale=1, min_width=170):
                            buscar_pieza_btn = gr.Button(
                                "Buscar pieza",
                                variant="primary",
                                elem_id="tracking-piece-search",
                            )
                            reopen_reference_btn = gr.Button(
                                "Ver Despiece",
                                visible=False,
                                elem_id="tracking-reference-reopen",
                            )
                            load_photo_btn = gr.Button(
                                "Cargar fotos",
                                visible=True,
                                elem_id="tracking-photo-load-trigger",
                            )
                            load_reference_photo_btn = gr.Button(
                                "Cargar fotos del desglose",
                                visible=True,
                                elem_id="tracking-reference-photo-load-trigger",
                            )
                    tracking_topbar = gr.HTML("")

                with gr.Row(elem_classes=["inspect-wrap"]):
                    with gr.Column(scale=5):
                        with gr.Group(elem_classes=["card"]):
                            pedido_head = gr.HTML(
                                _pedido_head_html(
                                    "Pedido / mueble asociado",
                                    "",
                                    "Introduce una etiqueta para consultar tracking y enlazar con el pedido.",
                                )
                            )
                            pedido_photo_action = gr.HTML("")
                            pedido_table = gr.Dataframe(
                                headers=["Campo", "Valor"],
                                value=[],
                                interactive=False,
                                wrap=True,
                                row_count=(18, "dynamic"),
                                column_count=(2, "fixed"),
                                show_label=False,
                                elem_id="pedido-table",
                            )

                    with gr.Column(scale=7):
                        with gr.Group(elem_classes=["card"]):
                            gr.HTML(
                                """
                                <div class="section-head">
                                  <h3>Registro Piezas Bremas</h3>
                                  <p>Seguimiento cronologico de la pieza por maquinas y usuarios.</p>
                                </div>
                                """
                            )
                            tracking_table = gr.Dataframe(
                                headers=TRACKING_HEADERS,
                                value=[],
                                interactive=False,
                                wrap=True,
                                row_count=(12, "dynamic"),
                                column_count=(len(TRACKING_HEADERS), "fixed"),
                                show_label=False,
                                elem_id="tracking-table",
                            )

                        with gr.Group(elem_classes=["card"]):
                            gr.HTML(
                                """
                                <div class="section-head">
                                  <h3>Registro Muebles Prensas</h3>
                                  <p>Pasos del mueble por puestos, ordenados de mas reciente a mas antiguo.</p>
                                </div>
                                """
                            )
                            prensas_table = gr.Dataframe(
                                headers=PRENSAS_HEADERS,
                                value=[],
                                interactive=False,
                                wrap=True,
                                row_count=(8, "dynamic"),
                                column_count=(len(PRENSAS_HEADERS), "fixed"),
                                show_label=False,
                                elem_id="prensas-table",
                            )

            with gr.Tab("Catalogo Fase2"):
                with gr.Group(elem_classes=["card", "toolbar-card"]):
                    gr.HTML(
                        """
                        <div class="section-head">
                          <h3>Explorador de catalogo</h3>
                          <p>Filtra por lote, plataforma o texto libre y selecciona una fila para ver el detalle tecnico.</p>
                        </div>
                        """
                    )
                    with gr.Row():
                        root_dir = gr.Textbox(label="Carpeta raiz Fase2", value=default_root, scale=5)
                        reload_btn = gr.Button("Recargar datos", variant="primary", scale=1)

                with gr.Group(elem_classes=["card"]):
                    with gr.Row():
                        lote_dd = gr.Dropdown(label="Lote", choices=["Todos"], value="Todos", scale=2)
                        plataforma_dd = gr.Dropdown(label="Plataforma", choices=["Todas"], value="Todas", scale=2)
                        query_box = gr.Textbox(
                            label="Busqueda",
                            placeholder="ID, serie-modulo, seccion, pagina, referencia...",
                            scale=3,
                        )
                        with gr.Column(scale=2, min_width=240):
                            summary_md = gr.Markdown(
                                "### Resumen\n- Sin datos cargados",
                                elem_classes=["summary-compact"],
                            )

                with gr.Group(elem_classes=["card"]):
                    modules_table = gr.Dataframe(
                        headers=TABLE_HEADERS,
                        value=[],
                        wrap=True,
                        interactive=False,
                        row_count=(15, "dynamic"),
                        column_count=(len(TABLE_HEADERS), "fixed"),
                        label="Listado de modulos",
                    )

                with gr.Row(elem_classes=["inspect-wrap"]):
                    with gr.Column(scale=7):
                        with gr.Group(elem_classes=["card", "module-detail-card"]):
                            detail_md = gr.HTML(
                                "<div class='module-detail'><h2 class='module-title'>Selecciona una fila para ver detalle</h2></div>"
                            )
                    with gr.Column(scale=5):
                        with gr.Group(elem_classes=["card", "viewer-card"]):
                            eps_status_md = gr.HTML(
                                "<div class='viewer-status'><h3>Visor EPS</h3><p>Selecciona una fila.</p></div>"
                            )
                            eps_image = gr.Image(
                                label=None,
                                show_label=False,
                                value=None,
                                type="pil",
                                format="png",
                                buttons=["fullscreen", "download"],
                                height=380,
                                interactive=False,
                            )

                with gr.Group(elem_classes=["card"]):
                    variants_table = gr.Dataframe(
                        headers=["Config", "Referencia", "Dimension", "Mano"] + [f"G{g}" for g in PRICE_GROUPS],
                        value=[],
                        wrap=False,
                        interactive=False,
                        row_count=(8, "dynamic"),
                        column_count=(13, "fixed"),
                        label="Variantes y precios",
                    )

                with gr.Accordion("EPS tecnico (avanzado)", open=False, elem_classes=["card"]):
                    eps_md = gr.Markdown("### EPS vinculados (detalle tecnico)\n-")

        reload_btn.click(
            fn=load_data,
            inputs=[root_dir],
            outputs=[data_state, lote_dd, plataforma_dd, modules_table, filtered_state, summary_md],
        )
        demo.load(
            fn=load_data,
            inputs=[root_dir],
            outputs=[data_state, lote_dd, plataforma_dd, modules_table, filtered_state, summary_md],
        )

        for comp in [lote_dd, plataforma_dd, query_box]:
            comp.change(
                fn=apply_filters,
                inputs=[data_state, lote_dd, plataforma_dd, query_box],
                outputs=[modules_table, filtered_state, summary_md],
            )

        modules_table.select(
            fn=select_module,
            inputs=[filtered_state],
            outputs=[detail_md, variants_table, eps_status_md, eps_image, eps_md],
        )

        buscar_pieza_evt = buscar_pieza_btn.click(
            fn=handle_tracking_search,
            inputs=[data_state, reference_modal_state, reference_context_state, pieza_box],
            outputs=[
                tracking_topbar,
                pedido_head,
                pedido_photo_action,
                pedido_table,
                tracking_table,
                prensas_table,
                photo_context_state,
                reference_modal_html,
                reference_modal_state,
                reopen_reference_btn,
                reference_context_state,
                reference_context_html,
            ],
        )
        buscar_pieza_evt.then(
            fn=_prepare_piece_photo_ui,
            inputs=[photo_context_state],
            outputs=[pedido_photo_action, photo_modal_html],
        )
        pieza_box_evt = pieza_box.submit(
            fn=handle_tracking_search,
            inputs=[data_state, reference_modal_state, reference_context_state, pieza_box],
            outputs=[
                tracking_topbar,
                pedido_head,
                pedido_photo_action,
                pedido_table,
                tracking_table,
                prensas_table,
                photo_context_state,
                reference_modal_html,
                reference_modal_state,
                reopen_reference_btn,
                reference_context_state,
                reference_context_html,
            ],
        )
        pieza_box_evt.then(
            fn=_prepare_piece_photo_ui,
            inputs=[photo_context_state],
            outputs=[pedido_photo_action, photo_modal_html],
        )
        load_photo_btn.click(
            fn=load_piece_photo_ui,
            inputs=[data_state, photo_context_state],
            outputs=[pedido_photo_action, photo_modal_html],
        )
        load_reference_photo_btn.click(
            fn=load_reference_photo_ui,
            inputs=[data_state, reference_modal_state],
            outputs=[photo_modal_html],
        )
        reopen_reference_btn.click(
            fn=_reopen_last_reference_modal,
            inputs=[reference_modal_state],
            outputs=[reference_modal_html],
        )

    return demo


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Dashboard Gradio para catalogo Fase2")
    parser.add_argument("--root", default="output/fase2", help="Carpeta raiz con lotes Fase2")
    parser.add_argument("--host", default="127.0.0.1", help="Host de escucha")
    parser.add_argument("--port", type=int, default=7860, help="Puerto HTTP")
    parser.add_argument("--share", action="store_true", help="Habilitar share publico de Gradio")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    demo = build_dashboard(args.root)
    demo.launch(
        server_name=args.host,
        server_port=args.port,
        share=args.share,
        show_error=True,
        allowed_paths=[str(MONTAJE_PHOTO_CACHE_DIR.resolve())],
    )


if __name__ == "__main__":
    main()
