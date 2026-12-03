"""The workflow calls a DBOS step; the step calls this offline/live model adapter."""
import json
import os
import urllib.request


def chat(mode, instruction, messages, *, json_output=False, fixture=None):
    if mode == "offline":
        if fixture is None:
            raise ValueError("Missing offline example for this model call")
        return fixture
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Set OPENAI_API_KEY for live mode.")
    root = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    body = {"model": os.environ.get("MODEL", "gpt-4o-mini"),
            "messages": [{"role": "system", "content": instruction}, *messages]}
    if json_output:
        body["response_format"] = {"type": "json_object"}
    request = urllib.request.Request(root + "/chat/completions", json.dumps(body).encode(),
                                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=90) as response:
        text = json.load(response)["choices"][0]["message"]["content"]
    return json.loads(text) if json_output else text


def user_message(text):
    return {"role": "user", "content": text}
