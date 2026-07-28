# Revision cambios conocimiento empresa

Generated: 2026-06-26T12:20:24.669Z
Workspace: D:\resilio\dropbox\Programacion\procesaCatalogo\tools
Workspace ID: ws_7c1c44fb399c8313bc076f62
Write mode: workspace
Bash mode: full

Purpose: paste this bundle into a high-context ChatGPT model when that model cannot call the CodexPro MCP tools directly.
Instruction for ChatGPT: use this as repository context, produce a narrow Codex execution plan, and avoid inventing files or runtime facts not shown here.

## Repository Tree

.
├── catalogo_llm/
│   ├── __init__.py
│   ├── catalogo_wrapper.py
│   └── README.md
├── conocimiento_empresa/
│   ├── __pycache__/
│   │   └── conocimiento_wrapper.cpython-310.pyc
│   ├── __init__.py
│   └── conocimiento_wrapper.py
├── empresa_llm/
│   ├── __pycache__/
│   │   └── empresa_cli.cpython-310.pyc
│   ├── __init__.py
│   ├── empresa_cli.py
│   └── README.md
├── registro_actividad/
│   ├── __init__.py
│   └── registro_wrapper.py
├── tests/
│   ├── __pycache__/
│   │   └── test_conocimiento_empresa.cpython-310.pyc
│   ├── test_conocimiento_empresa.py
│   └── test_registro_actividad.py
└── info.md

## Git Status

```text
## IDML...origin/IDML
 D ../debug_stories.py
 D ../debug_story_match.py
 D ../debug_textframes.py
 M ../docs/README_FASE2.md
 M ../infoCatalogo/contexto_catalogo_IDML.txt
 D ../inspect_idml.py
 D ../output/json_fase1_review/page_10.json
 D ../procesaCatalogo_Fase1.py
 M ../run_fase1.py
 M ../run_fase2.py
 D ../simple_test.py
 M ../src/core/fase2_qa.py
 M ../src/core/procesaCatalogo_Fase1.py
 M ../src/core/procesaCatalogo_Fase2.py
 M ../src/utils/text_classifier.py
 D ../test_story.py
 D ../verify_output.py
?? ../.vscode/
?? "../Lanzar Dashboard Actividad.cmd"
?? ../artifacts/
?? ../catalogo_wrapper.py
?? ../clara.md
?? ../docs/CONSULTA_HIBRIDA_CATALOGO_SQL.md
?? ../docs/ESTADO_PROCESAMIENTO_IDML.md
?? ../imdl_modulos/
?? ../output/.cache/
?? ../output/fase1/
?? ../output/fase2/
?? ../output/fase3/
?? ../output/fase3__backup_20260304_124723/
?? ../output/json_fase1.zip
?? ../output/reports/
?? ../procesaCatalogo.sln
?? ../puntosxcocina.txt
?? ../query_fase3.py
?? ../query_mueble_contexto.py
?? ../requirements-dashboard.txt
?? ../run_fase3.py
?? ../scripts/
?? ../src/core/catalog_info_processors.py
?? ../src/core/procesaCatalogo_Fase3.py
?? ../tests/
?? ./
```

## Recent Commits

```text
56af921 (HEAD -> IDML, origin/IDML) Continuo con codex a partir de aquí.
c0d4027 Fase 1 ok, todos los los json a partir de los IDML estan generados.
da3af51 Fase 1 ok. Json generados con toda la info de los idml.
11da37b Inicio_fase2
177544d (origin/PDF, origin/HEAD, PDF) Initial commit: Fase 1 y Fase 2 parser con validaciones
```

## Selected Files

Changed files detected: ../debug_stories.py, ../debug_story_match.py, ../debug_textframes.py, ../docs/README_FASE2.md, ../infoCatalogo/contexto_catalogo_IDML.txt, ../inspect_idml.py, ../output/json_fase1_review/page_10.json, ../procesaCatalogo_Fase1.py, ../run_fase1.py, ../run_fase2.py, ../simple_test.py, ../src/core/fase2_qa.py, ../src/core/procesaCatalogo_Fase1.py, ../src/core/procesaCatalogo_Fase2.py, ../src/utils/text_classifier.py, ../test_story.py, ../verify_output.py, ../.vscode/, ../Lanzar Dashboard Actividad.cmd, ../artifacts/, ../catalogo_wrapper.py, ../clara.md, ../docs/CONSULTA_HIBRIDA_CATALOGO_SQL.md, ../docs/ESTADO_PROCESAMIENTO_IDML.md, ../imdl_modulos/, ../output/.cache/, ../output/fase1/, ../output/fase2/, ../output/fase3/, ../output/fase3__backup_20260304_124723/, ../output/json_fase1.zip, ../output/reports/, ../procesaCatalogo.sln, ../puntosxcocina.txt, ../query_fase3.py, ../query_mueble_contexto.py, ../requirements-dashboard.txt, ../run_fase3.py, ../scripts/, ../src/core/catalog_info_processors.py, ../src/core/procesaCatalogo_Fase3.py, ../tests/
Explicit selected paths: conocimiento_empresa/conocimiento_wrapper.py, empresa_llm/empresa_cli.py, tests/test_conocimiento_empresa.py, empresa_llm/README.md, info.md
Extra globs: none
Files included below: empresa_llm/README.md, ../.vscode/, ../artifacts/, ../catalogo_wrapper.py, ../clara.md, ../debug_stories.py, ../debug_story_match.py, ../debug_textframes.py, ../docs/CONSULTA_HIBRIDA_CATALOGO_SQL.md, ../docs/ESTADO_PROCESAMIENTO_IDML.md

## File Contents

### empresa_llm/README.md

Bytes: 10868
SHA-256: 6ce613049210fc15aac1bb199941620212596421afb4d2ff30012eb849d2191f
Lines: 1-324 of 324

```markdown
  1 | # Empresa LLM
  2 | 
  3 | CLI comun para consultar fuentes locales desde ChatGPT web/MCP sin leer el repo entero ni mezclar dominios.
  4 | 
  5 | ## Punto de entrada
  6 | 
  7 | Ejecutar desde la raiz del repo:
  8 | 
  9 | ```powershell
 10 | python tools\empresa_llm\empresa_cli.py <dominio> <comando> [opciones]
 11 | ```
 12 | 
 13 | Dominios iniciales:
 14 | 
 15 | - `catalogo`: catalogo tecnico normalizado. Usa `tools\catalogo_llm\catalogo_wrapper.py`.
 16 | - `conocimiento`: conocimiento general de empresa. Usa `tools\conocimiento_empresa\conocimiento_wrapper.py`.
 17 | - `registro`: historial tecnico de actividad Codex. Usa `tools\registro_actividad\registro_wrapper.py`.
 18 | 
 19 | ## Ejemplos
 20 | 
 21 | ```powershell
 22 | python tools\empresa_llm\empresa_cli.py catalogo search --dataset auto --text portafregadero --limit 5
 23 | python tools\empresa_llm\empresa_cli.py catalogo lookup --kind id_modulo --value 1115
 24 | python tools\empresa_llm\empresa_cli.py catalogo topic --name variantes --text V-62 --limit 2
 25 | 
 26 | python tools\empresa_llm\empresa_cli.py conocimiento info
 27 | python tools\empresa_llm\empresa_cli.py conocimiento latest --limit 5
 28 | python tools\empresa_llm\empresa_cli.py conocimiento search --text "orden salida" --limit 10
 29 | python tools\empresa_llm\empresa_cli.py conocimiento get --id "sistemas/gestion-palets.txt"
 30 | python tools\empresa_llm\empresa_cli.py conocimiento add --category sistemas --title "Mi sistema" --type sistema --status validado --source "usuario + codigo" --context "Contexto confirmado" --knowledge "Hecho reutilizable" --evidence "Ruta o validacion"
 31 | 
 32 | python tools\empresa_llm\empresa_cli.py registro info
 33 | python tools\empresa_llm\empresa_cli.py registro latest --limit 10
 34 | python tools\empresa_llm\empresa_cli.py registro search --text "Gestion_Montaje" --limit 5
 35 | python tools\empresa_llm\empresa_cli.py registro search --text "montaje" --project webInterna --result warning --limit 5 --compact
 36 | python tools\empresa_llm\empresa_cli.py registro get --id "<id>"
 37 | ```
 38 | 
 39 | Busqueda multidominio:
 40 | 
 41 | ```powershell
 42 | python tools\empresa_llm\empresa_cli.py search --text "orden salida" --domains conocimiento,catalogo --limit 10
 43 | python tools\empresa_llm\empresa_cli.py search --text "montaje" --domains registro,conocimiento --limit 10
 44 | ```
 45 | 
 46 | En v1, `--limit` en busqueda multidominio se aplica por dominio.
 47 | 
 48 | Para tests o diagnostico, `search` acepta `--root` para `conocimiento` y `--registro-db-path` para `registro`. Para acotar `registro`, el agregado tambien acepta `--project`, `--category`, `--result`, `--tag`, `--pending`, `--since`, `--until` y `--compact`.
 49 | 
 50 | ## Contrato JSON comun
 51 | 
 52 | Todas las respuestas del orquestador incluyen:
 53 | 
 54 | ```json
 55 | {
 56 |   "ok": true,
 57 |   "command": "search",
 58 |   "domain": "conocimiento",
 59 |   "query": {},
 60 |   "source_order": [],
 61 |   "sources_used": [],
 62 |   "count": 0,
 63 |   "results": [],
 64 |   "warnings": []
 65 | }
 66 | ```
 67 | 
 68 | Si un dominio no existe, la respuesta tambien es JSON:
 69 | 
 70 | ```json
 71 | {
 72 |   "ok": false,
 73 |   "command": null,
 74 |   "domain": "desconocido",
 75 |   "query": {},
 76 |   "source_order": [],
 77 |   "sources_used": [],
 78 |   "count": 0,
 79 |   "results": [],
 80 |   "warnings": ["unknown_domain"]
 81 | }
 82 | ```
 83 | 
 84 | ## Wrapper de conocimiento
 85 | 
 86 | Punto de entrada directo:
 87 | 
 88 | ```powershell
 89 | python tools\conocimiento_empresa\conocimiento_wrapper.py <comando> [opciones]
 90 | ```
 91 | 
 92 | Comandos:
 93 | 
 94 | - `info`: diagnostico de ruta base, extensiones soportadas y exclusiones.
 95 | - `latest --limit 5`: ultimos registros de conocimiento, ordenados por la fecha interna del apunte y usando modificacion como desempate/fallback.
 96 | - `search --text "..." --limit 10`: busqueda textual simple sobre registros de conocimiento, ordenada por relevancia ligera y fecha interna.
 97 | - `get --id "ruta/relativa.txt"` o `get --path "ruta\relativa.txt"`: recupera un apunte.
 98 | - `add`: registra una nueva entrada estructurada de conocimiento.
 99 | 
100 | Ejemplo de alta:
101 | 
102 | ```powershell
103 | python tools\empresa_llm\empresa_cli.py conocimiento add `
104 |   --category sistemas `
105 |   --title "Mi sistema" `
106 |   --type sistema `
107 |   --status validado `
108 |   --source "usuario + codigo" `
109 |   --context "Sistema interno confirmado." `
110 |   --knowledge "Hecho reutilizable que debe condicionar futuras decisiones." `
111 |   --evidence "Ruta, comando, tabla, validacion o documento que lo sustenta."
112 | ```
113 | 
114 | Campos obligatorios de `add`:
115 | 
116 | - `--category`: `convenciones`, `sistemas`, `procesos`, `decisiones` o `incidencias`.
117 | - `--title`
118 | - `--type`: `convencion`, `sistema`, `proceso`, `decision` o `incidencia`.
119 | - `--status`: `validado`, `parcial` u `obsoleto`.
120 | - `--source`
121 | - `--context`
122 | - `--knowledge`
123 | - `--evidence`
124 | 
125 | Opcionales:
126 | 
127 | - `--implications`
128 | - `--pending`
129 | - `--date DD-MM-YYYY` o `--date YYYY-MM-DD`; si se omite, usa la fecha local actual.
130 | - `--slug`; si se omite, se genera desde el titulo.
131 | - `--featured`; ademas del indice de categoria, enlaza la entrada desde `INDICE.txt` raiz.
132 | 
133 | `add` crea `categoria/slug.txt`, actualiza `categoria/INDICE.txt` y falla si el fichero destino ya existe. No escribe en `catalogo/` ni en `plantillas/`.
134 | 
135 | Por defecto, `latest`, `search` y `get` tratan la base como registros de conocimiento y excluyen:
136 | 
137 | - `INDICE.txt`
138 | - `plantillas/`
139 | - `catalogo/`
140 | 
141 | Se pueden incluir explicitamente con:
142 | 
143 | ```powershell
144 | --include-index
145 | --include-templates
146 | --include-catalogo
147 | ```
148 | 
149 | Ruta base por defecto:
150 | 
151 | ```text
152 | C:\Users\mlago\.codex\conocimiento_empresa
153 | ```
154 | 
155 | Cada resultado de conocimiento incluye:
156 | 
157 | ```json
158 | {
159 |   "id": "sistemas/gestion-palets.txt",
160 |   "source": "conocimiento_empresa",
161 |   "path": "sistemas/gestion-palets.txt",
162 |   "title": "GestionPalets",
163 |   "created_at": "2026-06-01T10:00:00",
164 |   "updated_at": "2026-06-20T12:00:00",
165 |   "extension": ".txt",
166 |   "size_bytes": 1234,
167 |   "preview": "...",
168 |   "category": "sistemas",
169 |   "kind": "sistema",
170 |   "status": "validado",
171 |   "knowledge_date": "2026-05-14",
172 |   "summary": "Aplicacion WPF interna para gestion de palets...",
173 |   "key_points": [],
174 |   "evidence": [],
175 |   "implications": [],
176 |   "pending": [],
177 |   "record": {
178 |     "metadata": {},
179 |     "sections_available": []
180 |   }
181 | }
182 | ```
183 | 
184 | `get` anade `content`, limitado.
185 | 
186 | ## Diferencia entre dominios
187 | 
188 | - `catalogo` responde sobre catalogo tecnico: modulos, referencias, componentes, variantes y contexto de catalogo. Mantiene su contrato y comandos propios.
189 | - `conocimiento` responde sobre apuntes generales internos: sistemas, procesos, decisiones, incidencias y convenciones.
190 | - `registro` responde sobre actividad tecnica historica registrada desde Codex: cambios, validaciones, bloqueos, proyectos, tags, ficheros, SQL y pendientes.
191 | 
192 | Por defecto, `conocimiento` excluye `conocimiento_empresa\catalogo` para evitar mezclarlo con el wrapper especializado de catalogo. Puede incluirse explicitamente con `--include-catalogo`.
193 | 
194 | `conocimiento add` es escritura controlada para hechos persistentes confirmados. No debe usarse para hipotesis, debugging temporal ni notas de conversacion sin valor futuro.
195 | 
196 | `registro` es solo lectura. Para crear entradas se sigue usando la skill `registro-actividad` y su script `append_activity.py`.
197 | 
198 | ## Wrapper de registro
199 | 
200 | Punto de entrada directo:
201 | 
202 | ```powershell
203 | python tools\registro_actividad\registro_wrapper.py <comando> [opciones]
204 | ```
205 | 
206 | Comandos:
207 | 
208 | - `info`: diagnostico de SQLite, conteos por categoria/resultado y proyectos principales.
209 | - `latest --limit 10`: ultimos registros por `timestamp DESC`.
210 | - `search --text "..." --limit 10`: busqueda textual en resumen, detalle, validacion, proyecto, tags, ficheros, SQL, BDs y pendientes.
211 | - `get --id "<id>"`: recupera un registro concreto.
212 | 
213 | Filtros utiles para `latest` y `search`:
214 | 
215 | ```powershell
216 | --project webInterna
217 | --category code
218 | --result warning
219 | --tag gestion-montaje
220 | --pending visual
221 | --since 2026-06-01
222 | --until 2026-06-30
223 | --compact
224 | ```
225 | 
226 | Estos filtros estan pensados sobre todo como API interna para el LLM. El usuario puede pedir en lenguaje natural cosas como "busca en registro los ultimos warnings de webInterna sobre montaje" y el LLM traduce a los filtros adecuados.
227 | 
228 | Ruta base por defecto:
229 | 
230 | ```text
231 | C:\Users\mlago\.codex\data\registro-actividad\registro.sqlite3
232 | ```
233 | 
234 | Cada resultado de registro incluye:
235 | 
236 | ```json
237 | {
238 |   "id": "...",
239 |   "source": "registro_actividad",
240 |   "title": "Creado wrapper de registro",
241 |   "timestamp": "2026-06-25T09:00:00+02:00",
242 |   "project": "procesaCatalogo",
243 |   "category": "code",
244 |   "result": "ok",
245 |   "summary": "...",
246 |   "detail": "...",
247 |   "validation": "...",
248 |   "files": [],
249 |   "sql_objects": [],
250 |   "db_targets": [],
251 |   "pending": [],
252 |   "tags": [],
253 |   "origin": "codex",
254 |   "context_root": "...",
255 |   "notion_status": "pending",
256 |   "preview": "..."
257 | }
258 | ```
259 | 
260 | No expone `notion_page_id` ni `notion_last_error`.
261 | 
262 | Las respuestas de `latest` y `search` incluyen `overview` con resumen de proyectos, categorias, resultados, pendientes y fecha mas reciente dentro del lote devuelto.
263 | 
264 | ## Limites y exclusiones
265 | 
266 | El wrapper de conocimiento solo lee extensiones de texto razonables:
267 | 
268 | - `.md`
269 | - `.txt`
270 | - `.json`
271 | - `.yaml`
272 | - `.yml`
273 | - `.csv`
274 | - `.log`
275 | 
276 | Excluye:
277 | 
278 | - binarios y extensiones no permitidas
279 | - `.git`, `__pycache__`, `.venv`, `venv`, `env`, `node_modules`
280 | - `.env`
281 | - rutas con marcadores sensibles como `secret`, `credential`, `token`, `password`, `apikey`
282 | - ficheros mayores de `512 KiB`
283 | - `catalogo/` salvo `--include-catalogo`
284 | - `INDICE.txt` salvo `--include-index`
285 | - `plantillas/` salvo `--include-templates`
286 | 
287 | Limites:
288 | 
289 | - maximo aproximado de `2000` ficheros por recorrido
290 | - preview de `400` caracteres
291 | - contenido de `get` limitado a `20000` caracteres
292 | 
293 | ## Uso desde ChatGPT/MCP
294 | 
295 | Usar `empresa_cli.py` como unica entrada cuando el prompt no sepa de antemano que dominio consultar.
296 | 
297 | Reglas recomendadas para el consumidor LLM:
298 | 
299 | ```text
300 | Consulta fuentes locales con tools\empresa_llm\empresa_cli.py.
301 | Usa el dominio catalogo para preguntas de catalogo tecnico.
302 | Usa el dominio conocimiento para reglas internas, sistemas, procesos, incidencias y decisiones.
303 | Usa el dominio registro para revisar que cambios, validaciones o bloqueos se hicieron y cuando.
304 | Para preguntas humanas, preferir "busca en registro..." y dejar que el LLM elija filtros.
305 | No leas ficheros directamente si el wrapper devuelve resultados suficientes.
306 | Si count es 0, no inventes datos.
307 | Si ok es false, informa del warning/error y no asumas contenido no consultado.
308 | ```
309 | 
310 | ## Validacion rapida
311 | 
312 | ```powershell
313 | python tools\conocimiento_empresa\conocimiento_wrapper.py info
314 | python tools\conocimiento_empresa\conocimiento_wrapper.py latest --limit 5
315 | python tools\conocimiento_empresa\conocimiento_wrapper.py search --text "test" --limit 5
316 | python tools\registro_actividad\registro_wrapper.py info
317 | python tools\registro_actividad\registro_wrapper.py latest --limit 5
318 | python tools\registro_actividad\registro_wrapper.py search --text "montaje" --limit 5
319 | python tools\empresa_llm\empresa_cli.py conocimiento latest --limit 5
320 | python tools\empresa_llm\empresa_cli.py registro latest --limit 5
321 | python tools\empresa_llm\empresa_cli.py catalogo search --dataset auto --text portafregadero --limit 2
322 | python tools\empresa_llm\empresa_cli.py search --text "orden salida" --domains conocimiento,catalogo --limit 10
323 | ```
324 | 
```

## Skipped Files

- ../.vscode/ [Path escapes workspace root: ../.vscode/]
- ../artifacts/ [Path escapes workspace root: ../artifacts/]
- ../catalogo_wrapper.py [Path escapes workspace root: ../catalogo_wrapper.py]
- ../clara.md [Path escapes workspace root: ../clara.md]
- ../debug_stories.py [Path escapes workspace root: ../debug_stories.py]
- ../debug_story_match.py [Path escapes workspace root: ../debug_story_match.py]
- ../debug_textframes.py [Path escapes workspace root: ../debug_textframes.py]
- ../docs/CONSULTA_HIBRIDA_CATALOGO_SQL.md [Path escapes workspace root: ../docs/CONSULTA_HIBRIDA_CATALOGO_SQL.md]
- ../docs/ESTADO_PROCESAMIENTO_IDML.md [Path escapes workspace root: ../docs/ESTADO_PROCESAMIENTO_IDML.md]
