"""Employee database layer.

Locally this uses SQLite (zero setup). In Docker, docker-compose provides
Postgres and sets DATABASE_URL; if the `psycopg` driver is installed the
same functions run against Postgres. Only PII-safe fields are ever returned
to the agent: no email, phone, salary or government IDs are stored here.
"""
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
SQLITE_PATH = os.path.join(BASE, "helpdesk.db")
DATABASE_URL = os.environ.get("DATABASE_URL", "")

SEED_EMPLOYEES = [
    # id,    name,          department,    role,               manager
    ("E101", "Aarav Sharma", "Engineering", "Software Engineer", "Meera Joshi"),
    ("E102", "Priya Nair",   "Product",     "Product Manager",   "Rohan Verma"),
    ("E103", "Karan Singh",  "Engineering", "QA Engineer",       "Meera Joshi"),
]
SEED_LEAVES = [
    # employee_id, casual_left, sick_left, earned_left
    ("E101", 8, 7, 14),
    ("E102", 5, 9, 11),
    ("E103", 12, 10, 18),
]


def _connect():
    """Return (connection, placeholder) for Postgres if configured, else SQLite."""
    if DATABASE_URL.startswith(("postgres://", "postgresql://")):
        try:
            import psycopg
            return psycopg.connect(DATABASE_URL), "%s"
        except ImportError:
            pass  # driver not installed locally -> fall back to SQLite
    return sqlite3.connect(SQLITE_PATH), "?"


def init_db():
    conn, ph = _connect()
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS employees (
        id TEXT PRIMARY KEY, name TEXT, department TEXT, role TEXT, manager TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS leave_balances (
        employee_id TEXT PRIMARY KEY, casual_left INTEGER,
        sick_left INTEGER, earned_left INTEGER)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY, employee_id TEXT, category TEXT,
        description TEXT, status TEXT)""")
    cur.execute("SELECT COUNT(*) FROM employees")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            f"INSERT INTO employees VALUES ({ph},{ph},{ph},{ph},{ph})",
            SEED_EMPLOYEES)
        cur.executemany(
            f"INSERT INTO leave_balances VALUES ({ph},{ph},{ph},{ph})",
            SEED_LEAVES)
    conn.commit()
    conn.close()


def get_leave_balance(employee_id: str):
    conn, ph = _connect()
    cur = conn.cursor()
    cur.execute(
        f"""SELECT e.name, l.casual_left, l.sick_left, l.earned_left
            FROM employees e JOIN leave_balances l ON l.employee_id = e.id
            WHERE e.id = {ph}""", (employee_id.upper(),))
    row = cur.fetchone()
    conn.close()
    if not row:
        return {"error": f"No employee found with ID {employee_id.upper()}"}
    return {"employee_id": employee_id.upper(), "name": row[0],
            "casual_leave_left": row[1], "sick_leave_left": row[2],
            "earned_leave_left": row[3]}


def get_employee_info(employee_id: str):
    conn, ph = _connect()
    cur = conn.cursor()
    cur.execute(
        f"SELECT name, department, role, manager FROM employees WHERE id = {ph}",
        (employee_id.upper(),))
    row = cur.fetchone()
    conn.close()
    if not row:
        return {"error": f"No employee found with ID {employee_id.upper()}"}
    # Deliberately PII-safe: name/department/role/manager only.
    return {"employee_id": employee_id.upper(), "name": row[0],
            "department": row[1], "role": row[2], "manager": row[3]}


def create_ticket(employee_id: str, category: str, description: str):
    """Mock ticket creation (bonus tool): writes a row, returns a ticket ID."""
    conn, ph = _connect()
    cur = conn.cursor()
    cur.execute("SELECT COALESCE(MAX(id), 1000) FROM tickets")
    ticket_id = cur.fetchone()[0] + 1
    cur.execute(
        f"INSERT INTO tickets VALUES ({ph},{ph},{ph},{ph},{ph})",
        (ticket_id, (employee_id or "unknown").upper(), category,
         description, "open"))
    conn.commit()
    conn.close()
    return {"ticket_id": f"TKT-{ticket_id}", "status": "open",
            "category": category}
