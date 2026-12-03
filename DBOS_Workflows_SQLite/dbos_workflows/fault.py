"""Test hook called ONLY inside a step. A fresh process resumes without the flag."""
import os
from dbos import DBOS


def interrupt(point):
    if (os.environ.get("LAB_CRASH_AT") == point
            and os.environ.get("LAB_CRASH_CASE") == DBOS.workflow_id):
        print(f"Simulated process loss at {point}; exit 86", flush=True)
        os._exit(86)
