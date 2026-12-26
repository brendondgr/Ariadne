"""The server as a process of its own, over an in-memory graph and a scripted model (for the tests)."""

import os
import sys
import time

from utils.agent import agent as agent_module
from utils.agent import api as A
from utils.agent.catalog import catalog_for
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.mcp_server.server import parse, serve

LIVES = [[("expand", {"from": ["p1"], "relation": "livesIn", "direction": "out"})],
         [("finish", {"answer": "p1 lives in one city.", "handles": ["set:1"]})]]


class Slow(ScriptedModel):
    def __call__(self, messages, tools):
        time.sleep(float(os.environ.get("TOY_SLEEP", "0")))
        print("a stray print that must not reach the client")
        return super().__call__(messages, tools)


if __name__ == "__main__":
    agent_module.backend_for = A.backend_for = lambda catalog, client: client
    ariadne = A.Ariadne({"toy": catalog_for(TT.CARD)}, {"toy": TT.MemoryBackend()}, model=Slow(LIVES),
                        log_path=os.environ["TOY_LOG"])
    serve(ariadne, parse(sys.argv[1:]))
