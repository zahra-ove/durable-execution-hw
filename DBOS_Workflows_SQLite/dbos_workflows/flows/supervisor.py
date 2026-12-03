import json
from dbos import DBOS
from desk import CHARGES, KNOWLEDGE
from fault import interrupt
from model import chat, user_message

AREAS = ("billing", "technical", "sales")


@DBOS.step()
def make_plan(ticket, mode):
    prompt = ('Split the request into independent subtasks. Reply with JSON '
              '{"steps":[{"agent":"billing","objective":"..."}]}. '
              'Use each applicable area at most once: billing, technical, sales.')
    demo = {"steps": [{"agent": "billing", "objective": "Identify the duplicate charge."},
                      {"agent": "technical", "objective": "Find a Safari export workaround."},
                      {"agent": "sales", "objective": "Check pricing for 50 seats."}]}
    plan = chat(mode, prompt, [user_message(ticket)], json_output=True, fixture=demo)["steps"]
    names = [item["agent"] for item in plan]
    if not names or len(set(names)) != len(names) or not set(names) <= set(AREAS):
        raise ValueError("Invalid investigation plan")
    return plan


@DBOS.step()
def lookup(area, fail_technical):
    if fail_technical and area == "technical":
        raise RuntimeError("Simulated technical investigator failure")
    if area == "billing":
        return json.dumps(CHARGES)
    return KNOWLEDGE[area]


@DBOS.step()
def investigator_turn(area, messages, mode):
    tool = "get_charges" if area == "billing" else "search_knowledge_base"
    if len(messages) == 1:
        fixture = {"action": tool}
    else:
        fixture = {"action": "report", "text": messages[-1]["content"]}
    prompt = (f"You investigate {area}. Use your only read-only tool {tool} to gather evidence. "
              'Return JSON {"action":"tool name"} or {"action":"report","text":"finding"}.')
    return chat(mode, prompt, messages, json_output=True, fixture=fixture)


@DBOS.workflow()
def investigate(area, objective, mode, fail_technical):
    messages = [user_message(objective)]
    permitted = "get_charges" if area == "billing" else "search_knowledge_base"
    for _ in range(5):
        response = investigator_turn(area, messages, mode)
        if response["action"] == "report":
            return response["text"]
        if response["action"] != permitted:
            raise ValueError(f"Investigator {area} cannot use {response['action']}")
        evidence = lookup(area, fail_technical)
        messages.append({"role": "assistant", "content": json.dumps(response)})
        messages.append(user_message(evidence))
    raise RuntimeError(f"{area} did not complete the investigation")


@DBOS.step()
def synthesize(ticket, findings, failed, mode):
    interrupt("before-synthesis")
    notes = "\n".join(findings)
    if failed:
        notes += "\nFollow-up needed: " + ", ".join(failed)
    demo_reply = []
    if "billing" not in failed and any("ch_002" in item for item in findings):
        demo_reply.append("We found a duplicate $49 charge (ch_002) for order-7.")
    demo_reply.extend(item for item in findings if item in KNOWLEDGE.values())
    if failed:
        demo_reply.append("We will follow up on: " + ", ".join(failed) + ".")
    return chat(mode, "Write one customer reply from the evidence. Note missing findings.",
                [user_message(ticket + "\n" + notes)], fixture=" ".join(demo_reply))


@DBOS.workflow()
def supervisor(ticket, mode, fail_technical):
    plan = make_plan(ticket, mode)
    running = [(s["agent"], DBOS.start_workflow(investigate, s["agent"], s["objective"],
                                                  mode, fail_technical)) for s in plan]
    findings, failed = [], []
    for area, handle in running:
        try:
            findings.append(handle.get_result())
        except Exception:
            failed.append(area)
    return {"reply": synthesize(ticket, findings, failed, mode),
            "reported": len(findings), "failed": failed}
