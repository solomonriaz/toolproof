import json
import random

import pytest

from make import KNOWN, broken, transcript
from toolproof import check, main

TOOLS = [{"type": "function", "function": {"name": "add", "parameters": {
    "type": "object", "properties": {"a": {"type": "integer"}, "tags": {"type": "array", "items": {"type": "string"}}}, "required": ["a"]}}}]  # fmt: skip


def one_call(arguments='{"a": 1}', name="add", **message):
    call = {"id": "c1", "type": "function", "function": {"name": name, "arguments": arguments}}
    return {"tools": TOOLS, "messages": [{"role": "assistant", "content": None, "tool_calls": [call], **message}]}  # fmt: skip


def rules(t):
    return [p.rule for p in check(t)]


@pytest.mark.parametrize("seed", range(300))
def test_correct_transcripts_pass(seed):
    assert check(transcript(random.Random(seed))) == []


@pytest.mark.parametrize("fault", KNOWN, ids=lambda f: f.__name__)
def test_known_faults_are_found(fault):
    for seed in range(60):
        if t := broken(fault, seed):
            assert check(t), seed


@pytest.mark.parametrize(
    "arguments", ['{"a": 1', "", '{"a": NaN}', '{"a": 1, "a": 2}', "[" * 100_000, {"a": 1}, None]
)
def test_arguments_that_are_not_json(arguments):
    assert rules(one_call(arguments)) == ["bad-json"]


def test_the_place_of_a_wrong_argument():
    (problem,) = check(one_call('{"a": 1, "tags": ["x", 5]}'))
    assert problem.rule == "bad-arguments" and problem.detail.startswith("add.tags[1]: ")


def test_a_transcript_may_end_with_a_call():
    assert rules(one_call()) == []


def test_ids_and_results():
    t = one_call()
    t["messages"] += [{"role": "tool", "tool_call_id": "c1", "content": "2"}] * 2
    assert rules(t) == ["orphan-result"]
    t = one_call()
    t["messages"].append({"role": "user", "content": "hello?"})
    assert rules(t) == ["unanswered-call"]


def test_command_line(tmp_path, capsys):
    path = tmp_path / "t.jsonl"
    path.write_text(json.dumps(one_call()) + "\n\n" + json.dumps(one_call(name="sub")) + "\n")
    assert main([str(path)]) == 1
    assert "line 3, message 0: unknown-tool: 'sub'" in capsys.readouterr().out
    assert main([str(path), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["rule"] == "unknown-tool"
    path.write_text("{}")
    assert main([str(path)]) == 2
    assert main([str(tmp_path / "missing")]) == 2
