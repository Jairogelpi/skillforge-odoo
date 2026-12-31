"""Cross-check paired results against controls and Docker call receipts."""
import ast
import json
from pathlib import Path
import subprocess
import sys
from math import comb

from bench_report import summarize


def audit(work, controls):
    report = summarize(work)
    if report["pairs"] != 300 or report["errors"] or report["runs"] != 600:
        raise ValueError("Incomplete run")
    calls = {}
    exceptions = {}
    for i in range(4):
        proc = subprocess.Popen(["docker", "logs", f"sf-vercel-{i}"], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
        for line in proc.stdout:
            if line.startswith(b"{'model':"):
                entry = ast.literal_eval(line.decode())
                calls[entry["generation"]] = entry
        if proc.wait():
            raise ValueError("Missing Docker logs")
    included = set()
    outcomes = []
    for task in range(2000, 2300):
        control = json.loads((controls / f"{task}.control").read_bytes())
        if not control["valid"]:
            exceptions[task] = control
        passed = []
        for variant in ["base", "improved"]:
            result = json.loads((work / f"{task}-{variant}.result").read_bytes())
            for call in result["calls"]:
                key = call["generation"]
                if not key or key in included or calls[key]["usage"] != call["usage"]:
                    raise ValueError(f"Unverified receipt for {task} {variant}")
                included.add(key)
            passed.append(int(result["reward"]["passed"]))
        outcomes.append((task, *passed))
    extra = [c["usage"] for key, c in calls.items() if key not in included]
    wins = sum(a < b for _, a, b in outcomes)
    losses = sum(a > b for _, a, b in outcomes)
    n = wins + losses
    pvalue = min(1, 2 * sum(comb(n, k) for k in range(min(wins, losses)+1)) / 2**n)
    report.update(both=sum(a*b for _, a, b in outcomes), improved_only=wins,
                  base_only=losses, mcnemar_exact_p=round(pvalue, 6),
                  control_exceptions=exceptions,
                  validated_only=[sum(r[i] for r in outcomes if r[0] not in exceptions) for i in (1, 2)],
                  receipts=len(calls), extra_calls=len(extra),
                  extra_usd=sum(u["cost"] for u in extra),
                  total_recorded_usd=sum(c["usage"]["cost"] for c in calls.values()))
    print(json.dumps(report, indent=2))
    (work / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]))
