# sandbox_runner.py — runs INSIDE the sandbox process, started by sandbox.py.
#
# Reads {"code", "data"} from stdin, runs the code, prints one JSON line.
# The code sees only SAFE_BUILTINS and a `tools` object over a COPY of the data.
import builtins
import json
import sys

SAFE = ["abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int",
        "isinstance", "len", "list", "map", "max", "min", "range", "round", "set",
        "sorted", "str", "sum", "tuple", "zip", "Exception", "KeyError", "ValueError"]
SAFE_BUILTINS = {name: getattr(builtins, name) for name in SAFE}
# Not in the list: __import__, open, eval, exec, getattr, globals ... so no way out.


class Tools:
    """The read-only API the program can call."""

    def __init__(self, data):
        self._charges = data["charges"]
        self._articles = data["knowledge_base"]

    def get_charges(self, customer_id):
        return self._charges.get(customer_id, [])

    def search_knowledge_base(self, query):
        return [text for key, text in self._articles.items() if key in query.lower()]


job = json.loads(sys.stdin.read())
logs = []
scope = {
    "__builtins__": SAFE_BUILTINS,
    "tools": Tools(job["data"]),
    "print": lambda *args: logs.append(" ".join(map(str, args))),
}

try:
    exec(job["code"], scope)
    answer = {"ok": True, "result": scope.get("result"), "logs": logs}
except BaseException as error:
    answer = {"ok": False, "error": f"{type(error).__name__}: {error}", "logs": logs}

print(json.dumps(answer, default=str))
