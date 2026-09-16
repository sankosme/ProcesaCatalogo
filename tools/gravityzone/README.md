# GravityZone wrapper

Wrapper PowerShell 7 limitado para la API pública JSON-RPC de Bitdefender GravityZone.

## Configuración

La API key se lee exclusivamente de `GRAVITYZONE_API_KEY`. No se admite en parámetros ni en ficheros JSON.

```powershell
$env:GRAVITYZONE_API_URL = 'https://cloudgz.gravityzone.bitdefender.com/api'
$env:GRAVITYZONE_API_KEY = '<configurar fuera del chat y del repositorio>'
$env:GRAVITYZONE_TIMEOUT_SECONDS = '30'
```

Usar la URL exacta mostrada en **My Account > Control Center API**. `config.json` solo contiene opciones no sensibles y puede indicarse mediante `-ConfigPath`.

Opciones externas:

| Variable | Predeterminado | Uso |
|---|---:|---|
| `GRAVITYZONE_TIMEOUT_SECONDS` | 30 | Timeout HTTP |
| `GRAVITYZONE_MAX_RETRIES` | 3 | Reintentos transitorios |
| `GRAVITYZONE_MAX_PAGES` | 20 | Tope de paginación automática |
| `GRAVITYZONE_PER_PAGE` | 100 | Tamaño de página |
| `GRAVITYZONE_REQUESTS_PER_SECOND` | 8 | Límite local preventivo |
| `GRAVITYZONE_MAX_TASK_PROBES` | 100 | Tareas inspeccionadas por `endpoint-tasks` |
| `GRAVITYZONE_AUDIT_LOG` | `%LOCALAPPDATA%\Santos\GravityZone\audit\operations.jsonl` | Auditoría saneada |
| `GRAVITYZONE_PLAN_ROOT` | `%LOCALAPPDATA%\Santos\GravityZone\plans\` | Planes de escaneo |

Los datos operativos se guardan fuera del repositorio. Las variables anteriores permiten sobrescribir esas rutas cuando sea necesario.

## Uso

```powershell
pwsh -NoProfile -File .\tools\gravityzone\gravityzone.ps1 connection-test

pwsh -NoProfile -File .\tools\gravityzone\gravityzone.ps1 endpoint-find `
  -Hostname PC-OFICINA-01

pwsh -NoProfile -File .\tools\gravityzone\gravityzone.ps1 endpoint-status `
  -EndpointId 0123456789abcdef01234567

pwsh -NoProfile -File .\tools\gravityzone\gravityzone.ps1 incidents-list `
  -Hostname PC-OFICINA-01 `
  -StartDate '2026-07-01T00:00:00Z'
```

Selectores de endpoint: `-Hostname`, `-EndpointId` o `-IpAddress`. Cuando un comando requiere un endpoint debe indicarse exactamente uno. Los hostnames e IP se validan por coincidencia exacta después de consultar la API; nunca se elige un candidato ambiguo.

## Comandos

| Comando | API pública utilizada | Nota |
|---|---|---|
| `connection-test` | General y sondas de lectura habilitadas | Valida conexión, autenticación, scopes y permisos observables |
| `api-key-details` | `getApiKeyDetails` | No devuelve la clave |
| `endpoint-find`, `endpoints-list` | `getEndpointsList` | Coincidencia exacta local |
| `endpoint-status` | `getManagedEndpointDetails` | Endpoint administrado |
| `endpoint-tasks` | `getScanTasksList`, `getTaskStatus` | Solo tareas de análisis |
| `task-status` | `getTaskStatus` | Consulta por task ID |
| `detections-list` | `getIncidentsList` | Proyección parcial de incidentes |
| `incidents-list`, `incident-details` | `getIncidentsList`, `getIncident` | Requiere API/licencia de incidentes |
| `quarantine-list` | `getQuarantineItemsList` | Solo lectura |
| `policies-list`, `policy-details` | `getPoliciesList`, `getPolicyDetails` | Solo lectura |
| `reports-list` | `getReportsList` | Informes programados visibles por la clave |
| `scan-quick`, `scan-full` | `createScanTask`, `getTaskStatus` | Plan/hash/confirmación obligatorios |

No existe un comando para invocar métodos JSON-RPC arbitrarios.

## Escaneos

La primera llamada siempre es un dry-run:

```powershell
pwsh -NoProfile -File .\tools\gravityzone\gravityzone.ps1 scan-quick `
  -Hostname PC-OFICINA-01
```

La respuesta incluye `plan_path` y `plan_hash`. Tras mostrar el impacto y recibir una confirmación explícita en un mensaje posterior:

```powershell
pwsh -NoProfile -File .\tools\gravityzone\gravityzone.ps1 scan-quick `
  -Execute `
  -PlanPath '<ruta devuelta>' `
  -PlanHash '<hash devuelto>' `
  -Confirm `
  -ConfirmationReference 'chat-20260728-confirmacion-1'
```

La ejecución vuelve a validar la identidad, crea una tarea para un único endpoint y comprueba que el task ID existe. No espera a que finalice el análisis.

## Contrato JSON

Todos los comandos devuelven:

```json
{
  "ok": true,
  "domain": "gravityzone",
  "command": "endpoint-status",
  "query": {},
  "sources_used": [],
  "count": 0,
  "results": [],
  "warnings": []
}
```

Los fallos añaden:

```json
{
  "error": {
    "code": "",
    "message": "",
    "details": ""
  }
}
```

El proceso termina con código `0` solo si `ok` es `true`. `warnings` y `sources_used` forman parte del resultado y no deben ignorarse.

## Operaciones no soportadas

- Aislar o retirar el aislamiento.
- Restaurar o eliminar cuarentena.
- Crear listas de bloqueo.
- Modificar o asignar políticas.
- Añadir excepciones web, URL o dominios.
- Modificar Content Control.
- Automatizar o reutilizar APIs internas de la consola web.

Estas capacidades quedan fuera de esta versión aunque alguna tenga un método público independiente. No se debe deducir soporte API a partir de la consola.

## Fuentes oficiales

- [Public API](https://www.bitdefender.com/business/support/en/77209-125277-public-api.html)
- [API usage examples](https://www.bitdefender.com/business/support/en/77211-141188-api-usage-examples.html)
- [API rate limits](https://www.bitdefender.com/business/support/en/77209-394430-api-rate-limits.html)
- [getEndpointsList](https://www.bitdefender.com/business/support/en/77209-128483-getendpointslist.html)
- [getIncidentsList](https://www.bitdefender.com/business/support/en/77209-1463999-getincidentslist.html)
- [createScanTask](https://www.bitdefender.com/business/support/en/77209-128495-createscantask.html)
- [getTaskStatus](https://www.bitdefender.com/business/support/en/77211-440638-gettaskstatus.html)
