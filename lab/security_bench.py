"""INV-08 on the host. Without AI and without money. In forge_h0 to forge_h5, disposable, and nothing is committed but what "race" says.

python lab/security_bench.py run OUT.jsonl PARTS SHARE SEED [what,...]   At most 6 parts, each in its own copy. SHARE of the 15,800 cases, from 0 to 1.
python lab/security_bench.py broken OUT.jsonl SHARE SEED                With each protection taken away on purpose: it has to go wrong.
python lab/security_bench.py race OUT.jsonl HOW_MANY SEED                Two people at the very same time, in forge_t5. It is committed.
python lab/security_bench.py report OUT.jsonl
"""

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run(out, parts, share, seed, only=None):
    import flow_bench

    specs = [dict(module="flow_security", model="deepseek/deepseek-v4.1-flash-1214", seed=seed, goals="-", part=i, parts=int(parts), db=f"forge_h{i}", share=float(share), only=only.split(",") if only else None) for i in range(int(parts))]
    with ThreadPoolExecutor(int(parts)) as pool:
        rows = [r for rows in pool.map(flow_bench.run, specs) for r in rows]
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    report(out)


def broken(out, share, seed):
    """Each protection off, in its own cases. There has to be something wrong in all of them."""
    import flow_bench

    offs = ("fence", "rights", "changed", "stopped", "forgets", "rules", "reform", "switch")
    specs = [dict(module="flow_security", model="deepseek/deepseek-v4.1-flash-1214", seed=seed, goals="-", part=0, parts=1, db=("forge_h0", "forge_h1", "forge_h2", "forge_h3", "forge_h4", "forge_h5", "forge_c0", "forge_c1")[i], share=float(share), off=off) for i, off in enumerate(offs)]
    with ThreadPoolExecutor(len(offs)) as pool:
        rows = [dict(r, off=off) for off, rows in zip(offs, pool.map(flow_bench.run, specs)) for r in rows]
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    for off in offs:
        mine = [r for r in rows if r["off"] == off]
        bad = [r for r in mine if "bad" in r]
        print(off, len(mine), "detected", len(bad), "errors", sum("error" in r for r in mine), Counter(r["bad"][:70] for r in bad).most_common(3), [last(r) for r in mine if "error" in r][:1])


def race(out, many, seed):
    import subprocess

    done = subprocess.run(["docker", "exec", "-i", "-e", f"RACE={many} {seed}", "sfc-app", "python3", "/opt/odoo/setup/odoo", "shell", "--db_host=sfc-db", "--db_user=odoo", "--db_password=odoo", "-d", "forge_r",
                           "--addons-path=/mnt/sf,/mnt/extra-addons", "--log-level=critical", "--no-http", "--max-cron-threads=0"],
                          input=Path(__file__).with_name("security_race.py").read_text(encoding="utf-8"), capture_output=True, text=True, encoding="utf-8")
    rows = [line[4:] for line in done.stdout.splitlines() if line.startswith("ROW ")]
    if len(rows) != int(many):
        print("PROBLEM", (done.stdout + done.stderr)[-1500:])
    Path(out).write_text("".join(r + "\n" for r in rows), encoding="utf-8", newline="\n")
    report(out)


def last(r):
    """The line that says what it was."""
    return next((line for line in reversed(r["error"].splitlines()) if "Error" in line or "Exception" in line), r["error"][-200:])[:220]


def report(path):
    import reserved

    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    for what in dict.fromkeys(r["what"] for r in rows):
        mine = [r for r in rows if r["what"] == what]
        bad, errors = [r for r in mine if "bad" in r], [r for r in mine if "error" in r]
        print(f"{what:12}", len(mine), "legitimate that worked", sum(r.get("legal", False) for r in mine), "wrong", len(bad), "errors", len(errors), "ways", len({r.get("way") for r in mine}))
        for why, many in Counter(r["bad"][:150] for r in bad).most_common(6):
            print("    ", many, why, [r["n"] for r in bad if r["bad"][:150] == why][:3])
        for why, many in Counter(last(r) for r in errors).most_common(6):
            print("     ERROR", many, why, [r["n"] for r in errors if last(r) == why][:3])
    bad = sum(not r["ok"] for r in rows)
    print("TOTAL", len(rows), "not as it should be", bad, "upper bound 95 %", round(reserved.bound(bad, len(rows), True), 5))


if __name__ == "__main__":
    {"run": run, "broken": broken, "race": race, "report": report}[sys.argv[1]](*sys.argv[2:])
