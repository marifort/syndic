"""Syndic image commands.

`python -m gateway` is the product. It serves the gateway on port 9090.
`demo` is the lab screen: Ask, Record, and Decisions on one port.
`publish` is the policy screen. `install` writes the OpenFGA model and tuples.
`check` joins the gateway identity, the Vault roles, the rules, and the tuples.
"""
from __future__ import annotations

import sys

USAGE = "usage: python -m gateway [gateway|demo|publish|install|check|planner]"


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "gateway"
    if command == "gateway":
        from gateway.app import main as run
    elif command == "demo":
        from gateway.web import main as run
    elif command == "publish":
        from gateway.publish import main as run
    elif command == "install":
        from gateway.install_auth import main as run
    elif command == "check":
        from gateway.check import main as run
    elif command == "planner":
        from gateway.planner import main as run
    else:
        raise SystemExit(USAGE)
    run()


if __name__ == "__main__":
    main()
