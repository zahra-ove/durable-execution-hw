# sandbox.py — the one place model-written code runs. Never in our process.
#
#   run_in_sandbox(code, data) -> {"ok": True, "result": ...}
#                               or {"ok": False, "error": "..."}
#
# The code runs in a SEPARATE Python process (sandbox_runner.py):
#   · a hard timeout: the whole process is killed, even in `while True: pass`
#   · no imports, no open(), no files: only a few safe builtins and `tools`
#   · data goes in as a copy, one JSON result comes out. Nothing else crosses.
#
# Be honest about the limit: a restricted exec() is NOT a real security
# boundary. Production runs this in a throwaway micro-VM or container
# (e2b, Daytona, Modal, Cloudflare Sandbox, Firecracker). The harness's job is
# the same either way: every dangerous capability goes through ONE boundary.
import json
import subprocess
import sys
from pathlib import Path

RUNNER = Path(__file__).with_name("sandbox_runner.py")
TIMEOUT = 2   # seconds


def run_in_sandbox(code, data):
    job = json.dumps({"code": code, "data": data})
    try:
        done = subprocess.run(
            [sys.executable, "-I", str(RUNNER)],     # -I: ignore env vars and user site
            input=job, capture_output=True, text=True, timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Timed out after {TIMEOUT}s: killed."}

    if done.returncode != 0:
        return {"ok": False, "error": done.stderr.strip()[-400:]}
    return json.loads(done.stdout)


if __name__ == "__main__":
    # The guardrails, without an agent:  python sandbox.py
    data = {"charges": {"cus_1": [{"id": "ch_1", "amount": 4900}]}, "knowledge_base": {}}
    tests = {
        "1. code mode":     "result = sum(c['amount'] for c in tools.get_charges('cus_1')) / 100",
        "2. endless loop":  "while True:\n    pass",
        "3. import os":     "import os\nresult = os.listdir('.')",
        "4. open a file":   "result = open('/etc/passwd').read()",
        "5. a bug":         "result = charges[0]['amount']",
    }
    for name, code in tests.items():
        print(f"{name:16} {run_in_sandbox(code, data)}")
