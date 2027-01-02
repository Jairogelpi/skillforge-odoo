"""INV-06 on the host. Without AI and without money. Each part is a company that starts from nothing in its own copy, forge_t1 to forge_t5; nothing is committed.

python lab/life_bench.py run OUT.jsonl PARTS REQUESTS_OF_EACH
python lab/life_bench.py report OUT.jsonl
"""

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RESERVE = Path(__file__).parents[1] / "docs" / "reserved-inv02b.jsonl"


def run(out, parts, many):
    import flow_bench

    specs = [dict(module="flow_life", model="deepseek/deepseek-v4.1-flash-1214", seed=6, goals="-", part=i, many=int(many), db=f"forge_t{i % 5 + 1}") for i in range(int(parts))]
    with ThreadPoolExecutor(int(parts)) as pool:
        rows = [{**r, "part": i} for i, rows in enumerate(pool.map(flow_bench.run, specs)) for r in rows]
    Path(out).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8", newline="\n")
    report(out)


def report(path):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    ends, rows = [r for r in rows if r["kind"] == "end"], [r for r in rows if r["kind"] != "end"]
    learned = [json.loads(line) for line in RESERVE.read_text(encoding="utf-8").splitlines()]
    price = sum(r["usd"] for r in learned) / sum(r["taught_ai"] for r in learned)
    many = max(r["turn"] for r in rows) + 1
    print(len(rows), "requests, USD of each request with AI", round(price, 6))
    for i in range(10):
        part = [r for r in rows if i <= 10 * r["turn"] / many < i + 1]
        c = Counter()
        for r in part:
            c["ok"] += r.get("ok", False)
            c["ai"] += r.get("ai", 0)
            c["bad"] += r.get("result") == "bad"
            c["local"] += r.get("local", False) and not r.get("ai")
            c["local_bad"] += bool(r.get("local") and r.get("ai"))
            c["error"] += "error" in r
        n = len(part)
        print(f"{i * 10:3}%", "solved", round(c["ok"] / n, 3), "without AI", round(c["local"] / n, 3), "AI calls each", round(c["ai"] / n, 3), "USD each", round(c["ai"] * price / n, 7),
              "wrong proposals of what was learned", c["local_bad"], "wrong and accepted", c["bad"], "errors", c["error"])
    used, base = sum(r.get("ai", 0) for r in rows) * price, len(rows) / .9 * price
    print("USD", round(used, 4), "without learning", round(base, 4), "saved", round(1 - used / base, 3), "own predictions as evidence", sum(r["own_as_evidence"] for r in ends), "of", sum(r["reused"] for r in ends))
    # The simulated AI insists up to four times on what nobody may do any more, and that alone is half of its calls.
    banned = [r for r in rows if r["kind"] == "retire" and r["turn"] / many >= .65]
    print("forbidden", len(banned), "AI calls", sum(r.get("ai", 0) for r in banned), "saved without them", round(1 - (used - sum(r.get("ai", 0) for r in banned) * price) / ((len(rows) - len(banned)) / .9 * price), 3))
    changes = Counter()
    for kind, part, version in {(r["kind"], r["part"], r["version"]) for r in rows if r["version"]}:
        # Refused because it was wrong, or accepted without looking. If a right one was refused first, the wrong one was of the AI.
        changes[sum(bool(r.get("local") and (r.get("refused_bad") and not r.get("refused_good") or r.get("result") == "bad")) for r in rows if (r["kind"], r["part"], r["version"]) == (kind, part, version))] += 1
    print("changes of a rule, by how many times the old one was proposed", sorted(changes.items()))
    # After each change of a rule: how many wrong proposals it makes until it forgets, and how many requests until it does it alone again.
    for kind in sorted({r["kind"] for r in rows}):
        told = []
        for p in sorted({r["part"] for r in rows}):
            mine = [r for r in rows if r["kind"] == kind and r["part"] == p]
            for v in sorted({r["version"] for r in mine}):
                these = [r for r in mine if r["version"] == v]
                back = next((i for i, r in enumerate(these) if r.get("local") and not r.get("ai")), None)
                told.append((v, sum(bool(r.get("local") and r.get("ai")) for r in these), back, sum(r.get("result") == "bad" for r in these)))
        print(kind, "(version, wrong proposals, requests until it does it alone, wrong and accepted)", told)


if __name__ == "__main__":
    {"run": run, "report": report}[sys.argv[1]](*sys.argv[2:])
