"""A new set of ERP-Bench tasks, made with its own generator. Without AI. Only in the disposable container.

python3 exam.py SEED START SHARE OUT.zip     SHARE of the 300 tasks of the original recipe: 0.2 makes 60 and 0.8 makes 240.
Needs the code of ERP-Bench in /tmp/bench and ortools, pydantic, numpy and rich in /tmp/gen.

It changes one thing. The scorer counts other minutes for a task in a workcenter that is not the usual one, and refuses some products in some
workcenters, but neither the text nor Odoo says it: in the original, those tasks cannot be worked out. Here it is written in the
Internal Notes of each workcenter, next to its limit of minutes, which the text asks to read. The scorer and the right answer are the same.
"""

import hashlib
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path[:0] = ["/tmp/gen", "/tmp/bench"]


def told(scenario):
    """Writes in each workcenter what the scorer knows of it."""
    lines = defaultdict(list)
    for row in scenario["workcenters"]:
        lines[row["code"]].append(f"{row['product_code']}: {row['time_per_unit_minutes']:g} minutes per unit")
    for row in scenario["workcenters"]:
        row["note"] = "\n".join(filter(None, [row.get("note"), "Products that can be made here, and the time of each one in this workcenter:", *lines[row["code"]]]))
    return scenario


def main(seed, start, share, out):
    from erp_bench.generation.cli import main as generate

    recipe = Path("/tmp/bench/erp_bench/procurement/examples/diverse_300_dataset.toml").read_text()
    recipe = re.sub(r"(?m)^seed = .*", f"seed = {seed}", recipe)
    recipe = re.sub(r"(?m)^start_number = .*", f"start_number = {start}", recipe)
    recipe = re.sub(r"(?m)^count = (\d+)", lambda m: f"count = {max(1, round(int(m[1]) * float(share)))}", recipe)
    config = Path(f"/tmp/bench/erp_bench/procurement/examples/exam_{seed}.toml")
    config.write_text(recipe)
    folder = Path(f"/tmp/exam_{seed}/tasks")
    sys.argv = ["generate", "--category", "procurement", "--dataset-config", str(config), "--output", str(folder), "--force"]
    generate()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            data = path.read_bytes()
            if path.name == "scenario_data.json":
                data = json.dumps(told(json.loads(data))).encode()
            # A fixed date: the same seed has to give the same file.
            archive.writestr(zipfile.ZipInfo(f"exam/tasks/{path.relative_to(folder).as_posix()}"), data, zipfile.ZIP_DEFLATED)
    print(len(list(folder.iterdir())), "tasks", hashlib.sha256(Path(out).read_bytes()).hexdigest())


if __name__ == "__main__":
    main(*sys.argv[1:])
