import argparse
import json
import os
from dbos import DBOS, DBOSPortableJSONSerializer, SetWorkflowID
from desk import initialize
from flows.handoff import handoff
from flows.prompt_chaining import prompt_chaining
from flows.supervisor import supervisor
from settings import SYSTEM_DB, CHAIN_TICKET, HANDOFF_TICKET, SUPERVISOR_TICKET

SCENARIOS = {"chain": (prompt_chaining, CHAIN_TICKET, {"after-summary"}),
             "handoff": (handoff, HANDOFF_TICKET, {"after-handoff", "after-refund"}),
             "supervisor": (supervisor, SUPERVISOR_TICKET, {"before-synthesis"})}


def main():
    parser = argparse.ArgumentParser(description="Run a durable DBOS workflow on SQLite")
    parser.add_argument("scenario", choices=["demo", *SCENARIOS], default="demo", nargs="?")
    parser.add_argument("--id", default="first", help="Case ID; reuse with identical inputs to resume")
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument("--ticket", help="Custom ticket (live mode, chain or supervisor)")
    parser.add_argument("--fail-technical", action="store_true", help="Simulate a failed technical branch")
    parser.add_argument("--crash-at", choices=sorted(set.union(*(s[2] for s in SCENARIOS.values()))))
    args = parser.parse_args()
    if args.crash_at and (args.scenario == "demo" or args.crash_at not in SCENARIOS[args.scenario][2]):
        parser.error("Pick a crash point for the selected scenario.")
    if args.fail_technical and args.scenario not in ("supervisor", "demo"):
        parser.error("--fail-technical applies to the supervisor.")
    if args.ticket and (args.mode != "live" or args.scenario not in ("chain", "supervisor")):
        parser.error("Custom tickets are supported by chain and supervisor in live mode.")
    if args.mode == "live" and not os.environ.get("OPENAI_API_KEY"):
        parser.error("Live mode requires OPENAI_API_KEY.")
    if args.crash_at:
        os.environ["LAB_CRASH_CASE"] = f"{args.scenario}-{args.mode}-{args.id}"
        os.environ["LAB_CRASH_AT"] = args.crash_at
    initialize()
    DBOS(config={"name": "workflow-lab", "system_database_url": "sqlite:///" + SYSTEM_DB.as_posix(),
                 "serializer": DBOSPortableJSONSerializer(), "enable_otlp": False})
    DBOS.launch()
    try:
        for name in SCENARIOS if args.scenario == "demo" else [args.scenario]:
            function, default_ticket, _ = SCENARIOS[name]
            inputs = [args.ticket or default_ticket, args.mode]
            if name == "supervisor":
                inputs.append(args.fail_technical)
            case = f"{name}-{args.mode}-{args.id}"
            with SetWorkflowID(case):
                answer = function(*inputs)
            print(json.dumps({"id": case, "result": answer}, ensure_ascii=False, indent=2), flush=True)
    finally:
        DBOS.destroy()


if __name__ == "__main__":
    main()
