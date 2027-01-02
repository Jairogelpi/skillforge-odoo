"""INV-05 on the host. The five companies are disposable databases of the container sfc-app, without AI.

python lab/transfer_bench.py out OUT.json SEED            Teaches in "forge" and keeps the exported files.
python lab/transfer_bench.py in  OUT.json RESULTS.jsonl SEED [DATABASE…]   Puts them in forge_t1 … forge_t5.
python lab/transfer_bench.py report OUT.json RESULTS.jsonl
"""

import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flow_bench

COMPANIES = {"forge_t1": "distribución", "forge_t2": "fabricación", "forge_t3": "comercio", "forge_t4": "servicios", "forge_t5": "a medida"}
RESERVE = Path(__file__).parents[1] / "docs" / "reserved-inv02b.jsonl"


def learned():
    """The last flow that an AI wrote and a reviewer approved for each family, and what learning it cost."""
    out = {}
    for line in RESERVE.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        flows = [n["flow"] for n in row["notes"] if n.get("flow") and n.get("good")]
        if flows:
            out[f"{row['module']}.{row['family']}"] = {"flow": flows[-1], "usd": row["usd"], "calls": row["calls"], "taught_ai": row["taught_ai"], "llm_s": row["llm_s"]}
    return out


def each(db, data, seed, groups=3):
    told = f"/tmp/transfer_{db}.json"
    subprocess.run(["docker", "exec", "-i", "sfc-app", "sh", "-c", f"cat > {told}"], input=json.dumps(data).encode(), check=True)
    specs = []
    for module in sorted({name.split(".")[0] for name in data}):
        names = [name.split(".")[1] for name in data if name.startswith(module + ".")]
        # Nobody asks the model. With another name each process would write the setting and wait for the others.
        specs += [dict(module=module, model="deepseek/deepseek-v4.1-flash-1214", seed=seed, only=names[i::groups], transfer=told) for i in range(groups)]
    old = {**os.environ}
    script = ("import os,json,flow_bench;" "print(json.dumps(flow_bench.run(json.loads(os.environ['SPEC']))))")

    def one(spec):
        done = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).parent, capture_output=True, text=True, encoding="utf-8",
                              env={**old, "FLOW_DB": db, "SPEC": json.dumps(spec), "AI_GATEWAY_API_KEY": "none", "PYTHONIOENCODING": "utf-8"})
        try:
            return json.loads(done.stdout.splitlines()[-1])
        except (ValueError, IndexError):
            return [{"family": "?", "error": (done.stdout + done.stderr)[-800:]}]

    # The first one leaves the settings of the database written. At the same time they would clash.
    one({**specs[0], "only": ["none"]})
    with ThreadPoolExecutor(3) as pool:
        return [row for rows in pool.map(one, specs) for row in rows]


def main(step, path, *rest):
    if step == "out":
        cost = learned()
        # After a correction only what had not been exported is taught again.
        kept = {k: r for k, r in json.loads(Path(path).read_text(encoding="utf-8")).items() if "content" in r} if Path(path).exists() else {}
        for row in each("forge", {k: v for k, v in cost.items() if k not in kept}, rest[0]):
            kept[f"{row.get('module')}.{row['family']}"] = {**row, "cost": {k: v for k, v in cost.get(f"{row.get('module')}.{row['family']}", {}).items() if k != "flow"}}
        Path(path).write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print(len(kept), "exported", sum("content" in r for r in kept.values()), "names inside", sum(bool(r.get("names")) for r in kept.values()),
              Counter((r.get("refused") or r.get("error") or "ok")[:110] for r in kept.values()).most_common(12))
    elif step == "in":
        files = {k: {"content": r["content"], "answers": r["answers"]} for k, r in json.loads(Path(path).read_text(encoding="utf-8")).items() if "content" in r}
        rows = [{**row, "company": name} for db, name in COMPANIES.items() if db in (rest[2:] or COMPANIES) for row in each(db, files, rest[1])]
        Path(rest[0]).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
        report(path, rest[0])
    else:
        report(path, rest[0])


def report(path, results):
    kept = json.loads(Path(path).read_text(encoding="utf-8"))
    rows, by = [json.loads(line) for line in Path(results).read_text(encoding="utf-8").splitlines()], defaultdict(Counter)
    for r in rows:
        c = by[r["company"]]
        fits = not r.get("missing")
        c["compatible" if fits else "incompatible"] += 1
        c["error"] += "error" in r
        if not fits:
            c["rejected"] += r.get("state") != "trial"
            continue
        c["started"] += r.get("state") == "trial"
        for k in ("right", "wrong", "not_done", "passed_on", "filled", "ai_calls"):
            c[k] += r.get(k, 0)
        c["first_good"] += bool(r.get("first"))
    for name, c in by.items():
        print(name, dict(c))
    used = [r for r in rows if r.get("state") == "trial"]
    native = [kept[f"{r['module']}.{r['family']}"]["cost"] for r in used]
    print("demonstrations", 3 * len(used), "->", len(used), "AI to learn usd", round(sum(c["usd"] for c in native), 5), "-> 0", "calls", sum(c["calls"] for c in native), "->", sum(r.get("ai_calls", 0) for r in used))


if __name__ == "__main__":
    main(*sys.argv[1:])
