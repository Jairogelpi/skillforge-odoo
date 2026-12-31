"""Verify every expected row and summarize Odoo shell RESULT lines."""

from collections import Counter
import json
from pathlib import Path
import sys


def report(path):
    results = [
        json.loads(line[7:])
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.startswith("RESULT ")
    ]
    sources = ["deepseek-holdout", "glm-holdout"]
    if results and results[0]["source"] == "deepseek-confirm":
        sources = ["deepseek-confirm", "glm-confirm"]
    assert [(r["source"], r["index"]) for r in results] == [
        (source, i) for source in sources for i in range(100)
    ]
    assert all(r["status"] in {"correct", "abstain", "wrong"} for r in results)
    summary = {}
    for source in sources:
        data = Path(__file__).resolve().parents[1] / "docs" / (source + ".jsonl")
        rows = [json.loads(line) for line in data.read_text(encoding="utf-8").splitlines()]
        assert [r["index"] for r in rows] == list(range(100))
        summary[source] = dict(
            Counter(r["status"] for r in results if r["source"] == source),
            generation_quota=round(sum(r["cost"] for r in rows), 10),
            missing=sum(not r["text"] for r in rows),
        )
    summary["all"] = Counter(r["status"] for r in results)
    summary["novel_distinct"] = Counter(r["status"] for r in results if r["novel"])
    return dict(summary=summary, results=results)


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2))
