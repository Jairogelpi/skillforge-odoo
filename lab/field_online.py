"""Conditional Vercel run against previously verified Odoo outcomes, in chronological waves."""

import json
import os
import sys
import time
from pathlib import Path

from field_inference import run
from field_tasks import proposal, trial
from trace_plan import Learner


def evaluate(folder, log, key, fallback="verbose"):
    if fallback not in ("verbose", "structured"):
        raise ValueError("Unknown fallback")
    learners = [Learner() for _ in range(50)]
    for turn in range(20):
        end = (turn + 1) * 50
        cases = [trial(f, turn) for f in range(50)]
        started = time.process_time()
        predicted = {t["uid"]: learners[t["family"]].predict(t["text"]) for t in cases}
        pending = [t for t in cases if not predicted[t["uid"]]]
        run(folder, key, "router", indices=[t["uid"] - 1 for t in pending])

        def result(t, mode):
            return json.loads((folder / f"{mode}-{t['uid']}.json").read_bytes())

        retry = [t for t in pending if not proposal(t, result(t, "router"))]
        run(folder, key, fallback, indices=[t["uid"] - 1 for t in retry])
        deadline = time.monotonic() + 1800
        while True:
            rows = {
                r["uid"]: r
                for r in (
                    json.loads(s[6:])
                    for s in log.read_text(encoding="utf-8").splitlines()
                    if s.startswith("FIELD ") and s.endswith("}")
                )
            }
            if end in rows:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Missing Odoo wave through {end}")
            time.sleep(2)
        for t in cases:
            uid = t["uid"]
            actions = predicted[uid]
            calls = []
            if not actions:
                calls = [result(t, "router")]
                if t in retry:
                    calls.append(result(t, fallback))
                values = proposal(t, calls[-1])
                actions = [
                    {"model": t["model"], "ids": [uid], "values": {k: v}} for k, v in values.items()
                ]
            ok = rows[uid]["success"] and [a["values"] for a in actions] == [
                {k: v} for k, v in t["expected"].items()
            ]
            if calls and ok:
                learners[t["family"]].observe(t["text"], actions)
            if not calls and not ok:
                learners[t["family"]].observe(t["text"], None)
            print(
                "LIVE",
                json.dumps({"uid": uid, "success": ok, "reused": not calls, "calls": calls}),
                flush=True,
            )
        print("WAVE", turn, time.process_time() - started, flush=True)


if __name__ == "__main__":
    evaluate(Path(sys.argv[1]), Path(sys.argv[2]), os.environ["AI_GATEWAY_API_KEY"], *sys.argv[3:])
