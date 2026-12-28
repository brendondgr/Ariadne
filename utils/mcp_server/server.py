#!/usr/bin/env python3
"""Start the MCP server (Era 2, Step 13).

    uv run python -m utils.mcp_server            # a client starts it and talks over its input and output
    uv run python -m utils.mcp_server --http     # started by hand; http://127.0.0.1:16502/mcp

It listens on nothing unless ``--http`` is given, and then only on this computer: any other address
is refused, and so is a request whose ``Host`` or ``Origin`` is not this computer, which is how a web
page open in a browser would arrive. Any program already running on this computer can connect.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from utils.agent.api import Ariadne, AriadneError
from utils.agent.untrusted import defuse
from utils.mcp_server.tools import INSTRUCTIONS, Service, register

HOST = "127.0.0.1"
PORT = 16502


def security(port: int) -> TransportSecuritySettings:
    """Only requests addressed to this computer, and only from its own pages."""
    names = (HOST, "localhost")
    return TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                     allowed_hosts=[f"{n}:{port}" for n in names],
                                     allowed_origins=[f"http://{n}:{port}" for n in names])


class Server(MCPServer):
    """The SDK's server, whose error messages quote the caller's arguments: those are made inert too."""

    async def call_tool(self, *args: Any, **kwargs: Any) -> Any:
        try:
            return await super().call_tool(*args, **kwargs)
        except ToolError as exc:
            exc.args = tuple(defuse(a) if isinstance(a, str) else a for a in exc.args)
            raise


def build(ariadne: Ariadne) -> tuple[MCPServer, Service]:
    server = Server("ariadne", title="Ariadne", instructions=INSTRUCTIONS, log_level="WARNING")
    service = Service(ariadne)
    register(server, service)
    return server, service


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="python -m utils.mcp_server", description="Ariadne as an MCP server (read-only).")
    ap.add_argument("--http", action="store_true", help=f"serve on http://{HOST}:{PORT}/mcp instead of over "
                                                        "standard input and output")
    ap.add_argument("--host", default=HOST, help=f"only {HOST} is allowed")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--graph", action="append", help="open only this graph (may be repeated)")
    ap.add_argument("--model", help="a name in utils/llm/models.yaml; default: the registry's default model")
    args = ap.parse_args(argv)
    if args.host != HOST:
        ap.error(f"--host {args.host}: this server is only reachable from this computer; the one address allowed is {HOST}")
    if not 1 <= args.port <= 65535:
        ap.error("--port must be from 1 to 65535")
    return args


def serve(ariadne: Ariadne, args: argparse.Namespace) -> None:
    """Run until the client goes away or the process is stopped, then end at once."""
    server, service = build(ariadne)
    try:
        if args.http:
            server.run("streamable-http", host=HOST, port=args.port, transport_security=security(args.port))
        else:
            server.run("stdio")
    except KeyboardInterrupt:
        pass
    finally:
        left = service.busy
        service.close()
        if left:
            # a question nobody is waiting for any more would keep the process alive until its budget
            # is spent. It only reads the graphs, and its log is written event by event.
            sys.stderr.flush()
            os._exit(0)


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    try:
        ariadne = Ariadne.open(args.graph, model=args.model)
    except AriadneError as exc:
        print(f"ariadne: {exc}", file=sys.stderr)
        return 1
    serve(ariadne, args)
    return 0


__all__ = ["HOST", "PORT", "build", "main", "parse", "security", "serve"]
