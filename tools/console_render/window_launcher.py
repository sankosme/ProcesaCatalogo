from __future__ import annotations

import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


DEFAULT_COLUMNS = 150
DEFAULT_ROWS = 45
APPROX_WINDOW_WIDTH = 1500
APPROX_WINDOW_HEIGHT = 900


def open_rich_window(payload: dict[str, Any], tools_root: Path) -> Path:
    payload_path = _write_payload(payload)
    script = _build_launcher_script(payload_path, tools_root)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return payload_path


def _write_payload(payload: dict[str, Any]) -> Path:
    target_dir = Path(tempfile.gettempdir()) / "mlago_console_render"
    target_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", prefix="payload_", dir=target_dir, delete=False, encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
        return Path(handle.name)


def _build_launcher_script(payload_path: Path, tools_root: Path) -> str:
    python_exe = sys.executable
    display_command = (
        f"& '{_ps_escape(python_exe)}' -m console_render.display_payload "
        f"'{_ps_escape(str(payload_path))}'"
    )
    terminal_script = "\n".join(
        [
            f"Set-Location '{_ps_escape(str(tools_root))}'",
            "$env:PYTHONIOENCODING = 'utf-8'",
            display_command,
            "Write-Host \"`n=== FIN RICH ===\" -ForegroundColor Yellow",
        ]
    )
    terminal_encoded = base64.b64encode(terminal_script.encode("utf-16-le")).decode("ascii")

    return f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type @'
using System;
using System.Runtime.InteropServices;
public class ActiveWindowInfo {{
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  public struct RECT {{ public int Left; public int Top; public int Right; public int Bottom; }}
}}
'@

$hwnd = [ActiveWindowInfo]::GetForegroundWindow()
$rect = New-Object ActiveWindowInfo+RECT
[ActiveWindowInfo]::GetWindowRect($hwnd, [ref]$rect) | Out-Null
$cx = [int](($rect.Left + $rect.Right) / 2)
$cy = [int](($rect.Top + $rect.Bottom) / 2)
$screens = [System.Windows.Forms.Screen]::AllScreens
$current = $screens | Where-Object {{ $_.Bounds.Contains($cx, $cy) }} | Select-Object -First 1
$display1 = $screens | Where-Object {{ $_.DeviceName -eq '\\\\.\\DISPLAY1' }} | Select-Object -First 1
$display3 = $screens | Where-Object {{ $_.DeviceName -eq '\\\\.\\DISPLAY3' }} | Select-Object -First 1
if ($current -and $current.DeviceName -eq '\\\\.\\DISPLAY1' -and $display3) {{ $target = $display3 }}
elseif ($current -and $current.DeviceName -eq '\\\\.\\DISPLAY3' -and $display1) {{ $target = $display1 }}
elseif ($display1) {{ $target = $display1 }}
else {{ $target = [System.Windows.Forms.Screen]::PrimaryScreen }}

$winW = {APPROX_WINDOW_WIDTH}
$winH = {APPROX_WINDOW_HEIGHT}
$x = [int]($target.Bounds.X + (($target.Bounds.Width - $winW) / 2))
$y = [int]($target.Bounds.Y + (($target.Bounds.Height - $winH) / 2))

if (Get-Command wt.exe -ErrorAction SilentlyContinue) {{
  Start-Process -FilePath wt.exe -ArgumentList @('--window','new','--pos',"$x,$y",'--size','{DEFAULT_COLUMNS},{DEFAULT_ROWS}','powershell.exe','-NoExit','-NoProfile','-EncodedCommand','{terminal_encoded}')
}} else {{
  Start-Process -FilePath powershell.exe -ArgumentList @('-NoExit','-NoProfile','-EncodedCommand','{terminal_encoded}')
}}
"""


def _ps_escape(value: str) -> str:
    return value.replace("'", "''")
