# durable.py — durable execution in 40 lines. The idea behind Temporal and DBOS.
#
#   wf = Workflow("support-001")
#   result = wf.step("model-0", fn, *args)     fn runs ONCE, ever
#
# Every finished step is written to a journal: one JSON line per step.
# After a crash, run the workflow again with the SAME id. A step that already
# finished is read back from the journal instead of running again: no second
# LLM bill, no second email. The first unfinished step is where work resumes.
#
# The one rule: the code BETWEEN steps must do the same thing every time.
# Everything that doesn't (the model, the tools, the clock) goes INSIDE a step.
import json

from tools import RUNS


class Workflow:
    def __init__(self, workflow_id):
        self.id = workflow_id
        self.journal = RUNS / f"{workflow_id}.jsonl"
        self.done = self.load()                     # step name -> its saved result

    def step(self, name, fn, *args):
        """Run fn once. If it finished before a crash, return its saved result."""
        if name in self.done:
            return self.cached(name)                # from the journal: nothing runs
        result = fn(*args)
        self.save(name, result)                     # only now is the step "done"
        return result

    def cached(self, name):
        return self.done[name]

    def save(self, name, result):
        self.done[name] = result
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        with open(self.journal, "a") as file:       # append only: never rewrite
            file.write(json.dumps({"step": name, "result": result}) + "\n")

    def load(self):
        if not self.journal.exists():
            return {}
        entries = [json.loads(line) for line in self.journal.read_text().splitlines()]
        return {entry["step"]: entry["result"] for entry in entries}

    # ---- messages from outside the workflow (step 7) ----

    def recv(self, topic):
        """A message sent to this workflow, or None if it hasn't arrived yet."""
        return self.done.get(f"message:{topic}")


def send(workflow_id, topic, value):
    """Deliver a message to a workflow, even one that is not running.
    It goes into the journal, so it survives restarts and waits days if needed."""
    Workflow(workflow_id).save(f"message:{topic}", value)
