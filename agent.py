"""Agent orchestration: guardrails first, then route to a tool.

Routing order for every message (typed or spoken - same pipeline):
  1. Guardrails: block prompt injection, refuse non-HR/IT topics.
  2. Ticket intent          -> MCP create_ticket
  3. Employee ID + leave    -> MCP get_leave_balance
  4. Employee ID otherwise  -> MCP get_employee_info
  5. Policy question        -> RAG over policy docs, answer with sources
  6. Nothing matched        -> honest "I don't know", suggest a ticket
Every answer passes through PII redaction before it leaves the agent.
"""
import re

import guardrails
from mcp_client import MCPClient
from rag import VectorStore, answer_policy_question

EMPLOYEE_ID = re.compile(r"\b(E\d{3})\b", re.IGNORECASE)
TICKET_INTENT = re.compile(
    r"(create|raise|open|file).{0,20}ticket|ticket.{0,20}(create|raise|open)",
    re.IGNORECASE)


class HelpdeskAgent:
    def __init__(self):
        self.store = VectorStore()
        self.mcp = MCPClient()

    def ask(self, message: str, source: str = "text") -> dict:
        message = (message or "").strip()
        if not message:
            return self._reply("Please ask an HR or IT question.", "guardrails")

        # 1. Guardrails (identical for voice transcripts: source is ignored here)
        refusal = guardrails.check(message)
        if refusal:
            return self._reply(refusal, "guardrails")

        emp = EMPLOYEE_ID.search(message)
        employee_id = emp.group(1).upper() if emp else None
        lower = message.lower()

        # 2. Ticket creation (bonus tool)
        if TICKET_INTENT.search(message):
            category = "HR" if any(w in lower for w in
                                   ("leave", "salary", "payroll", "hr")) else "IT"
            result = self.mcp.call_tool("create_ticket", {
                "employee_id": employee_id or "",
                "category": category,
                "description": guardrails.redact_pii(message),
            })
            return self._reply(
                f"Ticket created: {result['ticket_id']} "
                f"(category: {result['category']}, status: {result['status']}). "
                "Our team will pick it up within 1 working day.",
                "mcp:create_ticket")

        # 3/4. Employee-specific questions go through MCP to the database
        if employee_id and "leave" in lower:
            r = self.mcp.call_tool("get_leave_balance",
                                   {"employee_id": employee_id})
            if "error" in r:
                return self._reply(r["error"] + ".", "mcp:get_leave_balance")
            return self._reply(
                f"{r['name']} ({r['employee_id']}) has "
                f"{r['casual_leave_left']} casual leaves, "
                f"{r['sick_leave_left']} sick leaves and "
                f"{r['earned_leave_left']} earned leaves remaining.",
                "mcp:get_leave_balance")

        if employee_id:
            r = self.mcp.call_tool("get_employee_info",
                                   {"employee_id": employee_id})
            if "error" in r:
                return self._reply(r["error"] + ".", "mcp:get_employee_info")
            return self._reply(
                f"{r['name']} ({r['employee_id']}) works as {r['role']} in "
                f"the {r['department']} department. Manager: {r['manager']}.",
                "mcp:get_employee_info")

        # 5. Policy questions go to RAG
        answer, sources = answer_policy_question(self.store, message)
        if answer:
            return self._reply(answer, "rag", sources)

        # 6. In scope but not covered by any policy doc: say so honestly
        return self._reply(
            "I don't have that information in the HR/IT policy documents. "
            "You can ask me to create a ticket and the team will help you.",
            "unknown")

    @staticmethod
    def _reply(text, route, sources=None):
        return {"answer": guardrails.redact_pii(text),
                "route": route, "sources": sources or []}
