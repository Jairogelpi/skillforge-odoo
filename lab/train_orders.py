"""Fit tools/orders.json from labelled phrases. Needs numpy and scipy, only here.

python lab/train_orders.py THRESHOLD phrases.jsonl [...]
What it prints comes from requests that were left out of each fit.
"""

import collections
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix

import reserved
import orders

SKILLS = [(d, f, v == "{n}") for d, f, v, _ in reserved.TASKS[: reserved.SEEN]]


def load(paths):
    rows = [json.loads(line) for p in paths for line in Path(p).read_text(encoding="utf-8").splitlines()]
    for r in rows:
        r["order"], r["no"] = r["labels"] == ["ORDEN"] * 2, r["labels"] == ["NO"] * 2
        noun, field, value, _ = reserved.TASKS[r["task"]]
        seen = orders.read(r["text"], SKILLS)
        r["seen"] = bool(seen)
        r["exact"] = bool(seen) and seen[1:4] == (
            (noun, field, value == "{n}"), r["n"], r["n"] if value == "{n}" else value.format(n=r["n"]).strip("«»"))
        r["features"] = orders.features(seen[0], seen[4]) if seen else ()
        full = ["<s>", *seen[0], "</s>"] if seen else []
        r["pairs"] = {f"{a} {b}" for a, b in zip(full, full[1:])}
        r["stop"] = bool(orders.STOP.intersection(full))
    return rows


def matrix(rows, index):
    cells = [(i, index[f]) for i, r in enumerate(rows) for f in r["features"] if f in index]
    i, j = zip(*cells)
    return csr_matrix((np.ones(len(cells)), (i, j)), shape=(len(rows), len(index)))


def fit(rows, strength=1.0):
    rows = [r for r in rows if r["seen"] and (r["order"] or r["no"])]
    count = collections.Counter(f for r in rows for f in r["features"])
    index = {f: i for i, f in enumerate(sorted(f for f, n in count.items() if n > 1))}
    x, y = matrix(rows, index), np.array([r["order"] for r in rows], float)

    def loss(t):
        z = x @ t[:-1] + t[-1]
        d = 1 / (1 + np.exp(-np.clip(z, -40, 40))) - y
        return (np.logaddexp(0, z) - y * z).sum() + strength / 2 * t[:-1] @ t[:-1], np.r_[
            x.T @ d + strength * t[:-1], d.sum()]

    t = minimize(loss, np.zeros(len(index) + 1), jac=True, method="L-BFGS-B", options={"maxiter": 150}).x
    return index, t


def pairs(rows):
    """Neighbouring words seen in at least one order."""
    return {g for r in rows if r["order"] for g in r["pairs"]}


def out_of_fold(rows, strength):
    s = np.full(len(rows), -99.0)
    for k in range(5):
        train = [r for r in rows if r["n"] % 5 != k]
        index, t = fit(train, strength)
        known = pairs(train)
        test = [i for i, r in enumerate(rows) if r["n"] % 5 == k and r["seen"] and not r["stop"] and r["pairs"] <= known]
        s[test] = matrix([rows[i] for i in test], index) @ t[:-1] + t[-1]
    return s


def main(cut, paths):
    rows = load(paths)
    order, no, exact = (np.array([r[k] for r in rows]) for k in ("order", "no", "exact"))
    domain = np.array([reserved.in_domain(r) for r in rows])
    s = out_of_fold(rows, 1.0)
    hits, false = ((s > cut) & order & domain & exact).sum(), ((s > cut) & no).sum()
    print("orders in domain", (order & domain).sum(), "recognized", round(hits / (order & domain).sum(), 4),
          "others", no.sum(), "misuse", false, round(false / no.sum(), 5), flush=True)
    index, t = fit(rows, 1.0)
    known = pairs(rows)
    # A feature with an unknown pair can never be reached.
    weights = {f: round(float(t[i]), 3) for f, i in index.items() if abs(t[i]) > 0.02 and (
        ":" in f or " _ " in f or all(f"{a} {b}" in known for a, b in zip(f.split(), f.split()[1:])))}
    path = Path(orders.__file__).with_name("orders.json")
    path.write_text(json.dumps(dict(threshold=cut, bias=round(float(t[-1]), 3), weights=weights, pairs=sorted(known)),
                               ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8", newline="\n")
    print("weights", len(weights), "pairs", len(known), "bytes", path.stat().st_size)
    for i in np.where(no & (s > cut))[0]:
        print("FALSE %.1f" % s[i], rows[i]["text"])


if __name__ == "__main__":
    main(float(sys.argv[1]), sys.argv[2:])
