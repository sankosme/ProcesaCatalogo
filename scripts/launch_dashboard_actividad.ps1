param(
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8501,
    [string]$DbPath = "",
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$pythonExe = Join-Path $repoRoot ".venv\Scripts\python.exe"
$dashboardScript = Join-Path $repoRoot "scripts\dashboard_actividad_streamlit.py"

if (-not (Test-Path $pythonExe)) {
    throw "No existe el Python de la .venv: $pythonExe"
}

if (-not (Test-Path $dashboardScript)) {
    throw "No existe el script del dashboard: $dashboardScript"
}

function Stop-DashboardProcess {
    param(
        [int]$TargetProcessId,
        [string]$Reason
    )

    $process = Get-Process -Id $TargetProcessId -ErrorAction SilentlyContinue
    if ($null -eq $process) {
        return
    }

    Write-Host "Cerrando PID $TargetProcessId ($($process.ProcessName)) por $Reason..."
    Stop-Process -Id $TargetProcessId -Force -ErrorAction Stop
}

$targets = @{}

Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" | ForEach-Object {
    $commandLine = $_.CommandLine
    if ($commandLine -and $commandLine -like "*dashboard_actividad_streamlit.py*") {
        $targets[[int]$_.ProcessId] = "instancia previa de dashboard_actividad_streamlit.py"
    }
}

$listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique

foreach ($listenerPid in $listeners) {
    $listenerProc = Get-CimInstance Win32_Process -Filter "ProcessId = $listenerPid" -ErrorAction SilentlyContinue
    if ($null -ne $listenerProc -and $listenerProc.Name -in @("python.exe", "pythonw.exe")) {
        $targets[[int]$listenerPid] = "bloqueo del puerto $Port"
    }
}

foreach ($entry in $targets.GetEnumerator()) {
    Stop-DashboardProcess -TargetProcessId $entry.Key -Reason $entry.Value
}

if ($targets.Count -gt 0) {
    Start-Sleep -Seconds 1
}

$arguments = @(
    "-m",
    "streamlit",
    "run",
    $dashboardScript,
    "--server.headless",
    "true",
    "--server.address",
    $BindHost,
    "--server.port",
    $Port
)

if ($DbPath) {
    $arguments += "--"
    $arguments += "--db-path"
    $arguments += $DbPath
}

Write-Host "Arrancando dashboard en http://$BindHost`:$Port ..."
Start-Process -FilePath $pythonExe -ArgumentList $arguments -WorkingDirectory $repoRoot | Out-Null

if (-not $NoBrowser) {
    Start-Sleep -Seconds 2
    Start-Process "http://$BindHost`:$Port" | Out-Null
}
