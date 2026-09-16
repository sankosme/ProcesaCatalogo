"""Resuelve una etiqueta de pagina del catalogo CT25 y la renderiza a PNG."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Union


DEFAULT_PDF_PATH = Path(r"C:\Catalogo\CT25_completo_matrices con codigo.pdf")
DEFAULT_SCALE = 2.0


def _json_dumps(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _base_response(
    page_label: Optional[str],
    pdf_path: Union[str, Path],
    output_dir: Optional[Union[str, Path]],
) -> Dict[str, Any]:
    return {
        "ok": True,
        "domain": "catalogo",
        "command": "render-page",
        "query": {
            "page_label": page_label,
            "pdf_path": str(pdf_path),
            "output_dir": str(output_dir) if output_dir is not None else None,
        },
        "source_order": ["catalogo_pdf_ct25"],
        "sources_used": [],
        "count": 0,
        "results": [],
        "paths": [],
        "warnings": [],
        "error": None,
    }


def _fail(response: Dict[str, Any], warning: str, error: str) -> Dict[str, Any]:
    response["ok"] = False
    response["warnings"].append(warning)
    response["error"] = error
    return response


def _safe_filename(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-._")
    return normalized or "catalogo"


def _render_path(pdf_path: Path, page_label: str, page_index: int, output_dir: Path) -> Path:
    stat = pdf_path.stat()
    fingerprint_source = "|".join(
        (
            str(pdf_path.resolve()),
            str(stat.st_size),
            str(stat.st_mtime_ns),
            page_label,
            str(page_index),
            str(DEFAULT_SCALE),
        )
    )
    fingerprint = hashlib.sha256(fingerprint_source.encode("utf-8")).hexdigest()[:12]
    pdf_name = _safe_filename(pdf_path.stem)
    label_name = _safe_filename(page_label)
    return output_dir / f"{pdf_name}__{label_name}__p{page_index + 1}__{fingerprint}.png"


def resolve_catalog_page(
    page_label: str,
    pdf_path: Union[str, Path] = DEFAULT_PDF_PATH,
    output_dir: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Devuelve una pagina renderizada cuando la etiqueta existe una sola vez."""

    label = str(page_label or "").strip()
    pdf = Path(pdf_path).expanduser()
    destination = (
        Path(output_dir).expanduser()
        if output_dir is not None
        else Path(tempfile.gettempdir()) / "Santos" / "CatalogoPdf"
    )
    response = _base_response(label, pdf, destination)

    if not label:
        return _fail(response, "invalid_page_label", "La etiqueta de pagina no puede estar vacia.")

    if not pdf.is_file():
        return _fail(response, "pdf_not_found", f"No existe el PDF: {pdf}")

    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        try:
            import fitz  # type: ignore
        except ImportError as exc:
            return _fail(
                response,
                "missing_dependency:pymupdf",
                f"No se puede importar PyMuPDF: {exc}",
            )

    document = None
    try:
        document = fitz.open(str(pdf))
        response["sources_used"] = [str(pdf.resolve())]
        stat = pdf.stat()
        response["document"] = {
            "path": str(pdf.resolve()),
            "size_bytes": stat.st_size,
            "modified_at_utc": datetime.fromtimestamp(
                stat.st_mtime, tz=timezone.utc
            ).isoformat(),
            "page_count": document.page_count,
        }

        matching_indexes = [
            page_index
            for page_index in range(document.page_count)
            if str(document.load_page(page_index).get_label() or "").strip() == label
        ]
        response["count"] = len(matching_indexes)

        if not matching_indexes:
            response["warnings"].append("page_label_not_found")
            return response

        if len(matching_indexes) > 1:
            response["results"] = [
                {
                    "page_label": label,
                    "pdf_page_number": page_index + 1,
                    "image_path": None,
                }
                for page_index in matching_indexes
            ]
            return _fail(
                response,
                "ambiguous_page_label",
                f"La etiqueta {label!r} aparece {len(matching_indexes)} veces.",
            )

        page_index = matching_indexes[0]
        destination.mkdir(parents=True, exist_ok=True)
        image_path = _render_path(pdf, label, page_index, destination)
        reused = image_path.is_file()

        if not reused:
            page = document.load_page(page_index)
            pixmap = page.get_pixmap(
                matrix=fitz.Matrix(DEFAULT_SCALE, DEFAULT_SCALE),
                alpha=False,
            )
            png_bytes = pixmap.tobytes("png")
            try:
                with image_path.open("xb") as stream:
                    stream.write(png_bytes)
            except FileExistsError:
                reused = True

        resolved_image = str(image_path.resolve())
        response["results"] = [
            {
                "page_label": label,
                "pdf_page_number": page_index + 1,
                "image_path": resolved_image,
                "render_scale": DEFAULT_SCALE,
                "reused": reused,
            }
        ]
        response["paths"] = [resolved_image]
        return response
    except Exception as exc:
        return _fail(response, "pdf_render_failed", f"No se pudo procesar el PDF: {exc}")
    finally:
        if document is not None:
            document.close()


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # pragma: no cover - integracion argparse
        response = _base_response(None, DEFAULT_PDF_PATH, None)
        _fail(response, f"argument_error:{message}", message)
        print(_json_dumps(response))
        raise SystemExit(2)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = JsonArgumentParser(description="Renderiza una pagina etiquetada del catalogo CT25")
    parser.add_argument("--page-label", required=True, help="Etiqueta exacta, por ejemplo 4.23")
    parser.add_argument("--pdf-path", default=str(DEFAULT_PDF_PATH), help="Ruta del PDF CT25")
    parser.add_argument("--output-dir", default=None, help="Directorio alternativo para el PNG")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_args(argv)
    response = resolve_catalog_page(
        page_label=args.page_label,
        pdf_path=args.pdf_path,
        output_dir=args.output_dir,
    )
    print(_json_dumps(response))
    raise SystemExit(0 if response["ok"] else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
