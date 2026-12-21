"""False alarms on correct transcripts, and faults found. Writes results.json."""

import json
import random
import time
from concurrent.futures import ProcessPoolExecutor

from heldout import HELD_OUT
from make import KNOWN, broken, transcript
from toolproof import check

RUNS = 1000


def score(fault):
    made = [t for seed in range(RUNS) if (t := broken(fault, seed))]
    return {"made": len(made), "found": sum(bool(check(t)) for t in made)}


def false_alarms(first):
    return sum(bool(check(transcript(random.Random(s)))) for s in range(first, first + RUNS))


if __name__ == "__main__":
    some = [transcript(random.Random(seed)) for seed in range(300)]
    begin = time.perf_counter()
    for t in some:
        check(t)
    seconds = time.perf_counter() - begin
    with ProcessPoolExecutor() as pool:
        results = {
            "correct_transcripts": 5 * RUNS,
            "false_alarms": sum(pool.map(false_alarms, range(0, 5 * RUNS, RUNS))),
            "transcripts_per_second": round(len(some) / seconds),
            "known": {f.__name__: r for f, r in zip(KNOWN, pool.map(score, KNOWN))},
            "held_out": {f.__name__: r for f, r in zip(HELD_OUT, pool.map(score, HELD_OUT))},
        }
    print(json.dumps(results, indent=2))
    with open("results.json", "w") as file:
        json.dump(results, file, indent=2)
