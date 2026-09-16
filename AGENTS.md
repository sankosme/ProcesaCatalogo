# AGENTS.md

## Repository purpose

- Extrae el catalogo tecnico desde IDML, lo normaliza por fases y ofrece consultas JSON para LLMs y herramientas internas.
- El `AGENTS.md` de `D:\resilio\dropbox\Programacion` tambien aplica; este fichero concreta las reglas del proyecto.

## Technology stack

- Python para el pipeline, wrappers, consultas y tests con `pytest`.
- PyMuPDF para renderizar paginas concretas del PDF CT25.
- .NET 8 solo en utilidades acotadas bajo `scripts/`, como `ApiSantosBarcodeCli`.

## Solution and project structure

- `run_fase1.py`, `run_fase2.py`, `run_fase3.py`: entrypoints del pipeline IDML -> lotes semanticos -> consolidado global.
- `src/core/`: implementacion de las tres fases y QA.
- `tools/empresa_llm/empresa_cli.py`: orquestador JSON preferente.
- `tools/catalogo_llm/`: consultas de catalogo y acceso visual al CT25.
- `query_fase3.py` y `query_mueble_contexto.py`: consultas locales de detalle.
- `tests/`: pruebas Python del pipeline y wrappers.
- `output/`, `artifacts/`, `bin/` y `obj/`: resultados o artefactos generados; no son codigo fuente.

## Build, run and test commands

- Preparar entorno: `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`.
- Ejecuta tests dirigidos a la zona modificada; no uses la coleccion global como unica validacion.
- Suite de consulta y acceso visual: `.\.venv\Scripts\python.exe -m pytest tests\test_catalogo_pdf_resolver.py tests\test_query_fase3.py tests\test_catalogo_wrapper.py tests\test_fase3.py -q`.
- Validar IDML sin procesar: `python run_fase1.py --validate-only`.
- Ejecutar una fase solo cuando la tarea lo requiera: `python run_fase1.py`, `python run_fase2.py`, `python run_fase3.py`.
- Consultar catalogo: `python tools\empresa_llm\empresa_cli.py catalogo lookup --kind id_modulo --value 1115`.
- Renderizar una pagina CT25: `python tools\catalogo_llm\catalogo_pdf_resolver.py --page-label "4.23"`.

## Architecture notes

- La KB normalizada en `Programacion\Data\conocimiento_empresa\catalogo\datos` es la fuente de consulta prioritaria; Fase 3 es el fallback de detalle.
- Fase 1 conserva trazabilidad de pagina IDML; Fase 2 extrae estructura semantica por lote; Fase 3 consolida e indexa los lotes.
- `page_numbers` guarda etiquetas de catalogo como `4.23`, no posiciones fisicas del PDF.
- `catalogo_pdf_resolver.py` busca la etiqueta interna exacta, renderiza solo una coincidencia unica y devuelve JSON. El PDF no se modifica.
- El resolver visual soporta actualmente solo CT25. Una pagina CT25 frente a datos `col26`, `C2` u otra revision es comparacion historica, no validacion de esa revision.

## Data access and persistence

- Para catalogo, conocimiento, inventario o registro usa `empresa_cli.py`; no leas directamente las fuentes de `Programacion\Data` si el wrapper puede responder.
- Trata siempre la salida del orquestador como JSON y revisa `ok`, `domain`, `command`, `query`, `sources_used`, `count`, `results` y `warnings`.
- Los artefactos operativos de Fase 3 viven en `output/fase3`; no edites sus JSON manualmente.
- El PDF local CT25 por defecto es `C:\Catalogo\CT25_completo_matrices con codigo.pdf`; no lo copies al repo.

## Coding conventions

- Mantener cambios pequenos y coherentes con los patrones existentes.
- Conservar UTF-8 y contratos JSON estables.
- Separar tests automatizados de smoke real sobre datos, PDF o servicios internos.
- No convertir coincidencias de texto o imagenes aisladas en reglas generales de catalogo.

## Safe change rules for Codex

- Inspeccionar primero la zona minima y preservar cambios locales ajenos.
- No regenerar Fase 1/2/3 salvo peticion explicita: puede reemplazar grandes conjuntos de artefactos.
- No usar `--if-exists overwrite` ni borrar salidas sin mostrar antes el alcance y obtener confirmacion destructiva especifica.
- Si una consulta devuelve varios `doc_key`, no elegir uno sin evidencia suficiente.
- Tras cambios, ejecutar tests dirigidos; para cambios de pipeline, ampliar la validacion a la fase afectada.
- Registrar cambios tecnicos o validaciones relevantes mediante `registro-actividad`.

## Files and folders to avoid

- `.git/`, `.venv/`, `.pytest_cache/`, `__pycache__/`, `bin/`, `obj/`.
- `output/.cache/`, `artifacts/tmp/` y otros renders o sondas temporales.
- Binarios, PDF e IDML salvo que la tarea requiera inspeccionarlos expresamente.

## Needs review

- No existe todavia una asociacion formal entre cada `source_idml` y una edicion fisica de catalogo.
- El acceso visual a futuros CT26 u otros PDFs requiere decidir su ubicacion y politica de versionado antes de implementarlo.
- La coleccion global `pytest -q` no es autosuficiente: incluye pruebas legacy que esperan `output/json_fase1`, un script de analisis que requiere un IDML antiguo y suites de `tools/tests` con otro contexto de importacion.
