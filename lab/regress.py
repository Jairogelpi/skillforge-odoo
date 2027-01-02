"""INV-02 again without AI: the flows that were learned in the last reserve, with the engine of today and cases of another seed.

python lab/regress.py OUT.jsonl SEED [family,...]     They are known processes, so it tells what gets worse, and nothing about new ones.
"""

import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flow_bench
from transfer_bench import learned

# What failed in the reserve, written by hand now that a flow can copy as Odoo does. It is not something that an AI has learned.
BY_HAND = {"flow_reserved2.ventas_09": {"steps": [
    {"find": "sale.order", "where": [["id", "=", "$1"]], "fields": ["amount_untaxed"], "one": True, "as": "order"},
    {"if": {">": ["$order.amount_untaxed", "$2"]}, "then": [{"press": "sale.order", "id": "$order.id", "button": "action_confirm"}], "else": [
        {"find": "res.partner", "where": [["name", "=", "$3"]], "one": True, "as": "client"},
        {"copy": "sale.order", "id": "$order.id", "values": {"partner_id": "$client.id", "client_order_ref": "$4"}}]}]}}


def main(out, seed, only=""):
    data = {**{name: one["flow"] for name, one in learned().items()}, **BY_HAND}
    data = {name: one for name, one in data.items() if not only or name.split(".")[1] in only.split(",")}
    subprocess.run(["docker", "exec", "-i", "sfc-app", "sh", "-c", "cat > /tmp/written.json"], input=json.dumps(data).encode(), check=True)
    base, specs = dict(model="deepseek/deepseek-v4.1-flash-1214", seed=seed, written="/tmp/written.json"), []
    for module in sorted({name.split(".")[0] for name in data}):
        names = [name.split(".")[1] for name in data if name.startswith(module + ".")]
        specs += [dict(base, module=module, only=names[i::4]) for i in range(4) if names[i::4]]
    # The first one leaves the settings of the database written. At the same time they would clash.
    flow_bench.run({**specs[0], "only": ["none"]})
    with ThreadPoolExecutor(8) as pool:
        rows = [row for found in pool.map(flow_bench.run, specs) for row in found]
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    total = Counter()
    for r in rows:
        total.update({k: r.get(k, 0) for k in ("right", "wrong", "not_done", "passed_on", "calls")}, families=1, below=r.get("right", 0) < 27)
        if r.get("right", 0) < 30:
            print(r["family"], {k: v for k, v in r.items() if k != "notes"}, str(r.get("notes"))[:700])
    print(dict(total))


if __name__ == "__main__":
    main(*sys.argv[1:])
