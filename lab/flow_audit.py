"""Audit the reference solutions of a reserve before the system sees it.

python lab/flow_audit.py OUT.jsonl SEED MODULE [MODULE...]    Needs only the disposable container. No AI.
"""

import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flow_bench

WORKERS = 6


def main(out, seed, *modules):
    os.environ.setdefault("AI_GATEWAY_API_KEY", "none")
    flow_bench.BOOT = flow_bench.BOOT.replace("flow_odoo.py", "flow_audit_odoo.py")
    jobs = []
    for module in modules:
        source = Path(__file__).with_name(f"{module}.py").read_text(encoding="utf-8")
        names = re.findall(r"\w+", re.search(r"FAMILIES = \((.*?)\)", source, re.S)[1])
        jobs += [dict(module=module, model="none", seed=seed, only=names[i::WORKERS]) for i in range(min(WORKERS, len(names)))]
    with ThreadPoolExecutor(WORKERS) as pool:
        rows = [row for rows in pool.map(flow_bench.run, jobs) for row in rows]
    rows.sort(key=lambda r: (r["module"], r["family"]))
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    for r in rows:
        if r["empty"] or r.get("undetermined") or r.get("not_literal") or "error" in r:
            print(r)
    print("families", len(rows))


if __name__ == "__main__":
    main(*sys.argv[1:])
