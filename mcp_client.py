"""Tiny MCP client: spawns mcp_server.py as a subprocess and talks
JSON-RPC to it over stdin/stdout, the standard MCP stdio transport."""
import json
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


class MCPClient:
    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(BASE, "mcp_server.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self._id = 0
        self._request("initialize", {})

    def _request(self, method, params):
        self._id += 1
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": self._id,
             "method": method, "params": params}) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["result"]

    def list_tools(self):
        return self._request("tools/list", {})["tools"]

    def call_tool(self, name, arguments):
        result = self._request("tools/call",
                               {"name": name, "arguments": arguments})
        return result["structuredContent"]

    def close(self):
        self.proc.terminate()
