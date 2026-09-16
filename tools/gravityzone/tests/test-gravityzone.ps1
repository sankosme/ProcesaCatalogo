[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Import-Module (Join-Path (Split-Path -Parent $PSScriptRoot) 'GravityZone.Core.psm1') -Force

$script:Passed = 0
$script:Failed = 0
$script:TestRoot = Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))) ".tmp\gravityzone-tests\$([guid]::NewGuid().ToString('N'))"

function Assert-True {
	param([bool]$Condition, [string]$Message)
	if (-not $Condition) { throw $Message }
}

function Assert-Equal {
	param([object]$Actual, [object]$Expected, [string]$Message)
	if ("$Actual" -ne "$Expected") {
		throw "$Message. Esperado='$Expected'; actual='$Actual'."
	}
}

function Invoke-TestCase {
	param([string]$Name, [scriptblock]$Body)
	try {
		& $Body
		$script:Passed++
		Write-Host "[PASS] $Name"
	}
	catch {
		$script:Failed++
		Write-Host "[FAIL] $Name - $($_.Exception.Message)"
	}
}

function New-TestConfiguration {
	[pscustomobject]@{
		ApiUrl            = 'https://gravityzone.test/api'
		ApiKey            = 'test-api-key-never-log'
		TimeoutSeconds    = 1
		MaxRetries        = 0
		MaxPages          = 2
		PerPage           = 2
		RequestsPerSecond = 0
		MaxTaskProbes     = 10
		AuditPath         = Join-Path $script:TestRoot 'audit.jsonl'
		PlanRoot          = Join-Path $script:TestRoot 'plans'
		AuditEnabled      = $false
		DiagnosticLog     = $false
		DiagnosticLogPath = Join-Path $script:TestRoot 'diagnostic.jsonl'
	}
}

function New-RpcSuccess {
	param([object]$Result)
	[pscustomobject]@{
		StatusCode = 200
		Content = (@{ jsonrpc = '2.0'; result = $Result; id = 'test' } | ConvertTo-Json -Compress -Depth 20)
		Headers = @{}
		TransportError = $null
	}
}

function New-RpcError {
	param([int]$Code, [string]$Message)
	[pscustomobject]@{
		StatusCode = 200
		Content = (@{ jsonrpc = '2.0'; error = @{ code = $Code; message = $Message }; id = 'test' } | ConvertTo-Json -Compress -Depth 20)
		Headers = @{}
		TransportError = $null
	}
}

function New-TestEndpoint {
	param([string]$Id = 'endpoint-1', [string]$Name = 'PC-UNO')
	[pscustomobject]@{
		id = $Id
		name = $Name
		fqdn = "$Name.factory.local"
		ip = @('10.10.10.20')
	}
}

Invoke-TestCase 'Clave válida' {
	$config = New-TestConfiguration
	$transport = { param($request) New-RpcSuccess @{ enabledApis = @('Network'); createdAt = '2026-07-28T00:00:00Z' } }
	$result = Invoke-GzCommand -Command api-key-details -Configuration $config -Transport $transport
	Assert-True $result.ok 'La clave válida debía producir ok=true'
	Assert-Equal $result.results[0].enabledApis[0] 'Network' 'Scope inesperado'
}

Invoke-TestCase 'Connection test enumera scopes y ejecuta sondas habilitadas' {
	$config = New-TestConfiguration
	$methods = [Collections.Generic.List[string]]::new()
	$transport = {
		param($request)
		$methods.Add($request.Method)
		if ($request.Method -eq 'getApiKeyDetails') {
			return New-RpcSuccess @{ enabledApis = @('Network', 'Incidents'); createdAt = '2026-07-28T00:00:00Z' }
		}
		return New-RpcSuccess @{ items = @(); hasMoreRecords = $false }
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command connection-test -Configuration $config -Transport $transport
	Assert-True $result.ok 'La conectividad y autenticación debían validarse'
	Assert-Equal $result.count 5 'Debía devolver la matriz de cinco APIs comprobables'
	Assert-True ($methods -contains 'getEndpointsList') 'Debía sondear Network'
	Assert-True ($methods -contains 'getIncidentsList') 'Debía sondear Incidents'
	Assert-True (-not ($methods -contains 'getPoliciesList')) 'No debía sondear un scope deshabilitado'
}

Invoke-TestCase 'Clave inválida' {
	$config = New-TestConfiguration
	$transport = {
		param($request)
		[pscustomobject]@{ StatusCode = 401; Content = ''; Headers = @{}; TransportError = 'Unauthorized' }
	}
	$result = Invoke-GzCommand -Command api-key-details -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'authentication_failed' 'Código de autenticación incorrecto'
}

Invoke-TestCase 'API sin permisos' {
	$config = New-TestConfiguration
	$transport = {
		param($request)
		[pscustomobject]@{ StatusCode = 403; Content = ''; Headers = @{}; TransportError = 'Forbidden' }
	}
	$result = Invoke-GzCommand -Command policies-list -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'permission_denied' 'Código de permiso incorrecto'
}

Invoke-TestCase 'Endpoint inexistente' {
	$config = New-TestConfiguration
	$transport = { param($request) New-RpcSuccess @{ items = @(); hasMoreRecords = $false } }
	$result = Invoke-GzCommand -Command endpoint-find -Hostname 'NO-EXISTE' -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'endpoint_not_found' 'Debía detectar endpoint inexistente'
	Assert-Equal $result.count 0 'El resultado debía estar vacío'
}

Invoke-TestCase 'Endpoint ambiguo' {
	$config = New-TestConfiguration
	$transport = {
		param($request)
		New-RpcSuccess @{ items = @((New-TestEndpoint 'endpoint-1' 'PC-DUP'), (New-TestEndpoint 'endpoint-2' 'PC-DUP')); hasMoreRecords = $false }
	}
	$result = Invoke-GzCommand -Command endpoint-find -Hostname 'PC-DUP' -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'ambiguous_endpoint' 'Debía detectar ambigüedad'
	Assert-Equal $result.count 2 'Debía devolver ambos candidatos'
}

Invoke-TestCase 'Respuesta paginada' {
	$config = New-TestConfiguration
	$config.MaxPages = 3
	$transport = {
		param($request)
		if ([int]$request.Parameters.page -eq 1) {
			return New-RpcSuccess @{ items = @((New-TestEndpoint 'endpoint-1' 'PC-1'), (New-TestEndpoint 'endpoint-2' 'PC-2')); hasMoreRecords = $true }
		}
		return New-RpcSuccess @{ items = @((New-TestEndpoint 'endpoint-3' 'PC-3')); hasMoreRecords = $false }
	}
	$result = Invoke-GzCommand -Command endpoints-list -Configuration $config -Transport $transport
	Assert-True $result.ok 'La paginación debía finalizar correctamente'
	Assert-Equal $result.count 3 'Debía agregar ambas páginas'
}

Invoke-TestCase 'Endpoint usa API Network v1.1 y filtro details.name' {
	$config = New-TestConfiguration
	$observed = [Collections.Generic.List[object]]::new()
	$transport = {
		param($request)
		$observed.Add($request)
		New-RpcSuccess @{ items = @(); hasMoreRecords = $false }
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command endpoints-list -Hostname 'PC-UNO' -Configuration $config -Transport $transport
	Assert-True $result.ok 'La consulta debía ser válida'
	Assert-True $observed[0].Url.EndsWith('/v1.1/jsonrpc/network') 'URL Network v1.1 incorrecta'
	Assert-Equal $observed[0].Parameters.filters.details.name 'PC-UNO' 'Filtro details.name incorrecto'
}

Invoke-TestCase 'Timeout normalizado' {
	$config = New-TestConfiguration
	$transport = {
		param($request)
		[pscustomobject]@{ StatusCode = 0; Content = ''; Headers = @{}; TransportError = 'The operation timed out' }
	}
	$result = Invoke-GzCommand -Command reports-list -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'timeout' 'Debía normalizar el timeout'
}

Invoke-TestCase 'Rate limit con reintento' {
	$config = New-TestConfiguration
	$config.MaxRetries = 1
	$calls = [Collections.Generic.List[int]]::new()
	$transport = {
		param($request)
		$calls.Add($request.Attempt)
		if ($request.Attempt -eq 1) {
			return [pscustomobject]@{ StatusCode = 429; Content = ''; Headers = @{}; TransportError = 'Too Many Requests' }
		}
		return New-RpcSuccess @{ items = @(); hasMoreRecords = $false }
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command reports-list -Configuration $config -Transport $transport
	Assert-True $result.ok 'El segundo intento debía funcionar'
	Assert-Equal $calls.Count 2 'Debía realizar un único reintento'
}

Invoke-TestCase 'Error JSON-RPC normalizado' {
	$config = New-TestConfiguration
	$transport = { param($request) New-RpcError -Code -32602 -Message 'Invalid params' }
	$result = Invoke-GzCommand -Command policies-list -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'invalid_parameters' 'Código JSON-RPC incorrecto'
}

Invoke-TestCase 'Secreto redactado en error de transporte' {
	$config = New-TestConfiguration
	$transport = {
		param($request)
		[pscustomobject]@{
			StatusCode = 0
			Content = ''
			Headers = @{}
			TransportError = "Falló una conexión que contenía $($config.ApiKey)"
		}
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command reports-list -Configuration $config -Transport $transport
	$json = $result | ConvertTo-Json -Depth 20
	Assert-True (-not $json.Contains($config.ApiKey)) 'La salida no debe contener la API key'
	Assert-True $json.Contains('[REDACTED]') 'La salida debía indicar redacción'
}

Invoke-TestCase 'Resultado vacío válido' {
	$config = New-TestConfiguration
	$transport = { param($request) New-RpcSuccess @{ items = @(); hasMoreRecords = $false } }
	$result = Invoke-GzCommand -Command reports-list -Configuration $config -Transport $transport
	Assert-True $result.ok 'Una lista vacía debe ser válida'
	Assert-Equal $result.count 0 'El count debía ser cero'
}

Invoke-TestCase 'Cuarentena usa servicio computers y endpointId superior' {
	$config = New-TestConfiguration
	$endpoint = New-TestEndpoint
	$observed = [Collections.Generic.List[object]]::new()
	$transport = {
		param($request)
		$observed.Add($request)
		if ($request.Method -eq 'getManagedEndpointDetails') {
			return New-RpcSuccess $endpoint
		}
		return New-RpcSuccess @{ items = @(); pagesCount = 1; total = 0 }
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command quarantine-list -EndpointId 'endpoint-1' -Configuration $config -Transport $transport
	Assert-True $result.ok 'La consulta de cuarentena debía funcionar'
	$quarantineRequest = @($observed | Where-Object { $_.Method -eq 'getQuarantineItemsList' })[0]
	Assert-True $quarantineRequest.Url.EndsWith('/v1.0/jsonrpc/quarantine/computers') 'URL de cuarentena incorrecta'
	Assert-Equal $quarantineRequest.Parameters.endpointId 'endpoint-1' 'endpointId debía estar en params'
}

Invoke-TestCase 'Detalle de incidente usa parametro id' {
	$config = New-TestConfiguration
	$observed = [Collections.Generic.List[object]]::new()
	$transport = {
		param($request)
		$observed.Add($request)
		New-RpcSuccess @{ incidentId = '0123456789abcdef01234567' }
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command incident-details -IncidentId '0123456789abcdef01234567' -Configuration $config -Transport $transport
	Assert-True $result.ok 'El detalle debía funcionar'
	Assert-Equal $observed[0].Parameters.id '0123456789abcdef01234567' 'getIncident debía usar params.id'
}

Invoke-TestCase 'Incidentes rechazan perPage inferior al minimo oficial' {
	$config = New-TestConfiguration
	$calls = [Collections.Generic.List[int]]::new()
	$transport = { param($request) $calls.Add(1); throw 'No debe llamarse' }.GetNewClosure()
	$result = Invoke-GzCommand -Command incidents-list -PerPage 1 -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'invalid_page_size' 'Debía validar el mínimo de incidentes'
	Assert-Equal $calls.Count 0 'No debía llamar a la API'
}

Invoke-TestCase 'Task status v1.1 usa options' {
	$config = New-TestConfiguration
	$observed = [Collections.Generic.List[object]]::new()
	$transport = {
		param($request)
		$observed.Add($request)
		New-RpcSuccess @{ status = 1; subtasks = @() }
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command task-status -TaskId 'task-1' -Configuration $config -Transport $transport
	Assert-True $result.ok 'El estado de tarea debía funcionar'
	Assert-True $observed[0].Url.EndsWith('/v1.1/jsonrpc/network') 'URL de task status incorrecta'
	Assert-True $observed[0].Parameters.options.returnSubtasks 'returnSubtasks debía estar en options'
	Assert-Equal $observed[0].Parameters.options.page 1 'page debía estar en options'
}

Invoke-TestCase 'Task status pagina subtareas' {
	$config = New-TestConfiguration
	$config.MaxPages = 3
	$transport = {
		param($request)
		if ([int]$request.Parameters.options.page -eq 1) {
			return New-RpcSuccess @{ status = 2; hasMoreSubtasks = $true; subtasks = @(@{ endpointId = 'endpoint-1' }) }
		}
		return New-RpcSuccess @{ status = 2; hasMoreSubtasks = $false; subtasks = @(@{ endpointId = 'endpoint-2' }) }
	}
	$result = Invoke-GzCommand -Command task-status -TaskId 'task-1' -Configuration $config -Transport $transport
	Assert-True $result.ok 'La paginación de subtareas debía funcionar'
	Assert-Equal $result.count 2 'Debía agregar ambas páginas de subtareas'
	Assert-Equal $result.results[0].pagesRead 2 'Debía indicar dos páginas leídas'
}

Invoke-TestCase 'Operación no soportada devuelve JSON contractual' {
	$config = New-TestConfiguration
	$result = Invoke-GzCommand -Command endpoint-isolate -Configuration $config
	Assert-Equal $result.error.code 'unsupported_operation' 'Debía informar operación no soportada'
	Assert-Equal $result.domain 'gravityzone' 'Debía conservar el dominio'
}

Invoke-TestCase 'Filtro no soportado no llama a la API' {
	$config = New-TestConfiguration
	$calls = [Collections.Generic.List[int]]::new()
	$transport = { param($request) $calls.Add(1); throw 'No debe llamarse' }.GetNewClosure()
	$result = Invoke-GzCommand -Command endpoints-list -User 'usuario' -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'unsupported_filter' 'Debía rechazar el filtro'
	Assert-Equal $calls.Count 0 'No debía ejecutar transporte'
}

Invoke-TestCase 'Acción requiere confirmación sin llamar a la API' {
	$config = New-TestConfiguration
	$calls = [Collections.Generic.List[int]]::new()
	$transport = { param($request) $calls.Add(1); throw 'No debe llamarse' }.GetNewClosure()
	$result = Invoke-GzCommand -Command scan-quick -Execute -PlanPath 'x' -PlanHash 'y' -Configuration $config -Transport $transport
	Assert-Equal $result.error.code 'confirmation_required' 'Debía exigir confirmación'
	Assert-Equal $calls.Count 0 'No debía ejecutar transporte'
}

Invoke-TestCase 'Dry-run crea plan y no ejecuta scan' {
	$config = New-TestConfiguration
	$methods = [Collections.Generic.List[string]]::new()
	$endpoint = New-TestEndpoint
	$transport = {
		param($request)
		$methods.Add($request.Method)
		New-RpcSuccess @{ items = @($endpoint); hasMoreRecords = $false }
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command scan-quick -Hostname 'PC-UNO' -Configuration $config -Transport $transport
	Assert-True $result.ok 'El dry-run debía ser válido'
	Assert-True $result.results[0].dry_run 'Debía marcar dry_run'
	Assert-True (Test-Path -LiteralPath $result.results[0].plan_path) 'Debía crear el plan'
	Assert-Equal (@($methods | Where-Object { $_ -eq 'createScanTask' }).Count) 0 'No debía crear tareas'
}

Invoke-TestCase 'Acción cancelada conserva el plan sin ejecutar' {
	$config = New-TestConfiguration
	$endpoint = New-TestEndpoint
	$previewTransport = { param($request) New-RpcSuccess @{ items = @($endpoint); hasMoreRecords = $false } }.GetNewClosure()
	$preview = Invoke-GzCommand -Command scan-full -Hostname 'PC-UNO' -Configuration $config -Transport $previewTransport
	$calls = [Collections.Generic.List[int]]::new()
	$cancelTransport = { param($request) $calls.Add(1); throw 'No debe llamarse' }.GetNewClosure()
	$cancel = Invoke-GzCommand -Command scan-full -Execute -PlanPath $preview.results[0].plan_path -PlanHash $preview.results[0].plan_hash -Configuration $config -Transport $cancelTransport
	Assert-Equal $cancel.error.code 'confirmation_required' 'La cancelación debía detenerse'
	Assert-Equal $calls.Count 0 'No debía ejecutar ninguna llamada'
}

Invoke-TestCase 'Acción ejecutada y verificada mediante mock' {
	$config = New-TestConfiguration
	$endpoint = New-TestEndpoint
	$previewTransport = { param($request) New-RpcSuccess @{ items = @($endpoint); hasMoreRecords = $false } }.GetNewClosure()
	$preview = Invoke-GzCommand -Command scan-quick -Hostname 'PC-UNO' -Configuration $config -Transport $previewTransport
	$methods = [Collections.Generic.List[string]]::new()
	$executeTransport = {
		param($request)
		$methods.Add($request.Method)
		switch ($request.Method) {
			'getManagedEndpointDetails' { return New-RpcSuccess $endpoint }
			'createScanTask' { return New-RpcSuccess @('task-1') }
			'getTaskStatus' { return New-RpcSuccess @{ id = 'task-1'; status = 'pending' } }
			default { throw "Método inesperado: $($request.Method)" }
		}
	}.GetNewClosure()
	$result = Invoke-GzCommand -Command scan-quick -Execute -Confirm `
		-ConfirmationReference 'test-confirmation' `
		-PlanPath $preview.results[0].plan_path `
		-PlanHash $preview.results[0].plan_hash `
		-Configuration $config `
		-Transport $executeTransport
	Assert-True $result.ok "La ejecución simulada debía funcionar: $($result | ConvertTo-Json -Compress -Depth 20)"
	Assert-True $result.results[0].action_executed 'Debía marcar la acción ejecutada'
	Assert-True ($methods -contains 'createScanTask') 'Debía crear la tarea'
	Assert-True ($methods -contains 'getTaskStatus') 'Debía verificar la tarea'
}

Write-Host ''
Write-Host "Passed: $script:Passed"
Write-Host "Failed: $script:Failed"
Write-Host "Artifacts retained: $script:TestRoot"

if ($script:Failed -gt 0) {
	exit 1
}
exit 0
