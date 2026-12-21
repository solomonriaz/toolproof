"""Kinds of fault written after the rules were frozen. Run once, and reported as they came out."""

import json

from make import WORDS, _edit, _pick


def number_as_text(t, rng):
    """5 becomes "5"."""
    spots = []
    for m in t["messages"]:
        for call in m.get("tool_calls", []):
            a = json.loads(call["function"]["arguments"])
            spots += [(call, k) for k, v in a.items() if type(v) in (int, float)]
    if not spots:
        return False
    call, key = rng.choice(spots)
    _edit(call, lambda a: a.update({key: str(a[key])}))


def encoded_twice(t, rng):
    """The arguments are a string that holds JSON, instead of JSON."""
    _, call, _ = _pick(t, rng)
    call["function"]["arguments"] = json.dumps(call["function"]["arguments"])


def fenced(t, rng):
    _, call, _ = _pick(t, rng)
    call["function"]["arguments"] = f"```json\n{call['function']['arguments']}\n```"


def two_calls_in_one(t, rng):
    """A server merged two streamed calls: {...}{...}"""
    _, call, _ = _pick(t, rng)
    call["function"]["arguments"] *= 2


def invented_argument(t, rng):
    _, call, _ = _pick(t, rng)
    _edit(call, lambda a: a.update({"verbose": True}))


def result_before_call(t, rng):
    at = rng.choice([i for i, m in enumerate(t["messages"]) if m.get("tool_calls")])
    t["messages"][at], t["messages"][at + 1] = t["messages"][at + 1], t["messages"][at]


def swapped_answers(t, rng):
    """Two results come back under each other's id."""
    groups = [m for m in t["messages"] if len(m.get("tool_calls", [])) > 1]
    if not groups:
        return False
    a, b = rng.sample([c["id"] for c in rng.choice(groups)["tool_calls"]], 2)
    for m in t["messages"]:
        if m.get("tool_call_id") in (a, b):
            m["tool_call_id"] = b if m["tool_call_id"] == a else a


def wrong_but_valid(t, rng):
    """Another tool's name, or another word where any text is allowed."""
    spots = []
    for m in t["messages"]:
        for call in m.get("tool_calls", []):
            tool = next(x for x in t["tools"] if x["function"]["name"] == call["function"]["name"])
            for key, value in json.loads(call["function"]["arguments"]).items():
                schema = tool["function"]["parameters"]["properties"][key]
                if isinstance(value, str) and "enum" not in schema:
                    spots.append((call, key))
    if not spots:
        return False
    call, key = rng.choice(spots)
    _edit(call, lambda a: a.update({key: rng.choice(WORDS)}))


def empty_arguments(t, rng):
    """Some servers send an empty string when a model gives no arguments."""
    _pick(t, rng)[1]["function"]["arguments"] = ""


HELD_OUT = [
    number_as_text, encoded_twice, fenced, two_calls_in_one, invented_argument,
    result_before_call, swapped_answers, wrong_but_valid, empty_arguments,
]  # fmt: skip
