"""Whether tools/supply.py sees a wrong plan and is quiet with a right one. Without AI. Only in the disposable containers.

odoo shell -d sfbench_cN … < lab/supply_bench.py     PART=N/PARTS. REST=all is only the right plan of every task. Prints one JSON for each plan.
The right plan is the reference of a quarter of the development tasks of ERP-Bench. Then it is broken in several ways, one at a time,
and the scorer of ERP-Bench says whether what is broken matters.
"""

import json
import os
import zipfile
from datetime import timedelta

import full_bench as lab

from odoo.addons.odoo_ai_skillforge.tools import supply

assert env.cr.dbname.startswith(("sfbench_c", "sfbench_v"))  # noqa: F821
os.environ["SETUP_LOG_FILE"] = "/tmp/setup.log"
REST = os.environ.get("REST", "15")
part, parts = map(int, os.environ["PART"].split("/"))


def broken(docs):
    """(name, what to do). Each one changes only one document."""
    made = docs["mrp.production"].filtered(lambda o: o.state == "confirmed").sorted("date_start")
    bought = docs["purchase.order"].filtered(lambda o: o.state == "purchase")
    yield "right", lambda: None
    if bought:
        yield "late purchase", lambda: bought[-1].order_line.write({"date_planned": bought[-1].order_line[0].date_planned + timedelta(days=9)})
        yield "too much", lambda: bought[0].order_line[0].write({"product_qty": bought[0].order_line[0].product_qty * 2 + 5})
        yield "too little", lambda: bought[0].order_line[0].write({"product_qty": 1})
    if made:
        yield "early production", lambda: made[-1].write({"date_start": made[-1].date_start - timedelta(days=8)})
        yield "late production", lambda: made[-1].write({"date_start": made[-1].date_start + timedelta(days=9), "date_deadline": made[-1].date_deadline + timedelta(days=9)})


with zipfile.ZipFile(lab.ARCHIVE) as archive:
    folders = {int(n.split("/tasks/")[1][:4]): n[: -len("instruction.md")] for n in archive.namelist() if "/tasks/" in n and n.endswith("instruction.md")}
    for task in [t for t in sorted(folders) if REST == "all" or t % 20 == int(REST)][part::parts]:
        read = lambda name: archive.read(folders[task] + name).decode()
        conn, last = lab.Connection(env), {m: env[m].search([], order="id desc", limit=1).id or 0 for m in supply.MODELS}  # noqa: F821
        try:
            lab.seed(read, conn)
            lab.definitions(read("solution/solver.py").split("\nOptimalSolver(_connect())")[0])["OptimalSolver"](conn).execute_plan()
            env.flush_all()  # noqa: F821
            docs = {m: env[m].search([("id", ">", i), ("state", "!=", "cancel")]) for m, i in last.items()}  # noqa: F821
            for name, change in [("right", lambda: None)] if REST == "all" else broken(docs):
                with env.cr.savepoint() as sp:  # noqa: F821
                    try:
                        change()
                        env.flush_all()  # noqa: F821
                        facts = supply.misfits(env, {(m, i) for m, r in docs.items() for i in r.ids})  # noqa: F821
                        score = lab.verify(read, conn)
                        failed = [x["rule"] for rules in score["rules"]["by_dimension"].values() for x in rules if x["applicable"] and not x["passed"]]
                        row = dict(passed=score["passed"], failed=failed, facts=facts)
                    except Exception as err:
                        row = dict(error=f"{type(err).__name__}: {err}"[:200])
                    sp.rollback()
                env.invalidate_all()  # noqa: F821
                print("PLAN " + json.dumps(dict(task=task, plan=name, **row), ensure_ascii=False), flush=True)
        except Exception as err:
            print("PLAN " + json.dumps(dict(task=task, plan="setup", error=f"{type(err).__name__}: {err}"[:300])), flush=True)
        finally:
            env.cr.rollback()  # noqa: F821
            env.transaction.invalidate_ormcache("stable")  # noqa: F821
