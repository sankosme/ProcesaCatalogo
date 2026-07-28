"""
Capturas visuales reutilizables para UIs locales.

Uso rapido:
    .\\.venv\\Scripts\\python.exe scripts/ui_snapshot.py --scenario tracking-pieza --barcode 60710000101

Ejemplos:
    .\\.venv\\Scripts\\python.exe scripts/ui_snapshot.py --url http://127.0.0.1:7860
    .\\.venv\\Scripts\\python.exe scripts/ui_snapshot.py --scenario tracking-pieza --barcode 60710000101 --headed
    .\\.venv\\Scripts\\python.exe scripts/ui_snapshot.py --scenario tracking-referencia --reference 26-11-415-2
    .\\.venv\\Scripts\\python.exe scripts/ui_snapshot.py --selector-shot topbar=.tracking-topbar
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright
except ImportError as exc:  # pragma: no cover - runtime guard
    raise SystemExit(
        "Playwright no esta instalado en la .venv. Ejecuta:\n"
        "  .\\.venv\\Scripts\\python.exe -m pip install playwright\n"
    ) from exc


DEFAULT_URL = "http://127.0.0.1:7860"
DEFAULT_OUTPUT_ROOT = Path("output/.cache/ui_snapshots")


@dataclass(frozen=True)
class ShotSpec:
    name: str
    mode: str
    value: str


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return cleaned or "snapshot"


def _parse_shot_specs(values: Sequence[str], mode: str) -> List[ShotSpec]:
    specs: List[ShotSpec] = []
    for raw in values:
        if "=" not in raw:
            raise SystemExit(f"Formato invalido para captura '{raw}'. Usa nombre=valor.")
        name, value = raw.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not name or not value:
            raise SystemExit(f"Formato invalido para captura '{raw}'. Usa nombre=valor.")
        specs.append(ShotSpec(name=name, mode=mode, value=value))
    return specs


def _scenario_tracking_pieza(page: Page, barcode: str, wait_ms: int) -> List[ShotSpec]:
    if not barcode:
        raise SystemExit("El escenario 'tracking-pieza' requiere --barcode.")

    input_box = page.locator("textarea[placeholder*='60710000101']").first
    input_box.wait_for(state="visible", timeout=15_000)
    input_box.fill(barcode)
    page.get_by_role("button", name="Buscar pieza").click()

    page.locator(".tracking-topbar").first.wait_for(state="visible", timeout=20_000)
    page.wait_for_timeout(wait_ms)

    return [
        ShotSpec("tracking-topbar", "selector", ".tracking-topbar:not(.pedido-topbar)"),
        ShotSpec("pedido-head", "selector", ".pedido-topbar"),
        ShotSpec("pedido-card", "heading-card", "Pedido / mueble asociado"),
        ShotSpec("eps-card", "selector", ".block:has(.viewer-status)"),
        ShotSpec("tracking-table-card", "heading-card", "Registro Piezas Bremas"),
        ShotSpec("prensas-table-card", "heading-card", "Registro Muebles Prensas"),
    ]


def _scenario_tracking_referencia(page: Page, reference: str, wait_ms: int) -> List[ShotSpec]:
    if not reference:
        raise SystemExit("El escenario 'tracking-referencia' requiere --reference.")

    input_box = page.locator("#tracking-piece-input textarea, #tracking-piece-input input").first
    input_box.wait_for(state="visible", timeout=15_000)
    input_box.fill(reference)
    page.get_by_role("button", name="Buscar pieza").click()

    page.locator("#tracking-reference-modal.open").wait_for(state="visible", timeout=20_000)
    page.wait_for_timeout(wait_ms)

    return [
        ShotSpec("reference-topbar", "selector", ".tracking-status"),
        ShotSpec("reference-modal", "selector", "#tracking-reference-modal.open .tracking-reference-modal-panel"),
        ShotSpec(
            "reference-doors",
            "selector",
            "#tracking-reference-modal.open .tracking-reference-section:first-of-type",
        ),
        ShotSpec(
            "reference-pieces",
            "selector",
            "#tracking-reference-modal.open .tracking-reference-section:last-of-type",
        ),
    ]


def _wait_for_dashboard_ready(page: Page, scenario: str) -> None:
    if scenario in {"tracking-pieza", "tracking-referencia"}:
        page.locator("textarea[placeholder*='60710000101']").first.wait_for(state="visible", timeout=20_000)
        page.get_by_role("button", name="Buscar pieza").wait_for(state="visible", timeout=20_000)
        return
    ready_selectors = [
        ".stApp",
        "[data-testid='stAppViewContainer']",
        "main",
        "body",
    ]
    for selector in ready_selectors:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="visible", timeout=10_000)
            return
        except PlaywrightTimeoutError:
            continue
    raise PlaywrightTimeoutError("No encontre un contenedor visible para la UI.")


def _locator_for_heading_card(page: Page, heading_text: str):
    escaped = json.dumps(heading_text)
    return page.locator(
        "xpath="
        f"//*[self::h1 or self::h2 or self::h3][normalize-space()={escaped}]"
        "/ancestor::div[contains(concat(' ', normalize-space(@class), ' '), ' block ')][1]"
    ).first


def _ensure_locator(page: Page, spec: ShotSpec):
    if spec.mode == "selector":
        return page.locator(spec.value).first
    if spec.mode == "heading-card":
        return _locator_for_heading_card(page, spec.value).first
    raise ValueError(f"Modo no soportado: {spec.mode}")


def _take_element_shot(page: Page, spec: ShotSpec, output_dir: Path) -> Optional[Path]:
    locator = _ensure_locator(page, spec)
    if locator.count() == 0:
        print(f"[skip] No encontre '{spec.value}' para {spec.name}", file=sys.stderr)
        return None
    locator.scroll_into_view_if_needed(timeout=10_000)
    locator.wait_for(state="visible", timeout=10_000)
    target = output_dir / f"{_slugify(spec.name)}.png"
    locator.screenshot(path=str(target))
    return target


def _launch_browser(playwright, channel: str, headed: bool):
    browser_type = playwright.chromium
    launch_kwargs = {
        "headless": not headed,
        "channel": channel,
    }
    return browser_type.launch(**launch_kwargs)


def _write_manifest(
    output_dir: Path,
    *,
    url: str,
    scenario: str,
    barcode: str,
    reference: str,
    viewport_width: int,
    viewport_height: int,
    shots: Iterable[Path],
) -> None:
    manifest = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "url": url,
        "scenario": scenario,
        "barcode": barcode,
        "reference": reference,
        "viewport": {"width": viewport_width, "height": viewport_height},
        "shots": [str(path) for path in shots],
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capturas UI reutilizables para dashboards locales")
    parser.add_argument("--url", default=DEFAULT_URL, help="URL base del dashboard")
    parser.add_argument(
        "--scenario",
        default="tracking-pieza",
        choices=["tracking-pieza", "tracking-referencia", "none"],
        help="Escenario automatizado a ejecutar antes de capturar",
    )
    parser.add_argument("--barcode", default="", help="Codigo de barras a consultar en tracking-pieza")
    parser.add_argument("--reference", default="", help="Referencia a consultar en tracking-referencia")
    parser.add_argument("--browser-channel", default="msedge", help="Canal Chromium local (msedge, chrome, ...)")
    parser.add_argument("--headed", action="store_true", help="Muestra el navegador durante la captura")
    parser.add_argument("--wait-ms", type=int, default=1200, help="Espera extra tras cada accion principal")
    parser.add_argument("--viewport-width", type=int, default=1840, help="Ancho de viewport")
    parser.add_argument("--viewport-height", type=int, default=960, help="Alto de viewport")
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT), help="Carpeta raiz de salida")
    parser.add_argument(
        "--selector-shot",
        action="append",
        default=[],
        help="Captura adicional por selector CSS en formato nombre=selector",
    )
    parser.add_argument(
        "--heading-shot",
        action="append",
        default=[],
        help="Captura adicional del contenedor .card que contiene un encabezado, en formato nombre=texto cabecera",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_root = Path(args.output_root)
    output_dir = output_root / datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)

    shot_specs = _parse_shot_specs(args.selector_shot, "selector")
    shot_specs.extend(_parse_shot_specs(args.heading_shot, "heading-card"))

    created_paths: List[Path] = []

    with sync_playwright() as playwright:
        try:
            browser = _launch_browser(playwright, args.browser_channel, args.headed)
        except PlaywrightError as exc:
            raise SystemExit(
                "No pude abrir el navegador local. "
                f"Canal probado: {args.browser_channel}. Error: {exc}"
            ) from exc

        try:
            page = browser.new_page(viewport={"width": args.viewport_width, "height": args.viewport_height})
            page.goto(args.url, wait_until="domcontentloaded", timeout=20_000)
            _wait_for_dashboard_ready(page, args.scenario)
            page.wait_for_timeout(args.wait_ms)

            if args.scenario == "tracking-pieza":
                shot_specs.extend(_scenario_tracking_pieza(page, args.barcode, args.wait_ms))
            if args.scenario == "tracking-referencia":
                shot_specs.extend(_scenario_tracking_referencia(page, args.reference, args.wait_ms))

            full_page_path = output_dir / "full-page.png"
            page.screenshot(path=str(full_page_path), full_page=True)
            created_paths.append(full_page_path)

            for spec in shot_specs:
                shot_path = _take_element_shot(page, spec, output_dir)
                if shot_path:
                    created_paths.append(shot_path)
        except PlaywrightTimeoutError as exc:
            raise SystemExit(f"Timeout interactuando con la UI: {exc}") from exc
        finally:
            browser.close()

    _write_manifest(
        output_dir,
        url=args.url,
        scenario=args.scenario,
        barcode=args.barcode,
        reference=args.reference,
        viewport_width=args.viewport_width,
        viewport_height=args.viewport_height,
        shots=created_paths,
    )

    print(f"Capturas guardadas en: {output_dir}")
    for path in created_paths:
        print(f" - {path}")


if __name__ == "__main__":
    main()
