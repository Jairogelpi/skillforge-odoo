"""The cheapest plan of the product against the right answer of each ERP-Bench task. Without AI: it is given the data of the task in order.

python3 cheapest_bench.py TASKS.zip     In the container that has ortools in /tmp/gen.
It measures the calculation, not whether an AI reads the data well. Tasks that change a plan already under way are left out.
"""

import json
import sys
import time
import zipfile
from collections import Counter
from datetime import date, timedelta

sys.path[:0] = ["/tmp/gen", "/mnt/sf/odoo_ai_skillforge/tools"]
import cheapest  # noqa: E402


def told(n):
    return (date(2030, 1, 1) + timedelta(days=int(n))).isoformat()


def asked(data, best):
    """What an AI would have to give to the tool."""
    needs = [{"item": data["products"][0]["code"], "quantity": a["demand"], "day": told(a["deadline"])} for a in best["allocations"] if a["accepted"]]
    made, starts = {b["product_code"]: {c["component_code"]: c["quantity"] for c in b["components"]} for b in data["boms"]}, {}
    ways = [{"item": p["code"], "name": f"{v['partner_ref']} {p['code']}", "supplier": v["partner_ref"], "price": v["price"], "least": v["min_qty"],
             "most": v["max_qty"], "day": told(v["delay"])} for p in data["products"] for v in p["vendor_info"]]
    # Made for each day on which something is needed, from what is asked for to the parts of the parts.
    todo = [(n["item"], n["day"]) for n in needs]
    for item, day in todo:
        for c in data["workcenters"]:
            if c["product_code"] == item and item in made and (item, day, c["code"]) not in starts:
                start = (date.fromisoformat(day) - timedelta(days=int(c["lead_days"]))).isoformat()
                starts[item, day, c["code"]] = start
                if start < told(0):
                    continue
                ways.append({"item": item, "name": f"{c['code']} {day}", "price": c["unit_cost"], "uses": made[item], "starts": start, "day": day,
                             "takes": {c["code"]: c["time_per_unit_minutes"]}})
                todo += [(part, start) for part in made[item] if part in made]
    margin = next(float(p["value"]) for p in data["system_parameters"] if p["key"] == "erp_bench.min_margin_percent")
    stock = Counter()
    for s in data["stock_levels"]:
        stock[s["product_code"]] += s["quantity"]
    return {"needs": needs, "ways": ways, "stock": stock, "limits": {c["code"]: c["capacity_minutes"] for c in data["workcenters"]},
            "worth": {needs[0]["item"]: data["products"][0]["list_price"] * (1 - margin / 100)},
            "fewest": best["objective_kind"] == "vendor_consolidation"}


def main(path):
    count, slow = Counter(), []
    with zipfile.ZipFile(path) as archive:
        for name in sorted(n for n in archive.namelist() if n.endswith("solution/optimal_plan.json")):
            best = json.loads(archive.read(name))
            data = json.loads(archive.read(name.replace("solution/optimal_plan", "environment/scenario_data")))
            kind, task = best["objective_kind"], data["scenario_number"]
            if kind not in ("min_new_spend", "vendor_consolidation") or data["existing_purchase_orders"] or data["existing_manufacturing_orders"]:
                count[f"left out {kind}"] += 1
                continue
            began = time.monotonic()
            try:
                given = asked(data, best)
                found = cheapest.plan(**given)
            except cheapest.NoPlan as err:
                count[f"{kind} no plan"] += 1
                print(task, kind, err)
                continue
            slow.append(time.monotonic() - began)
            supplier = {w["name"]: w.get("supplier") for w in given["ways"]}
            got = len({supplier[s["name"]] for s in found["steps"]} - {None}) if given["fewest"] else found["cost"]
            # Cheaper than the right answer would be a mistake too: a limit that was not respected.
            good = abs(got - best["objective_value"]) < 0.06
            count[f"{kind} {'same' if good else 'better' if got < best['objective_value'] else 'worse'}"] += 1
            count["not proven"] += not found["best"]
            if not good:
                print(task, kind, got, best["objective_value"])
    print(dict(count), f"slowest {max(slow):.1f} s, all {sum(slow):.1f} s")


if __name__ == "__main__":
    main(*sys.argv[1:])
