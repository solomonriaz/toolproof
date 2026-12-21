"""Check the tool calls in chat transcripts.

A transcript is {"tools": [...], "messages": [...]} in the format of OpenAI-compatible APIs. An
assistant message may also carry the "finish_reason" the API returned with it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any

from jsonschema.exceptions import SchemaError
from jsonschema.validators import validator_for

# Special tokens and tags that models use for tool calls. In the text they mean that the server
# failed to turn a call into a call.
_LEAK = re.compile(r"<\|tool_calls?_|</?tool_calls?>|<function=|\[TOOL_CALLS\]|<\|python_tag\|>")


@dataclass(frozen=True)
class Problem:
    message: int  # position in the transcript
    rule: str
    detail: str


def check(transcript: dict[str, Any]) -> list[Problem]:
    schemas = {}
    for tool in transcript.get("tools") or []:
        function = tool["function"]
        schema = function.get("parameters") or {"type": "object"}
        kind = validator_for(schema)
        kind.check_schema(schema)
        schemas[function["name"]] = kind(schema)

    found: list[Problem] = []
    seen: set[str] = set()
    waiting: dict[str, int] = {}  # calls without an answer yet -> message that made them
    messages = transcript["messages"]
    for at, message in enumerate(messages):
        role = message["role"]
        if role == "tool":
            answered = message.get("tool_call_id")
            if waiting.pop(answered, None) is None:
                known = answered in seen
                found.append(Problem(at, "orphan-result", f"{answered!r} " + ("was already answered" if known else "was never called")))  # fmt: skip
            continue
        found += _unanswered(waiting)
        waiting.clear()
        if role != "assistant":
            continue

        calls = message.get("tool_calls") or []
        for call in calls:
            id_, function = call.get("id"), call.get("function") or {}
            if not id_ or not isinstance(id_, str):
                found.append(Problem(at, "missing-id", f"a call to {function.get('name')!r}"))
            elif id_ in seen:
                found.append(Problem(at, "duplicate-id", repr(id_)))
            else:
                seen.add(id_)
                waiting[id_] = at
            found += [Problem(at, rule, detail) for rule, detail in _call(function, schemas)]
        text = message.get("content")
        if isinstance(text, list):
            text = "".join(p.get("text") or "" for p in text)
        if match := _LEAK.search(text or ""):
            found.append(Problem(at, "leaked-call", f"{match[0]!r} in the text"))
        reason = message.get("finish_reason")
        if reason is not None and (reason == "tool_calls") != bool(calls):
            found.append(Problem(at, "finish-reason", f"{reason!r} with {len(calls)} tool calls"))
    if messages and messages[-1]["role"] == "tool":
        found += _unanswered(waiting)  # some results arrived, so the others are missing
    return sorted(found, key=lambda p: p.message)


def _unanswered(waiting: dict[str, int]) -> list[Problem]:
    return [Problem(at, "unanswered-call", repr(id_)) for id_, at in waiting.items()]


def _call(function: dict[str, Any], schemas: dict[str, Any]) -> list[tuple[str, str]]:
    name, raw = function.get("name"), function.get("arguments")
    problems = [] if name in schemas else [("unknown-tool", repr(name))]
    if not isinstance(raw, str):
        return [*problems, ("bad-json", f"arguments must be a string, not {type(raw).__name__}")]
    try:
        arguments = json.loads(raw, object_pairs_hook=_no_repeats, parse_constant=_no_constants)
    except (ValueError, RecursionError) as error:
        return [*problems, ("bad-json", str(error))]
    if name in schemas:
        for error in schemas[name].iter_errors(arguments):
            problems.append(
                ("bad-arguments", f"{name}{error.json_path[1:]}: {error.message[:200]}")
            )
    return problems


def _no_repeats(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("an object has the same key twice")
    return result


def _no_constants(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="toolproof", description=(__doc__ or "").split("\n")[0])
    parser.add_argument("file", help="JSONL, one transcript per line")
    parser.add_argument("--json", action="store_true", help="print one JSON object per problem")
    args = parser.parse_args(argv)
    rules: Counter[str] = Counter()
    transcripts = calls = bad = 0
    try:
        with open(args.file, encoding="utf-8") as file:
            for number, line in enumerate(file, 1):
                if not line.strip():
                    continue
                try:
                    transcript = json.loads(line)
                    problems = check(transcript)
                    calls += sum(len(m.get("tool_calls") or []) for m in transcript["messages"])
                except (ValueError, KeyError, TypeError, AttributeError, SchemaError) as error:
                    print(
                        f"toolproof: line {number}: {type(error).__name__}: {error}",
                        file=sys.stderr,
                    )
                    return 2
                transcripts += 1
                bad += bool(problems)
                for problem in problems:
                    rules[problem.rule] += 1
                    if args.json:
                        print(json.dumps({"line": number, **asdict(problem)}))
                    else:
                        print(f"line {number}, message {problem.message}: {problem.rule}: {problem.detail}")  # fmt: skip
    except OSError as error:
        print(f"toolproof: {error}", file=sys.stderr)
        return 2
    if not args.json:
        counts = ", ".join(f"{n} {rule}" for rule, n in rules.most_common())
        print(f"{transcripts} transcripts, {calls} tool calls, {bad} transcripts with problems")
        if counts:
            print(counts)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
