[CmdletBinding()]
param(
    [ValidatePattern("^[a-z0-9][a-z0-9._-]{0,63}$")]
    [string]$Alias = "watchguard-172.16.0.254",

    [ValidateSet("smoke", "inventory")]
    [string]$Profile = "smoke",

    [string]$Target = "172.16.0.254",

    [ValidateRange(1, 65535)]
    [int]$Port = 4118,

    [string]$CredentialRoot = (Join-Path $env:LOCALAPPDATA "Santos\RedLan\credentials"),

    [string]$KnownHostsPath = (Join-Path $env:LOCALAPPDATA "Santos\RedLan\known_hosts"),

    [string]$PythonPath = (Join-Path $env:LOCALAPPDATA "Santos\RedLan\venv\Scripts\python.exe")
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-WrapperError {
    param([string]$Message)

    [ordered]@{
        ok       = $false
        target   = $Target
        profile  = $Profile
        coverage = "desconocida"
        commands = @()
        warnings = @($Message)
    } | ConvertTo-Json -Depth 5
}

$credentialPath = Join-Path ([System.IO.Path]::GetFullPath($CredentialRoot)) "$Alias.credential.clixml"
$resolvedKnownHosts = [System.IO.Path]::GetFullPath($KnownHostsPath)
$scriptPath = Join-Path $PSScriptRoot "watchguard_readonly.py"

try {
    foreach ($requiredPath in @($credentialPath, $resolvedKnownHosts, $PythonPath, $scriptPath)) {
        if (-not (Test-Path -LiteralPath $requiredPath -PathType Leaf)) {
            Write-WrapperError -Message "Falta el fichero requerido '$requiredPath'."
            exit 2
        }
    }

    $credential = Import-Clixml -LiteralPath $credentialPath
    if ($credential -isnot [System.Management.Automation.PSCredential]) {
        throw "El alias '$Alias' no contiene una PSCredential válida."
    }
    if ($credential.UserName -ine "status") {
        throw "Este wrapper solo permite la cuenta de solo lectura 'status'."
    }

    $passwordPointer = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($credential.Password)
    try {
        $plainPassword = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
        $credentialJson = @{
            username = $credential.UserName
            password = $plainPassword
        } | ConvertTo-Json -Compress

        $credentialJson | & $PythonPath $scriptPath `
            --host $Target `
            --port $Port `
            --profile $Profile `
            --known-hosts $resolvedKnownHosts
        exit $LASTEXITCODE
    }
    finally {
        $plainPassword = $null
        $credentialJson = $null
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    }
}
catch {
    Write-WrapperError -Message $_.Exception.Message
    exit 2
}
