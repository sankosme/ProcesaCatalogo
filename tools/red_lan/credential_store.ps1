[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("save", "check", "list")]
    [string]$Action,

    [ValidatePattern("^[a-z0-9][a-z0-9._-]{0,63}$")]
    [string]$Alias,

    [string]$Username,

    [string]$StoreRoot = (Join-Path $env:LOCALAPPDATA "Santos\RedLan\credentials"),

    [System.Management.Automation.PSCredential]$Credential
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$resolvedStoreRoot = [System.IO.Path]::GetFullPath($StoreRoot)

function Write-StoreResult {
    param(
        [bool]$Ok,
        [object[]]$Results = @(),
        [string[]]$Warnings = @()
    )

    $payload = [ordered]@{
        ok         = $Ok
        action     = $Action
        store_root = $resolvedStoreRoot
        count      = @($Results).Count
        results    = @($Results)
        warnings   = @($Warnings)
    }

    $payload | ConvertTo-Json -Depth 5
}

function Get-CredentialPath {
    param([string]$CredentialAlias)

    Join-Path $resolvedStoreRoot "$CredentialAlias.credential.clixml"
}

function Test-RequiredAlias {
    if ([string]::IsNullOrWhiteSpace($Alias)) {
        Write-StoreResult -Ok $false -Warnings @("Alias is required for action '$Action'.")
        return $false
    }

    return $true
}

try {
    if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
        Write-StoreResult -Ok $false -Warnings @("This credential store requires Windows DPAPI.")
        return
    }

    switch ($Action) {
        "save" {
            if (-not (Test-RequiredAlias)) {
                return
            }

            $credentialPath = Get-CredentialPath -CredentialAlias $Alias
            if (Test-Path -LiteralPath $credentialPath) {
                Write-StoreResult -Ok $false -Warnings @(
                    "Alias '$Alias' already exists at '$credentialPath'. Existing credentials are never overwritten."
                )
                return
            }

            if ($null -eq $Credential) {
                if ([string]::IsNullOrWhiteSpace($Username)) {
                    Write-StoreResult -Ok $false -Warnings @("Username is required when Credential is not supplied.")
                    return
                }

                $Credential = Get-Credential -UserName $Username -Message "Credential for alias '$Alias'"
            }

            if ($null -eq $Credential) {
                Write-StoreResult -Ok $false -Warnings @("Credential capture was cancelled.")
                return
            }

            if (-not (Test-Path -LiteralPath $resolvedStoreRoot)) {
                New-Item -ItemType Directory -Path $resolvedStoreRoot | Out-Null
            }

            $Credential | Export-Clixml -Path $credentialPath -Depth 3

            $roundTrip = Import-Clixml -LiteralPath $credentialPath
            if ([string]::IsNullOrWhiteSpace($roundTrip.UserName) -or
                $roundTrip.Password -isnot [System.Security.SecureString]) {
                throw "The stored credential could not be validated."
            }

            $result = [ordered]@{
                alias        = $Alias
                username     = $roundTrip.UserName
                path         = $credentialPath
                protected_by = "Windows DPAPI CurrentUser"
                decryptable  = $true
            }

            Write-StoreResult -Ok $true -Results @($result)
            return
        }

        "check" {
            if (-not (Test-RequiredAlias)) {
                return
            }

            $credentialPath = Get-CredentialPath -CredentialAlias $Alias
            if (-not (Test-Path -LiteralPath $credentialPath)) {
                Write-StoreResult -Ok $false -Warnings @("Alias '$Alias' does not exist.")
                return
            }

            $storedCredential = Import-Clixml -LiteralPath $credentialPath
            if ([string]::IsNullOrWhiteSpace($storedCredential.UserName) -or
                $storedCredential.Password -isnot [System.Security.SecureString]) {
                throw "The stored credential is not a valid PSCredential."
            }

            $result = [ordered]@{
                alias       = $Alias
                username    = $storedCredential.UserName
                path        = $credentialPath
                decryptable = $true
            }

            Write-StoreResult -Ok $true -Results @($result)
            return
        }

        "list" {
            if (-not (Test-Path -LiteralPath $resolvedStoreRoot)) {
                Write-StoreResult -Ok $true
                return
            }

            $results = [System.Collections.Generic.List[object]]::new()
            $warnings = [System.Collections.Generic.List[string]]::new()

            foreach ($credentialFile in Get-ChildItem -LiteralPath $resolvedStoreRoot -Filter "*.credential.clixml" -File | Sort-Object Name) {
                $credentialAlias = $credentialFile.Name -replace "\.credential\.clixml$", ""
                try {
                    $storedCredential = Import-Clixml -LiteralPath $credentialFile.FullName
                    $results.Add([ordered]@{
                        alias       = $credentialAlias
                        username    = $storedCredential.UserName
                        path        = $credentialFile.FullName
                        decryptable = $storedCredential.Password -is [System.Security.SecureString]
                    })
                }
                catch {
                    $warnings.Add("Alias '$credentialAlias' could not be read: $($_.Exception.Message)")
                }
            }

            Write-StoreResult -Ok ($warnings.Count -eq 0) -Results $results.ToArray() -Warnings $warnings.ToArray()
            return
        }
    }
}
catch {
    Write-StoreResult -Ok $false -Warnings @($_.Exception.Message)
}
