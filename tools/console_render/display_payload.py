from __future__ import annotations

import json
import sys
from pathlib import Path

from .rich_renderer import render_response


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("Uso: python -m console_render.display_payload <payload-json>")
        return 2

    payload_path = Path(args[0])
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    render_response(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
