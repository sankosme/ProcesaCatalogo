[CmdletBinding()]
param(
	[Parameter(Mandatory, Position = 0)]
	[string]$Command,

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
	[switch]$DiagnosticLog
)

$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'GravityZone.Core.psm1') -Force

$arguments = @{}
foreach ($key in $PSBoundParameters.Keys) {
	$arguments[$key] = $PSBoundParameters[$key]
}

try {
	$result = Invoke-GzCommand @arguments
}
catch {
	$result = [ordered]@{
		ok           = $false
		domain       = 'gravityzone'
		command      = $Command
		query        = @{}
		sources_used = @()
		count        = 0
		results      = @()
		warnings     = @()
		error        = [ordered]@{
			code    = 'cli_error'
			message = 'Falló la ejecución de la CLI GravityZone.'
			details = $_.Exception.Message
		}
	}
}

$result | ConvertTo-Json -Depth 30
if ($result.ok -eq $true) {
	exit 0
}
exit 1
