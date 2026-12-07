"""Entry point for `python3 -m qnx_mcp_copilot`."""

from __future__ import annotations

import sys

from qnx_mcp_copilot.cli import main

if __name__ == "__main__":
    sys.exit(main())
