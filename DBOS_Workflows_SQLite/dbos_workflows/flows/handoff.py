import json
from dbos import DBOS
from desk import CHARGES, apply_effect
from fault import interrupt
from model import chat, user_message

# A tool request must pass the same permission check in both live and offline modes.
ALLOWED = {"triage": {"classify", "handoff", "finish"},
           "billing": {"lookup", "refund", "draft", "send", "finish"}}
ACTIONS = {
    "classify": {}, "handoff": {"to": "billing"}, "lookup": {},
    "refund": {"charge_id": "ch_002"}, "draft": {"text": "Your $49 refund was issued."},
    "send": {}, "finish": {"text": "The duplicate $49 charge was refunded and confirmation sent."},
}


@DBOS.step()
def agent_turn(agent, history, mode):
    if agent == "billing":
        interrupt("after-handoff")
    allowed = sorted(ALLOWED[agent])
    protocol = {name: {key: "string" for key in ACTIONS[name]} for name in allowed}
    instruction = (f"You are the {agent} support agent. Choose ONE allowed action. "
                   f"Argument schemas: {json.dumps(protocol)}. Respond with JSON "
                   '{"action":"action name","args":{...}}. '
                   "Triage classifies then hands refunds to billing. Billing verifies charges, "
                   "refunds the duplicate once, drafts and sends confirmation, then finishes.")
    sequence = ["classify", "handoff", "lookup", "refund", "draft", "send", "finish"]
    turn = sum(m["role"] == "assistant" for m in history)
    name = sequence[min(turn, len(sequence) - 1)]
    return chat(mode, instruction, history, json_output=True,
                fixture={"action": name, "args": ACTIONS[name]})


@DBOS.step()
def transfer(agent, target):
    if agent != "triage" or target != "billing":
        raise ValueError(f"Invalid transfer {agent} -> {target}")
    return target


@DBOS.step()
def use_tool(agent, action, args, case_id):
    if action not in ALLOWED[agent]:
        return f"Permission denied for {agent}: {action}"
    if action == "classify":
        return "billing"
    if action == "lookup":
        return json.dumps(CHARGES)
    receipt = apply_effect(case_id, action, args)
    if action == "refund":
        interrupt("after-refund")  # after desk COMMIT, before DBOS records this step
    return receipt


@DBOS.workflow()
def handoff(ticket, mode):
    agent = "triage"
    history = [user_message(ticket)]
    for _ in range(12):
        request = agent_turn(agent, history, mode)
        action, args = request["action"], request["args"]
        history.append({"role": "assistant", "content": json.dumps(request, ensure_ascii=False)})
        if action not in ALLOWED[agent]:
            result = f"Permission denied for {agent}: {action}"
        elif action == "finish":
            return args["text"]
        elif action == "handoff":
            agent = transfer(agent, args.get("to"))
            result = f"{agent} has taken control."
        else:
            result = use_tool(agent, action, args, DBOS.workflow_id)
        history.append(user_message("Tool result: " + result))
    return "Stopped after 12 turns."
