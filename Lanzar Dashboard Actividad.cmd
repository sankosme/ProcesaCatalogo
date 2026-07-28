@echo off
setlocal

set "REPO_ROOT=%~dp0"
set "POWERSHELL_LAUNCHER=%REPO_ROOT%scripts\launch_dashboard_actividad.ps1"

if not exist "%POWERSHELL_LAUNCHER%" (
    echo No existe el lanzador PowerShell:
    echo %POWERSHELL_LAUNCHER%
    echo.
    pause
    exit /b 1
)

powershell.exe ^
    -NoLogo ^
    -NoProfile ^
    -ExecutionPolicy Bypass ^
    -File "%POWERSHELL_LAUNCHER%" ^
    %*

set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo El dashboard no se pudo iniciar. Codigo: %EXIT_CODE%
    pause
)

exit /b %EXIT_CODE%
