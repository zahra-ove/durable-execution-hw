"""Durable Step 5. Run one process at a time for a given workflow ID."""
import argparse
import hashlib
import json
import os
from collections import Counter
from tempfile import NamedTemporaryFile

from agents import AGENTS, TRIAGE
from durable import Workflow
from llm import chat, tool_calls, tool_result

MAX_STEPS = 12
TASK = ("item-1: Customer cus_88121 says they were charged twice and wants "
        "the duplicate charge refunded. Sort it out.")


class HandoffWorkflow(Workflow):
    def save(self, name, result):
        """Atomically publish a complete JSONL journal. Small, bounded teaching example."""
        journal = self.journal
        journal.parent.mkdir(parents=True, exist_ok=True)
        previous = journal.read_bytes() if journal.exists() else b""
        record = json.dumps({"step": name, "result": result}) + "\n"
        temporary = None
        try:
            with NamedTemporaryFile(dir=journal.parent, delete=False) as stream:
                temporary = stream.name
                stream.write(previous)
                stream.write(record.encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, journal)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
        self.done[name] = result


class DemoDesk:
    """Per-run simulation. Rebuild drafts, sent mail and refunds from saved receipts."""

    def __init__(self):
        self.drafts = {}
        self.outbox = []
        self.refunds = []

    def tool_receipt(self, agent, call):
        allowed = {tool.__name__: tool for tool in agent.tools}
        if call.name not in allowed:
            return {"text": f"Error: the {agent.name} agent has no tool called {call.name}"}

        # In this repo these three tools model local lists/dicts. Their durable
        # equivalent commits the effect together with the reply in one record.
        args = call.args
        if call.name == "draft_reply":
            draft = f"draft-{args['item_id']}"
            return {"text": f"Saved {draft}. Nothing was sent.",
                    "draft": {"id": draft, "message": args["message"]}}
        if call.name == "send_reply":
            item, draft = args["item_id"], args["draft_id"]
            return {"text": f"Sent {draft} to the customer of {item}.",
                    "email": {"item": item, "draft": draft, "text": self.drafts.get(draft, "")}}
        if call.name == "issue_refund":
            cents = int(args["amount_cents"])
            customer, charge = args["customer_id"], args["charge_id"]
            return {"text": f"Refunded ${cents / 100:.2f} of {charge} to {customer}.",
                    "refund": {"customer": customer, "charge": charge, "cents": cents}}
        return {"text": allowed[call.name](**args)}

    def replay(self, receipt):
        # Runs on every pass, on a NEW DemoDesk. Never sends mail or moves money.
        if "draft" in receipt:
            draft = receipt["draft"]
            self.drafts[draft["id"]] = draft["message"]
        if "email" in receipt:
            self.outbox.append(receipt["email"])
        if "refund" in receipt:
            self.refunds.append(receipt["refund"])

    def summary(self):
        counts = Counter(email["item"] for email in self.outbox)
        repeats = sorted(item for item, count in counts.items() if count > 1)
        line = f"Emails sent: {len(self.outbox)}"
        if repeats:
            line += f"  (DUPLICATES to {', '.join(repeats)})"
        cents = sum(refund["cents"] for refund in self.refunds)
        return line + f"  ·  Refunded: ${cents / 100:.2f}"


def model_turn(messages, agent):
    return chat(messages, agent.tools).message


def take_handoff(agent, call):
    permitted = any(tool.__name__ == "handoff" for tool in agent.tools)
    target = call.args.get("to")
    if not permitted or target not in AGENTS:
        return {"text": f"Error: {agent.name} cannot hand off to {target}."}
    return {"to": target, "text": f"You are now the {target} specialist. "
                                  "Take over and FINISH the task: call the tools you need."}


def execute(task, desk, workflow_id, stop_after_handoff):
    # A distinct case ID can be supplied even when two tickets have identical text.
    identity = json.dumps([workflow_id, task], ensure_ascii=False)
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
    wf = HandoffWorkflow(f"handoff-{digest}")
    agent = TRIAGE
    messages = [{"role": "system", "content": agent.system},
                {"role": "user", "content": task}]

    for turn in range(MAX_STEPS):
        # All calls in this message were issued under THIS agent's permissions.
        issuer = agent
        message = wf.step(f"model-{turn}-{issuer.name}", model_turn, messages, issuer)
        messages.append(message)
        calls = tool_calls(message)
        if not calls:
            return message["content"]

        for index, call in enumerate(calls):
            key = f"turn-{turn}/{index}-{call.name}-{call.id}"
            if call.name == "handoff":
                receipt = wf.step(key, take_handoff, issuer, call)
                if "to" in receipt:
                    agent = AGENTS[receipt["to"]]
                    messages[0] = {"role": "system", "content": agent.system}
                    if stop_after_handoff:
                        raise SystemExit(f"Handoff to {agent.name} recorded in {wf.journal}. "
                                         "Resume without --stop-after-handoff.")
            else:
                receipt = wf.step(key, desk.tool_receipt, issuer, call)
                desk.replay(receipt)
            messages.append(tool_result(call, receipt["text"]))
    return "Stopped: too many steps."


def run_agents(task, *, workflow_id=None, stop_after_handoff=False):
    return execute(task, DemoDesk(), workflow_id, stop_after_handoff)


def run(task, *, workflow_id=None, stop_after_handoff=False):
    desk = DemoDesk()
    answer = execute(task, desk, workflow_id, stop_after_handoff)
    return f"{answer}\n\n{desk.summary()}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Durable triage-to-billing handoff")
    parser.add_argument("--workflow-id", help="Case ID; reuse it with the same task to resume.")
    parser.add_argument("--stop-after-handoff", action="store_true",
                        help="Stop after saving the transfer, before the next model turn.")
    args = parser.parse_args()
    print(run(TASK, workflow_id=args.workflow_id, stop_after_handoff=args.stop_after_handoff))
