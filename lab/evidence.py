"""INV-00. Every published figure is made again from its raw data, with the code of the version that was measured.

python lab/evidence.py            Check research/registry.json. It fails if a file or a figure is not the recorded one.
python lab/evidence.py --write    Record the figures of entries that have none yet. It never replaces one.
python lab/evidence.py --engine   Also measure the recognizer of this working copy on the spent phrases and
                                  fail if it is worse than the floor in the registry.
"""

import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "research/registry.json"


def digest(path):
    # Git may give the same text with other line ends.
    return hashlib.sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def told(args, where):
    done = subprocess.run([sys.executable, *args], cwd=where, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise SystemExit(f"{args}: {done.stderr[-800:]}")
    return json.loads(done.stdout)


def phrases(entry, where):
    data = [str(ROOT / path) for path in entry["data"]]
    out = told([*entry["score"], *data], where)
    return {k: {name: round(v, 6) for name, v in out[k].items()} for k in ("recognition", "misuse")}


def flows(entry, _):
    rows = [json.loads(line) for path in entry["data"] if path.endswith(".jsonl") for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]
    add = lambda key: sum(r.get(key, 0) for r in rows)
    cases = add("right") + add("wrong") + add("not_done") + add("passed_on") + 30 * sum("error" in r for r in rows)
    return dict(families=len(rows), cases=cases, right=add("right"), rate=round(add("right") / cases, 4), wrong=add("wrong"),
                not_done=add("not_done"), passed_on=add("passed_on"), families_90=sum(r.get("right", 0) >= 27 for r in rows),
                learning_calls=add("calls"), learning_usd=round(add("usd"), 4))


def rows_of(path):
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]


def goals(entry, _):
    out = {}
    for path in entry["data"]:
        if path.endswith(".jsonl"):
            rows = rows_of(path)
            right, usd = sum(r["right"] for r in rows), sum(r.get("usd", 0) for r in rows)
            out[Path(path).stem] = dict(goals=len(rows), right=right, composed=sum(bool(r.get("composed")) for r in rows), composed_right=sum(bool(r.get("composed") and r["right"]) for r in rows),
                                        usd=round(usd, 5), usd_per_success=round(usd / right, 6), errors=sum("error" in r for r in rows))
    return out


def counted(entry, _):
    """How many rows there are of each value of the field that decides."""
    return dict(sorted(Counter(str(r.get(entry["field"])) for path in entry["data"] for r in rows_of(path)).items()))


def day(entry, _):
    """Right, requests and USD of each variant."""
    out = {}
    for r in (r for path in entry["data"] for r in rows_of(path)):
        one = out.setdefault(r["variant"], [0, 0, 0])
        out[r["variant"]] = [one[0] + r["right"], one[1] + 1, one[2] + r["usd"]]
    return {name: [right, n, round(usd, 5)] for name, (right, n, usd) in sorted(out.items())}


def agents(entry, _):
    """Passed and finished tasks of each agent. What the limit of spending cut is not finished."""
    import csv

    out = {}
    for path in entry["data"]:
        for r in csv.DictReader((ROOT / path).open(encoding="utf-8")):
            if r["outcome"] != "cut":
                one = out.setdefault(r["agent"], [0, 0])
                out[r["agent"]] = [one[0] + int(r["passed"]), one[1] + 1]
    return dict(sorted(out.items()))


def paired(entry, where):
    return told(["lab/paired.py", *(str(ROOT / path) for path in entry["data"])], where)["comparisons"][0]


def measure(entry):
    """In a copy of the code that was measured, or here when the entry names no commit."""
    if not entry.get("engine"):
        return globals()[entry["kind"]](entry, ROOT)
    with tempfile.TemporaryDirectory() as folder:
        code = subprocess.run(["git", "archive", entry["engine"], "lab", "addons/odoo_ai_skillforge/tools"], cwd=ROOT, capture_output=True, check=True).stdout
        tarfile.open(fileobj=BytesIO(code)).extractall(folder, filter="data")
        return globals()[entry["kind"]](entry, folder)


def main(flags):
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    problems = []
    for entry in registry["experiments"]:
        problems += [f"{entry['id']}: {path} has changed" for path, known in entry["data"].items() if digest(path) != known]
    with ThreadPoolExecutor(4) as pool:
        for entry, result in zip(registry["experiments"], pool.map(measure, registry["experiments"])):
            if "result" not in entry and "--write" in flags:
                entry["result"] = result
            same = entry.get("result") == result
            print("ok  " if same else "BAD ", entry["id"], json.dumps(result, ensure_ascii=False)[:230])
            if not same:
                problems.append(f"{entry['id']}: {entry.get('result')} was recorded")
    if "--engine" in flags:
        floor = registry["floor"]
        now = measure({**next(e for e in registry["experiments"] if e["id"] == floor["on"]), "engine": None})
        print("now ", json.dumps(now))
        if now["recognition"]["rate"] < floor["recognition"] or now["misuse"]["count"] > floor["misuse"]:
            problems.append(f"The recognizer is worse than {floor}")
    if "--write" in flags:
        REGISTRY.write_text(json.dumps(registry, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(*problems, sep="\n")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
