"""Audit conditional model use, clustering by field family, with no paid calls."""

import gzip
import json
import random
import sys
from pathlib import Path
from statistics import median

from field_tasks import proposal, trial
from trace_plan import Learner


def measure(rows):
    calls = [c for row in rows for c in row["calls"]]
    cost = sum(c["cost"] for c in calls)
    solved = sum(row["success"] for row in rows)
    return {
        "n": len(rows),
        "solved": solved,
        "calls": len(calls),
        "quota": cost,
        "quota_per_success": cost / solved if solved else None,
        "market": sum(c["market"] for c in calls),
        "input": sum(c["input"] for c in calls),
        "output": sum(c["output"] for c in calls),
        "cached": sum(c["cached"] for c in calls),
        "reasoning": sum(c["reasoning"] for c in calls)
        if all(c.get("reasoning") is not None for c in calls)
        else None,
        "median_inference_s": median(sum(c["seconds"] for c in r["calls"]) for r in rows),
        "reused": sum(r.get("reused", False) for r in rows),
        "incorrect_reuse": sum(r.get("reused", False) and not r["success"] for r in rows),
    }


def contrast(base, live):
    def group(rows):
        return [
            (
                sum(r["success"] for r in rows[i::50]),
                sum(c["cost"] for r in rows[i::50] for c in r["calls"]),
            )
            for i in range(50)
        ]

    groups = list(zip(group(base), group(live)))

    def score(pairs):
        (a, b), (c, d) = [tuple(map(sum, zip(*col))) for col in zip(*pairs)]
        return 1 - (d / c) / (b / a), (c - a) / 1000

    rng = random.Random(9217)
    estimates = [score(rng.choices(groups, k=50)) for _ in range(5000)]
    return {
        key: {"estimate": value, "ci95": [sorted(xs)[124], sorted(xs)[4874]]}
        for key, value, xs in zip(
            ("quota_reduction_per_success", "accuracy_delta"), score(groups), zip(*estimates)
        )
    }


def replay(odoo, raw, live=None):
    """Regenerate each plan before looking at its verified outcome."""
    learners = {}
    for i, record in enumerate(odoo):
        t = trial(i % 50, i // 50)
        uid = t["uid"]
        learner = learners.setdefault(t["family"], Learner())
        plan = learner.predict(t["text"])
        row = record if live is None else live[i]
        if bool(plan) != row["reused"]:
            raise ValueError(f"Route mismatch at {uid}")
        if live is not None:
            calls = row["calls"]
            if bool(plan) == bool(calls) or any(c["uid"] != uid for c in calls):
                raise ValueError(f"Provider mismatch at {uid}")
        if not plan:
            response = raw.get(f"retry-{uid}", raw[f"compact-{uid}"]) if live is None else calls[-1]
            plan = [
                {"model": t["model"], "ids": [uid], "values": {k: v}}
                for k, v in proposal(t, response).items()
            ]
        correct = plan == [
            {"model": t["model"], "ids": [uid], "values": {k: v}} for k, v in t["expected"].items()
        ]
        if live is not None:
            correct = correct and record["success"]
        if correct != row["success"]:
            raise ValueError(f"Outcome mismatch at {uid}")
        if not row["reused"] and correct:
            learner.observe(t["text"], plan)
        elif row["reused"] and not correct:
            learner.observe(t["text"], None)


def report(data):
    raw = data["inference"]
    odoo = data["odoo"]
    runs = data["live"]
    ids = list(range(1, 1001))
    for sequence in [odoo, *runs]:
        if [r["uid"] for r in sequence] != ids:
            raise ValueError("Missing or repeated trial")
    replay(odoo, raw)
    for run in runs:
        replay(odoo, raw, run)

    def baseline(mode, fallback=None, n=1000):
        rows = []
        for i in range(n):
            task = trial(i % 50, i // 50)
            calls = [raw[f"{mode}-{i + 1}"]]
            if fallback and not proposal(task, calls[0]):
                calls.append(raw[f"{fallback}-{i + 1}"])
            if any(c["uid"] != i + 1 for c in calls):
                raise ValueError("Unpaired provider result")
            ok = proposal(task, calls[-1]) == task["expected"]
            rows.append({"uid": i + 1, "calls": calls, "success": ok})
        return rows

    base = baseline("router", "structured")
    result = {
        "odoo": {
            "executed": len(odoo),
            "correct": sum(r["success"] for r in odoo),
            "reuse": sum(r["reused"] for r in odoo),
            "incorrect_reuse": sum(r["reused"] and not r["success"] for r in odoo),
            "families": len({r["family"] for r in odoo if r["reused"] and r["success"]}),
            "median_execution_s": median(r["apply_s"] for r in odoo if "apply_s" in r),
        },
        "first50": {m: measure(baseline(m, n=50)) for m in ("compact", "verbose", "router", "effort")},
        "glm": measure(baseline("compact", "retry")),
        "deepseek": measure(baseline("router")),
        "deepseek_verbose": measure(baseline("router", "verbose")),
        "deepseek_structured": measure(base),
        "conditional": [],
    }
    for run in runs:
        result["conditional"].append(
            {
                "total": measure(run),
                "first300": measure(run[:300]),
                "last700": measure(run[300:]),
                "families": len({(r["uid"] - 1) % 50 for r in run if r["reused"] and r["success"]}),
                "vs_structured": contrast(base, run),
                "vs_deepseek": contrast(baseline("router"), run),
            }
        )
    all_calls = list(raw.values()) + [c for run in runs for row in run for c in row["calls"]]
    result["experiment"] = {"responses": len(all_calls), "quota": sum(c["cost"] for c in all_calls)}
    return result


if __name__ == "__main__":
    with gzip.open(Path(sys.argv[1]), "rt", encoding="utf-8") as stream:
        print(json.dumps(report(json.load(stream)), indent=2, allow_nan=False))
