"""Gaming Control Panel CLI entry point (console/PowerShell mod-style backend)."""

from __future__ import annotations

import sys


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--cli"]
    from control_panel.cli import main as cli_main
    return cli_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
