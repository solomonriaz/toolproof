# tool-call-linter

[![tests](https://github.com/solomonriaz/tool-call-linter/actions/workflows/tests.yml/badge.svg)](https://github.com/solomonriaz/tool-call-linter/actions/workflows/tests.yml)

Checks the tool calls in chat transcripts. It raised no false alarm in 5,000
correct transcripts. It caught 6 of 9 new kinds of fault every time, and the table
below shows the three it misses.

```
$ toolproof transcripts.jsonl
line 3, message 4: bad-arguments: get_weather.days: '5' is not of type 'integer'
line 8, message 2: leaked-call: '<|tool_call_begin|>' in the text
200 transcripts, 611 tool calls, 2 transcripts with problems
1 bad-arguments, 1 leaked-call
```

## Inspired by Moonshot AI

Moonshot AI noticed that the same open model, Kimi K2, called tools well with some
providers and badly with others. So they published the
[K2 Vendor Verifier](https://github.com/MoonshotAI/K2-Vendor-Verifier), and
later the [Kimi Vendor Verifier](https://www.kimi.com/blog/kimi-vendor-verifier),
to measure it. I like that they checked the whole chain and not only the model.

This is an independent project. It is not affiliated with Moonshot AI. Theirs sends a
fixed set of prompts to a provider. This one reads transcripts you already have.

## What it checks

| Rule | Meaning |
|---|---|
| `bad-json` | the arguments are not one valid JSON value |
| `bad-arguments` | they do not match the tool's JSON Schema |
| `unknown-tool` | no such tool was offered |
| `missing-id`, `duplicate-id` | the call cannot be told apart from others |
| `unanswered-call`, `orphan-result` | calls and results do not pair up |
| `finish-reason` | `tool_calls` without a call, or a call without it |
| `leaked-call` | special tokens for a call ended up in the text |

Input is JSONL with one `{"tools": [...], "messages": [...]}` per line, in the
format of OpenAI-compatible APIs. If an assistant message has a `finish_reason`, that is
checked too.

## Does it work?

Finding faults I planted myself would prove little. So the rules were written with
eight kinds of fault at hand and then frozen in
[one commit](https://github.com/solomonriaz/tool-call-linter/commits/main). After that I
wrote nine new kinds and ran them once, up to 1,000 transcripts each. From
`results.json`, written by `python benchmark.py`:

| Fault, written after the freeze | Found |
|---|---:|
| number sent as text | 844 of 844 |
| JSON encoded twice | 1,000 of 1,000 |
| JSON inside a Markdown code block | 1,000 of 1,000 |
| two calls merged into one | 1,000 of 1,000 |
| result before its call | 1,000 of 1,000 |
| empty arguments | 1,000 of 1,000 |
| an invented argument | **491 of 1,000** |
| two results swapped | **0 of 944** |
| a valid but wrong value | **0 of 568** |

All eight kinds known beforehand were found every time.

**Invented arguments** are only caught when the schema says
`"additionalProperties": false`. Without it, JSON Schema allows them. If you write tools,
add that line.

**Swapped results and wrong values** look exactly like correct transcripts. No
checker of this kind can find them, so passing toolproof means that a transcript is
well formed. It does not mean that it is right.

## Run it

```bash
pip install git+https://github.com/solomonriaz/tool-call-linter
toolproof transcripts.jsonl          # exits with 1 if it finds a problem
toolproof transcripts.jsonl --json   # one JSON object per problem
```

## Limitations

- The transcripts in the benchmark are generated. I had no large set of real
  ones that I could publish.
- It handles about 190 transcripts per second on one core. Most of the time goes into
  checking the schemas themselves.
- Text about special tokens, such as a question about `<tool_call>` tags, can
  set off `leaked-call`.

## License

MIT, for the code in this repository.
