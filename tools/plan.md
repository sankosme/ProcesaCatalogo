# plan.md — Añadir Rich como salida opcional para los orquestadores Mlago

## 0. Objetivo

Añadir una capa de presentación en consola basada en **Rich** para que los resultados de los orquestadores puedan visualizarse de forma clara, humana y atractiva en PowerShell / Windows Terminal / Codex CLI, sin romper el contrato JSON actual.

La salida Rich debe ser **opcional**.  
La salida por defecto debe seguir siendo JSON.

Orquestadores objetivo:

- `Mlago_Orquestador`
  - `empresa_llm/empresa_cli.py`
  - dominios: `catalogo`, `conocimiento`, `inventario-operativo`, `registro`, `sqlserver`
- `Mlago_GastosLLM`
  - `gastos_llm_cli.py`
  - dominios: `gastos`, `tinyrss`

---

## 1. Principio arquitectónico

Rich no debe consultar datos.

Rich solo debe recibir una respuesta JSON ya generada por los wrappers y transformarla en una vista de terminal.

Flujo correcto:

```text
consulta
  -> wrapper/orquestador
  -> JSON común
  -> renderer Rich opcional
  -> salida visual en consola
```

Flujo incorrecto:

```text
Rich
  -> consulta SQL / TinyRSS / catálogo / gastos
```

Rich no debe conocer credenciales, cadenas de conexión, rutas `.env`, SQL ni lógica de dominio.

---

## 2. Contrato JSON que debe respetarse

Todos los renderizadores deben trabajar sobre el contrato común ya existente:

```json
{
  "ok": true,
  "domain": "tinyrss_mariadb",
  "command": "entries",
  "query": {},
  "source_order": [],
  "sources_used": [],
  "count": 0,
  "results": [],
  "warnings": []
}
```

Campos obligatorios para el renderer:

- `ok`
- `domain`
- `command`
- `query`
- `sources_used`
- `count`
- `results`
- `warnings`

Regla estricta:

> Ningún cambio de Rich puede modificar la estructura JSON emitida cuando el modo de salida sea JSON.

---

## 3. Modos de salida

Añadir un argumento común:

```text
--output json
--output rich
```

Opcionalmente, también se puede admitir alias:

```text
--render rich
```

Recomendación:

```text
--output json   # modo por defecto, consumo por ChatGPT / automatizaciones / scripts
--output rich   # modo visual para terminal humano
```

No implementar todavía `--output both` salvo que haga falta. Mantener v1 simple.

---

## 4. Estructura propuesta

Crear un módulo compartido Python reutilizable.

Ubicación recomendada si se quiere compartir entre ambos proyectos:

```text
tools/
  console_render/
    __init__.py
    rich_renderer.py
    adapters/
      __init__.py
      common.py
      sqlserver.py
      tinyrss.py
      catalogo.py
      conocimiento.py
      registro.py
      gastos.py
```

Si los dos orquestadores viven en repos distintos y no comparten raíz física, hay dos opciones:

### Opción A — Duplicación mínima inicial

Copiar `console_render/` en ambos proyectos.

Ventaja:

- rápida;
- menos dependencia entre repos;
- fácil de probar.

Inconveniente:

- habrá duplicación temporal.

### Opción B — Paquete local compartido

Crear un pequeño paquete interno:

```text
mlago_console_render/
  pyproject.toml
  src/
    mlago_console_render/
      __init__.py
      rich_renderer.py
      adapters/
```

Instalarlo en editable:

```powershell
pip install -e D:\ruta\mlago_console_render
```

Ventaja:

- una sola implementación;
- ambos orquestadores consumen la misma lógica.

Inconveniente:

- algo más de mantenimiento inicial.

Recomendación para v1:

> Empezar con Opción A si se quiere validar rápido.  
> Migrar a Opción B cuando el diseño esté estable.

---

## 5. Dependencia

Añadir Rich a los requisitos del entorno donde se ejecutan los wrappers:

```text
rich
```

Si existe `requirements.txt`, añadir:

```text
rich>=13.0
```

No fijar una versión excesivamente concreta salvo que aparezcan incompatibilidades.

---

## 6. CLI: integración en `empresa_cli.py`

### Estado actual

`empresa_cli.py` ejecuta el wrapper del dominio, normaliza la respuesta y la imprime como JSON.

### Cambio propuesto

Añadir argumento opcional global:

```text
--output json|rich
```

Debe poder usarse al final del comando:

```powershell
python tools\empresa_llm\empresa_cli.py conocimiento search --text "tinyrss" --limit 10 --output rich
```

```powershell
python tools\empresa_llm\empresa_cli.py sqlserver query --target general --sql "SELECT TOP 10 * FROM dbo.Tabla" --output rich
```

### Regla importante

Los argumentos propios de los wrappers no deben recibir `--output rich` si no lo soportan.

Por tanto, `empresa_cli.py` debe extraer `--output` antes de reenviar argumentos al wrapper.

Ejemplo lógico:

```text
args originales:
  sqlserver query --target general --sql "..." --output rich

args para empresa_cli:
  output = rich

args reenviados al wrapper:
  query --target general --sql "..."
```

---

## 7. CLI: integración en `gastos_llm_cli.py`

### Estado actual

`gastos_llm_cli.py` enruta:

```text
gastos  -> gastos_cli.py
tinyrss -> ttrss_cli.py
```

Y valida que la respuesta tenga el contrato JSON mínimo.

### Cambio propuesto

Añadir el mismo argumento opcional:

```text
--output json|rich
```

Ejemplos:

```powershell
python tools\gastos_llm\gastos_llm_cli.py tinyrss entries --label Pelis4k --limit 20 --output rich
```

```powershell
python tools\gastos_llm\gastos_llm_cli.py gastos movimientos-ing --limit 20 --output rich
```

Misma regla:

> `--output` lo consume el orquestador, no el wrapper delegado.

---

## 8. Renderer principal

Crear una función de entrada común:

```python
render_response(payload: dict, profile: str = "auto") -> None
```

Responsabilidades:

1. Validar que `payload` es un diccionario.
2. Leer `domain`, `command`, `ok`, `count`, `warnings`.
3. Elegir adaptador:
   - `sqlserver`
   - `tinyrss`
   - `catalogo`
   - `conocimiento`
   - `registro`
   - `gastos`
   - `common`
4. Imprimir con Rich usando `Console().print(...)`.
5. No devolver datos de negocio modificados.

---

## 9. Detección automática de perfil

Implementar función:

```python
detect_profile(payload: dict) -> str
```

Reglas iniciales:

```text
domain contiene "tinyrss"       -> tinyrss
domain == "sqlserver"           -> sqlserver
domain == "catalogo"            -> catalogo
domain == "conocimiento"        -> conocimiento
domain == "registro"            -> registro
domain contiene "gastos"        -> gastos
en otro caso                    -> common
```

No bloquear si el dominio no se reconoce. Usar `common`.

---

## 10. Vista común v1

La primera versión debe funcionar para cualquier JSON del contrato.

Renderizar:

1. Cabecera:
   - `domain`
   - `command`
   - estado `OK` / `ERROR`
   - `count`
2. Panel de consulta:
   - `query`
3. Tabla de resultados:
   - si `results` es lista de diccionarios, columnas automáticas;
   - limitar columnas demasiado largas;
   - truncar valores largos;
   - máximo inicial recomendado: 8 columnas visibles.
4. Panel de warnings:
   - solo si existen warnings.
5. Panel de fuentes:
   - solo si `sources_used` no está vacío.

---

## 11. Reglas de tabla genérica

Para `results: list[dict]`:

1. Calcular claves más frecuentes.
2. Priorizar columnas conocidas:
   - `id`
   - `title`
   - `name`
   - `summary`
   - `path`
   - `updated`
   - `created_at`
   - `count`
   - `status`
   - `source`
3. Completar hasta un máximo de 8 columnas.
4. Convertir valores complejos (`dict`, `list`) a JSON compacto truncado.
5. Truncar texto largo.
6. Si no hay resultados, mostrar panel:
   - “Sin resultados”
   - `count = 0`

---

## 12. Perfil SQL Server

Objetivo:

Renderizar resultados tabulares de forma clara.

Vista:

```text
Panel: SQL Server · query
Tabla: filas devueltas
Footer: count, target, warnings
```

Reglas:

- Si `results` contiene filas planas, usar tabla directa.
- Si cada resultado contiene `record`, intentar usar `record`.
- Priorizar nombres de columnas reales.
- Evitar pintar objetos anidados enormes.
- Mostrar advertencia si hay truncado visual.

No ejecutar SQL desde Rich.

---

## 13. Perfil TinyRSS

Objetivo:

Mostrar artículos/feed de forma legible.

Columnas sugeridas:

- `id`
- `title`
- `feed_title` o `feed`
- `updated`
- `date_entered`
- `author`
- `unread`
- `link`

Reglas:

- Truncar `title` largo.
- No mostrar `content` ni `cached_content` completos en tabla.
- Si existen campos de longitud como `content_len`, `cached_content_len`, mostrarlos mejor que el contenido completo.
- Si hay `ingesta_last_error`, mostrarlo como warning/panel secundario.
- Si `label` viene en `query`, mostrarlo en cabecera.

---

## 14. Perfil catálogo

Objetivo:

Vista técnica compacta.

Columnas sugeridas:

- `dataset`
- `doc_key`
- `score`
- `titulo`
- `codigo`
- `referencia`
- `preview`

Reglas:

- Si el dato real está dentro de `record`, extraer desde ahí.
- Mostrar `sources_used`.
- No inventar campos que no existan.
- Si hay múltiples datasets, mostrarlo en la cabecera.

---

## 15. Perfil conocimiento

Objetivo:

Vista tipo índice/documentos.

Columnas sugeridas:

- `title`
- `category`
- `kind`
- `status`
- `knowledge_date`
- `path`
- `summary`

También puede usarse un panel por resultado si la lista es corta.

Regla:

- Para más de 5 resultados, tabla.
- Para 5 o menos, paneles/cards.

---

## 16. Perfil registro

Objetivo:

Vista tipo timeline técnico.

Columnas sugeridas:

- `timestamp`
- `project`
- `category`
- `result`
- `summary`
- `pending`
- `tags`

Reglas:

- Resaltar warnings, bloqueos o pendientes.
- Si existe `detail`, no meterlo entero en tabla; truncarlo.

---

## 17. Perfil gastos

Objetivo:

Vista económica compacta.

Columnas sugeridas:

- `fecha`
- `descripcion`
- `proveedor`
- `importe`
- `anio_mes`
- `emparejado`
- `ticket_id`

Reglas:

- Alinear importes a la derecha.
- No calcular totales nuevos salvo que los datos lo permitan de forma directa y no ambigua.
- Si el comando ya devuelve totales, mostrarlos en panel resumen.

---

## 18. Manejo de errores

Si `ok = false`:

- Mostrar cabecera de error.
- Mostrar `warnings`.
- Mostrar `error` si existe.
- Mostrar `query`.
- No intentar pintar `results` como si fueran válidos.

La salida JSON en modo `json` debe seguir devolviendo el error estructurado original.

---

## 19. ANSI y compatibilidad Windows

Rich usa ANSI. En Windows moderno funciona bien en:

- Windows Terminal
- PowerShell moderno
- Codex CLI si soporta ANSI

Consideraciones:

- Añadir opción futura `--no-color` si hace falta.
- No usar emojis como información crítica.
- No depender solo del color para indicar estado.
- Usar texto `OK`, `ERROR`, `WARN`.

---

## 20. ChatGPT web

No usar Rich para respuestas destinadas a ChatGPT web.

Regla operativa:

```text
ChatGPT web / automatización -> JSON
PowerShell / Windows Terminal / Codex CLI humano -> Rich
```

Motivo:

- Rich está pensado para terminal real.
- En web puede perder formato o mostrar ANSI.
- El JSON es más fiable para análisis posterior.

---

## 21. Pruebas mínimas

Crear tests unitarios para:

### Renderer común

- payload válido con resultados.
- payload válido sin resultados.
- payload con `ok=false`.
- payload con warnings.
- payload con listas/dicts anidados.
- payload con textos largos.

### Integración CLI

- `--output json` conserva salida JSON parseable.
- sin `--output` conserva comportamiento actual.
- `--output rich` no imprime JSON crudo.
- `--output rich` no pasa `--output` al wrapper delegado.
- dominio desconocido sigue funcionando como error JSON en modo default.
- dominio desconocido se renderiza como error visual en modo rich.

---

## 22. Comandos de validación esperados

### Mlago_Orquestador

```powershell
python tools\empresa_llm\empresa_cli.py conocimiento search --text "tinyrss" --limit 5
```

Debe devolver JSON.

```powershell
python tools\empresa_llm\empresa_cli.py conocimiento search --text "tinyrss" --limit 5 --output rich
```

Debe devolver vista Rich.

```powershell
python tools\empresa_llm\empresa_cli.py sqlserver info --output rich
```

Debe devolver vista Rich sin romper SQL Server.

### Mlago_GastosLLM

```powershell
python tools\gastos_llm\gastos_llm_cli.py tinyrss labels
```

Debe devolver JSON.

```powershell
python tools\gastos_llm\gastos_llm_cli.py tinyrss labels --output rich
```

Debe devolver vista Rich.

```powershell
python tools\gastos_llm\gastos_llm_cli.py gastos movimientos-ing --limit 10 --output rich
```

Debe devolver vista Rich.

---

## 23. Criterios de aceptación

La implementación se considera correcta si:

1. El modo por defecto sigue siendo JSON.
2. El JSON anterior no cambia.
3. `--output rich` funciona en ambos orquestadores.
4. Rich no ejecuta consultas ni contiene lógica de conexión.
5. Los wrappers delegados no reciben argumentos desconocidos.
6. Los errores se muestran correctamente.
7. Los warnings no desaparecen.
8. `count`, `sources_used`, `query` y `results` siguen visibles de alguna forma.
9. La vista común funciona aunque no haya perfil específico.
10. ChatGPT/Codex pueden seguir consumiendo JSON sin cambios.

---

## 24. Orden de implementación recomendado

### Paso 1

Crear módulo `console_render` con renderer común.

### Paso 2

Añadir dependencia `rich`.

### Paso 3

Implementar `render_response(payload)` con vista genérica.

### Paso 4

Integrar `--output rich` en `gastos_llm_cli.py`.

Motivo: es más pequeño y tiene menos dominios.

### Paso 5

Validar con:

```powershell
tinyrss labels
tinyrss entries
gastos movimientos-ing
```

### Paso 6

Integrar `--output rich` en `empresa_cli.py`.

### Paso 7

Validar con:

```powershell
conocimiento search
registro latest
catalogo search
sqlserver info
```

### Paso 8

Añadir perfiles específicos empezando por:

1. `tinyrss`
2. `sqlserver`
3. `conocimiento`
4. `registro`
5. `catalogo`
6. `gastos`

---

## 25. Riesgos y mitigaciones

### Riesgo: romper consumo por ChatGPT/Codex

Mitigación:

- mantener JSON como default;
- tests que validen `json.loads(stdout)`.

### Riesgo: wrappers reciben `--output` y fallan

Mitigación:

- extraer `--output` en el orquestador antes del passthrough.

### Riesgo: resultados grandes hacen tablas ilegibles

Mitigación:

- limitar columnas;
- truncar valores largos;
- mostrar aviso de truncado.

### Riesgo: campos distintos por dominio

Mitigación:

- vista común robusta;
- perfiles progresivos;
- nunca asumir que un campo existe.

### Riesgo: ANSI se ve mal en algunos entornos

Mitigación:

- mantener JSON;
- añadir futuro `--no-color`;
- usar Rich solo en consola humana.

---

## 26. No hacer en esta fase

No implementar todavía:

- dashboards interactivos;
- prompts Rich;
- spinners/progress;
- live updates;
- ejecución SQL dentro del renderer;
- modificación de datos;
- exportación HTML/PDF;
- integración con Spectre.Console;
- sustitución del JSON por salida Rich.

---

## 27. Resultado esperado

Al terminar, se podrá ejecutar:

```powershell
python tools\empresa_llm\empresa_cli.py sqlserver query --target general --sql "SELECT TOP 10 * FROM dbo.Tabla" --output rich
```

Y ver una tabla Rich clara en PowerShell.

También:

```powershell
python tools\gastos_llm\gastos_llm_cli.py tinyrss entries --label Pelis4k --limit 20 --output rich
```

Y ver una vista cómoda de artículos TinyRSS.

Sin afectar al modo actual:

```powershell
python tools\gastos_llm\gastos_llm_cli.py tinyrss entries --label Pelis4k --limit 20
```

que seguirá devolviendo JSON limpio.
