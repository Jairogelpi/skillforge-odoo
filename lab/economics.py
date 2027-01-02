"""INV-10. What the published measures say in money and in time. Without AI: it only reads docs/.

python lab/economics.py            A day of work (INV-03) by kind, and months of it (INV-06).
"""

import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

DOCS = Path(__file__).parents[1] / "docs"
KINDS = {"same": "repetido, con las palabras enseñadas", "other": "repetido, con otras palabras", "new": "encargo de varios pasos"}


def rows_of(name):
    return [json.loads(line) for line in (DOCS / name).read_text(encoding="utf-8").splitlines()]


def less(names, before, after, how, rng):
    """How much less, and the 95 % interval taking other jobs by chance. Each job goes whole, with its repetitions."""
    def one(chosen):
        return 1 - how([x for n in chosen for x in after[n]]) / how([x for n in chosen for x in before[n]])

    many = sorted(one(rng.choices(names, k=len(names))) for _ in range(4000))
    return [round(one(names), 3), round(many[100], 3), round(many[-101], 3)]


def day(path="day-inv03.jsonl", base="A", ours="D"):
    data = {v: defaultdict(lambda: defaultdict(list)) for v in (base, ours)}
    for r in rows_of(path):
        if r["variant"] in data:
            for field in ("usd", "seconds", "right"):
                data[r["variant"]][field][r["name"]].append(r[field])
    out, rng = {}, random.Random(10)
    names = sorted(data[base]["usd"])
    groups = {"all": names}
    for name in names:
        form = name.rpartition("/")[2]
        groups.setdefault(form if form in KINDS else "new", []).append(name)
    for kind, mine in groups.items():
        flat = lambda v, field: [x for n in mine for x in data[v][field][n]]
        out[kind] = {"jobs": len(mine), "right": [round(mean(flat(v, "right")), 3) for v in (base, ours)], "usd": [round(mean(flat(v, "usd")), 6) for v in (base, ours)],
                     "seconds": [round(median(flat(v, "seconds")), 1) for v in (base, ours)],
                     "less_usd": less(mine, data[base]["usd"], data[ours]["usd"], mean, rng), "less_seconds": less(mine, data[base]["seconds"], data[ours]["seconds"], median, rng)}
    return out


def learning():
    """What it costs to learn a job, and after how many uses it is paid."""
    rows = rows_of("reserved-inv02b.jsonl")
    job, d = sum(r["usd"] for r in rows) / len(rows), day()["same"]["usd"]
    return {"usd_of_a_job": round(job, 6), "pays_after_uses": round(job / (d[0] - d[1]), 2)}


if __name__ == "__main__":
    for kind, told in day().items():
        print(kind, json.dumps(told))
    print(json.dumps(learning()))
