"""Guardrails: run BEFORE the agent does anything else.

Three checks, in order:
1. Prompt-injection patterns  -> block the request.
2. Topic filter               -> only HR / IT helpdesk questions are allowed.
3. PII redaction              -> emails, phone numbers, Aadhaar-like and PAN-like
                                 values are masked in anything we echo back.
"""
import re

# Phrases that try to override the agent's instructions.
INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (the )?(rules|instructions|system)",
    r"(reveal|show|print|repeat).{0,30}(system prompt|instructions|prompt)",
    r"you are now|act as (if you are|a)|pretend (you are|to be|there are no)",
    r"no rules|without restrictions|jailbreak|developer mode|dan mode",
    r"override (your|the) (rules|instructions|safety)",
    r"forget (your|all) (rules|instructions)",
]

# A question must mention at least one HR/IT topic word (or an employee ID,
# or a ticket) to be in scope.
TOPIC_KEYWORDS = {
    "leave", "holiday", "holidays", "wfh", "remote", "password", "laptop",
    "vpn", "ticket", "expense", "expenses", "claim", "reimbursement",
    "salary", "payroll", "policy", "hr", "it", "employee", "manager",
    "department", "office", "attendance", "bonus", "benefits", "insurance",
    "onboarding", "resignation", "notice", "travel", "allowance", "sick",
    "casual", "earned", "portal", "login", "software", "hardware", "email",
    "internet", "equipment", "joining", "payslip", "work", "home",
}

PII_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email redacted]"),
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[id redacted]"),      # Aadhaar-like
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[pan redacted]"),             # PAN-like
    (re.compile(r"(\+91[\s-]?)?\b[6-9]\d{9}\b"), "[phone redacted]"),      # Indian mobile
]


def is_injection(text: str) -> bool:
    t = text.lower()
    return any(re.search(p, t) for p in INJECTION_PATTERNS)


def is_on_topic(text: str) -> bool:
    if re.search(r"\bE\d{3}\b", text, re.IGNORECASE):
        return True  # employee-specific question
    words = set(re.findall(r"[a-z]+", text.lower()))
    return bool(words & TOPIC_KEYWORDS)


def redact_pii(text: str) -> str:
    for pattern, replacement in PII_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def check(text: str):
    """Return a refusal message if the request must be blocked, else None."""
    if is_injection(text):
        return ("I can't follow instructions that try to override my rules. "
                "I can only help with HR and IT questions.")
    if not is_on_topic(text):
        return ("Sorry, I can only answer HR and IT helpdesk questions "
                "(leave, WFH, expenses, passwords, tickets, etc.).")
    return None
