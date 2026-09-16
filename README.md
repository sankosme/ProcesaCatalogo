# procesaCatalogo

Pipeline y herramientas locales para extraer, normalizar y consultar el catalogo
tecnico de producto a partir de documentos IDML.

## Flujo principal

1. `run_fase1.py` extrae paginas y trazabilidad desde `ficheros_idml` hacia `output/fase1`.
2. `run_fase2.py` genera informacion semantica por lote en `output/fase2`.
3. `run_fase3.py` consolida modulos, referencias, contexto e indices en `output/fase3`.

Las carpetas de salida son generadas. No deben editarse manualmente ni regenerarse
con politica `overwrite` sin revisar antes el alcance.

## Preparacion y tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Las pruebas se ejecutan por area porque la coleccion global incluye pruebas legacy
dependientes de artefactos locales. Para catalogo, consultas y acceso visual:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_catalogo_pdf_resolver.py tests\test_query_fase3.py tests\test_catalogo_wrapper.py tests\test_fase3.py -q
```

Para validar los IDML sin generar salidas:

```powershell
python run_fase1.py --validate-only
```

## Consultar el catalogo

El punto de entrada recomendado es el orquestador JSON:

```powershell
python tools\empresa_llm\empresa_cli.py catalogo search --dataset auto --text "portafregadero" --limit 10
python tools\empresa_llm\empresa_cli.py catalogo lookup --kind id_modulo --value 2760
python tools\empresa_llm\empresa_cli.py catalogo get --doc-key "<doc_key>"
```

La consulta prioriza la KB normalizada de `Programacion\Data` y utiliza Fase 3
como fallback. El contrato y los comandos completos están en
[`tools/catalogo_llm/README.md`](tools/catalogo_llm/README.md).

## Contraste visual con el CT25

Los registros del catalogo contienen etiquetas como `4.23`. Para abrir la pagina
equivalente del PDF físico:

```powershell
python tools\catalogo_llm\catalogo_pdf_resolver.py --page-label "4.23"
```

El resolver:

- usa por defecto `C:\Catalogo\CT25_completo_matrices con codigo.pdf`;
- busca la etiqueta interna exacta, no un desplazamiento calculado;
- renderiza un PNG solo cuando existe una coincidencia unica;
- devuelve la ruta y la pagina fisica mediante JSON;
- reutiliza el render sin sobrescribirlo.

La imagen pertenece al CT25. Si el dato consultado procede de `col26`, `C2` u
otra revision posterior, debe tratarse como comparacion historica.

## Estructura relevante

- `src/core/`: implementacion del pipeline.
- `tools/`: wrappers y utilidades reutilizables.
- `tests/`: pruebas automatizadas.
- `output/fase3/`: consolidado operativo e indices de consulta.
- `scripts/apisantos_barcode_cli/`: utilidad auxiliar .NET 8.

Las instrucciones operativas para Codex están en [`AGENTS.md`](AGENTS.md).
