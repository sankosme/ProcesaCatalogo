"""Utilidades para inspeccionar y extraer contenido de PDF.

Solo genera evidencia neutra en JSON por pagina (texto, tablas, features de layout y senales crudas).
Depende de PyMuPDF (fitz) y Camelot; requiere Ghostscript para tablas con Camelot.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional
import unicodedata

import fitz  # PyMuPDF

try:
    import camelot
except ImportError as exc:  # pragma: no cover - fallo en runtime, no en test
    raise ImportError(
        "Camelot no esta instalado. Ejecuta 'pip install camelot-py[cv]' y ten Ghostscript disponible."
    ) from exc


@dataclass
class PageExtraction:
    page_number: int  # 1-based
    needs_ocr: bool
    text: str
    tables: List[List[List[str]]]  # tables[row][col] strings
    features: dict
    raw_signals: dict
    meta: dict


def page_needs_ocr(page: fitz.Page, *, min_chars: int = 25, min_blocks: int = 1, image_cover_threshold: float = 0.6) -> bool:
    """Heuristica rapida para decidir si la pagina tiene texto interpretable."""

    text = page.get_text("text") or ""
    num_chars = len(text.strip())

    blocks = page.get_text("blocks") or []
    text_blocks = sum(1 for b in blocks if len(str(b[4]).strip()) > 0)

    page_area = page.rect.width * page.rect.height or 1.0
    image_area = 0.0
    for xref, *_ in page.get_images(full=True):
        try:
            bbox = page.get_image_bbox(xref)
            image_area += bbox.get_area()
        except Exception:
            # Si no se puede obtener bbox, ignoramos esa imagen.
            continue
    image_cover_ratio = image_area / page_area

    low_text = num_chars < min_chars or text_blocks < min_blocks
    mostly_image = image_cover_ratio >= image_cover_threshold

    return low_text or mostly_image


def _strip_accents(text: str) -> str:
    """Quita acentos para comparar tokens sin dependencias extra."""

    norm = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")


def _normalize_ligatures(text: str) -> str:
    """Normaliza ligaduras comunes (p.ej. fi/fl) sin introducir Unicode en el codigo."""

    # https://en.wikipedia.org/wiki/Alphabetic_Presentation_Forms
    lig_map = {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "st",
        "\ufb06": "st",
    }
    for src, dst in lig_map.items():
        if src in text:
            text = text.replace(src, dst)
    return text


def _is_punct_only(token: str) -> bool:
    """True si el token es solo puntuacion/simbolos (ruido para top_tokens/ngrams)."""

    if not token:
        return True
    for ch in token:
        cat = unicodedata.category(ch)
        if not (cat.startswith("P") or cat.startswith("S")):
            return False
    return True


def _normalize_token(token: str) -> str:
    """Normaliza a minusculas sin acentos y recorta espacios."""

    token = _normalize_ligatures(token)
    return _strip_accents(token).lower().strip()


def _tokenize_words(words: List[tuple]) -> List[str]:
    """Normaliza palabras basicas, quitando puntuacion ligera y espacios extra."""

    # Mantenerlo "crudo pero util": quitamos tokens que sean solo puntuacion
    # y limpiamos signos frecuentes (incluye guiones que contaminan top_tokens).
    punct = str.maketrans({c: "" for c in ".,;:-–—()[]{}<>|/\\\"'!?"})
    norm_tokens: List[str] = []
    for _, _, _, _, w, *_ in words:
        if not w:
            continue
        raw = _normalize_ligatures(w)
        tok = _normalize_token(raw.translate(punct))
        if tok and not _is_punct_only(tok):
            norm_tokens.append(tok)
    return norm_tokens


def extract_layout_features(page: fitz.Page, *, column_gap: float = 40.0) -> dict:
    """Extrae senales de layout basicas para caracterizar la pagina."""

    blocks_dict = page.get_text("dict") or {}
    blocks = blocks_dict.get("blocks", []) or []
    drawings = page.get_drawings() or []
    images = page.get_images(full=True) or []

    text_blocks = [b for b in blocks if any(line.get("spans") for line in b.get("lines", []))]
    n_text_blocks = len(text_blocks)

    page_area = page.rect.width * page.rect.height or 1.0
    image_area = 0.0
    for xref, *_ in images:
        try:
            bbox = page.get_image_bbox(xref)
            image_area += bbox.get_area()
        except Exception:
            continue
    image_area_ratio = image_area / page_area

    horiz, vert = 0, 0
    for drawing in drawings:
        for item in drawing.get("items", []):
            if not item or item[0] != "l":
                continue
            try:
                if len(item) == 5:
                    _, x0, y0, x1, y1 = item
                elif len(item) == 3 and isinstance(item[1], (tuple, list)) and isinstance(item[2], (tuple, list)):
                    _, p0, p1 = item
                    x0, y0 = p0
                    x1, y1 = p1
                else:
                    continue
            except Exception:
                continue

            dx, dy = abs(x1 - x0), abs(y1 - y0)
            if dx > dy:
                horiz += 1
            elif dy > dx:
                vert += 1

    xs = sorted({b["bbox"][0] for b in text_blocks})
    clusters_x = 0
    last = None
    for x in xs:
        if last is None or abs(x - last) > column_gap:
            clusters_x += 1
            last = x

    lengths = []
    for b in text_blocks:
        for line in b.get("lines", []):
            text = "".join(span.get("text", "") for span in line.get("spans", []))
            if text:
                lengths.append(len(text))
    avg_line_length = sum(lengths) / len(lengths) if lengths else 0.0

    return {
        "n_text_blocks": n_text_blocks,
        "n_images": len(images),
        "image_area_ratio": image_area_ratio,
        "n_horizontal_lines": horiz,
        "n_vertical_lines": vert,
        "clusters_x": clusters_x,
        "avg_line_length": avg_line_length,
    }


def _histogram(values: List[float], *, bins: int, span: float) -> List[int]:
    """Histograma simple para posiciones, devolviendo counts por bin."""

    if bins <= 0 or span <= 0:
        return []
    counts = [0 for _ in range(bins)]
    for v in values:
        idx = int((v / span) * bins)
        if idx < 0:
            continue
        if idx >= bins:
            idx = bins - 1
        counts[idx] += 1
    return counts


def _clusters_by_gap(values: List[float], *, gap: float) -> List[float]:
    """Agrupa valores ordenados con un gap maximo; devuelve centros promedio."""

    if not values:
        return []
    values = sorted(values)
    clusters: List[List[float]] = []
    current: List[float] = [values[0]]
    for v in values[1:]:
        if abs(v - current[-1]) <= gap:
            current.append(v)
        else:
            clusters.append(current)
            current = [v]
    clusters.append(current)
    return [sum(c) / len(c) for c in clusters if c]


def _infer_bold(span: dict) -> bool:
    """Heuristica robusta para detectar negrita en spans de PyMuPDF."""

    flags = int(span.get("flags") or 0)
    if flags & getattr(fitz, "TEXT_FONT_BOLD", 0):
        return True

    font = str(span.get("font") or "").lower()
    return "bold" in font or "black" in font or "demi" in font


def _infer_italic(span: dict) -> bool:
    """Heuristica robusta para detectar cursiva en spans de PyMuPDF."""

    flags = int(span.get("flags") or 0)
    if flags & getattr(fitz, "TEXT_FONT_ITALIC", 0):
        return True

    font = str(span.get("font") or "").lower()
    return "italic" in font or "oblique" in font


def _horizontal_line_segments(page: fitz.Page, *, max_segments: int = 4000) -> List[tuple[float, float, float]]:
    """Extrae segmentos horizontales (x0, x1, y) desde drawings.

    Se usa para detectar subrayado de forma best-effort.
    """

    drawings = page.get_drawings() or []
    segs: List[tuple[float, float, float]] = []
    for drawing in drawings:
        for item in drawing.get("items", []) or []:
            if not item:
                continue
            if item[0] != "l":
                continue
            try:
                if len(item) == 5:
                    _, x0, y0, x1, y1 = item
                elif len(item) == 3 and isinstance(item[1], (tuple, list)) and isinstance(item[2], (tuple, list)):
                    _, p0, p1 = item
                    x0, y0 = p0
                    x1, y1 = p1
                else:
                    continue
            except Exception:
                continue

            if abs(y0 - y1) <= 0.75 and abs(x1 - x0) >= 3.0:
                segs.append((min(x0, x1), max(x0, x1), (y0 + y1) / 2.0))
                if len(segs) >= max_segments:
                    return segs
    return segs


def _span_is_underlined(span_bbox: list[float], span_size: float, segs: List[tuple[float, float, float]]) -> bool:
    """Detecta subrayado por proximidad a una linea horizontal.

    Nota: el subrayado no viene explicitamente en el texto extraido de PDF;
    aqui inferimos a partir de vectores (drawings) cerca del borde inferior del span.
    """

    if not segs or not span_bbox or len(span_bbox) != 4:
        return False

    x0, y0, x1, y1 = (float(span_bbox[0]), float(span_bbox[1]), float(span_bbox[2]), float(span_bbox[3]))
    width = max(0.0, x1 - x0)
    if width <= 0.0:
        return False

    # Tolerancias: el subrayado suele estar muy cerca del borde inferior.
    tol_y = max(1.0, float(span_size) * 0.15)
    y_min = y1 - tol_y
    y_max = y1 + tol_y

    for sx0, sx1, sy in segs:
        if sy < y_min or sy > y_max:
            continue

        overlap = min(x1, sx1) - max(x0, sx0)
        if overlap <= 0:
            continue

        if (overlap / width) >= 0.6:
            return True

    return False


def extract_text_style_signals(page: fitz.Page, *, max_span_samples: int = 200) -> dict:
    """Extrae info de estilo (tamano fuente, negrita/cursiva/subrayado).

    - Negrita/cursiva: via flags de PyMuPDF + fallback por nombre de fuente.
    - Subrayado: best-effort detectando lineas horizontales bajo el bbox del span.

    Devuelve un resumen agregable y una muestra acotada de spans.
    """

    text_dict = page.get_text("dict") or {}
    blocks = text_dict.get("blocks", []) or []

    spans_all: List[dict] = []
    size_counts: Counter = Counter()
    font_counts: Counter = Counter()
    bold_count = 0
    italic_count = 0

    for b in blocks:
        for line in (b.get("lines", []) or []):
            for span in (line.get("spans", []) or []):
                font = str(span.get("font") or "")
                size = float(span.get("size") or 0.0)
                flags = int(span.get("flags") or 0)
                color = span.get("color")
                bbox = span.get("bbox")
                text = str(span.get("text") or "")

                is_bold = _infer_bold(span)
                is_italic = _infer_italic(span)

                if is_bold:
                    bold_count += 1
                if is_italic:
                    italic_count += 1

                size_key = round(size, 1)
                if size_key > 0:
                    size_counts[size_key] += 1
                if font:
                    font_counts[font] += 1

                spans_all.append(
                    {
                        "text": text[:120],
                        "size": size,
                        "font": font,
                        "flags": flags,
                        "color": color,
                        "bbox": bbox,
                        "bold": is_bold,
                        "italic": is_italic,
                    }
                )

    n_spans = len(spans_all)
    if n_spans == 0:
        return {
            "n_spans": 0,
            "bold_spans": 0,
            "italic_spans": 0,
            "underline_spans": 0,
            "top_font_sizes": [],
            "top_fonts": [],
            "span_style_samples": [],
            "underline_detection": {"method": "drawings_horizontal_lines", "note": "no_spans"},
        }

    # Downsample para evitar JSON enormes.
    if n_spans <= max_span_samples:
        sampled = spans_all
    else:
        step = max(1, n_spans // max_span_samples)
        sampled = spans_all[::step][:max_span_samples]

    # Subrayado (best-effort) basado en drawings.
    segs = _horizontal_line_segments(page)
    underline_count = 0
    for s in sampled:
        bbox = s.get("bbox")
        size = float(s.get("size") or 0.0)
        under = _span_is_underlined(bbox, size, segs) if bbox else False
        s["underline"] = under
        if under:
            underline_count += 1

    top_font_sizes = [[str(sz), cnt] for sz, cnt in size_counts.most_common(15)]
    top_fonts = [[font, cnt] for font, cnt in font_counts.most_common(15)]

    return {
        "n_spans": n_spans,
        "bold_spans": bold_count,
        "italic_spans": italic_count,
        # Ojo: underline_count se calcula sobre la muestra (no sobre todos los spans).
        "underline_spans": underline_count,
        "top_font_sizes": top_font_sizes,
        "top_fonts": top_fonts,
        "span_style_samples": sampled,
        "underline_detection": {
            "method": "drawings_horizontal_lines",
            "note": "best_effort; underline is inferred and may be false-positive/false-negative",
            "n_horizontal_segments": len(segs),
            "sampled_spans": len(sampled),
        },
    }


def compute_raw_signals(
    page: fitz.Page,
    tables: List[List[List[str]]],
    tables_extraction_meta: Optional[dict] = None,
    *,
    bins: int = 20,
    cluster_gap: float = 40.0,
) -> dict:
    """Genera senales neutrales/observables para uso posterior (sin logica derivada)."""

    words = page.get_text("words") or []
    words_with_geometry = [list(w) for w in words] if words else []
    page_width = page.rect.width or 1.0
    page_height = page.rect.height or 1.0

    norm_tokens = _tokenize_words(words) if words else []

    x_positions = [w[0] for w in words] if words else []
    y_positions = [w[1] for w in words] if words else []

    word_x_histogram = _histogram(x_positions, bins=bins, span=page_width)
    word_y_histogram = _histogram(y_positions, bins=bins, span=page_height)
    word_x_clusters = _clusters_by_gap(x_positions, gap=cluster_gap)

    top_n = 30
    token_counts = Counter(norm_tokens)
    top_tokens = [[tok, cnt] for tok, cnt in token_counts.most_common(top_n)]

    ngrams = []
    for i in range(len(norm_tokens) - 1):
        ngrams.append(f"{norm_tokens[i]} {norm_tokens[i+1]}")
    ng_counts = Counter(ngrams)
    token_ngrams = [[ng, cnt] for ng, cnt in ng_counts.most_common(top_n)]

    drawings = page.get_drawings() or []
    drawings_items = 0
    for d in drawings:
        drawings_items += len(d.get("items", []) or [])

    n_tables = len(tables)
    tables_shapes: List[List[int]] = []
    max_rows = 0
    max_cols = 0
    header_row_samples: List[str] = []
    for table in tables:
        rows = len(table)
        cols = max((len(r) for r in table), default=0)
        tables_shapes.append([rows, cols])
        max_rows = max(max_rows, rows)
        max_cols = max(max_cols, cols)
        if rows > 0:
            limit = min(2, rows)
            for r in table[:limit]:
                header_row_samples.append(" | ".join(str(c) for c in r))

    text_style = extract_text_style_signals(page)

    return {
        "words": words_with_geometry,
        "word_x_clusters": word_x_clusters,
        "word_x_histogram": word_x_histogram,
        "word_y_histogram": word_y_histogram,
        "top_tokens": top_tokens,
        "token_ngrams": token_ngrams,
        "text_style": text_style,
        "drawings_stats": {
            "n_drawings": len(drawings),
            "n_items": drawings_items,
        },
        "tables_stats": {
            "n_tables": n_tables,
            "tables_shapes": tables_shapes,
            "max_rows": max_rows,
            "max_cols": max_cols,
            "header_row_samples": header_row_samples,
            "camelot_flavor": (tables_extraction_meta or {}).get("flavor"),
            "camelot_status": (tables_extraction_meta or {}).get("status"),
            "camelot_errors": (tables_extraction_meta or {}).get("errors", []),
        },
    }


def _extract_tables(pdf_path: Path, page_number: int) -> tuple[List[List[List[str]]], dict]:
    """Extrae tablas de una pagina con Camelot (lattice y stream) y reporta metadatos."""

    page_str = str(page_number)
    tables: List[List[List[str]]] = []
    chosen_flavor: Optional[str] = None
    errors: List[str] = []

    for flavor in ("lattice", "stream"):
        try:
            parsed = camelot.read_pdf(str(pdf_path), pages=page_str, flavor=flavor)
        except Exception as exc:
            msg = str(exc).strip() or exc.__class__.__name__
            errors.append(msg[:200])
            continue

        for table in parsed:
            tables.append(table.df.astype(str).values.tolist())

        if tables:
            chosen_flavor = flavor
            break

    if tables:
        status = "ok"
    elif errors:
        status = "error"
    else:
        status = "empty"

    meta = {
        "status": status,
        "flavor": chosen_flavor,
        "errors": errors,
    }
    return tables, meta


def extract_pdf_pages(pdf_path: str | Path, output_dir: Optional[str | Path] = None) -> List[PageExtraction]:
    """Procesa todas las paginas del PDF y guarda un JSON por pagina."""

    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"No se encuentra el PDF en {pdf_path}")

    output_path = Path(output_dir) if output_dir else pdf_path.with_suffix("").parent / "salida_pdf_json"
    output_path.mkdir(parents=True, exist_ok=True)

    results: List[PageExtraction] = []

    with fitz.open(pdf_path) as doc:
        for idx, page in enumerate(doc, start=1):
            needs_ocr = page_needs_ocr(page)
            features = extract_layout_features(page)

            text_content = page.get_text("text") if not needs_ocr else ""
            if not needs_ocr:
                tables_content, tables_meta = _extract_tables(pdf_path, idx)
            else:
                tables_content, tables_meta = [], {"status": "skipped", "flavor": None, "errors": []}

            raw_signals = compute_raw_signals(page, tables_content, tables_meta)

            page_data = PageExtraction(
                page_number=idx,
                needs_ocr=needs_ocr,
                text=text_content,
                tables=tables_content,
                features=features,
                raw_signals=raw_signals,
                meta={
                    "width": page.rect.width,
                    "height": page.rect.height,
                },
            )

            json_path = output_path / f"page_{idx:03}.json"
            json_path.write_text(json.dumps(asdict(page_data), ensure_ascii=False, indent=2), encoding="utf-8")
            results.append(page_data)

    return results


def ejemplo_ejecucion():
    """Ejemplo basico sobre C:\\Users\\manue\\Documents\\procesaCatalogo\\prueba.pdf."""

    pdf_entrada = Path(r"C:\\Users\\manue\\Documents\\procesaCatalogo\\prueba.pdf")
    extras = extract_pdf_pages(pdf_entrada)
    print(f"Paginas procesadas: {len(extras)}. JSON en {pdf_entrada.parent / 'salida_pdf_json'}")


if __name__ == "__main__":
    ejemplo_ejecucion()
