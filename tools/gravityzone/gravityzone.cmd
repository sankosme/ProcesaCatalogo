@echo off
pwsh -NoProfile -File "%~dp0gravityzone.ps1" %*
exit /b %ERRORLEVEL%
