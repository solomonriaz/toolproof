"""Random transcripts that are correct by construction, and ways to break them.

Does not import toolproof or jsonschema, so the checker is not tested against itself.
"""

import copy
import json
import random

WORDS = [
    "amber",
    "basil",
    "cedar",
    "delta",
    "ember",
    "fjord",
    "grove",
    "hazel",
    "ivory",
    "jade",
    "karst",
    "lotus",
]


def value_schema(rng, depth=0):
    kinds = ["string", "integer", "number", "boolean", "enum"] + ["array", "object"] * (depth < 2)
    kind = rng.choice(kinds)
    if kind == "enum":
        return {"type": "string", "enum": rng.sample(WORDS, 3)}
    if kind == "integer":
        return {"type": "integer", "minimum": 0, "maximum": rng.randint(5, 500)}
    if kind == "array":
        return {"type": "array", "items": value_schema(rng, depth + 1), "minItems": 1}
    return object_schema(rng, depth + 1) if kind == "object" else {"type": kind}


def object_schema(rng, depth=0):
    names = rng.sample(WORDS, rng.randint(1, 4))
    schema = {"type": "object", "properties": {n: value_schema(rng, depth) for n in names}}
    schema["required"] = names[: rng.randint(1, len(names))]
    if rng.random() < 0.5:
        schema["additionalProperties"] = False
    return schema


def valid(schema, rng):
    if "enum" in schema:
        return rng.choice(schema["enum"])
    kind = schema["type"]
    if kind == "object":
        chosen = [n for n in schema["properties"] if n in schema["required"] or rng.random() < 0.6]
        return {n: valid(schema["properties"][n], rng) for n in chosen}
    return {
        "string": lambda: (
            " ".join(rng.sample(WORDS, 2)) + rng.choice(["", ' "quoted"', " é漢", "\n"])
        ),
        "integer": lambda: rng.randint(0, schema.get("maximum", 9)),
        "number": lambda: rng.choice([0, -1.5, 2.25e10, 7]),
        "boolean": lambda: rng.random() < 0.5,
        "array": lambda: [valid(schema["items"], rng) for _ in range(rng.randint(1, 3))],
    }[kind]()


def transcript(rng):
    names = rng.sample(WORDS, 3)
    tools = [
        {"type": "function", "function": {"name": f"get_{n}", "parameters": object_schema(rng)}}
        for n in names
    ]
    messages, number = [{"role": "system", "content": "Use the tools."}], 0
    for _ in range(rng.randint(1, 3)):
        messages.append({"role": "user", "content": "What about " + rng.choice(WORDS) + "?"})
        for _ in range(rng.randint(1, 3)):
            calls = []
            for _ in range(rng.randint(1, 3)):
                function = rng.choice(tools)["function"]
                arguments = json.dumps(valid(function["parameters"], rng), ensure_ascii=rng.random() < 0.5)  # fmt: skip
                calls.append({"id": f"call_{number}", "type": "function", "function": {"name": function["name"], "arguments": arguments}})  # fmt: skip
                number += 1
            messages.append({"role": "assistant", "content": rng.choice([None, "", "Let me look."]), "tool_calls": calls, "finish_reason": "tool_calls"})  # fmt: skip
            results = [{"role": "tool", "tool_call_id": c["id"], "content": rng.choice(WORDS)} for c in calls]  # fmt: skip
            rng.shuffle(results)
            messages += results
        messages.append({"role": "assistant", "content": "It is " + rng.choice(WORDS) + ".", "finish_reason": "stop"})  # fmt: skip
    return {"tools": tools, "messages": messages}


def _pick(t, rng):
    """A random message with calls, one of its calls, and that call's schema."""
    message = rng.choice([m for m in t["messages"] if m.get("tool_calls")])
    call = rng.choice(message["tool_calls"])
    schema = next(x["function"]["parameters"] for x in t["tools"] if x["function"]["name"] == call["function"]["name"])  # fmt: skip
    return message, call, schema


def _edit(call, change):
    arguments = json.loads(call["function"]["arguments"])
    change(arguments)
    call["function"]["arguments"] = json.dumps(arguments)


def cut_off(t, rng):
    _, call, _ = _pick(t, rng)
    text = call["function"]["arguments"]
    call["function"]["arguments"] = text[: rng.randrange(1, len(text))]


def missing_argument(t, rng):
    _, call, schema = _pick(t, rng)
    _edit(call, lambda a: a.pop(schema["required"][0]))


def wrong_type(t, rng):
    _, call, schema = _pick(t, rng)
    _edit(call, lambda a: a.update({schema["required"][0]: None}))


def unknown_tool(t, rng):
    _pick(t, rng)[1]["function"]["name"] = "get_nothing"


def repeated_id(t, rng):
    calls = [c for m in t["messages"] for c in m.get("tool_calls", [])]
    if len(calls) < 2:
        return False
    a, b = rng.sample(calls, 2)
    a["id"] = b["id"]


def lost_result(t, rng):
    t["messages"].remove(rng.choice([m for m in t["messages"] if m["role"] == "tool"]))


def wrong_finish_reason(t, rng):
    message = rng.choice([m for m in t["messages"] if m["role"] == "assistant"])
    message["finish_reason"] = "stop" if message.get("tool_calls") else "tool_calls"


def call_left_in_text(t, rng):
    message, call, _ = _pick(t, rng)
    text = f"<|tool_call_begin|>functions.{call['function']['name']}:0"
    ids = {c["id"] for c in message["tool_calls"]}
    t["messages"] = [m for m in t["messages"] if m.get("tool_call_id") not in ids]
    message.update(content=text, finish_reason="stop")
    del message["tool_calls"]


KNOWN = [
    cut_off, missing_argument, wrong_type, unknown_tool,
    repeated_id, lost_result, wrong_finish_reason, call_left_in_text,
]  # fmt: skip


def broken(fault, seed):
    """A transcript with one fault, or None when the fault does not fit this one."""
    rng = random.Random(seed)
    t = copy.deepcopy(transcript(rng))
    return None if fault(t, rng) is False else t
