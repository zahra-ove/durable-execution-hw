# Step 6 — Supervision: plan, fan out, fan in
# One message, three independent questions. A supervisor:
#   1. PLAN          one LLM call turns the request into a plan (JSON)
#   2. FAN OUT       one investigator per plan step, in parallel, each in its OWN context
#   3. FAN IN        collect what came back. A failed investigator is noted, not fatal
#   4. SYNTHESIZE    one reply from whatever made it
#
# Unlike a handoff (step 5), the supervisor never gives up control.
import argparse
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from agent import MAX_STEPS, run_tool
from durable import Workflow
from llm import chat, tool_calls, tool_result
from tools import get_charges, search_knowledge_base

CHAOS_FAIL = "technical"    # demo: this one crashes. Set "" for a clean run.

PLANNER = """Split a customer escalation into independent sub-tasks: one per area the
message really raises (billing, technical or sales). Reply with JSON only:
{"steps": [{"agent": "billing", "objective": "what to find out"}]}"""

INVESTIGATORS = {
    "billing": ("You are a billing investigator. Use get_charges to find duplicate charges. "
                "Report the charge ids, the amount, and the refund you'd recommend. Be brief.",
                [get_charges]),
    "technical": ("You are a technical investigator. Use search_knowledge_base to find known "
                  "bugs and workarounds. Report the issue, the ticket, the workaround. Be brief.",
                  [search_knowledge_base]),
    "sales": ("You are a sales investigator. Use search_knowledge_base for pricing. "
              "State the numbers that matter and the next step. Be brief.",
              [search_knowledge_base]),
}

WRITER = """You are a support lead. Using your investigators' findings, write ONE clear,
friendly reply to the customer that answers every point they raised. If an area has
no findings, say so briefly and promise a follow-up. No more than 120 words."""


class JournalError(RuntimeError):
    """A persistence failure must stop the workflow, not become a missing report."""


class SupervisorWorkflow(Workflow):
    """Shared by threads in one active process per workflow ID."""

    def __init__(self, workflow_id):
        self.write_lock = Lock()
        super().__init__(workflow_id)

    def load(self):
        # An interrupted append can leave a partial final line. Only complete
        # newline-terminated records are committed. A corrupt complete line is an error.
        if self.journal.exists():
            with self.journal.open("rb+") as journal:
                last_complete = 0
                for line in journal:
                    if not line.endswith(b"\n"):
                        journal.truncate(last_complete)
                        break
                    last_complete += len(line)
        return super().load()

    def save(self, name, result):
        # Each parallel branch owns distinct step names. Lock only the commit,
        # so that the investigators can still call models and tools concurrently.
        record = json.dumps({"step": name, "result": result}) + "\n"
        with self.write_lock:
            try:
                self.journal.parent.mkdir(parents=True, exist_ok=True)
                with self.journal.open("ab") as journal:
                    journal.write(record.encode("utf-8"))
                    journal.flush()
                    os.fsync(journal.fileno())
            except OSError as error:
                raise JournalError(f"Could not commit step {name!r}") from error
            self.done[name] = result
            
def run(task, *, stop_after_plan=False):
    # The same task resumes its journal. The prefix keeps this demo's runs separate.
    task_id = hashlib.sha256(task.encode("utf-8")).hexdigest()[:24]
    wf = SupervisorWorkflow(f"supervisor-{task_id}")
    plan = wf.step("plan", make_plan, task)
    if stop_after_plan:
        raise SystemExit(f"Plan saved in {wf.journal}. Run again without --stop-after-plan.")

    with ThreadPoolExecutor() as pool:
        running = []
        for index, step in enumerate(plan):
            agent = step["agent"]
            branch = f"investigator-{index}-{agent}"
            future = pool.submit(wf.step, f"{branch}/outcome", investigate,
                                 wf, branch, agent, step["objective"])
            running.append((agent, future))

        # Collect in plan order, even if workers finish in a different order.
        # The inputs to this loop are already journaled, so it can be replayed.
        findings, failed = [], []
        for agent, future in running:
            outcome = future.result()
            if outcome["ok"]:
                findings.append(f"[{agent}] {outcome['report']}")
            else:
                failed.append(agent)

    reply = wf.step("synthesize", synthesize, task, findings, failed)
    return f"{reply}\n\n({len(findings)} of {len(plan)} investigators reported)"


def make_plan(task):
    reply = chat([
        {"role": "system", "content": PLANNER},
        {"role": "user", "content": task},
    ], json_mode=True)
    return json.loads(reply.text)["steps"]


def model_turn(messages, tools):
    return chat(messages, tools=tools).message


def investigate(wf, branch, agent, objective):
    """Replay the branch from its saved messages and read-only tool results."""
    try:
        if agent == CHAOS_FAIL:
            raise RuntimeError(f"the {agent} investigator crashed")
        system, tools = INVESTIGATORS[agent]
        by_name = {tool.__name__: tool for tool in tools}
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": objective},
        ]

        for turn in range(MAX_STEPS):
            turn_key = f"{branch}/model-{turn}"
            message = wf.step(turn_key, model_turn, messages, tools)
            messages.append(message)
            calls = tool_calls(message)
            if not calls:
                return {"ok": True, "report": message["content"]}
            for call in calls:
                result = wf.step(f"{turn_key}/tool-{call.id}", run_tool, by_name, call)
                messages.append(tool_result(call, result))
        return {"ok": True, "report": "Stopped: too many steps."}
    except JournalError:
        raise
    except Exception as error:
        # The original supervisor accepts a failed branch and writes a partial reply.
        # Record that decision too so replay produces the same fan-in.
        return {"ok": False, "error": str(error)}


def synthesize(task, findings, failed):
    notes = "\n\n".join(findings) or "(none)"
    if failed:
        notes += f"\n\nNo findings from: {', '.join(failed)} (that investigation failed)."
    reply = chat([
        {"role": "system", "content": WRITER},
        {"role": "user", "content": f"The customer wrote:\n{task}\n\nFindings:\n{notes}"},
    ])
    return reply.text


TASK = ("Customer cus_88121: they were charged twice, the export button is broken "
        "in Safari, and they want pricing for 50 seats.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the durable supervisor demo.")
    parser.add_argument("--stop-after-plan", action="store_true",
                        help="Exit after recording the plan, to demonstrate resumption.")
    args = parser.parse_args()
    print(run(TASK, stop_after_plan=args.stop_after_plan))
