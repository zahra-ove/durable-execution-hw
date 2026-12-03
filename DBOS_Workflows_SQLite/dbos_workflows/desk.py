"""Simulated business system, separate from DBOS's system tables."""
import json
import sqlite3
from contextlib import closing
from settings import DATA, DESK_DB

CHARGES = [
    {"id": "ch_001", "customer": "cus_88121", "cents": 4900, "order": "order-7"},
    {"id": "ch_002", "customer": "cus_88121", "cents": 4900, "order": "order-7"},
]
KNOWLEDGE = {
    "technical": "Safari export is tracked as TICKET-4412. Use Chrome or CSV export.",
    "sales": "Team costs $20 per seat per month. For 50 seats contact sales for a volume quote.",
}


def initialize():
    DATA.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DESK_DB)) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS effects (
            workflow_id TEXT NOT NULL, action_key TEXT NOT NULL, tool TEXT NOT NULL,
            payload TEXT NOT NULL, receipt TEXT NOT NULL,
            PRIMARY KEY (workflow_id, action_key))""")


def apply_effect(case, tool, args):
    """Commit a simulated external effect and its receipt together, keyed by business action."""
    with closing(sqlite3.connect(DESK_DB, timeout=20)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if tool == "refund":
            charge = args.get("charge_id")
            if charge != "ch_002":
                return "Refund declined: only the verified duplicate ch_002 is refundable."
            key = "refund:" + charge
            payload = {"charge_id": charge, "customer": "cus_88121", "cents": 4900}
            receipt = "Refunded $49.00 for ch_002."
        elif tool == "draft":
            key = "confirmation-draft"
            payload = {"text": args["text"]}
            receipt = "Confirmation draft saved."
        elif tool == "send":
            key = "confirmation-email"
            row = conn.execute("SELECT payload FROM effects WHERE workflow_id=? AND action_key=?",
                               (case, "confirmation-draft")).fetchone()
            if not row:
                return "Cannot send: draft missing."
            payload = json.loads(row[0])
            receipt = "Confirmation email sent."
        else:
            raise ValueError(f"Unknown desk effect: {tool}")
        existing = conn.execute("SELECT receipt FROM effects WHERE workflow_id=? AND action_key=?",
                                (case, key)).fetchone()
        if existing:
            return existing[0]
        conn.execute("INSERT INTO effects VALUES (?, ?, ?, ?, ?)",
                     (case, key, tool, json.dumps(payload, ensure_ascii=False), receipt))
        return receipt
