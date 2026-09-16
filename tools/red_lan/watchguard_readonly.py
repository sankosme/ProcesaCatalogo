from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from typing import Any

from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException


PROFILES = {
    "smoke": ("sysinfo", "show interface"),
    "inventory": (
        "sysinfo",
        "show interface",
        "show vlan",
        "show ip route",
    ),
}

SENSITIVE_LINE = re.compile(
    r"(?i)^.*(?:password|passphrase|pre-shared|private[- ]key|community|secret|serial(?: number)?).*$"
)
CLI_ERROR = re.compile(
    r"(?im)^%\s+(?:invalid|unrecognized|incomplete|execution|syntax|ambiguous)\b"
)


def emit(payload: dict[str, Any], exit_code: int) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    raise SystemExit(exit_code)


def sanitize(text: str) -> str:
    lines: list[str] = []
    for line in text.replace("\r\n", "\n").splitlines():
        lines.append("[REDACTED]" if SENSITIVE_LINE.match(line.strip()) else line.rstrip())
    return "\n".join(lines).strip()


def read_credentials() -> tuple[str, str]:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError("No se recibió una credencial JSON válida por stdin.") from exc

    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or not password:
        raise ValueError("La credencial recibida está incompleta.")
    if username.casefold() != "status":
        raise ValueError("Este wrapper solo permite la cuenta de solo lectura 'status'.")
    return username, password


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inventario de solo lectura de WatchGuard Firebox.")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=4118)
    parser.add_argument("--profile", choices=tuple(PROFILES), default="smoke")
    parser.add_argument("--known-hosts", required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    captured_at = datetime.now().astimezone().isoformat(timespec="seconds")
    base: dict[str, Any] = {
        "ok": False,
        "target": args.host,
        "port": args.port,
        "access_method": "ssh",
        "driver": "netmiko/watchguard_fireware",
        "profile": args.profile,
        "captured_at": captured_at,
        "coverage": "desconocida",
        "commands": [],
        "warnings": [],
    }

    try:
        username, password = read_credentials()
    except ValueError as exc:
        base["warnings"].append(str(exc))
        emit(base, 2)

    connection = None
    try:
        connection = ConnectHandler(
            device_type="watchguard_fireware",
            host=args.host,
            port=args.port,
            username=username,
            password=password,
            ssh_strict=True,
            alt_host_keys=True,
            alt_key_file=args.known_hosts,
            allow_agent=False,
            use_keys=False,
            conn_timeout=10,
            auth_timeout=15,
            banner_timeout=15,
            read_timeout_override=30,
            fast_cli=False,
        )

        for command in PROFILES[args.profile]:
            output = connection.send_command(command, read_timeout=30)
            command_failed = bool(CLI_ERROR.search(output))
            base["commands"].append(
                {
                    "command": command,
                    "output": sanitize(output),
                    "ok": not command_failed,
                }
            )
            if command_failed:
                base["warnings"].append(f"El Firebox rechazó el comando de lectura '{command}'.")

        base["ok"] = not base["warnings"]
        base["coverage"] = "parcial"
        emit(base, 0 if base["ok"] else 6)
    except NetmikoAuthenticationException:
        base["warnings"].append("Autenticación rechazada; no se reintentó con otras credenciales.")
        emit(base, 3)
    except NetmikoTimeoutException as exc:
        base["warnings"].append(f"Timeout de conexión o lectura: {sanitize(str(exc))}")
        emit(base, 4)
    except Exception as exc:
        base["warnings"].append(f"Error de consulta: {sanitize(str(exc))}")
        emit(base, 5)
    finally:
        if connection is not None:
            connection.disconnect()


if __name__ == "__main__":
    main()
