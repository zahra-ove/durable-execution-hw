"""Integration test: real DBOS + SQLite, scripted model, isolated temporary database."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from contextlib import closing

ROOT = Path(__file__).resolve().parent


def run(data, *args, code=0):
    p = subprocess.run([sys.executable, str(ROOT / "main.py"), *args], capture_output=True,
                       text=True, encoding="utf-8", timeout=90,
                       env={**os.environ, "LAB_DATA": str(data), "PYTHONIOENCODING": "utf-8"})
    if p.returncode != code:
        raise AssertionError(f"{args}: {p.returncode}\n{p.stdout}\n{p.stderr}")
    return p.stdout


def query(data, db, sql, args=()):
    with closing(sqlite3.connect(data / db)) as conn:
        return conn.execute(sql, args).fetchall()


def steps(data, case):
    return query(data, "dbos.sqlite", """SELECT function_id,function_name,completed_at_epoch_ms
        FROM operation_outputs WHERE workflow_uuid=? ORDER BY function_id""", (case,))


def verify(data):
    for flow, point in [("chain", "after-summary"), ("handoff", "after-handoff"),
                        ("handoff", "after-refund"), ("supervisor", "before-synthesis")]:
        case = f"{flow}-offline-{point}"
        args = [flow, "--id", point]
        run(data, *args, "--crash-at", point, code=86)
        before = steps(data, case)
        assert before and query(data, "dbos.sqlite", "SELECT status FROM workflow_status WHERE workflow_uuid=?",
                                (case,)) == [("PENDING",)]
        first = run(data, *args)
        after = steps(data, case)
        assert set(before).issubset(after) and len(after) > len(before)
        again = run(data, *args)
        assert steps(data, case) == after
        if flow == "chain":
            assert "MODEL summarize_ticket" not in first
            assert "MODEL" not in again
        if flow == "handoff":
            effects = query(data, "desk.sqlite", """SELECT tool,count(*) FROM effects
                            WHERE workflow_id=? GROUP BY tool ORDER BY tool""", (case,))
            assert effects == [("draft", 1), ("refund", 1), ("send", 1)]
        if flow == "supervisor":
            assert '"reported": 3' in first
            assert query(data, "dbos.sqlite", """SELECT count(*) FROM workflow_status
                WHERE parent_workflow_id=? AND status='SUCCESS'""", (case,)) == [(3,)]
        print("PASS", flow, point, flush=True)
    partial = run(data, "supervisor", "--id", "partial", "--fail-technical")
    assert '"reported": 2' in partial and '"technical"' in partial
    print("PASS supervisor partial result", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify(Path(directory))
