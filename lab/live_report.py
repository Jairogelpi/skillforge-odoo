"""Descriptive comparison only. Repeated tasks are dependent."""

from pathlib import Path
from statistics import median
import json
import sys


def report(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    result = {}
    assert len(rows) == 60
    for arm in ("baseline", "learn"):
        part = [r for r in rows if r["arm"] == arm]
        assert [r["i"] for r in part] == list(range(1, 31))
        assert all(r["quota"] >= 0 and (r["called"] or r["quota"] == 0) for r in part)
        ok = sum(r["ok"] for r in part)
        total = sum(r["quota"] for r in part)
        result[arm] = dict(
            correct=ok,
            calls=sum(r["called"] for r in part),
            quota=round(total, 10),
            per_success=total / ok if ok else None,
            seconds=sum(r["seconds"] for r in part),
            median_seconds=median(r["seconds"] for r in part),
        )
    assert result["baseline"]["calls"] == 30
    if all(r["per_success"] for r in result.values()):
        result["savings"] = 1 - result["learn"]["per_success"] / result["baseline"]["per_success"]
    return result


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2))
