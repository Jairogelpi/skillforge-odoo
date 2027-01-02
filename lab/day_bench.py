"""INV-03 on the host. Needs AI_GATEWAY_API_KEY.

python lab/day_bench.py run OUT.jsonl WHAT SEED [REPEATS]     WHAT is "all" or names of variants: A,D,B:rtk,C:rtk. E:compiler+partial has only those two.
python lab/day_bench.py report OUT.jsonl
Each part runs in its own copy, forge_h0 to forge_h5. Already measured variants are not repeated.
"""

import json
import os
import random
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DOCS = Path(__file__).parents[1] / "docs"
MAIN, SMALL = "deepseek/deepseek-v4.1-flash-1214", "alibaba/qwen3.7-flash"
SWITCHED = ("rtk", "prompt_cache", "semantic_cache", "compiler", "partial", "adaptive", "routing", "monty", "toolfence", "batching", "dedup", "tool_choice")
TEXTS = ("skillopt", "gepa", "ace", "tellonce", "cortex", "dream")
# With the small model for everything. What the strong one wrote for it only makes sense here.
SMALLS = ("A@small", "B:distill@small", "D@small", "D:distill@small")
# What the product does today. The others are added to it one at a time.
FULL = ("rtk", "prompt_cache", "semantic_cache", "compiler", "partial", "adaptive", "monty", "toolfence", "batching", "dedup")
GOALS = (8, 16, 24, 32, 44, 50, 56, 70, 80, 86, 93, 106)


def variant(name):
    letter, _, t = name.removesuffix("@small").partition(":")
    on = {"A": [], "B": [t], "C": [x for x in FULL if x != t], "D": [*FULL, *([t] if t and t not in FULL else [])], "E": t.split("+")}[letter]
    return dict(name=name, on=sorted(on), small=SMALL, **({"model": SMALL} if name.endswith("@small") else {}))


def every():
    return ["A", "D", *(f"B:{t}" for t in (*SWITCHED, *TEXTS)), *(f"C:{t}" for t in FULL), *(f"D:{t}" for t in (*SWITCHED, *TEXTS) if t not in FULL), *SMALLS]


def run(out, what, seed, repeats=1, texts=DOCS / "techniques-inv03.json"):
    import flow_bench

    names = every() if what == "all" else what.split(",")
    learned = json.loads(Path(texts).read_text(encoding="utf-8"))["texts"] if Path(texts).exists() else {}
    goals = [g for g in json.loads((DOCS / "goals-inv07.json").read_text(encoding="utf-8"))["goals"] if g["id"] in GOALS]
    flows = json.loads((DOCS / "goalflows-inv07.json").read_text(encoding="utf-8"))["flows"]
    subprocess.run(["docker", "exec", "-i", "sfc-app", "sh", "-c", "cat > /tmp/day.json"], input=json.dumps(dict(goals=goals, flows=flows)), text=True, encoding="utf-8", check=True)
    done = {(r["variant"], r["repeat"]) for r in map(json.loads, Path(out).read_text(encoding="utf-8").splitlines())} if Path(out).exists() else set()
    todo = [(name, i) for i in range(int(repeats)) for name in names if (name, i) not in done]
    random.Random(1).shuffle(todo)
    free = [f"forge_{os.environ.get('LAB_COPIES', 'h')}{i}" for i in range(6)]

    def part(one):
        name, i = one
        db = free.pop()
        try:
            rows = flow_bench.run(dict(module="flow_day", model=MAIN, seed=f"{seed}/{i}", repeat=i, goals="/tmp/day.json", variants=[variant(name)], texts=learned, db=db, any_provider=True))
        finally:
            free.append(db)
        with open(out, "a", encoding="utf-8", newline="\n") as file:
            file.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(name, i, sum(r["right"] for r in rows), "of", len(rows), "usd", round(sum(r["usd"] for r in rows), 5), flush=True)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(part, todo))
    report(out)


def report(path, draws=2000):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    by = defaultdict(dict)
    for r in rows:
        by[r["variant"]][r["repeat"], r["name"]] = r
    print("variant".ljust(20), "right  usd/req  usd/right  calls  seconds  tokens in  cached")
    for name in sorted(by):
        mine = list(by[name].values())
        n, right, add = len(mine), sum(r["right"] for r in mine), lambda k: sum(r[k] for r in mine)
        print(name.ljust(20), f"{right}/{n}".ljust(7), f"{add('usd') / n:.6f} {add('usd') / max(right, 1):.6f} {add('calls') / n:6.2f} {sorted(r['seconds'] for r in mine)[n // 2]:7.1f} {add('in') / n:9.0f} {add('cached') / max(add('in'), 1):6.0%}", "errors", sum("error" in r for r in mine))
    print("\nEach technique alone (B-A) and in the whole (D-C): right, and cost of each request, with 95 % intervals")
    pairs = [(t, told, a, b) for t in (*SWITCHED, *TEXTS) for told, a, b in (("alone", "A", f"B:{t}"), ("whole", f"C:{t}" if t in FULL else "D", "D" if t in FULL else f"D:{t}"))]
    pairs += [(name[2:], "alone", "A", name) for name in sorted(by) if name.startswith("E:")]
    pairs += [("everything", "", "A", "D"), ("small model", "alone", "A", "A@small"), ("small model", "whole", "D", "D@small"), ("distill", "alone", "A@small", "B:distill@small"), ("distill", "whole", "D@small", "D:distill@small")]
    for t, told, a, b in pairs:
        keys = sorted(set(by[a]) & set(by[b]))
        if not keys:
            continue
        x, y, rng = [by[a][k] for k in keys], [by[b][k] for k in keys], random.Random(5)
        quality, cost = [], []
        for _ in range(draws):
            pick = [rng.randrange(len(keys)) for _ in keys]
            quality.append(sum(y[i]["right"] - x[i]["right"] for i in pick) / len(keys))
            cost.append(sum(y[i]["usd"] for i in pick) / max(sum(x[i]["usd"] for i in pick), 1e-9) - 1)
        quality.sort(), cost.sort()
        low, high = draws // 40, -draws // 40
        print(t.ljust(15), told, "n", len(keys), f"right {sum(r['right'] for r in y) - sum(r['right'] for r in x):+d} [{quality[low]:+.0%}, {quality[high]:+.0%}]",
              f"cost {sum(r['usd'] for r in y) / max(sum(r['usd'] for r in x), 1e-9) - 1:+.0%} [{cost[low]:+.0%}, {cost[high]:+.0%}]")


if __name__ == "__main__":
    {"run": run, "report": report}[sys.argv[1]](*sys.argv[2:])
