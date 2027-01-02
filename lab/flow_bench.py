"""Run flow_odoo.py in a disposable container, one process per group of families.

python lab/flow_bench.py OUT.jsonl MODULE MODEL SEED [family,...] [effort] [phrases]    Needs AI_GATEWAY_API_KEY.
FLOW_DB is the database: forge, or forge_erp for the families of flow_erp.py.
phrases is the file of "flow_phrases.py pack", already copied to the container.
The key goes to the container only as an environment variable of that process.
"""

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BOOT = """import tempfile,sys,odoo.cli
sys.stdin=tempfile.TemporaryFile(mode="w+")
sys.stdin.write("exec(open('/mnt/lab/flow_odoo.py').read())")
sys.stdin.seek(0)
odoo.cli.main()
"""


def run(spec):
    done = subprocess.run(
        ["docker", "exec", "-e", "AI_GATEWAY_API_KEY", "-e", "FLOW_BENCH", "-e", "PYTHONPATH=/opt/odoo:/mnt/lab", "sfc-app",
         "python3", "-c", BOOT, "shell", "--db_host=sfc-db", "--db_user=odoo", "--db_password=odoo", "-d", spec.get("db") or os.environ.get("FLOW_DB", "forge"),
         "--addons-path=/mnt/sf,/mnt/extra-addons", "--log-level=error", "--no-http", "--max-cron-threads=0"],
        env={**os.environ, "FLOW_BENCH": json.dumps(spec)}, capture_output=True, text=True, encoding="utf-8")
    rows = [json.loads(line[4:]) for line in done.stdout.splitlines() if line.startswith("ROW ")]
    if done.returncode or not rows:
        print("PROBLEM", spec.get("only"), done.returncode, (done.stdout + done.stderr)[-1500:], flush=True)
    return rows


def main(out, module, model, seed, only=None, effort=None, phrases=None):
    source = Path(__file__).with_name(f"{module}.py").read_text(encoding="utf-8")
    names = only.split(",") if only else re.findall(r"\w+", re.search(r"FAMILIES = \((.*?)\)", source, re.S)[1])
    specs = [dict(module=module, model=model, seed=seed, only=[name], effort=effort, phrases=phrases) for name in names]
    total = {}
    with ThreadPoolExecutor(8) as pool, open(out, "w", encoding="utf-8") as file:
        for rows in pool.map(run, specs):
            for row in rows:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
                print({k: v for k, v in row.items() if k != "notes"}, flush=True)
                for k in ("right", "wrong", "not_done", "passed_on", "usd", "calls"):
                    total[k] = round(total.get(k, 0) + row.get(k, 0), 6)
    print("TOTAL", total)


if __name__ == "__main__":
    main(*sys.argv[1:])
