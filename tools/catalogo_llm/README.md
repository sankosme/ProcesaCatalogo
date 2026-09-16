# Catalogo LLM Wrapper

Este directorio contiene la interfaz recomendada para que un LLM externo consulte el catalogo tecnico sin leer todo el repo ni inferir reglas.

## Punto de entrada

Ejecutar desde la raiz del repo:

```powershell
python tools\catalogo_llm\catalogo_wrapper.py <comando> [opciones]
```

Tambien puede consultarse desde el orquestador comun:

```powershell
python tools\empresa_llm\empresa_cli.py catalogo <comando> [opciones]
```

Tambien queda disponible el shim historico:

```powershell
python catalogo_wrapper.py <comando> [opciones]
```

La salida siempre es JSON. El consumidor debe leer `ok`, `domain`, `count`, `results` y `warnings`.

## Fuentes

Orden de consulta:

1. `D:\resilio\dropbox\Programacion\Data\conocimiento_empresa\catalogo\datos`
2. `D:\resilio\dropbox\Programacion\procesaCatalogo\output\fase3`

La KB normalizada es la fuente por defecto porque esta preparada para consulta y no expone precios ni grupos de precio. Fase3 se usa como fallback cuando no hay resultados en la KB.

SQL no esta activo en v1. Si se pasa `--include-sql`, el wrapper devuelve el warning `sql_not_available_in_v1`.

## Contrato JSON

Forma comun:

```json
{
  "ok": true,
  "command": "search",
  "domain": "catalogo",
  "query": {},
  "source_order": ["kb_normalizada", "fase3"],
  "sources_used": ["kb_normalizada"],
  "count": 1,
  "results": [],
  "warnings": []
}
```

Cada resultado incluye:

```json
{
  "source": "kb_normalizada",
  "dataset": "modulos",
  "doc_key": "...",
  "lote": "...",
  "source_idml": "...",
  "page_numbers": ["..."],
  "page_number": null,
  "record": {}
}
```

Regla para el LLM: usar siempre la trazabilidad disponible (`doc_key`, `lote`, `source_idml`, `page_numbers` o `page_number`) al explicar una respuesta.

## Comandos

### search

Busqueda textual y filtrada sobre datasets.

Datasets:

- `auto`
- `modulos`
- `referencias`
- `componentes`
- `variantes`
- `contextos`

Ejemplos:

```powershell
python tools\catalogo_llm\catalogo_wrapper.py search --dataset modulos --text portafregadero --limit 5
python tools\catalogo_llm\catalogo_wrapper.py search --dataset contextos --text "variantes incompatibles" --limit 5
python tools\catalogo_llm\catalogo_wrapper.py search --dataset modulos --tipo-principal columna --height-family H204 --limit 10
```

Filtros utiles:

- `--id-modulo 1115`
- `--tipo-principal bajo`
- `--semantic-tag gavetero`
- `--mecanismo gaveta`
- `--height-family H84`
- `--context-tipo limitaciones`
- `--referencia "BF 45 84 GSC"`
- `--variante V-62`
- `--lote "..."`
- `--source-idml "..."`

### lookup

Resolver claves frecuentes.

```powershell
python tools\catalogo_llm\catalogo_wrapper.py lookup --kind id_modulo --value 1115
python tools\catalogo_llm\catalogo_wrapper.py lookup --kind referencia --value "BF 45 84 GSC"
python tools\catalogo_llm\catalogo_wrapper.py lookup --kind variante --value V-62
python tools\catalogo_llm\catalogo_wrapper.py lookup --kind context_tipo --value limitaciones
```

Kinds disponibles:

- `id_modulo`
- `referencia`
- `tipo_principal`
- `semantic_tag`
- `mecanismo`
- `height_family`
- `context_tipo`
- `variante`

### get

Recupera detalle por `doc_key`.

```powershell
python tools\catalogo_llm\catalogo_wrapper.py get --doc-key "1.2 Modulos H84 2024-12-13 ES_1::module::1115"
```

Puede devolver varias filas de KB con el mismo `doc_key`, por ejemplo modulo, referencias y componentes.

### topic

Consulta guiada por temas generales.

Temas:

- `metodologia`
- `series`
- `frentes`
- `variantes`
- `tipos_muebles`
- `limitaciones`

Ejemplos:

```powershell
python tools\catalogo_llm\catalogo_wrapper.py topic --name metodologia --limit 10
python tools\catalogo_llm\catalogo_wrapper.py topic --name series --text "plataforma A" --limit 10
python tools\catalogo_llm\catalogo_wrapper.py topic --name variantes --text V-62 --limit 5
python tools\catalogo_llm\catalogo_wrapper.py topic --name limitaciones --text portafregadero --limit 10
```

## Evidencia visual del CT25

Cuando una consulta necesite contrastar visualmente el catalogo, la etiqueta guardada
en `page_numbers` se puede resolver contra el PDF local del CT25:

```powershell
python tools\catalogo_llm\catalogo_pdf_resolver.py --page-label "4.23"
```

El PDF por defecto es `C:\Catalogo\CT25_completo_matrices con codigo.pdf`. Se puede
indicar otra ubicacion con `--pdf-path` y un directorio de render alternativo con
`--output-dir`.

El resolver usa la etiqueta interna exacta del PDF, no un desplazamiento numerico.
Solo genera un PNG cuando encuentra una pagina unica y devuelve siempre JSON con
`ok`, `domain`, `command`, `query`, `sources_used`, `count`, `results`, `paths`,
`warnings` y `error`.

Esta evidencia pertenece exclusivamente al CT25. Si el dato consultado procede de
`col26`, `C2` u otra revision, la pagina sirve como comparacion historica y no como
validacion de esa revision.

## Instrucciones recomendadas para el LLM

Usar este texto en el system/developer prompt del LLM externo:

```text
Para responder preguntas sobre el catalogo tecnico, usa exclusivamente el comando catalogo_wrapper.py.
No leas Fase1 ni Fase2 salvo que el usuario pida trazabilidad de extraccion o reproceso.
Consulta primero con topic, lookup o search segun la pregunta.
No inventes cantidades, compatibilidades, limitaciones ni reglas si no aparecen en results.
Si count es 0, responde que no consta en las fuentes consultadas.
Si warnings contiene sql_not_available_in_v1, no asumas datos de SQL.
Cita siempre doc_key, lote, source_idml y pagina cuando esten disponibles.
```

## Decisiones de v1

- Interfaz: CLI local con JSON.
- Sin servidor HTTP.
- Sin MCP propio.
- Sin SQL.
- Sin precios ni grupos de precio en la fuente principal.
- Fase3 solo como fallback de detalle.

## Validacion rapida

```powershell
python tools\catalogo_llm\catalogo_wrapper.py search --dataset modulos --text portafregadero --limit 2
python tools\catalogo_llm\catalogo_wrapper.py lookup --kind id_modulo --value 1115 --limit 1
python tools\catalogo_llm\catalogo_wrapper.py topic --name variantes --text V-62 --limit 2
```

Tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_query_fase3.py tests/test_catalogo_wrapper.py -q
```
