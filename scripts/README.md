# Scripts de Utilidad

Colección de scripts auxiliares para diagnóstico, validación y análisis del sistema de extracción IDML.

---

## 📁 Estructura

### `debug/` - Scripts de Diagnóstico (14 scripts)
Scripts creados durante la resolución del **Error #3: EPS de plataforma no extraídos** (13 Feb 2026).

**Propósito:** Investigar por qué los identificadores de plataforma (ABDEF) no se extraían del IDML.

Principales scripts:
- `debug_page20_missing_abdef.py` - Análisis de elementos faltantes en página específica
- `debug_masterspreads_applied.py` - Diagnóstico de elementos a nivel de Spread
- `debug_rectangle_page_assignment.py` - Pruebas de asignación con diferentes márgenes
- `debug_coord_filtering.py` - Validación de filtros de coordenadas
- `debug_links_distribution.py` - Distribución de Links por spread
- `debug_page_names*.py` - Extracción de atributos Name de páginas

**Resultado:** Identificación de la causa raíz (margin=50 insuficiente) y fix aplicado (margin=800).

---

### `validation/` - Scripts de Validación (6 scripts)
Scripts para verificar la correctitud de los datos extraídos.

- `verify_page_number_format.py` - Valida formato `capítulo.página` en todos los JSON
- `verify_page1.py` / `verify_page20.py` - Verificación rápida de contenido específico
- `verify_page_numbers.py` - Inspección de formato page_number
- `verify_output.py` - Validación general de estructura JSON
- `verify_screenshot_modules.py` - Comparación con capturas de InDesign

### `ui_snapshot.py` - Capturas UI reutilizables
Genera capturas completas y recortes de zonas clave de UIs locales, pensado para dashboards Gradio y revisiones visuales iterativas.

**Uso típico:**
```bash
.venv\Scripts\python.exe scripts/ui_snapshot.py --scenario tracking-pieza --barcode 60710000101
```

**Uso típico:**
```bash
python scripts/validation/verify_page_number_format.py
```

---

### `analysis/` - Scripts de Análisis (6 scripts)
Herramientas para explorar y analizar la estructura IDML y resultados extraídos.

- `list_abdef_per_page.py` - Conteo de identificadores ABDEF por página (útil para detectar asimetrías)
- `find_indesign_page20.py` - Mapeo entre números de página InDesign y archivos JSON
- `inspect_idml.py` - Exploración de estructura interna de archivos IDML
- `test_eps.py` - Análisis de distribución de archivos EPS extraídos
- `test_story.py` - Inspección de Stories y TextFrames
- `simple_test.py` - Pruebas básicas de funcionalidad

**Uso típico:**
```bash
python scripts/analysis/list_abdef_per_page.py
```

---

## 🔧 Mantenimiento

Estos scripts son **herramientas de diagnóstico** conservadas para referencia futura. No forman parte del pipeline principal de extracción.

**Tests automatizados oficiales:** `tests/test_fase1_graphics_extraction.py`

---

**Fecha creación carpeta:** 13 de Febrero de 2026
