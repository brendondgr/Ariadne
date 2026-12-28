"""``python -m utils.mcp_server``"""

import sys

if __name__ == "__main__":
    try:
        from utils.mcp_server.server import main
    except ModuleNotFoundError as exc:
        if (exc.name or "").split(".")[0] not in ("mcp", "mcp_types"):
            raise
        sys.exit("ariadne: the MCP server needs an optional package; install it with: uv sync --extra mcp")
    sys.exit(main())
