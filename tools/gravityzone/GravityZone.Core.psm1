Set-StrictMode -Version 3

$script:LastGravityZoneRequestUtc = [datetime]::MinValue

function Get-GzProperty {
	[CmdletBinding()]
	param(
		[Parameter()]
		[AllowNull()]
		[object]$InputObject,

		[Parameter(Mandatory)]
		[string]$Name,

		[Parameter()]
		[AllowNull()]
		[object]$Default = $null
	)

	if ($null -eq $InputObject) {
		return $Default
	}
	if ($InputObject -is [System.Collections.IDictionary]) {
		if ($InputObject.Contains($Name)) {
			return $InputObject[$Name]
		}
		return $Default
	}
	if ($InputObject -is [System.Collections.Specialized.NameValueCollection]) {
		$value = $InputObject.Get($Name)
		if ($null -ne $value) {
			return $value
		}
		return $Default
	}

	$property = $InputObject.PSObject.Properties[$Name]
	if ($null -ne $property) {
		return $property.Value
	}
	return $Default
}

function New-GzResult {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)]
		[string]$Command,

		[Parameter()]
		[AllowNull()]
		[object]$Query = @{}
	)

	[ordered]@{
		ok           = $false
		domain       = 'gravityzone'
		command      = $Command
		query        = $Query
		sources_used = @()
		count        = 0
		results      = @()
		warnings     = @()
		error        = $null
	}
}

function Set-GzResultError {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)]
		[System.Collections.IDictionary]$Result,

		[Parameter(Mandatory)]
		[string]$Code,

		[Parameter(Mandatory)]
		[string]$Message,

		[Parameter()]
		[AllowEmptyString()]
		[string]$Details = ''
	)

	$Result.ok = $false
	$Result.error = [ordered]@{
		code    = $Code
		message = $Message
		details = $Details
	}
	return $Result
}

function ConvertTo-GzSanitizedValue {
	[CmdletBinding()]
	param(
		[Parameter()]
		[AllowNull()]
		[object]$Value
	)

	if ($null -eq $Value) {
		return $null
	}
	if ($Value -is [string] -or $Value -is [ValueType]) {
		return $Value
	}
	if ($Value -is [System.Collections.IDictionary]) {
		$clean = [ordered]@{}
		foreach ($key in $Value.Keys) {
			$keyText = [string]$key
			if ($keyText -match '(?i)(api.?key|authorization|credential|password|secret|token|headers?)') {
				$clean[$keyText] = '[REDACTED]'
			}
			else {
				$clean[$keyText] = ConvertTo-GzSanitizedValue -Value $Value[$key]
			}
		}
		return $clean
	}
	if ($Value -is [System.Collections.IEnumerable]) {
		return @($Value | ForEach-Object { ConvertTo-GzSanitizedValue -Value $_ })
	}

	$object = [ordered]@{}
	foreach ($property in $Value.PSObject.Properties) {
		if ($property.Name -match '(?i)(api.?key|authorization|credential|password|secret|token|headers?)') {
			$object[$property.Name] = '[REDACTED]'
		}
		else {
			$object[$property.Name] = ConvertTo-GzSanitizedValue -Value $property.Value
		}
	}
	return $object
}

function Get-GzConfiguration {
	[CmdletBinding()]
	param(
		[Parameter()]
		[string]$ConfigPath
	)

	$localAppData = [Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)
	if ([string]::IsNullOrWhiteSpace($localAppData)) {
		throw 'configuration_missing|No se pudo resolver la carpeta LocalApplicationData.'
	}
	$runtimeRoot = Join-Path $localAppData 'Santos\GravityZone'
	$fileConfig = $null
	if ($ConfigPath) {
		if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) {
			throw "config_not_found|No se encontró el fichero de configuración: $ConfigPath"
		}
		$fileConfig = Get-Content -Raw -LiteralPath $ConfigPath | ConvertFrom-Json
		foreach ($forbidden in @('apiKey', 'api_key', 'token', 'password', 'authorization')) {
			if ($null -ne $fileConfig.PSObject.Properties[$forbidden]) {
				throw "secret_in_config|La propiedad sensible '$forbidden' no está permitida en el fichero de configuración."
			}
		}
	}

	function Get-ConfigValue {
		param([string]$EnvironmentName, [string]$PropertyName, [object]$DefaultValue)
		$environmentValue = [Environment]::GetEnvironmentVariable($EnvironmentName)
		if (-not [string]::IsNullOrWhiteSpace($environmentValue)) {
			return $environmentValue
		}
		if ($null -ne $fileConfig) {
			$property = $fileConfig.PSObject.Properties[$PropertyName]
			if ($null -ne $property -and $null -ne $property.Value -and "$($property.Value)" -ne '') {
				return $property.Value
			}
		}
		return $DefaultValue
	}

	$apiUrl = [string](Get-ConfigValue 'GRAVITYZONE_API_URL' 'apiUrl' '')
	$apiKey = [Environment]::GetEnvironmentVariable('GRAVITYZONE_API_KEY')
	if ([string]::IsNullOrWhiteSpace($apiUrl)) {
		throw 'configuration_missing|Falta GRAVITYZONE_API_URL o apiUrl en la configuración externa.'
	}
	if ([string]::IsNullOrWhiteSpace($apiKey)) {
		throw 'configuration_missing|Falta GRAVITYZONE_API_KEY en el entorno.'
	}

	$uri = $null
	if (-not [Uri]::TryCreate($apiUrl, [UriKind]::Absolute, [ref]$uri) -or $uri.Scheme -ne 'https') {
		throw 'configuration_invalid|GRAVITYZONE_API_URL debe ser una URL HTTPS absoluta.'
	}

	$timeoutSeconds = [int](Get-ConfigValue 'GRAVITYZONE_TIMEOUT_SECONDS' 'timeoutSeconds' 30)
	$maxRetries = [int](Get-ConfigValue 'GRAVITYZONE_MAX_RETRIES' 'maxRetries' 3)
	$maxPages = [int](Get-ConfigValue 'GRAVITYZONE_MAX_PAGES' 'maxPages' 20)
	$perPage = [int](Get-ConfigValue 'GRAVITYZONE_PER_PAGE' 'perPage' 100)
	$requestsPerSecond = [double](Get-ConfigValue 'GRAVITYZONE_REQUESTS_PER_SECOND' 'requestsPerSecond' 8)
	$maxTaskProbes = [int](Get-ConfigValue 'GRAVITYZONE_MAX_TASK_PROBES' 'maxTaskProbes' 100)
	if ($timeoutSeconds -lt 1 -or $timeoutSeconds -gt 600) {
		throw 'configuration_invalid|GRAVITYZONE_TIMEOUT_SECONDS debe estar entre 1 y 600.'
	}
	if ($maxRetries -lt 0 -or $maxRetries -gt 10) {
		throw 'configuration_invalid|GRAVITYZONE_MAX_RETRIES debe estar entre 0 y 10.'
	}
	if ($maxPages -lt 1 -or $maxPages -gt 1000) {
		throw 'configuration_invalid|GRAVITYZONE_MAX_PAGES debe estar entre 1 y 1000.'
	}
	if ($perPage -lt 1 -or $perPage -gt 1000) {
		throw 'configuration_invalid|GRAVITYZONE_PER_PAGE debe estar entre 1 y 1000.'
	}
	if ($requestsPerSecond -le 0 -or $requestsPerSecond -gt 10) {
		throw 'configuration_invalid|GRAVITYZONE_REQUESTS_PER_SECOND debe ser mayor que 0 y no superar 10.'
	}
	if ($maxTaskProbes -lt 1 -or $maxTaskProbes -gt 10000) {
		throw 'configuration_invalid|GRAVITYZONE_MAX_TASK_PROBES debe estar entre 1 y 10000.'
	}

	[pscustomobject]@{
		ApiUrl              = $apiUrl.TrimEnd('/')
		ApiKey              = $apiKey
		TimeoutSeconds      = $timeoutSeconds
		MaxRetries          = $maxRetries
		MaxPages            = $maxPages
		PerPage             = $perPage
		RequestsPerSecond   = $requestsPerSecond
		MaxTaskProbes       = $maxTaskProbes
		AuditPath           = [string](Get-ConfigValue 'GRAVITYZONE_AUDIT_LOG' 'auditPath' (Join-Path $runtimeRoot 'audit\operations.jsonl'))
		PlanRoot            = [string](Get-ConfigValue 'GRAVITYZONE_PLAN_ROOT' 'planRoot' (Join-Path $runtimeRoot 'plans'))
		AuditEnabled        = $true
		DiagnosticLog       = $false
		DiagnosticLogPath   = [string](Get-ConfigValue 'GRAVITYZONE_DIAGNOSTIC_LOG' 'diagnosticLogPath' (Join-Path $runtimeRoot 'audit\diagnostic.jsonl'))
	}
}

function Get-GzMethodDefinition {
	[CmdletBinding()]
	param([Parameter(Mandatory)][string]$Method)

	$definitions = @{
		getApiKeyDetails            = @{ Version = 'v1.0'; Service = 'general'; Scope = 'General' }
		getEndpointsList            = @{ Version = 'v1.1'; Service = 'network'; Scope = 'Network' }
		getManagedEndpointDetails   = @{ Version = 'v1.0'; Service = 'network'; Scope = 'Network' }
		getScanTasksList            = @{ Version = 'v1.0'; Service = 'network'; Scope = 'Network' }
		getTaskStatus               = @{ Version = 'v1.1'; Service = 'network'; Scope = 'Network' }
		createScanTask              = @{ Version = 'v1.0'; Service = 'network'; Scope = 'Network' }
		getIncidentsList            = @{ Version = 'v1.2'; Service = 'incidents'; Scope = 'Incidents' }
		getIncident                 = @{ Version = 'v1.2'; Service = 'incidents'; Scope = 'Incidents' }
		getQuarantineItemsList      = @{ Version = 'v1.0'; Service = 'quarantine'; Scope = 'Quarantine'; PathSuffix = 'computers' }
		getPoliciesList             = @{ Version = 'v1.0'; Service = 'policies'; Scope = 'Policies' }
		getPolicyDetails            = @{ Version = 'v1.1'; Service = 'policies'; Scope = 'Policies' }
		getReportsList              = @{ Version = 'v1.0'; Service = 'reports'; Scope = 'Reports' }
	}
	if (-not $definitions.ContainsKey($Method)) {
		throw "unsupported_method|El método '$Method' no forma parte del wrapper permitido."
	}
	return $definitions[$Method]
}

function ConvertTo-GzNormalizedErrorCode {
	[CmdletBinding()]
	param(
		[Parameter()]
		[AllowNull()]
		[object]$JsonRpcCode,
		[Parameter()]
		[int]$HttpStatus = 0
	)

	if ($HttpStatus -eq 401) { return 'authentication_failed' }
	if ($HttpStatus -eq 403) { return 'permission_denied' }
	if ($HttpStatus -eq 429) { return 'rate_limited' }
	if ($HttpStatus -ge 500) { return 'gravityzone_unavailable' }
	switch ([string]$JsonRpcCode) {
		'-32700' { return 'invalid_json_response' }
		'-32600' { return 'invalid_request' }
		'-32601' { return 'method_not_available' }
		'-32602' { return 'invalid_parameters' }
		'-32000' { return 'server_error' }
		'-32001' { return 'authentication_or_license_failed' }
		'-32002' { return 'resource_not_found' }
		'-32003' { return 'rate_limited' }
		default { return 'jsonrpc_error' }
	}
}

function Write-GzDiagnosticEntry {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][object]$Entry
	)

	if (-not [bool](Get-GzProperty $Configuration 'DiagnosticLog' $false)) {
		return
	}
	$path = [string](Get-GzProperty $Configuration 'DiagnosticLogPath' '')
	if ([string]::IsNullOrWhiteSpace($path)) {
		return
	}
	$directory = Split-Path -Parent $path
	if ($directory) {
		New-Item -ItemType Directory -Path $directory -Force | Out-Null
	}
	$sanitized = ConvertTo-GzSanitizedValue -Value $Entry
	($sanitized | ConvertTo-Json -Compress -Depth 12) | Add-Content -LiteralPath $path -Encoding utf8
}

function Invoke-GzHttpTransport {
	[CmdletBinding()]
	param([Parameter(Mandatory)][pscustomobject]$Request)

	try {
		$response = Invoke-WebRequest `
			-Uri $Request.Url `
			-Method Post `
			-Headers $Request.Headers `
			-ContentType 'application/json' `
			-Body $Request.Body `
			-TimeoutSec $Request.TimeoutSeconds `
			-UseBasicParsing `
			-ErrorAction Stop

		return [pscustomobject]@{
			StatusCode     = [int]$response.StatusCode
			Content        = [string]$response.Content
			Headers        = $response.Headers
			TransportError = $null
		}
	}
	catch {
		$statusCode = 0
		$headers = @{}
		$content = ''
		if ($null -ne $_.Exception.Response) {
			try { $statusCode = [int]$_.Exception.Response.StatusCode } catch { $statusCode = 0 }
			try { $headers = $_.Exception.Response.Headers } catch { $headers = @{} }
		}
		if ($null -ne $_.ErrorDetails -and $_.ErrorDetails.Message) {
			$content = [string]$_.ErrorDetails.Message
		}
		return [pscustomobject]@{
			StatusCode     = $statusCode
			Content        = $content
			Headers        = $headers
			TransportError = [string]$_.Exception.Message
		}
	}
}

function Invoke-GzJsonRpc {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][string]$Method,
		[Parameter()][AllowNull()][object]$Parameters = @{},
		[Parameter()][scriptblock]$Transport
	)

	$definition = Get-GzMethodDefinition -Method $Method
	$pathSuffix = [string](Get-GzProperty $definition 'PathSuffix' '')
	$sourceService = if ($pathSuffix) { "$($definition.Service)/$pathSuffix" } else { $definition.Service }
	$source = "gravityzone:$sourceService/$Method"
	$url = "$($Configuration.ApiUrl)/$($definition.Version)/jsonrpc/$($definition.Service)"
	if ($pathSuffix) {
		$url = "$url/$pathSuffix"
	}
	$credentialBytes = [Text.Encoding]::UTF8.GetBytes("$($Configuration.ApiKey):")
	$headers = @{ Authorization = "Basic $([Convert]::ToBase64String($credentialBytes))" }
	$payload = [ordered]@{
		jsonrpc = '2.0'
		method  = $Method
		params  = if ($null -eq $Parameters) { @{} } else { $Parameters }
		id      = [guid]::NewGuid().ToString('N')
	}
	$body = $payload | ConvertTo-Json -Compress -Depth 20
	$maxRetries = [Math]::Max(0, [int]$Configuration.MaxRetries)
	$attempt = 0

	while ($attempt -le $maxRetries) {
		$attempt++
		$minimumIntervalMs = if ($Configuration.RequestsPerSecond -gt 0) {
			[math]::Ceiling(1000 / $Configuration.RequestsPerSecond)
		} else { 0 }
		$elapsedMs = ([datetime]::UtcNow - $script:LastGravityZoneRequestUtc).TotalMilliseconds
		if ($minimumIntervalMs -gt 0 -and $elapsedMs -lt $minimumIntervalMs) {
			Start-Sleep -Milliseconds ([int]($minimumIntervalMs - $elapsedMs))
		}

		$request = [pscustomobject]@{
			Url            = $url
			Headers        = $headers
			Body           = $body
			TimeoutSeconds = [int]$Configuration.TimeoutSeconds
			Method         = $Method
			Parameters     = $Parameters
			Attempt        = $attempt
		}
		$script:LastGravityZoneRequestUtc = [datetime]::UtcNow
		$response = if ($Transport) { & $Transport $request } else { Invoke-GzHttpTransport -Request $request }
		$statusCode = [int](Get-GzProperty $response 'StatusCode' 0)
		$transportError = [string](Get-GzProperty $response 'TransportError' '')
		if ($Configuration.ApiKey -and $transportError) {
			$transportError = $transportError.Replace([string]$Configuration.ApiKey, '[REDACTED]')
		}

		Write-GzDiagnosticEntry -Configuration $Configuration -Entry ([ordered]@{
			timestamp_utc = [datetime]::UtcNow.ToString('o')
			source        = $source
			attempt       = $attempt
			http_status   = $statusCode
			transport_ok  = [string]::IsNullOrWhiteSpace($transportError)
		})

		$retryableHttp = $statusCode -in @(408, 429, 502, 503, 504)
		if ($transportError -and $statusCode -eq 0) {
			if ($attempt -le $maxRetries) {
				Start-Sleep -Milliseconds ([Math]::Min(4000, 250 * [Math]::Pow(2, $attempt - 1)))
				continue
			}
			$code = if ($transportError -match '(?i)timed?\s*out|timeout') { 'timeout' } else { 'connection_failed' }
			return [pscustomobject]@{
				Ok = $false; Result = $null; Source = $source; Warnings = @()
				Error = [ordered]@{ code = $code; message = 'Falló la comunicación con GravityZone.'; details = $transportError }
			}
		}
		if ($retryableHttp -and $attempt -le $maxRetries) {
			$retryAfter = 0
			$responseHeaders = Get-GzProperty $response 'Headers' @{}
			try {
				$retryText = [string](Get-GzProperty $responseHeaders 'Retry-After' '')
				if (-not $retryText) {
					try { $retryText = [string]$responseHeaders['Retry-After'] } catch { $retryText = '' }
				}
				if ($retryText) { $retryAfter = [int]$retryText }
			} catch { $retryAfter = 0 }
			if ($retryAfter -gt 0) {
				Start-Sleep -Seconds ([Math]::Min(60, $retryAfter))
			}
			else {
				Start-Sleep -Milliseconds ([Math]::Min(4000, 250 * [Math]::Pow(2, $attempt - 1)))
			}
			continue
		}
		if ($statusCode -lt 200 -or $statusCode -ge 300) {
			$code = ConvertTo-GzNormalizedErrorCode -HttpStatus $statusCode
			return [pscustomobject]@{
				Ok = $false; Result = $null; Source = $source; Warnings = @()
				Error = [ordered]@{ code = $code; message = "GravityZone devolvió HTTP $statusCode."; details = $transportError }
			}
		}

		$content = [string](Get-GzProperty $response 'Content' '')
		try {
			$json = $content | ConvertFrom-Json -Depth 30
		}
		catch {
			return [pscustomobject]@{
				Ok = $false; Result = $null; Source = $source; Warnings = @()
				Error = [ordered]@{ code = 'invalid_json_response'; message = 'GravityZone devolvió JSON no válido.'; details = $_.Exception.Message }
			}
		}

		$jsonError = Get-GzProperty $json 'error'
		if ($null -ne $jsonError) {
			$jsonCode = Get-GzProperty $jsonError 'code'
			$normalized = ConvertTo-GzNormalizedErrorCode -JsonRpcCode $jsonCode -HttpStatus $statusCode
			if ($normalized -eq 'rate_limited' -and $attempt -le $maxRetries) {
				Start-Sleep -Milliseconds ([Math]::Min(4000, 250 * [Math]::Pow(2, $attempt - 1)))
				continue
			}
			return [pscustomobject]@{
				Ok = $false; Result = $null; Source = $source; Warnings = @()
				Error = [ordered]@{
					code = $normalized
					message = [string](Get-GzProperty $jsonError 'message' 'Error JSON-RPC de GravityZone.')
					details = [string](Get-GzProperty $jsonError 'data' "JSON-RPC $jsonCode")
				}
			}
		}

		return [pscustomobject]@{
			Ok = $true
			Result = Get-GzProperty $json 'result'
			Source = $source
			Warnings = @()
			Error = $null
		}
	}
}

function ConvertTo-GzItems {
	[CmdletBinding()]
	param([Parameter()][AllowNull()][object]$PageResult)

	if ($null -eq $PageResult) { return @() }
	if ($PageResult -is [System.Array]) { return @($PageResult) }
	foreach ($name in @('items', 'endpoints', 'incidents', 'quarantineItems', 'policies', 'reports', 'tasks', 'results')) {
		$propertyExists = if ($PageResult -is [System.Collections.IDictionary]) {
			$PageResult.Contains($name)
		}
		else {
			$null -ne $PageResult.PSObject.Properties[$name]
		}
		if ($propertyExists) {
			return @(Get-GzProperty $PageResult $name)
		}
	}
	return @($PageResult)
}

function Invoke-GzPagedMethod {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][string]$Method,
		[Parameter()][hashtable]$BaseParameters = @{},
		[Parameter()][int]$Page = 1,
		[Parameter()][int]$PerPage,
		[Parameter()][int]$MaxPages,
		[Parameter()][scriptblock]$Transport
	)

	if ($PerPage -le 0) { $PerPage = [int]$Configuration.PerPage }
	if ($MaxPages -le 0) { $MaxPages = [int]$Configuration.MaxPages }
	$minimumPerPage = if ($Method -eq 'getIncidentsList') { 10 } else { 1 }
	$maximumPerPage = switch ($Method) {
		'getEndpointsList' { 1000 }
		'getIncidentsList' { 10000 }
		default { 100 }
	}
	if ($PerPage -lt $minimumPerPage -or $PerPage -gt $maximumPerPage) {
		return [pscustomobject]@{
			Ok = $false
			Items = @()
			Sources = @()
			Warnings = @()
			Error = [ordered]@{
				code = 'invalid_page_size'
				message = "perPage no es válido para $Method."
				details = "Rango permitido: $minimumPerPage-$maximumPerPage."
			}
		}
	}
	$currentPage = [Math]::Max(1, $Page)
	$pagesRead = 0
	$allItems = @()
	$warnings = @()
	$source = $null

	while ($pagesRead -lt $MaxPages) {
		$parameters = @{}
		foreach ($key in $BaseParameters.Keys) { $parameters[$key] = $BaseParameters[$key] }
		$parameters.page = $currentPage
		$parameters.perPage = $PerPage
		$response = Invoke-GzJsonRpc -Configuration $Configuration -Method $Method -Parameters $parameters -Transport $Transport
		$source = $response.Source
		if (-not $response.Ok) {
			return [pscustomobject]@{ Ok = $false; Items = @(); Sources = @($source); Warnings = $warnings; Error = $response.Error }
		}

		$items = @(ConvertTo-GzItems -PageResult $response.Result)
		$allItems += $items
		$pagesRead++

		$hasMoreValue = Get-GzProperty $response.Result 'hasMoreRecords'
		$pagesCount = Get-GzProperty $response.Result 'pagesCount'
		$total = Get-GzProperty $response.Result 'total'
		if ($null -ne $hasMoreValue) {
			$hasMore = [bool]$hasMoreValue
		}
		elseif ($null -ne $pagesCount) {
			$hasMore = $currentPage -lt [int]$pagesCount
		}
		elseif ($null -ne $total) {
			$hasMore = ($currentPage * $PerPage) -lt [int]$total
		}
		else {
			$hasMore = $items.Count -ge $PerPage
		}

		if (-not $hasMore) { break }
		$currentPage++
	}

	if ($pagesRead -ge $MaxPages -and $hasMore) {
		$warnings += "pagination_truncated: se alcanzó el máximo de $MaxPages páginas."
	}
	return [pscustomobject]@{ Ok = $true; Items = $allItems; Sources = @($source); Warnings = $warnings; Error = $null }
}

function Invoke-GzTaskStatusPaged {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][string]$TaskId,
		[int]$Page = 1,
		[int]$PerPage = 0,
		[int]$MaxPages = 0,
		[scriptblock]$Transport
	)

	if ($PerPage -le 0) { $PerPage = [int]$Configuration.PerPage }
	if ($MaxPages -le 0) { $MaxPages = [int]$Configuration.MaxPages }
	if ($PerPage -lt 1 -or $PerPage -gt 1000) {
		return [pscustomobject]@{
			Ok = $false; Result = $null; Sources = @(); Warnings = @()
			Error = [ordered]@{ code = 'invalid_page_size'; message = 'perPage no es válido para getTaskStatus.'; details = 'Rango permitido: 1-1000.' }
		}
	}

	$currentPage = [Math]::Max(1, $Page)
	$pagesRead = 0
	$allSubtasks = @()
	$firstResult = $null
	$source = $null
	$warnings = @()
	$hasMore = $false

	while ($pagesRead -lt $MaxPages) {
		$response = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getTaskStatus' -Parameters @{
			taskId = $TaskId
			options = @{ returnSubtasks = $true; page = $currentPage; perPage = $PerPage }
		} -Transport $Transport
		$source = $response.Source
		if (-not $response.Ok) {
			return [pscustomobject]@{ Ok = $false; Result = $null; Sources = @($source); Warnings = $warnings; Error = $response.Error }
		}
		if ($null -eq $firstResult) { $firstResult = $response.Result }
		$allSubtasks += @(Get-GzProperty $response.Result 'subtasks' @())
		$hasMore = [bool](Get-GzProperty $response.Result 'hasMoreSubtasks' $false)
		$pagesRead++
		if (-not $hasMore) { break }
		$currentPage++
	}

	if ($pagesRead -ge $MaxPages -and $hasMore) {
		$warnings += "pagination_truncated: se alcanzó el máximo de $MaxPages páginas de subtareas."
	}

	$normalized = [ordered]@{}
	if ($null -ne $firstResult) {
		foreach ($property in $firstResult.PSObject.Properties) {
			if ($property.Name -notin @('subtasks', 'hasMoreSubtasks')) {
				$normalized[$property.Name] = $property.Value
			}
		}
	}
	$normalized.hasMoreSubtasks = $hasMore
	$normalized.subtasks = $allSubtasks
	$normalized.pagesRead = $pagesRead
	return [pscustomobject]@{ Ok = $true; Result = $normalized; Sources = @($source); Warnings = $warnings; Error = $null }
}

function Get-GzEndpoints {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[string]$Name,
		[string]$GroupId,
		[int]$Page = 1,
		[int]$PerPage = 0,
		[int]$MaxPages = 0,
		[scriptblock]$Transport
	)

	$filters = @{}
	if ($Name) { $filters.name = $Name }
	$parameters = @{}
	if ($filters.Count -gt 0) { $parameters.filters = @{ details = $filters } }
	if ($GroupId) { $parameters.parentId = $GroupId }
	return Invoke-GzPagedMethod -Configuration $Configuration -Method 'getEndpointsList' -BaseParameters $parameters -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
}

function Test-GzEndpointExactMatch {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][object]$Endpoint,
		[string]$Hostname,
		[string]$IpAddress
	)

	if ($Hostname) {
		$candidateNames = @(
			[string](Get-GzProperty $Endpoint 'name' ''),
			[string](Get-GzProperty $Endpoint 'fqdn' '')
		) | Where-Object { $_ }
		foreach ($candidate in $candidateNames) {
			if ($candidate -ieq $Hostname) { return $true }
			$shortName = $candidate.Split('.')[0]
			if ($shortName -ieq $Hostname) { return $true }
		}
		return $false
	}
	if ($IpAddress) {
		$ips = @(Get-GzProperty $Endpoint 'ip' @()) + @(Get-GzProperty $Endpoint 'ipAddresses' @())
		return @($ips | Where-Object { [string]$_ -eq $IpAddress }).Count -gt 0
	}
	return $false
}

function Resolve-GzEndpoint {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[string]$Hostname,
		[string]$EndpointId,
		[string]$IpAddress,
		[scriptblock]$Transport
	)

	$selectorCount = @($Hostname, $EndpointId, $IpAddress | Where-Object { $_ }).Count
	if ($selectorCount -ne 1) {
		return [pscustomobject]@{
			Ok = $false; Endpoint = $null; Candidates = @(); Sources = @(); Warnings = @()
			Error = [ordered]@{ code = 'endpoint_selector_invalid'; message = 'Indica exactamente uno de hostname, endpoint-id o IP.'; details = '' }
		}
	}

	if ($EndpointId) {
		$response = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getManagedEndpointDetails' -Parameters @{ endpointId = $EndpointId } -Transport $Transport
		if (-not $response.Ok) {
			return [pscustomobject]@{ Ok = $false; Endpoint = $null; Candidates = @(); Sources = @($response.Source); Warnings = @(); Error = $response.Error }
		}
		return [pscustomobject]@{ Ok = $true; Endpoint = $response.Result; Candidates = @($response.Result); Sources = @($response.Source); Warnings = @(); Error = $null }
	}

	$list = Get-GzEndpoints -Configuration $Configuration -Name $Hostname -Transport $Transport
	if (-not $list.Ok) {
		return [pscustomobject]@{ Ok = $false; Endpoint = $null; Candidates = @(); Sources = $list.Sources; Warnings = $list.Warnings; Error = $list.Error }
	}
	$candidates = @($list.Items | Where-Object { Test-GzEndpointExactMatch -Endpoint $_ -Hostname $Hostname -IpAddress $IpAddress })
	if ($candidates.Count -eq 0) {
		return [pscustomobject]@{
			Ok = $false; Endpoint = $null; Candidates = @(); Sources = $list.Sources; Warnings = $list.Warnings
			Error = [ordered]@{ code = 'endpoint_not_found'; message = 'No se encontró un endpoint con coincidencia exacta.'; details = '' }
		}
	}
	if ($candidates.Count -gt 1) {
		return [pscustomobject]@{
			Ok = $false; Endpoint = $null; Candidates = $candidates; Sources = $list.Sources; Warnings = $list.Warnings
			Error = [ordered]@{ code = 'ambiguous_endpoint'; message = 'Existen varios endpoints con la misma identidad solicitada.'; details = 'Selecciona un endpoint-id exacto.' }
		}
	}
	return [pscustomobject]@{ Ok = $true; Endpoint = $candidates[0]; Candidates = $candidates; Sources = $list.Sources; Warnings = $list.Warnings; Error = $null }
}

function Write-GzAuditEntry {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][System.Collections.IDictionary]$Result,
		[string]$RequestedBy,
		[string]$ConfirmationReference
	)

	if (-not [bool](Get-GzProperty $Configuration 'AuditEnabled' $true)) { return }
	$path = [string](Get-GzProperty $Configuration 'AuditPath' '')
	if ([string]::IsNullOrWhiteSpace($path)) { return }
	$directory = Split-Path -Parent $path
	if ($directory) { New-Item -ItemType Directory -Path $directory -Force | Out-Null }
	if (-not $RequestedBy) {
		$RequestedBy = try { [Security.Principal.WindowsIdentity]::GetCurrent().Name } catch { [Environment]::UserName }
	}
	$taskIds = @()
	foreach ($item in @($Result.results)) {
		foreach ($propertyName in @('taskId', 'task_id', 'taskIds', 'task_ids')) {
			$value = Get-GzProperty $item $propertyName
			if ($null -ne $value) { $taskIds += @($value) }
		}
	}
	$entry = [ordered]@{
		timestamp_utc          = [datetime]::UtcNow.ToString('o')
		command                = $Result.command
		resource               = ConvertTo-GzSanitizedValue -Value $Result.query
		requested_by           = $RequestedBy
		ok                     = [bool]$Result.ok
		count                  = [int]$Result.count
		error_code             = if ($Result.error) { [string](Get-GzProperty $Result.error 'code' '') } else { $null }
		confirmation_reference = $ConfirmationReference
		task_ids               = @($taskIds | Select-Object -Unique)
		sources_used           = @($Result.sources_used)
		warnings               = @($Result.warnings)
	}
	($entry | ConvertTo-Json -Compress -Depth 12) | Add-Content -LiteralPath $path -Encoding utf8
}

function Get-GzPlanHash {
	[CmdletBinding()]
	param([Parameter(Mandatory)][string]$Path)
	return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function New-GzScanPlan {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][string]$Command,
		[Parameter(Mandatory)][object]$Endpoint
	)

	$endpointId = [string](Get-GzProperty $Endpoint 'id' '')
	if (-not $endpointId) {
		throw 'endpoint_identity_invalid|GravityZone no devolvió un endpoint ID utilizable.'
	}
	$planRoot = [IO.Path]::GetFullPath([string]$Configuration.PlanRoot)
	New-Item -ItemType Directory -Path $planRoot -Force | Out-Null
	$planId = [guid]::NewGuid().ToString('N')
	$path = Join-Path $planRoot "$([datetime]::UtcNow.ToString('yyyyMMddTHHmmssZ'))-$planId.json"
	$scanType = if ($Command -eq 'scan-quick') { 1 } else { 2 }
	$plan = [ordered]@{
		schema_version        = 1
		plan_id               = $planId
		created_utc           = [datetime]::UtcNow.ToString('o')
		domain                = 'gravityzone'
		command               = $Command
		risk                  = 'Write'
		confirmation_required = $true
		impact                = 'GravityZone puede analizar y remediar o poner elementos en cuarentena según la política efectiva.'
		endpoint              = [ordered]@{
			id   = $endpointId
			name = [string](Get-GzProperty $Endpoint 'name' '')
			fqdn = [string](Get-GzProperty $Endpoint 'fqdn' '')
			ip   = @(Get-GzProperty $Endpoint 'ip' @())
		}
		parameters            = [ordered]@{
			scan_type      = $scanType
			scan_type_name = if ($scanType -eq 1) { 'quick' } else { 'full' }
		}
	}
	$json = $plan | ConvertTo-Json -Depth 12
	[IO.File]::WriteAllText($path, $json, [Text.UTF8Encoding]::new($false))
	return [pscustomobject]@{ Plan = $plan; Path = $path; Hash = Get-GzPlanHash -Path $path }
}

function Read-GzValidatedPlan {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][string]$PlanPath,
		[Parameter(Mandatory)][string]$PlanHash,
		[Parameter(Mandatory)][string]$ExpectedCommand
	)

	if (-not (Test-Path -LiteralPath $PlanPath -PathType Leaf)) {
		throw 'plan_not_found|No se encontró el plan indicado.'
	}
	$root = [IO.Path]::GetFullPath([string]$Configuration.PlanRoot).TrimEnd('\', '/')
	$fullPath = [IO.Path]::GetFullPath($PlanPath)
	if (-not $fullPath.StartsWith("$root$([IO.Path]::DirectorySeparatorChar)", [StringComparison]::OrdinalIgnoreCase)) {
		throw 'plan_path_invalid|El plan debe estar dentro de GRAVITYZONE_PLAN_ROOT.'
	}
	$actualHash = Get-GzPlanHash -Path $fullPath
	if ($actualHash -ne $PlanHash.ToLowerInvariant()) {
		throw 'plan_hash_mismatch|El contenido del plan no coincide con el hash confirmado.'
	}
	$plan = Get-Content -Raw -LiteralPath $fullPath | ConvertFrom-Json
	if ([int](Get-GzProperty $plan 'schema_version' 0) -ne 1 -or [string](Get-GzProperty $plan 'domain' '') -ne 'gravityzone') {
		throw 'plan_invalid|El fichero no es un plan GravityZone compatible.'
	}
	if ([string](Get-GzProperty $plan 'command' '') -ne $ExpectedCommand) {
		throw 'plan_command_mismatch|El comando no coincide con el plan confirmado.'
	}
	return [pscustomobject]@{ Plan = $plan; Path = $fullPath; Hash = $actualHash }
}

function Get-GzQuery {
	[CmdletBinding()]
	param([Parameter(Mandatory)][hashtable]$Arguments)

	$query = [ordered]@{}
	foreach ($key in $Arguments.Keys | Sort-Object) {
		if ($key -in @('Command', 'Configuration', 'Transport', 'ConfigPath', 'DiagnosticLog', 'RequestedBy')) { continue }
		if ($key -match '(?i)(api.?key|authorization|credential|password|secret|token|headers?)') { continue }
		$value = $Arguments[$key]
		if ($null -ne $value -and "$value" -ne '' -and -not ($value -is [switch] -and -not $value.IsPresent)) {
			$query[$key] = ConvertTo-GzSanitizedValue -Value $value
		}
	}
	return $query
}

function Add-GzSources {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][System.Collections.IDictionary]$Result,
		[Parameter()][string[]]$Sources
	)
	$Result.sources_used = @(@($Result.sources_used) + @($Sources) | Where-Object { $_ } | Select-Object -Unique)
}

function Complete-GzCommand {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][pscustomobject]$Configuration,
		[Parameter(Mandatory)][System.Collections.IDictionary]$Result,
		[string]$RequestedBy,
		[string]$ConfirmationReference
	)
	try {
		Write-GzAuditEntry -Configuration $Configuration -Result $Result -RequestedBy $RequestedBy -ConfirmationReference $ConfirmationReference
	}
	catch {
		$Result.warnings = @($Result.warnings) + @("audit_failed: $($_.Exception.Message)")
	}
	return $Result
}

function Invoke-GzCommand {
	[CmdletBinding()]
	param(
		[Parameter(Mandatory)][string]$Command,
		[string]$Hostname,
		[string]$EndpointId,
		[string]$IpAddress,
		[string]$GroupId,
		[string]$Status,
		[string]$User,
		[datetime]$StartDate,
		[datetime]$EndDate,
		[string]$IncidentId,
		[string]$PolicyId,
		[string]$TaskId,
		[int]$Page = 1,
		[int]$PerPage = 0,
		[int]$MaxPages = 0,
		[switch]$Execute,
		[switch]$Confirm,
		[string]$ConfirmationReference,
		[string]$PlanPath,
		[string]$PlanHash,
		[string]$RequestedBy,
		[string]$ConfigPath,
		[switch]$DiagnosticLog,
		[pscustomobject]$Configuration,
		[scriptblock]$Transport
	)

	$arguments = @{}
	foreach ($key in $PSBoundParameters.Keys) { $arguments[$key] = $PSBoundParameters[$key] }
	$query = Get-GzQuery -Arguments $arguments
	$result = New-GzResult -Command $Command -Query $query
	$supportedCommands = @(
		'connection-test', 'api-key-details', 'endpoint-find', 'endpoint-status',
		'endpoints-list', 'endpoint-tasks', 'task-status', 'detections-list',
		'incidents-list', 'incident-details', 'quarantine-list', 'policies-list',
		'policy-details', 'reports-list', 'scan-quick', 'scan-full'
	)
	$knownUnsupportedCommands = @(
		'endpoint-isolate', 'endpoint-unisolate', 'quarantine-restore',
		'quarantine-delete', 'policy-assign', 'policy-update',
		'web-exception-add', 'content-control-update', 'blocklist-update'
	)
	if ($Command -in $knownUnsupportedCommands) {
		Set-GzResultError -Result $result -Code 'unsupported_operation' -Message "La operación '$Command' no está soportada por esta versión del wrapper." -Details 'No se ha enviado ninguna llamada a GravityZone.' | Out-Null
		return $result
	}
	if ($Command -notin $supportedCommands) {
		Set-GzResultError -Result $result -Code 'unsupported_command' -Message "El comando '$Command' no existe en el wrapper limitado." -Details 'No se ha enviado ninguna llamada a GravityZone.' | Out-Null
		return $result
	}

	try {
		if ($null -eq $Configuration) {
			$Configuration = Get-GzConfiguration -ConfigPath $ConfigPath
		}
		if ($DiagnosticLog) { $Configuration.DiagnosticLog = $true }
		if ($User) {
			Set-GzResultError -Result $result -Code 'unsupported_filter' -Message 'El filtro de usuario no está documentado para estos métodos públicos.' -Details 'No se ha enviado ninguna llamada a GravityZone.' | Out-Null
			return Complete-GzCommand -Configuration $Configuration -Result $result -RequestedBy $RequestedBy
		}
		if ($StartDate -and $EndDate -and $StartDate -gt $EndDate) {
			Set-GzResultError -Result $result -Code 'invalid_date_range' -Message 'La fecha inicial no puede ser posterior a la final.' | Out-Null
			return Complete-GzCommand -Configuration $Configuration -Result $result -RequestedBy $RequestedBy
		}

		switch ($Command) {
			'connection-test' {
				$keyResponse = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getApiKeyDetails' -Transport $Transport
				Add-GzSources -Result $result -Sources @($keyResponse.Source)
				if (-not $keyResponse.Ok) {
					$result.error = $keyResponse.Error
					break
				}
				$enabledApis = @(Get-GzProperty $keyResponse.Result 'enabledApis' @())
				$capabilities = @()
				$probes = @(
					@{ Scope = 'Network'; Method = 'getEndpointsList'; Params = @{ page = 1; perPage = 1 } },
					@{ Scope = 'Incidents'; Method = 'getIncidentsList'; Params = @{ page = 1; perPage = 10 } },
					@{ Scope = 'Quarantine'; Method = 'getQuarantineItemsList'; Params = @{ page = 1; perPage = 1 } },
					@{ Scope = 'Policies'; Method = 'getPoliciesList'; Params = @{ page = 1; perPage = 1 } },
					@{ Scope = 'Reports'; Method = 'getReportsList'; Params = @{ page = 1; perPage = 1 } }
				)
				foreach ($probe in $probes) {
					$enabled = @($enabledApis | Where-Object { [string]$_ -match "(?i)^$([regex]::Escape($probe.Scope))$" }).Count -gt 0
					$probeResult = $null
					if ($enabled) {
						$probeResult = Invoke-GzJsonRpc -Configuration $Configuration -Method $probe.Method -Parameters $probe.Params -Transport $Transport
						Add-GzSources -Result $result -Sources @($probeResult.Source)
						if (-not $probeResult.Ok) {
							$result.warnings += "$($probe.Scope): $($probeResult.Error.code)"
						}
					}
					$capabilities += [ordered]@{
						api_scope       = $probe.Scope
						enabled         = $enabled
						probe_performed = $enabled
						probe_ok        = if ($enabled) { [bool]$probeResult.Ok } else { $null }
						error           = if ($enabled -and -not $probeResult.Ok) { $probeResult.Error } else { $null }
					}
				}
				$result.ok = $true
				$result.results = @([ordered]@{
					api_key_details = $keyResponse.Result
					capabilities    = $capabilities
				})
				$result.count = $capabilities.Count
			}
			'api-key-details' {
				$response = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getApiKeyDetails' -Transport $Transport
				Add-GzSources -Result $result -Sources @($response.Source)
				if (-not $response.Ok) { $result.error = $response.Error; break }
				$result.ok = $true
				$result.results = @($response.Result)
				$result.count = $result.results.Count
			}
			'endpoints-list' {
				if ($Status) {
					Set-GzResultError $result 'unsupported_filter' 'El estado no es un filtro documentado de getEndpointsList.' 'No se ha enviado ninguna llamada a GravityZone.' | Out-Null
					break
				}
				$list = Get-GzEndpoints -Configuration $Configuration -Name $Hostname -GroupId $GroupId -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $list.Sources
				$result.warnings += $list.Warnings
				if (-not $list.Ok) { $result.error = $list.Error; break }
				$items = @($list.Items)
				if ($IpAddress) { $items = @($items | Where-Object { Test-GzEndpointExactMatch -Endpoint $_ -IpAddress $IpAddress }) }
				$result.ok = $true
				$result.results = $items
				$result.count = $items.Count
			}
			'endpoint-find' {
				$resolved = Resolve-GzEndpoint -Configuration $Configuration -Hostname $Hostname -EndpointId $EndpointId -IpAddress $IpAddress -Transport $Transport
				Add-GzSources -Result $result -Sources $resolved.Sources
				$result.warnings += $resolved.Warnings
				$result.results = @($resolved.Candidates)
				$result.count = $result.results.Count
				if (-not $resolved.Ok) { $result.error = $resolved.Error; break }
				$result.ok = $true
			}
			'endpoint-status' {
				$resolved = Resolve-GzEndpoint -Configuration $Configuration -Hostname $Hostname -EndpointId $EndpointId -IpAddress $IpAddress -Transport $Transport
				Add-GzSources -Result $result -Sources $resolved.Sources
				$result.warnings += $resolved.Warnings
				if (-not $resolved.Ok) {
					$result.results = @($resolved.Candidates); $result.count = $result.results.Count; $result.error = $resolved.Error; break
				}
				$id = [string](Get-GzProperty $resolved.Endpoint 'id' '')
				$details = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getManagedEndpointDetails' -Parameters @{
					endpointId = $id
					options = @{ includeScanLogs = $true; includeLastLoggedUsers = $true }
				} -Transport $Transport
				Add-GzSources -Result $result -Sources @($details.Source)
				if (-not $details.Ok) { $result.error = $details.Error; break }
				$result.ok = $true
				$result.results = @($details.Result)
				$result.count = $result.results.Count
			}
			'incidents-list' {
				$parameters = @{ filters = @{} }
				if ($Hostname -or $EndpointId -or $IpAddress) {
					$resolved = Resolve-GzEndpoint -Configuration $Configuration -Hostname $Hostname -EndpointId $EndpointId -IpAddress $IpAddress -Transport $Transport
					Add-GzSources -Result $result -Sources $resolved.Sources
					$result.warnings += $resolved.Warnings
					if (-not $resolved.Ok) { $result.results = @($resolved.Candidates); $result.count = $result.results.Count; $result.error = $resolved.Error; break }
					$parameters.filters.endpointId = [string](Get-GzProperty $resolved.Endpoint 'id' '')
				}
				if ($Status) { $parameters.filters.status = @($Status) }
				if ($StartDate) { $parameters.filters.startDate = $StartDate.ToUniversalTime().ToString('o') }
				if ($EndDate) { $parameters.filters.endDate = $EndDate.ToUniversalTime().ToString('o') }
				$list = Invoke-GzPagedMethod -Configuration $Configuration -Method 'getIncidentsList' -BaseParameters $parameters -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $list.Sources
				$result.warnings += $list.Warnings
				if (-not $list.Ok) { $result.error = $list.Error; break }
				$result.ok = $true; $result.results = @($list.Items); $result.count = $result.results.Count
			}
			'detections-list' {
				$resolved = Resolve-GzEndpoint -Configuration $Configuration -Hostname $Hostname -EndpointId $EndpointId -IpAddress $IpAddress -Transport $Transport
				Add-GzSources -Result $result -Sources $resolved.Sources
				$result.warnings += $resolved.Warnings
				if (-not $resolved.Ok) { $result.results = @($resolved.Candidates); $result.count = $result.results.Count; $result.error = $resolved.Error; break }
				$filters = @{ endpointId = [string](Get-GzProperty $resolved.Endpoint 'id' '') }
				if ($Status) { $filters.status = @($Status) }
				if ($StartDate) { $filters.startDate = $StartDate.ToUniversalTime().ToString('o') }
				if ($EndDate) { $filters.endDate = $EndDate.ToUniversalTime().ToString('o') }
				$list = Invoke-GzPagedMethod -Configuration $Configuration -Method 'getIncidentsList' -BaseParameters @{ filters = $filters } -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $list.Sources
				$result.warnings += @($list.Warnings)
				if (-not $list.Ok) { $result.error = $list.Error; break }
				$detections = @($list.Items | ForEach-Object {
					[ordered]@{
						incident_id    = Get-GzProperty $_ 'incidentId' (Get-GzProperty $_ 'id')
						detection_name = Get-GzProperty $_ 'detectionName'
						endpoint_id    = Get-GzProperty $_ 'computerId'
						endpoint_name  = Get-GzProperty $_ 'computerName'
						severity       = Get-GzProperty $_ 'severityScore' (Get-GzProperty $_ 'severity')
						action         = Get-GzProperty $_ 'mainAction'
						status         = Get-GzProperty $_ 'status'
					}
				})
				$result.warnings += 'partial_detection_coverage: proyección de incidentes públicos; no equivale al histórico completo de Threats Xplorer.'
				$result.ok = $true; $result.results = $detections; $result.count = $detections.Count
			}
			'incident-details' {
				if (-not $IncidentId) { Set-GzResultError $result 'missing_parameter' 'Falta incident-id.' | Out-Null; break }
				if ($IncidentId -notmatch '^[0-9a-fA-F]{24}$') {
					Set-GzResultError $result 'invalid_parameters' 'incident-id debe contener exactamente 24 caracteres hexadecimales.' | Out-Null
					break
				}
				$response = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getIncident' -Parameters @{ id = $IncidentId } -Transport $Transport
				Add-GzSources -Result $result -Sources @($response.Source)
				if (-not $response.Ok) { $result.error = $response.Error; break }
				$result.ok = $true; $result.results = @($response.Result); $result.count = $result.results.Count
			}
			'quarantine-list' {
				$parameters = @{}
				if ($Hostname -or $EndpointId -or $IpAddress) {
					$resolved = Resolve-GzEndpoint -Configuration $Configuration -Hostname $Hostname -EndpointId $EndpointId -IpAddress $IpAddress -Transport $Transport
					Add-GzSources -Result $result -Sources $resolved.Sources
					$result.warnings += $resolved.Warnings
					if (-not $resolved.Ok) { $result.results = @($resolved.Candidates); $result.count = $result.results.Count; $result.error = $resolved.Error; break }
					$parameters.endpointId = [string](Get-GzProperty $resolved.Endpoint 'id' '')
				}
				$quarantineFilters = @{}
				if ($StartDate) { $quarantineFilters.startDate = $StartDate.ToUniversalTime().ToString('o') }
				if ($EndDate) { $quarantineFilters.endDate = $EndDate.ToUniversalTime().ToString('o') }
				if ($Status) {
					Set-GzResultError $result 'unsupported_filter' 'Usa un actionStatus numérico documentado; el parámetro textual -Status no se aplica a cuarentena.' 'No se ha consultado la cuarentena.' | Out-Null
					break
				}
				if ($quarantineFilters.Count -gt 0) { $parameters.filters = $quarantineFilters }
				$list = Invoke-GzPagedMethod -Configuration $Configuration -Method 'getQuarantineItemsList' -BaseParameters $parameters -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $list.Sources
				$result.warnings += $list.Warnings
				if (-not $list.Ok) { $result.error = $list.Error; break }
				$result.ok = $true; $result.results = @($list.Items); $result.count = $result.results.Count
			}
			'policies-list' {
				$list = Invoke-GzPagedMethod -Configuration $Configuration -Method 'getPoliciesList' -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $list.Sources; $result.warnings += $list.Warnings
				if (-not $list.Ok) { $result.error = $list.Error; break }
				$result.ok = $true; $result.results = @($list.Items); $result.count = $result.results.Count
			}
			'policy-details' {
				if (-not $PolicyId) { Set-GzResultError $result 'missing_parameter' 'Falta policy-id.' | Out-Null; break }
				$response = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getPolicyDetails' -Parameters @{ policyId = $PolicyId } -Transport $Transport
				Add-GzSources -Result $result -Sources @($response.Source)
				if (-not $response.Ok) { $result.error = $response.Error; break }
				$result.ok = $true; $result.results = @($response.Result); $result.count = $result.results.Count
			}
			'reports-list' {
				$list = Invoke-GzPagedMethod -Configuration $Configuration -Method 'getReportsList' -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $list.Sources; $result.warnings += $list.Warnings
				if (-not $list.Ok) { $result.error = $list.Error; break }
				$result.ok = $true; $result.results = @($list.Items); $result.count = $result.results.Count
			}
			'task-status' {
				if (-not $TaskId) { Set-GzResultError $result 'missing_parameter' 'Falta task-id.' | Out-Null; break }
				$response = Invoke-GzTaskStatusPaged -Configuration $Configuration -TaskId $TaskId -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $response.Sources
				$result.warnings += $response.Warnings
				if (-not $response.Ok) { $result.error = $response.Error; break }
				$result.ok = $true; $result.results = @($response.Result); $result.count = @($response.Result.subtasks).Count
			}
			'endpoint-tasks' {
				$resolved = Resolve-GzEndpoint -Configuration $Configuration -Hostname $Hostname -EndpointId $EndpointId -IpAddress $IpAddress -Transport $Transport
				Add-GzSources -Result $result -Sources $resolved.Sources
				$result.warnings += $resolved.Warnings
				if (-not $resolved.Ok) { $result.results = @($resolved.Candidates); $result.count = $result.results.Count; $result.error = $resolved.Error; break }
				$endpointIdentity = [string](Get-GzProperty $resolved.Endpoint 'id' '')
				$base = @{}
				if ($StartDate -or $EndDate) {
					Set-GzResultError $result 'unsupported_filter' 'getScanTasksList no documenta filtros por intervalo de fechas.' 'No se han enumerado tareas.' | Out-Null
					break
				}
				if ($Status) {
					$statusNumber = 0
					if (-not [int]::TryParse($Status, [ref]$statusNumber) -or $statusNumber -notin @(1, 2, 3)) {
						Set-GzResultError $result 'invalid_parameters' 'El estado de tarea debe ser 1 (pendiente), 2 (en curso) o 3 (finalizada).' | Out-Null
						break
					}
					$base.status = $statusNumber
				}
				$list = Invoke-GzPagedMethod -Configuration $Configuration -Method 'getScanTasksList' -BaseParameters $base -Page $Page -PerPage $PerPage -MaxPages $MaxPages -Transport $Transport
				Add-GzSources -Result $result -Sources $list.Sources; $result.warnings += $list.Warnings
				if (-not $list.Ok) { $result.error = $list.Error; break }
				$matches = @()
				$probed = 0
				foreach ($task in @($list.Items)) {
					if ($probed -ge [int]$Configuration.MaxTaskProbes) {
						$result.warnings += "task_probe_truncated: se alcanzó el máximo de $($Configuration.MaxTaskProbes) tareas."
						break
					}
					$taskIdentity = [string](Get-GzProperty $task 'id' (Get-GzProperty $task 'taskId' ''))
					if (-not $taskIdentity) { continue }
					$probed++
					$statusResponse = Invoke-GzTaskStatusPaged -Configuration $Configuration -TaskId $taskIdentity -Page 1 -PerPage $Configuration.PerPage -MaxPages $MaxPages -Transport $Transport
					Add-GzSources -Result $result -Sources $statusResponse.Sources
					$result.warnings += $statusResponse.Warnings
					if (-not $statusResponse.Ok) { $result.warnings += "task_status_failed:${taskIdentity}:$($statusResponse.Error.code)"; continue }
					$subtasks = @(Get-GzProperty $statusResponse.Result 'subtasks' @())
					if (@($subtasks | Where-Object {
						[string](Get-GzProperty $_ 'endpointId' (Get-GzProperty $_ 'targetId' '')) -eq $endpointIdentity
					}).Count -gt 0) {
						$matches += [ordered]@{ task = $task; status = $statusResponse.Result }
					}
				}
				$result.warnings += 'scan_tasks_only: la API pública consultada solo permite enumerar tareas de análisis en este flujo.'
				$result.ok = $true; $result.results = $matches; $result.count = $matches.Count
			}
			{ $_ -in @('scan-quick', 'scan-full') } {
				if (-not $Execute) {
					$resolved = Resolve-GzEndpoint -Configuration $Configuration -Hostname $Hostname -EndpointId $EndpointId -IpAddress $IpAddress -Transport $Transport
					Add-GzSources -Result $result -Sources $resolved.Sources
					$result.warnings += $resolved.Warnings
					if (-not $resolved.Ok) { $result.results = @($resolved.Candidates); $result.count = $result.results.Count; $result.error = $resolved.Error; break }
					$planInfo = New-GzScanPlan -Configuration $Configuration -Command $Command -Endpoint $resolved.Endpoint
					$result.ok = $true
					$result.results = @([ordered]@{
						dry_run                = $true
						action_executed         = $false
						operation               = $Command
						endpoint                = $planInfo.Plan.endpoint
						parameters              = $planInfo.Plan.parameters
						risk                    = $planInfo.Plan.risk
						impact                  = $planInfo.Plan.impact
						confirmation_required   = $true
						plan_path               = $planInfo.Path
						plan_hash               = $planInfo.Hash
					})
					$result.count = 1
					break
				}
				if (-not $Confirm -or -not $ConfirmationReference) {
					Set-GzResultError $result 'confirmation_required' 'La ejecución requiere -Confirm y -ConfirmationReference.' 'No se ha enviado createScanTask.' | Out-Null
					break
				}
				if (-not $PlanPath -or -not $PlanHash) {
					Set-GzResultError $result 'plan_required' 'La ejecución requiere el plan y hash mostrados en la vista previa.' 'No se ha enviado createScanTask.' | Out-Null
					break
				}
				$validated = Read-GzValidatedPlan -Configuration $Configuration -PlanPath $PlanPath -PlanHash $PlanHash -ExpectedCommand $Command
				$plannedEndpoint = Get-GzProperty $validated.Plan 'endpoint'
				$plannedEndpointId = [string](Get-GzProperty $plannedEndpoint 'id' '')
				$current = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getManagedEndpointDetails' -Parameters @{ endpointId = $plannedEndpointId } -Transport $Transport
				Add-GzSources -Result $result -Sources @($current.Source)
				if (-not $current.Ok) { $result.error = $current.Error; break }
				$currentName = [string](Get-GzProperty $current.Result 'name' '')
				$plannedName = [string](Get-GzProperty $plannedEndpoint 'name' '')
				if ($plannedName -and $currentName -and $plannedName -ine $currentName) {
					Set-GzResultError $result 'endpoint_identity_changed' 'La identidad visible del endpoint cambió desde la vista previa.' "Plan: $plannedName; actual: $currentName" | Out-Null
					break
				}
				$scanType = [int](Get-GzProperty (Get-GzProperty $validated.Plan 'parameters') 'scan_type' 0)
				$create = Invoke-GzJsonRpc -Configuration $Configuration -Method 'createScanTask' -Parameters @{ targetIds = @($plannedEndpointId); type = $scanType; returnAllTaskIds = $true } -Transport $Transport
				Add-GzSources -Result $result -Sources @($create.Source)
				if (-not $create.Ok) { $result.error = $create.Error; break }
				$taskIds = @(
					if ($create.Result -is [System.Array]) {
						$create.Result
					}
					elseif ($create.Result -is [string]) {
						[string]$create.Result
					}
					else {
						Get-GzProperty $create.Result 'taskIds' (Get-GzProperty $create.Result 'taskId' @())
					}
				)
				if ($taskIds.Count -eq 0) {
					Set-GzResultError $result 'task_not_returned' 'GravityZone no devolvió ningún identificador de tarea.' | Out-Null
					break
				}
				$verified = @()
				foreach ($createdTaskId in $taskIds) {
					$taskResponse = Invoke-GzJsonRpc -Configuration $Configuration -Method 'getTaskStatus' -Parameters @{
						taskId = [string]$createdTaskId
					} -Transport $Transport
					Add-GzSources -Result $result -Sources @($taskResponse.Source)
					if (-not $taskResponse.Ok) {
						Set-GzResultError $result 'task_verification_failed' 'La tarea fue solicitada, pero no pudo verificarse en GravityZone.' "${createdTaskId}: $($taskResponse.Error.code)" | Out-Null
						break
					}
					$verified += [ordered]@{ task_id = [string]$createdTaskId; status = $taskResponse.Result }
				}
				if ($result.error) { break }
				$result.ok = $true
				$result.results = @([ordered]@{
					dry_run         = $false
					action_executed  = $true
					operation        = $Command
					endpoint         = $plannedEndpoint
					confirmation     = $ConfirmationReference
					task_ids         = $taskIds
					verified_tasks   = $verified
				})
				$result.count = $taskIds.Count
			}
		}
	}
	catch {
		$parts = $_.Exception.Message -split '\|', 2
		$code = if ($parts.Count -gt 1) { $parts[0] } else { 'wrapper_error' }
		$message = if ($parts.Count -gt 1) { $parts[1] } else { 'Falló el wrapper GravityZone.' }
		$detailText = "$($_.Exception.GetType().FullName): $($_.Exception.Message)"
		if ($null -ne $Configuration -and $Configuration.ApiKey) {
			$detailText = $detailText.Replace([string]$Configuration.ApiKey, '[REDACTED]')
		}
		Set-GzResultError -Result $result -Code $code -Message $message -Details $detailText | Out-Null
	}

	if ($null -eq $Configuration) {
		return $result
	}
	return Complete-GzCommand -Configuration $Configuration -Result $result -RequestedBy $RequestedBy -ConfirmationReference $ConfirmationReference
}

Export-ModuleMember -Function 'Invoke-GzCommand'
