"""Report only paired trials. Never count missing runs as failures."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median
import time


def summarize(work):
    rows = []
    variants = ("base", "improved")
    for task in range(2000, 2300):
        pair = [work / f"{task}-{v}.result" for v in variants]
        if not all(path.exists() for path in pair):
            continue
        for variant, path in zip(variants, pair):
            data = json.loads(path.read_text(encoding="utf-8"))
            if (data["task"], data["variant"]) != (task, variant) or not data["calls"]:
                raise ValueError(path)
            calls = data["calls"]
            reward = data["reward"]
            rows.append(dict(task=task, variant=variant, passed=int(reward["passed"]),
                             score=reward["overall_score"], seconds=round(data["seconds"], 3),
                             api_usd=data["api_usd"], market_usd=data.get("market_usd", 0), calls=len(calls),
                             paused_s=sum(c.get("paused", 0) for c in calls),
                             quick=sum(c["model"] in ("qwen3:1.7b", "zai/glm-5.3-flash") for c in calls),
                             input_tokens=sum(c["usage"]["prompt_tokens"] for c in calls),
                             output_tokens=sum(c["usage"]["completion_tokens"] for c in calls),
                             last=data["entries"][-1]))
    report = dict(pairs=len(rows)//2, runs=len(list(work.glob("*.result"))),
                  errors=sorted(p.stem for p in work.glob("*.error")))
    if rows:
        for v in variants:
            results = [r for r in rows if r["variant"] == v]
            report[v] = {k: round(sum(r[k] for r in results), 9) for k in
                         ("passed", "seconds", "paused_s", "api_usd", "market_usd", "calls", "quick", "input_tokens", "output_tokens")}
            report[v].update(mean_score=round(mean(r["score"] for r in results), 3),
                             accuracy_pct=round(100*report[v]["passed"]/len(results), 3),
                             median_s=round(median(r["seconds"] for r in results), 3))
        report["improved_minus_base"] = {
            k: round(report["improved"][k] - n, 9) for k, n in report["base"].items()}
        tmp = work / "paired.tmp"
        with tmp.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        tmp.replace(work / "paired.csv")
    tmp = work / "report.tmp"
    tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    tmp.replace(work / "report.json")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    while True:
        report = summarize(args.work)
        print(json.dumps(report), flush=True)
        if not args.watch or report["pairs"] == 300:
            break
        time.sleep(30)
