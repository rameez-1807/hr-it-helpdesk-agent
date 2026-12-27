"""Minimal MCP (Model Context Protocol) server over stdio.

Speaks JSON-RPC 2.0, one message per line, exactly like a real MCP server:
  - initialize   -> server info + capabilities
  - tools/list   -> the tools this server exposes
  - tools/call   -> run one tool and return its result as text content

Tools are backed by db.py (SQLite locally, Postgres in Docker).
Run it directly to try it:  python3 mcp_server.py
then paste: {"jsonrpc":"2.0","id":1,"method":"tools/list"}
"""
import json
import sys

import db

TOOLS = [
    {
        "name": "get_leave_balance",
        "description": "Get remaining casual/sick/earned leave for an employee ID, e.g. E102.",
        "inputSchema": {
            "type": "object",
            "properties": {"employee_id": {"type": "string"}},
            "required": ["employee_id"],
        },
    },
    {
        "name": "get_employee_info",
        "description": "Get PII-safe employee info (name, department, role, manager).",
        "inputSchema": {
            "type": "object",
            "properties": {"employee_id": {"type": "string"}},
            "required": ["employee_id"],
        },
    },
    {
        "name": "create_ticket",
        "description": "Create a mock IT/HR support ticket and return its ticket ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string"},
                "category": {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["description"],
        },
    },
]


def call_tool(name, args):
    if name == "get_leave_balance":
        return db.get_leave_balance(args["employee_id"])
    if name == "get_employee_info":
        return db.get_employee_info(args["employee_id"])
    if name == "create_ticket":
        return db.create_ticket(args.get("employee_id", ""),
                                args.get("category", "IT"),
                                args["description"])
    return {"error": f"Unknown tool: {name}"}


def handle(msg):
    method = msg.get("method")
    if method == "initialize":
        return {"protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "hr-it-helpdesk-mcp", "version": "1.0.0"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        params = msg.get("params", {})
        result = call_tool(params.get("name"), params.get("arguments", {}))
        return {"content": [{"type": "text", "text": json.dumps(result)}],
                "structuredContent": result,
                "isError": "error" in result}
    if method == "ping":
        return {}
    return None  # notifications (no id) and unknown methods: stay silent


def main():
    db.init_db()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        result = handle(msg)
        if result is not None and "id" in msg:
            sys.stdout.write(json.dumps(
                {"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
