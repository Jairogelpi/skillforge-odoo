"""Paired, task-clustered comparisons. Money columns are amounts per attempt."""
import argparse
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import median

MONEY = ("provider_usd", "infrastructure_usd", "learning_usd", "subscription_allocated_usd")
ARMS = ("base", "alone", "without", "improved")


def read(path, ablation=False):
    arms = ARMS if ablation else ("base", "improved")
    pairs = defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        if len(set(columns)) != len(columns):
            raise ValueError("Duplicate column")
        full = all(k in columns for k in MONEY)
        if any(k in columns for k in MONEY) and not full:
            raise ValueError("Incomplete cost breakdown")
        for i, row in enumerate(reader, 2):
            key = row["task"], row.get("seed", "single")
            arm = row["variant"]
            if not all(key) or arm not in arms or arm in pairs[key] or row["passed"] not in ("0", "1"):
                raise ValueError(f"Invalid or duplicate trial at line {i}")
            seconds, quota, *costs = [float(row[k]) for k in
                                      ("seconds", "api_usd", *(MONEY if full else ()))]
            if any(not math.isfinite(x) or x < 0 for x in (seconds, quota, *costs)):
                raise ValueError(f"Invalid measure at line {i}")
            pairs[key][arm] = int(row["passed"]), seconds, quota, sum(costs) if full else None
    if not pairs or any(set(pair) != set(arms) for pair in pairs.values()):
        raise ValueError("Empty or unpaired experiment")
    seeds = defaultdict(set)
    for task, seed in pairs:
        seeds[task].add(seed)
    if len({frozenset(s) for s in seeds.values()}) != 1:
        raise ValueError("Every task must have the same seed set")
    return pairs


def ratio(a, b):
    return a / b if b else None


def metrics(rows):
    passed, seconds, quota, cost = zip(*rows)
    return dict(accuracy=sum(passed)/len(rows), median_seconds=median(seconds),
                quota_per_success=ratio(sum(quota), sum(passed)),
                total_cost_per_success=ratio(sum(cost), sum(passed)) if None not in cost else None)


def change(a, b):
    result = {"accuracy_delta": b["accuracy"] - a["accuracy"]}
    for key in ("median_seconds", "quota_per_success", "total_cost_per_success"):
        result[key + "_reduction"] = 1 - b[key]/a[key] if a[key] and b[key] is not None else None
    return result


def compare(pairs, left, right, draws=2000, seed=42):
    groups = defaultdict(list)
    for (task, run), pair in sorted(pairs.items()):
        groups[task].append((pair[left], pair[right]))
    clusters = list(groups.values())

    def evaluate(sample):
        a, b = zip(*(trial for cluster in sample for trial in cluster))
        return metrics(a), metrics(b)

    a, b = evaluate(clusters)
    point = change(a, b)
    rng = random.Random(seed)
    samples = [change(*evaluate(rng.choices(clusters, k=len(clusters)))) for _ in range(draws)]
    intervals = {}
    for key in point:
        values = [s[key] for s in samples]
        # Never silently drop resamples with zero successes or zero baseline cost.
        if len(clusters) < 2 or None in values:
            intervals[key] = None
        else:
            values.sort()
            intervals[key] = [values[int(.025*draws)], values[math.ceil(.975*draws)-1]]
    return {left: a, right: b, "change": point, "ci95": intervals}


def report(path, ablation=False):
    pairs = read(path, ablation)
    contrasts = [("base", "improved")]
    if ablation:
        contrasts.extend([("base", "alone"), ("without", "improved")])
    return dict(tasks=len({t for t, _ in pairs}), pairs=len(pairs), draws=2000, bootstrap_seed=42,
                comparisons=[compare(pairs, *contrast) for contrast in contrasts])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("csv", type=Path)
    cli.add_argument("--ablation", action="store_true")
    args = cli.parse_args()
    print(json.dumps(report(args.csv, args.ablation), indent=2, allow_nan=False))
