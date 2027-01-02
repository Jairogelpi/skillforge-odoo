"""INV-05 with companies that have their own fields and documents. On the host, without AI.

python lab/own_bench.py prepare                       Adds them, once, to the disposable databases forge_c0 … forge_c5.
python lab/own_bench.py run PROCESSES.json RESULTS.jsonl SEED [flow_own2]     Teaches in forge_c0 and uses it in the other five.
"""

import json
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flow_bench
from transfer_bench import each

COMPANIES = {"forge_c1": "los mismos, con nombres de Studio", "forge_c2": "nombres en inglés y parecidos engañosos", "forge_c3": "otros nombres y otras etiquetas",
             "forge_c4": "faltan algunos", "forge_c5": "de otro tipo"}


def flows(module="flow_own"):
    """The flows of a module that needs Odoo to be imported. They are at the end of it."""
    source = Path(__file__).with_name(f"{module}.py").read_text(encoding="utf-8")
    space = {}
    exec(source[source.index("\nNAMED = "):], space)  # noqa: S102
    return {f"{module}.{name}": {"flow": {"steps": steps}} for name, steps in space["FLOWS"].items()}


def main(step, *rest):
    if step == "prepare":
        spec = dict(module="flow_own", model="", seed="", prepare=True)
        with ThreadPoolExecutor(3) as pool:
            print(list(pool.map(lambda db: flow_bench.run({**spec, "db": db}), ["forge_c0", *COMPANIES])))
        return
    path, results, seed, *module = rest
    written = flows(*module)
    kept = {f"{r['module']}.{r['family']}": r for r in each("forge_c0", written, seed) if "error" not in r}
    Path(path).write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("exported", sum("content" in r for r in kept.values()), "of", len(written), {k: r.get("refused") or r.get("error") for k, r in kept.items() if "content" not in r}, "names inside", [r["names"] for r in kept.values() if r.get("names")])
    files = {k: {"content": r["content"], "answers": r["answers"]} for k, r in kept.items() if "content" in r}
    with ThreadPoolExecutor(3) as pool:
        rows = [{**row, "company": name} for name, found in zip(COMPANIES.values(), pool.map(lambda db: each(db, files, seed, 2), COMPANIES), strict=True) for row in found]
    Path(results).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    by = defaultdict(Counter)
    for r in rows:
        c, started = by[r["company"]], r.get("state") == "trial"
        c["error"] += "error" in r
        c["fits" if r.get("fits") else "does not fit"] += 1
        c["fits and is used" if r.get("fits") and started else "fits and is refused" if r.get("fits") else "does not fit and is used" if started else "does not fit and is refused"] += 1
        c["used wrong"] += len(r.get("used_wrong") or [])
        for k in ("right", "wrong", "not_done", "passed_on", "proposed_right", "proposed_wrong", "not_proposed", "ai_calls"):
            c[k] += r.get(k, 0)
        if r.get("error") or r.get("why") or r.get("used_wrong") or bool(r.get("fits")) != started:
            print(r["company"], r["family"], str({k: r.get(k) for k in ("error", "fits", "state", "problem", "used_wrong", "why")})[-900:])
    for name, c in by.items():
        print(name, {k: v for k, v in c.items() if v})


if __name__ == "__main__":
    os.chdir(Path(__file__).parents[1])
    main(*sys.argv[1:])
