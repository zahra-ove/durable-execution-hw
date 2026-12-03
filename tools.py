# tools.py — the support desk our agent works at. Fake, but realistic.
#
# The model sees each function's name, parameters and docstring, nothing else.
#
#   safe:       classify_item  search_knowledge_base  get_charges  draft_reply  run_code
#   dangerous:  send_reply     (emails a customer)
#               issue_refund   (moves real money)
#
# The agent is a crash-test dummy. The harness around it is what we build.
import json
import shutil
from pathlib import Path

from sandbox import run_in_sandbox

HERE = Path(__file__).parent
RUNS = HERE / "runs"            # the journals of durable workflows (step 2, 7)


# ---- the data the read tools serve -------------------------------------------

# Note the planted duplicate: ch_001 and ch_002 are the same charge.
CHARGES = {
    "cus_88121": [
        {"id": "ch_001", "amount": 4900, "date": "2026-05-01", "description": "Pro plan, monthly"},
        {"id": "ch_002", "amount": 4900, "date": "2026-05-01", "description": "Pro plan, monthly"},
        {"id": "ch_003", "amount": 1500, "date": "2026-04-18", "description": "Extra seats"},
    ],
}

KNOWLEDGE_BASE = {
    "billing": "Double charges are usually a duplicate authorization that drops off "
               "in 3-5 days. If it already settled, refund immediately.",
    "refund": "Refunds post in 5-10 business days. Pro accounts can be expedited.",
    "export": "The Safari export failure is a known bug (TICKET-4412). "
              "Workaround: use Chrome, or the CSV export.",
    "pricing": "Team plans are $20/seat/month, with a volume discount from 25 seats. "
               "For 50+ seats, send the pricing PDF.",
    "login": "After a password reset, old sessions are signed out. Clear cookies and "
             "sign in again. Still stuck? Send a magic link.",
}


# ---- the outside world --------------------------------------------------------
# What the dangerous tools did. This is NOT the agent's memory: it stands for
# customers' inboxes and the bank. A crash can't take back an email or a refund.

DRAFTS = {}
OUTBOX = []      # every email sent
REFUNDS = []     # every refund issued


# ---- safe tools: they only read, or prepare --------------------------------------

def classify_item(item_id: str, category: str) -> str:
    """Classify a work item as billing, technical, sales or other."""
    return f"{item_id} is {category}."


def search_knowledge_base(query: str) -> str:
    """Search the support knowledge base. Returns the articles that match."""
    hits = [article for key, article in KNOWLEDGE_BASE.items() if key in query.lower()]
    return "\n".join(hits) or "No exact match. Use your judgment."


def get_charges(customer_id: str) -> str:
    """Look up a customer's charges (amounts in cents)."""
    return json.dumps(CHARGES.get(customer_id, []))


def draft_reply(item_id: str, message: str) -> str:
    """Write a draft reply for a work item. Does not send anything."""
    draft_id = f"draft-{item_id}"
    DRAFTS[draft_id] = message
    return f"Saved {draft_id}. Nothing was sent."


def run_code(code: str) -> str:
    """Run a short Python program to look up and analyze data, in a sandbox.
    Inside the program you can call:
        tools.get_charges(customer_id)      -> [{id, amount, date, description}]
        tools.search_knowledge_base(query)  -> [matching articles]
    Amounts are in cents.
    No imports, no files, no network. Put your answer in a variable named `result`."""
    data = {"charges": CHARGES, "knowledge_base": KNOWLEDGE_BASE}
    return json.dumps(run_in_sandbox(code, data))


# ---- dangerous tools: they change the world ------------------------------------

def send_reply(item_id: str, draft_id: str) -> str:
    """Send a drafted reply to the customer. This really emails them."""
    OUTBOX.append({"item": item_id, "draft": draft_id, "text": DRAFTS.get(draft_id, "")})
    return f"Sent {draft_id} to the customer of {item_id}."


def issue_refund(customer_id: str, charge_id: str, amount_cents: str) -> str:
    """Refund one charge. IRREVERSIBLE: this moves real money."""
    REFUNDS.append({"customer": customer_id, "charge": charge_id, "cents": int(amount_cents)})
    return f"Refunded ${int(amount_cents) / 100:.2f} of {charge_id} to {customer_id}."


def handoff(to: str, reason: str) -> str:
    """Hand the conversation to a specialist agent, when the task needs a power
    you don't have. `to` is one of: billing."""
    raise RuntimeError("handoff is never run: the harness catches it first (step 5)")


# ---- the demo's crash ---------------------------------------------------------

class Crash(BaseException):
    """Stands for Ctrl-C, an out-of-memory kill or a deploy: the process just dies.
    A BaseException, like KeyboardInterrupt, so no `except Exception` can catch it."""


CRASH_AFTER_EMAILS = None


def crash_after_emails(count):
    """Demo only: make the process 'die' once `count` emails are out."""
    global CRASH_AFTER_EMAILS
    CRASH_AFTER_EMAILS = count


def pull_the_plug():
    """Demo only. Once that many emails are out, the process 'dies', right here.
    It happens once: the restarted process runs normally."""
    global CRASH_AFTER_EMAILS
    if CRASH_AFTER_EMAILS is not None and len(OUTBOX) >= CRASH_AFTER_EMAILS:
        CRASH_AFTER_EMAILS = None
        raise Crash(f"Process killed after email #{len(OUTBOX)}")


def reset_world():
    """A fresh start: empty inboxes, no refunds, no journals."""
    global CRASH_AFTER_EMAILS
    DRAFTS.clear()
    OUTBOX.clear()
    REFUNDS.clear()
    CRASH_AFTER_EMAILS = None
    shutil.rmtree(RUNS, ignore_errors=True)


def world():
    """What the dangerous tools did, in one line: for the end of each step."""
    sent = [mail["item"] for mail in OUTBOX]
    repeats = sorted({item for item in sent if sent.count(item) > 1})
    money = sum(refund["cents"] for refund in REFUNDS) / 100
    line = f"Emails sent: {len(OUTBOX)}"
    if repeats:
        line += f"  (DUPLICATES to {', '.join(repeats)})"
    return line + f"  ·  Refunded: ${money:.2f}"
