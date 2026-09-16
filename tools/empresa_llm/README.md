# Empresa LLM

CLI comun para consultar fuentes locales desde ChatGPT web/MCP sin leer el repo entero ni mezclar dominios.

## Punto de entrada

Ejecutar desde la raiz del repo:

```powershell
python tools\empresa_llm\empresa_cli.py <dominio> <comando> [opciones]
```

Dominios iniciales:

- `archivos`: localizacion de rutas, busqueda de contenido y lectura parcial de solo lectura. Usa `tools\archivos_llm\archivos_wrapper.py`.
- `catalogo`: catalogo tecnico normalizado. Usa `tools\catalogo_llm\catalogo_wrapper.py`.
- `conocimiento`: conocimiento general de empresa. Usa `tools\conocimiento_empresa\conocimiento_wrapper.py`.
- `inventario-operativo`: inventario de servicios, APIs, scripts, apps y jobs internos. Usa `tools\inventario_operativo\inventario_wrapper.py`.
- `personal`: informacion personal generica y persistente. Usa `tools\personal_llm\personal_wrapper.py`.
- `registro`: historial tecnico de actividad Codex. Usa `tools\registro_actividad\registro_wrapper.py`.
- `sesiones`: conversaciones historicas de Codex. Usa `VisorCodex\sessions_wrapper.py`.
- `sqlserver`: consultas SQL Server de solo lectura. Usa `tools\sqlserver_llm\sqlserver_wrapper.py`.

## Ejemplos

```powershell
python tools\empresa_llm\empresa_cli.py catalogo search --dataset auto --text portafregadero --limit 5
python tools\empresa_llm\empresa_cli.py catalogo lookup --kind id_modulo --value 1115
python tools\empresa_llm\empresa_cli.py catalogo topic --name variantes --text V-62 --limit 2

python tools\empresa_llm\empresa_cli.py conocimiento info
python tools\empresa_llm\empresa_cli.py conocimiento latest --limit 5
python tools\empresa_llm\empresa_cli.py conocimiento search --text "orden salida" --limit 10
python tools\empresa_llm\empresa_cli.py conocimiento get --id "sistemas/gestion-palets.txt"
python tools\empresa_llm\empresa_cli.py conocimiento add --category sistemas --title "Mi sistema" --type sistema --status validado --source "usuario + codigo" --context "Contexto confirmado" --knowledge "Hecho reutilizable" --evidence "Ruta o validacion"

python tools\empresa_llm\empresa_cli.py registro info
python tools\empresa_llm\empresa_cli.py registro add --project webInterna --category documentation --summary "Cambio registrado" --detail "Detalle tecnico" --validation "Validacion realizada"
python tools\empresa_llm\empresa_cli.py registro latest --limit 10
python tools\empresa_llm\empresa_cli.py registro search --text "Gestion_Montaje" --limit 5
python tools\empresa_llm\empresa_cli.py registro search --text "montaje" --project webInterna --result warning --limit 5 --compact
python tools\empresa_llm\empresa_cli.py registro get --id "<id>"

python tools\empresa_llm\empresa_cli.py sesiones info
python tools\empresa_llm\empresa_cli.py sesiones search --text "decision sobre montaje" --limit 5 --compact
python tools\empresa_llm\empresa_cli.py sesiones get --id "<session_id>" --turn 3 --compact

python tools\empresa_llm\empresa_cli.py inventario-operativo info
python tools\empresa_llm\empresa_cli.py inventario-operativo add --name youtube-audio-api --kind api --host nas --location "/volume1/docker/youtube-audio-api" --entrypoint "docker compose service youtube_audio_api" --status activo --evidence "docker compose revisado"
python tools\empresa_llm\empresa_cli.py inventario-operativo latest --host nas --limit 10
python tools\empresa_llm\empresa_cli.py inventario-operativo search --text "youtube audio" --kind api --limit 5
python tools\empresa_llm\empresa_cli.py inventario-operativo get --id "nas-api-youtube-audio-api"

python tools\empresa_llm\empresa_cli.py personal info
python tools\empresa_llm\empresa_cli.py personal latest --category recetas --limit 5
python tools\empresa_llm\empresa_cli.py personal search --text "papilla pollo" --limit 5
python tools\empresa_llm\empresa_cli.py personal get --id "<id>"

python tools\empresa_llm\empresa_cli.py sqlserver info
python tools\empresa_llm\empresa_cli.py sqlserver query --target general --sql "select top 10 * from dbo.RegistroMueblesPrensas"
python tools\empresa_llm\empresa_cli.py sqlserver query --target semanal --file consulta.sql --max-rows 100
python tools\empresa_llm\empresa_cli.py sqlserver describe --target general --object dbo.RegistroMueblesPrensas

$env:ARCHIVOS_ALLOWED_ROOTS="D:\resilio\dropbox\Programacion"
python tools\empresa_llm\empresa_cli.py archivos estado
python tools\empresa_llm\empresa_cli.py archivos buscar-rutas --text ".csproj" --root "D:\resilio\dropbox\Programacion" --extension csproj --limit 20
python tools\empresa_llm\empresa_cli.py archivos buscar-contenido --text "ProjectReference" --root "D:\resilio\dropbox\Programacion\MiProyecto" --extension cs --limit 20
python tools\empresa_llm\empresa_cli.py archivos leer-fragmento --path "D:\resilio\dropbox\Programacion\MiProyecto\Clase.cs" --start-line 40 --max-lines 20
```

Busqueda multidominio:

```powershell
python tools\empresa_llm\empresa_cli.py search --text "orden salida" --domains conocimiento,catalogo --limit 10
python tools\empresa_llm\empresa_cli.py search --text "montaje" --domains registro,conocimiento --limit 10
python tools\empresa_llm\empresa_cli.py search --text "youtube" --domains inventario-operativo,conocimiento --host nas --limit 10
python tools\empresa_llm\empresa_cli.py search --text "papilla pollo" --domains personal --limit 5
```

En v1, `--limit` en busqueda multidominio se aplica por dominio.

Para tests o diagnostico, `search` acepta `--root` para `conocimiento`, `--registro-db-path` para `registro`, `--inventario-db-path` para `inventario-operativo` y `--personal-db-path` para `personal`. Para acotar `registro`, el agregado acepta `--project`, `--category`, `--result`, `--tag`, `--pending`, `--since`, `--until` y `--compact`. Para acotar `inventario-operativo`, acepta `--kind`, `--host`, `--status`, `--tag` y `--compact`. Para `personal`, acepta `--category`, `--tag`, `--status`, `--since`, `--until` y `--compact`.

## Contexto transversal

`context` construye un paquete JSON de contexto operativo para que lo consuma
posteriormente un LLM u otra herramienta. No responde la pregunta recibida, no usa
ningun LLM, no consulta SQL, no lee codigo automaticamente y no escribe en ninguna
fuente.

La V1 busca el texto original en `inventario-operativo`, `conocimiento` y `registro`,
extrae como maximo cinco anchors desde campos estructurados y ejecuta una unica
expansion con esos anchors. Los resultados de la expansion no producen nuevos
anchors, por lo que la profundidad siempre es uno y el resultado es determinista para
el mismo input y las mismas fuentes.

```powershell
python tools\empresa_llm\empresa_cli.py context --text "santoscli2" --limit 5
python tools\empresa_llm\empresa_cli.py context --text "webInterna ApiTotales" --limit 5 --output rich-inline
```

Contrato reducido:

```json
{
  "ok": true,
  "command": "context",
  "domain": "multi",
  "query": {"text": "webInterna", "limit": 5},
  "source_order": ["inventario-operativo", "conocimiento", "registro"],
  "sources_used": ["inventario_operativo"],
  "count": 1,
  "results": [
    {
      "domain": "inventario-operativo",
      "stage": "seed",
      "matched_anchors": ["ApiTotales"],
      "record": {"id": "asset-1"}
    }
  ],
  "warnings": [],
  "context": {
    "anchors": [
      {
        "value": "ApiTotales",
        "kind": "asset",
        "priority": 100,
        "origin_domain": "inventario-operativo",
        "origin_id": "asset-1"
      }
    ],
    "relations": [
      {
        "source": "ApiTotales",
        "relation": "runs_on",
        "target": "servidor02",
        "evidence_domain": "inventario-operativo",
        "evidence_id": "asset-1"
      }
    ]
  }
}
```

`--limit` se aplica por dominio en la busqueda inicial y vale 5 por defecto. El
limite de expansion es interno y fijo. `context` no acepta dominios configurables,
profundidad, SQL, ficheros ni busqueda semantica en esta V1.

## Contrato JSON comun

Las respuestas enrutadas correctamente por el orquestador incluyen las claves comunes
y diagnostico de ejecucion:

```json
{
  "ok": true,
  "command": "search",
  "domain": "conocimiento",
  "query": {},
  "source_order": [],
  "sources_used": [],
  "count": 0,
  "results": [],
  "warnings": [],
  "execution": {
    "duration_ms": 12,
    "orchestrator_duration_ms": 12,
    "returned_count": 0,
    "total_count": 0,
    "output_bytes": 320,
    "truncated": false
  }
}
```

Los campos propios de `execution` que aporte un wrapper se conservan. El orquestador
anade sus metricas comunes sin sustituirlos. Para `search`, `latest` y `context`, la
respuesta JSON tiene un presupuesto de 128 KiB. Si se supera, se conservan resultados
completos hasta el limite y se anade un warning `response_truncated`; debe repetirse la
consulta con `--compact`, menor `--limit` o filtros mas concretos.

El dominio `archivos`, por ejemplo, conserva ademas el target y la herramienta usada:

```json
{
  "execution": {
    "target": "local",
    "tool": "everything-es",
    "duration_ms": 12,
    "returned_count": 10,
    "total_count": 27,
    "truncated": true
  }
}
```

Si un dominio no existe, la respuesta tambien es JSON:

```json
{
  "ok": false,
  "command": null,
  "domain": "desconocido",
  "query": {},
  "source_order": [],
  "sources_used": [],
  "count": 0,
  "results": [],
  "warnings": ["unknown_domain"]
}
```

## Wrapper de conocimiento

Punto de entrada directo:

```powershell
python tools\conocimiento_empresa\conocimiento_wrapper.py <comando> [opciones]
```

Comandos:

- `info`: diagnostico de ruta base, extensiones soportadas y exclusiones.
- `latest --limit 5`: ultimos registros de conocimiento, ordenados por la fecha interna del apunte y usando modificacion como desempate/fallback.
- `search --text "..." --limit 10`: busqueda textual simple sobre registros de conocimiento, ordenada por relevancia ligera y fecha interna.
- `get --id "ruta/relativa.txt"` o `get --path "ruta\relativa.txt"`: recupera un apunte.
- `add`: registra una nueva entrada estructurada de conocimiento.

`latest` y `search` aceptan `--compact`. Este modo devuelve solo identificacion,
clasificacion y resumen; omite `preview`, listas de detalle y `record`. Para consumo
desde un LLM debe usarse en descubrimientos amplios, especialmente con
`--include-index` o `--include-templates`. El detalle completo se recupera despues con
`get`.

Ejemplo de alta:

```powershell
python tools\empresa_llm\empresa_cli.py conocimiento add `
  --category sistemas `
  --title "Mi sistema" `
  --type sistema `
  --status validado `
  --source "usuario + codigo" `
  --context "Sistema interno confirmado." `
  --knowledge "Hecho reutilizable que debe condicionar futuras decisiones." `
  --evidence "Ruta, comando, tabla, validacion o documento que lo sustenta."
```

Campos obligatorios de `add`:

- `--category`: `convenciones`, `sistemas`, `procesos`, `decisiones` o `incidencias`.
- `--title`
- `--type`: `convencion`, `sistema`, `proceso`, `decision` o `incidencia`.
- `--status`: `validado`, `parcial` u `obsoleto`.
- `--source`
- `--context`
- `--knowledge`
- `--evidence`

Opcionales:

- `--implications`
- `--pending`
- `--date DD-MM-YYYY` o `--date YYYY-MM-DD`; si se omite, usa la fecha local actual.
- `--slug`; si se omite, se genera desde el titulo.
- `--featured`; ademas del indice de categoria, enlaza la entrada desde `INDICE.txt` raiz.

`add` crea `categoria/slug.txt`, actualiza `categoria/INDICE.txt` y falla si el fichero destino ya existe. No escribe en `catalogo/` ni en `plantillas/`.

Por defecto, `latest`, `search` y `get` tratan la base como registros de conocimiento y excluyen:

- `INDICE.txt`
- `plantillas/`
- `catalogo/`

Se pueden incluir explicitamente con:

```powershell
--include-index
--include-templates
--include-catalogo
```

Ruta base por defecto:

```text
D:\resilio\dropbox\Programacion\Data\conocimiento_empresa
```

Cada resultado de conocimiento incluye:

```json
{
  "id": "sistemas/gestion-palets.txt",
  "source": "conocimiento_empresa",
  "path": "sistemas/gestion-palets.txt",
  "title": "GestionPalets",
  "created_at": "2026-06-01T10:00:00",
  "updated_at": "2026-06-20T12:00:00",
  "extension": ".txt",
  "size_bytes": 1234,
  "preview": "...",
  "category": "sistemas",
  "kind": "sistema",
  "status": "validado",
  "knowledge_date": "2026-05-14",
  "summary": "Aplicacion WPF interna para gestion de palets...",
  "key_points": [],
  "evidence": [],
  "implications": [],
  "pending": [],
  "record": {
    "metadata": {},
    "sections_available": []
  }
}
```

`get` anade `content`, limitado.

## Wrapper de archivos

Punto de entrada directo:

```powershell
python tools\archivos_llm\archivos_wrapper.py <comando> [opciones]
```

Comandos:

- `estado`: comprueba Everything, `es.exe`, IPC, ripgrep y la configuracion de raices.
- `buscar-rutas`: consulta el indice de Everything sin leer contenidos.
- `buscar-contenido`: ejecuta ripgrep sobre una raiz o hasta 20 rutas autorizadas.
- `leer-fragmento`: devuelve un rango de lineas con un maximo absoluto de 64 KiB.

Perfiles:

- `--profile desarrollo` es el valor por defecto. Usa `ARCHIVOS_ALLOWED_ROOTS`,
  respeta ficheros ignore y excluye carpetas de build y dependencias.
- `--profile auditoria` descubre todos los volumenes fijos locales, no aplica las
  exclusiones de desarrollo y hace que ripgrep incluya ocultos e ignore reglas ignore.
  Las operaciones exigen una sesion administrativa y `--case-id`.

El perfil de auditoria amplia el ambito, no los limites de salida. Mantiene el modo de
solo lectura, el rechazo de binarios para fragmentos y la proteccion de rutas sensibles.
`coverage` informa de los volumenes considerados y marca cobertura parcial cuando la
sesion no tiene privilegios o alguna raiz no es accesible.

```powershell
python tools\empresa_llm\empresa_cli.py archivos estado --profile desarrollo
python tools\empresa_llm\empresa_cli.py archivos estado --profile auditoria --case-id IR-20260728-01
python tools\empresa_llm\empresa_cli.py archivos buscar-rutas --profile auditoria --case-id IR-20260728-01 --text "*.exe" --modified-from "2026-07-25" --limit 100
```

Configuracion por entorno:

```powershell
$env:ARCHIVOS_ALLOWED_ROOTS="D:\resilio\dropbox\Programacion;C:\Users\mlago\Documents\Visual Studio 2022\Projects"
$env:ARCHIVOS_ES_PATH="C:\ruta\es.exe"             # opcional
$env:ARCHIVOS_EVERYTHING_PATH="C:\ruta\Everything.exe" # opcional, diagnostico
$env:ARCHIVOS_RG_PATH="C:\ruta\rg.exe"             # opcional
$env:ARCHIVOS_EXCLUDED_DIRS="packages,dist"        # opcional, se suma a las exclusiones base
```

`ARCHIVOS_ALLOWED_ROOTS` es obligatorio para el perfil `desarrollo`. Las rutas se
separan con `;` en Windows. En `auditoria`, las raices proceden de los volumenes fijos
detectados y no de esta variable. El wrapper no inicia Everything, no sigue enlaces
fuera del ambito resuelto y rechaza rutas sensibles para busqueda de contenido y lectura.

Limites:

- rutas: 50 por defecto, 200 maximo;
- coincidencias: 100 por defecto, 500 maximo;
- contexto: 10 lineas por lado;
- fragmento: 500 lineas y 64 KiB;
- timeout: 10 segundos por defecto, 60 maximo.

`buscar-contenido` es literal por defecto. Usar `--regex` solo cuando se necesite una
expresion regular. `archivos` no participa en `search` multidominio: requiere una
operacion y una raiz explicitas.

Dependencias:

- Everything 1.4 o posterior, instalado y ejecutandose.
- `es.exe`, configurado con `ARCHIVOS_ES_PATH`, disponible en PATH o junto a Everything.
- ripgrep (`rg.exe`), configurado con `ARCHIVOS_RG_PATH` o disponible en PATH.

La disponibilidad real se comprueba sin modificar el sistema:

```powershell
python tools\empresa_llm\empresa_cli.py archivos estado
```

El wrapper no descarga, instala ni inicia estas herramientas. Si `es.exe` no existe o
Everything no responde por IPC, `buscar-rutas` falla de forma estructurada. MarkItDown,
la extraccion de documentos no textuales y la ejecucion remota mediante WinRM quedan
fuera de esta version. El parametro `--target` sigue aceptando solo `local`; el perfil
de auditoria no instala Everything automaticamente ni sustituye un triage forense.

## Diferencia entre dominios

- `catalogo` responde sobre catalogo tecnico: modulos, referencias, componentes, variantes y contexto de catalogo. Mantiene su contrato y comandos propios.
- `conocimiento` responde sobre apuntes generales internos: sistemas, procesos, decisiones, incidencias y convenciones.
- `inventario-operativo` responde sobre ubicacion y operativa basica de servicios, APIs, scripts, apps y jobs internos.
- `personal` responde sobre recetas, compras, mantenimientos, decisiones y otras notas personales persistentes.
- `registro` responde sobre actividad tecnica historica registrada desde Codex: cambios, validaciones, bloqueos, proyectos, tags, ficheros, SQL y pendientes.
- `sesiones` recupera evidencia literal de conversaciones historicas de Codex. No representa conocimiento vigente y no participa todavia en `search` multidominio ni en `context`.
- `sqlserver` ejecuta consultas SQL Server de solo lectura contra un target explicito (`general` o `semanal`). No participa en busqueda multidominio porque puede tocar datos reales.
- `archivos` localiza rutas y contenido de forma acotada. No participa en busqueda multidominio porque exige raices autorizadas y una operacion explicita.

Por defecto, `conocimiento` excluye `conocimiento_empresa\catalogo` para evitar mezclarlo con el wrapper especializado de catalogo. Puede incluirse explicitamente con `--include-catalogo`.

`conocimiento add` es escritura controlada para hechos persistentes confirmados. No debe usarse para hipotesis, debugging temporal ni notas de conversacion sin valor futuro.

`registro add` es escritura controlada local para actividad tecnica. No sincroniza con servicios externos y no expone campos legacy de integraciones antiguas.

`inventario-operativo` permite altas manuales validadas mediante `add`. La v1 no descubre automaticamente servicios en NAS, hosts, Docker ni repositorios.

## Wrapper de sesiones

Punto de entrada directo:

```powershell
python ..\VisorCodex\sessions_wrapper.py <comando> [opciones]
```

Expone `info`, `search` y `get` en modo de solo lectura. Trabaja sobre el manifiesto
de VisorCodex y normaliza cada rollout bajo demanda; no usa SQLite ni mantiene un
indice adicional. `search` consulta mensajes reales, respuestas visibles e
interacciones, excluyendo contexto inyectado y acciones salvo `--include-actions`.
`get` acepta un `session_id` completo o un prefijo unico y permite acotar con
`--turn <numero|turn_id>`. Para consumo desde un LLM se recomienda `--compact`:
en `search` elimina campos duplicados y rutas repetidas; en `get` devuelve mensajes
e interacciones con metadatos minimos. Las acciones de un turno compacto solo se
incluyen con `--include-actions`. Sin `--compact` se conserva la salida completa.

El wrapper avisa con `manifest_stale:age_hours=<n>` cuando el manifiesto fue generado
hace mas de 24 horas. `info` incluye `manifest_age_seconds` y
`latest_session_started_at`; el aviso indica que las sesiones mas recientes pueden no
estar indexadas, pero no regenera el manifiesto automaticamente.

Los resultados de este dominio son evidencia historica de apoyo: pueden contener
hipotesis o decisiones obsoletas y deben contrastarse con el codigo o conocimiento
vigente.

Este dominio es local: necesita las rutas de `.codex-accounts` presentes en el PC.
El `programacion-mcp` remoto no puede consumirlo mientras los rollouts no esten
disponibles en su host.

## Wrapper personal

Punto de entrada directo:

```powershell
python tools\personal_llm\personal_wrapper.py <comando> [opciones]
```

La fuente canonica es `Programacion/Data/personal/personal.sqlite3`. La raiz se toma
de `PROGRAMACION_ROOT` o se deriva de la ubicacion del wrapper. El volumen
sincronizado `Programacion` es la unica fuente de verdad.

Expone `info`, `add`, `latest`, `search` y `get`. El alta admite categoria y estado
abiertos, titulo, texto libre, un objeto `data_json`, tags, origen y timestamp ISO.
Las consultas permiten salida compacta y filtros por categoria, tag, estado y fechas.

En produccion el unico escritor es `programacion-mcp` mediante `personal_add`. Las
copias sincronizadas del PC y otros equipos se usan en lectura. El wrapper conserva
`add` para la implementacion MCP, tests y mantenimiento controlado, pero no debe
usarse para escribir simultaneamente desde otro equipo. SQLite usa journal `DELETE`,
no WAL, para no sincronizar ficheros `-wal` y `-shm`.

No se permiten secretos, credenciales ni numeros completos de tarjeta. `data_json`
debe ser siempre un objeto JSON.

## Wrapper de SQL Server

Punto de entrada directo:

```powershell
python tools\sqlserver_llm\sqlserver_wrapper.py <comando> [opciones]
```

Requisitos:

- Paquete Python `mssql-python`.
- Configuracion local en `tools\sqlserver_llm\.env` siguiendo `tools\sqlserver_llm\.env.example`.
- Usuario SQL de solo lectura. El wrapper tambien bloquea DML/DDL antes de ejecutar.

Comandos:

- `info`: diagnostico del driver y targets configurados, sin mostrar secretos.
- `query --target general|semanal --sql "..."`: ejecuta `SELECT` o CTE de solo lectura.
- `query --target general|semanal --file consulta.sql`: lee la consulta desde fichero.
- `describe --target general|semanal --object dbo.TablaOVista`: lista columnas usando metadatos SQL Server.

Reglas:

- El target es obligatorio para evitar mezclar roles de instancia.
- `general` usa las variables `SQLSERVER_PRODUCCION_*` y representa la instancia `sqlserver`: tablas generales, registros y tracking.
- `semanal` usa las variables `SQLSERVER_PRUEBAS_*` y representa `sqlserver.dsantos.com\pruevas`: tablas productivas del proceso semanal de muebles y piezas. La palabra `pruebas` aqui no significa entorno de pruebas.
- Los alias antiguos `produccion`, `prod` y `pruebas` se aceptan por compatibilidad, pero no son los nombres recomendados.
- Solo se permiten consultas que empiezan por `SELECT` o `WITH`.
- Se bloquean tokens de escritura o administracion como `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `CREATE`, `ALTER`, `DROP`, `TRUNCATE`, `EXEC`, `USE`, `GRANT`, `BACKUP`, `RESTORE` y `DBCC`.
- `--max-rows` limita filas devueltas, con maximo interno de `1000`.
- Los parametros se pasan con `--param`, repetible, y se enlazan como `?` segun DB-API.

Ejemplo de `.env`:

```env
# Target wrapper: general. Instancia sqlserver para tablas generales, registros y tracking.
SQLSERVER_PRODUCCION_SERVER=sqlserver
SQLSERVER_PRODUCCION_DATABASE=Totales
SQLSERVER_PRODUCCION_USER=usuario_lectura
SQLSERVER_PRODUCCION_PASSWORD=...
SQLSERVER_PRODUCCION_ENCRYPT=yes
SQLSERVER_PRODUCCION_TRUST_SERVER_CERTIFICATE=yes

# Target wrapper: semanal. Instancia sqlserver.dsantos.com\pruevas para produccion semanal de muebles/piezas.
SQLSERVER_PRUEBAS_SERVER=sqlserver\pruebas
SQLSERVER_PRUEBAS_DATABASE=Totales
SQLSERVER_PRUEBAS_USER=usuario_lectura
SQLSERVER_PRUEBAS_PASSWORD=...
SQLSERVER_PRUEBAS_ENCRYPT=yes
SQLSERVER_PRUEBAS_TRUST_SERVER_CERTIFICATE=yes
```

## Wrapper de inventario-operativo

Punto de entrada directo:

```powershell
python tools\inventario_operativo\inventario_wrapper.py <comando> [opciones]
```

Comandos:

- `info`: diagnostico de SQLite, conteos y valores soportados.
- `add`: registra o actualiza un activo operativo validado y crea la base si no existe.
- `latest --limit 10`: ultimos activos por `updated_at DESC`.
- `search --text "..." --limit 10`: busqueda textual en nombre, host, ruta, endpoint, descripcion, dependencias, tags, notas y evidencia.
- `get --id "<id>"`: recupera un activo concreto.

`add` detecta entradas relacionadas por nombre, ruta, entrypoint o URL. Si devuelve `related_records_found`, usar `--update-id <id>` para actualizar una ficha existente o `--force-new` solo si se confirmo que es una pieza distinta.

Ejemplo de alta:

```powershell
python tools\empresa_llm\empresa_cli.py registro add `
  --project "webInterna" `
  --category "documentation" `
  --summary "Resumen corto" `
  --detail "Detalle tecnico" `
  --validation "Validacion realizada" `
  --result "ok" `
  --file "ruta/relativa.cs" `
  --sql-object "dbo.Tabla" `
  --db-target "Totales" `
  --pending "Pendiente concreto" `
  --tag "sqlserver"
```

Campos obligatorios de `add`:

- `--category`: `code`, `sql`, `infra`, `validation`, `decision`, `documentation` o `process`.
- `--summary`.

Campos opcionales utiles:

- `--project`, `--project-path`, `--detail`, `--validation`, `--result`.
- `--file`, `--sql-object`, `--db-target`, `--pending`, `--tag` son repetibles.

Filtros utiles para `latest` y `search`:

```powershell
--kind api
--host nas
--status activo
--tag docker
--compact
```

Ruta base por defecto:

```text
D:\resilio\dropbox\Programacion\Data\inventario-operativo\inventario.sqlite3
```

Cada resultado de inventario incluye:

```json
{
  "id": "nas-api-youtube-audio-api",
  "source": "inventario_operativo",
  "title": "youtube-audio-api",
  "name": "youtube-audio-api",
  "kind": "api",
  "host": "nas",
  "location": "/volume1/docker/youtube-audio-api",
  "entrypoint": "docker compose service youtube_audio_api",
  "url": "http://nas:8780",
  "port": "8780",
  "status": "activo",
  "dependencies": [],
  "tags": [],
  "evidence": "docker compose revisado",
  "source_project": "",
  "context_root": "",
  "preview": "..."
}
```

## Wrapper de registro

Punto de entrada directo:

```powershell
python tools\registro_actividad\registro_wrapper.py <comando> [opciones]
```

Comandos:

- `info`: diagnostico de SQLite, conteos por categoria/resultado y proyectos principales.
- `latest --limit 10`: ultimos registros por `timestamp DESC`.
- `search --text "..." --limit 10`: busqueda textual en resumen, detalle, validacion, proyecto, tags, ficheros, SQL, BDs y pendientes.
- `get --id "<id>"`: recupera un registro concreto.
- `add`: registra una entrada local de actividad tecnica.

Ejemplo de alta:

```powershell
python tools\empresa_llm\empresa_cli.py registro add `
  --project "webInterna" `
  --category "documentation" `
  --summary "Resumen corto" `
  --detail "Detalle tecnico" `
  --validation "Validacion realizada" `
  --result "ok" `
  --file "ruta/relativa.cs" `
  --sql-object "dbo.Tabla" `
  --db-target "Totales" `
  --pending "Pendiente concreto" `
  --tag "sqlserver"
```

Campos obligatorios de `add`:

- `--category`: `code`, `sql`, `infra`, `validation`, `decision`, `documentation` o `process`.
- `--summary`.

Campos opcionales utiles:

- `--project`, `--project-path`, `--detail`, `--validation`, `--result`.
- `--file`, `--sql-object`, `--db-target`, `--pending`, `--tag` son repetibles.

Filtros utiles para `latest` y `search`:

```powershell
--project webInterna
--category code
--result warning
--tag gestion-montaje
--pending visual
--since 2026-06-01
--until 2026-06-30
--compact
```

Estos filtros estan pensados sobre todo como API interna para el LLM. El usuario puede pedir en lenguaje natural cosas como "busca en registro los ultimos warnings de webInterna sobre montaje" y el LLM traduce a los filtros adecuados.

Ruta base por defecto:

```text
D:\resilio\dropbox\Programacion\Data\registro-actividad\registro.sqlite3
```

Cada resultado de registro incluye:

```json
{
  "id": "...",
  "source": "registro_actividad",
  "title": "Creado wrapper de registro",
  "timestamp": "2026-06-25T09:00:00+02:00",
  "project": "procesaCatalogo",
  "category": "code",
  "result": "ok",
  "summary": "...",
  "detail": "...",
  "validation": "...",
  "files": [],
  "sql_objects": [],
  "db_targets": [],
  "pending": [],
  "tags": [],
  "origin": "codex",
  "context_root": "...",
  "preview": "..."
}
```

No expone campos legacy de integraciones antiguas.

Las respuestas de `latest` y `search` incluyen `overview` con resumen de proyectos, categorias, resultados, pendientes y fecha mas reciente dentro del lote devuelto.

## Limites y exclusiones

El wrapper de conocimiento solo lee extensiones de texto razonables:

- `.md`
- `.txt`
- `.json`
- `.yaml`
- `.yml`
- `.csv`
- `.log`

Excluye:

- binarios y extensiones no permitidas
- `.git`, `__pycache__`, `.venv`, `venv`, `env`, `node_modules`
- `.env`
- rutas con marcadores sensibles como `secret`, `credential`, `token`, `password`, `apikey`
- ficheros mayores de `512 KiB`
- `catalogo/` salvo `--include-catalogo`
- `INDICE.txt` salvo `--include-index`
- `plantillas/` salvo `--include-templates`

Limites:

- maximo aproximado de `2000` ficheros por recorrido
- preview de `400` caracteres
- contenido de `get` limitado a `20000` caracteres

## Uso desde ChatGPT/MCP

Usar `empresa_cli.py` como entrada comun para lecturas y escrituras soportadas.

Reglas recomendadas para el consumidor LLM:

```text
Consulta fuentes locales con tools\empresa_llm\empresa_cli.py.
Usa el dominio catalogo para preguntas de catalogo tecnico.
Usa el dominio conocimiento para reglas internas, sistemas, procesos, incidencias y decisiones.
Usa el dominio registro para revisar o crear actividad tecnica local.
Para preguntas humanas, preferir "busca en registro..." y dejar que el LLM elija filtros.
No leas ficheros directamente si el wrapper devuelve resultados suficientes.
Si count es 0, no inventes datos.
Si ok es false, informa del warning/error y no asumas contenido no consultado.
```

## Validacion rapida

```powershell
python tools\conocimiento_empresa\conocimiento_wrapper.py info
python tools\conocimiento_empresa\conocimiento_wrapper.py latest --limit 5
python tools\conocimiento_empresa\conocimiento_wrapper.py search --text "test" --limit 5
python tools\registro_actividad\registro_wrapper.py info
python tools\registro_actividad\registro_wrapper.py latest --limit 5
python tools\registro_actividad\registro_wrapper.py search --text "montaje" --limit 5
python tools\inventario_operativo\inventario_wrapper.py info
python tools\sqlserver_llm\sqlserver_wrapper.py info
python tools\empresa_llm\empresa_cli.py conocimiento latest --limit 5
python tools\empresa_llm\empresa_cli.py registro latest --limit 5
python tools\empresa_llm\empresa_cli.py inventario-operativo latest --limit 5
python tools\empresa_llm\empresa_cli.py sqlserver info
python tools\empresa_llm\empresa_cli.py archivos estado
python tools\empresa_llm\empresa_cli.py catalogo search --dataset auto --text portafregadero --limit 2
python tools\empresa_llm\empresa_cli.py search --text "orden salida" --domains conocimiento,catalogo --limit 10
```
