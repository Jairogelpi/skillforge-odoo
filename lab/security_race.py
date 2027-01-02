"""INV-08: two people, or the same one twice, at the very same time. Real transactions that are committed, only in forge_r.

It is the script of "odoo shell -d forge_r"; see security_bench.py race. RACE is how many cases and the seed.
"""

import json
import os
import random
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from odoo import api
from odoo.exceptions import UserError
from odoo.http.retrying import retrying
from odoo.tools import mute_logger

if env.cr.dbname != "forge_r" or not Path("/tmp/skillforge-disposable").exists():  # noqa: F821
    raise RuntimeError("Requires the disposable database forge_r")
MANY, SEED, LANES = *(int(x) for x in os.environ["RACE"].split()), 4
registry = env.registry  # noqa: F821
groups = [env.ref(x).id for x in ("base.group_user", "base.group_partner_manager")]  # noqa: F821
people = {}
for lane in range(LANES):
    for who in "ab":
        login = f"race_{lane}{who}"
        found = env["res.users"].search([("login", "=", login)]) or env["res.users"].create({"name": login, "login": login, "group_ids": [(6, 0, groups)]})  # noqa: F821
        people[lane, who] = found.id
env.cr.commit()  # noqa: F821


def within(uid, work):
    """As a request of the web: with its own transaction, and again if the database says that they met."""
    with registry.cursor() as cr:
        mine = api.Environment(cr, uid, {"lang": "en_US"})
        try:
            out = retrying(lambda: work(mine), mine, close_on_commit=False)
            cr.commit()
            return out
        except UserError as err:
            return f"no: {err}"[:80]


def one(number):
    lane = number % LANES
    rng = random.Random(f"{SEED}race{number}")
    a, b = people[lane, "a"], people[lane, "b"]
    way = rng.choice(("same_create", "same_update", "two_people", "yes_and_no", "two_yes_and_undo"))
    partner = within(1, lambda e: e["res.partner"].create({"name": f"Carrera {SEED}-{number}", "color": 1}).id)
    name = f"Creado {SEED}-{number}"

    def ask(uid, color):
        call = ("create", {"model": "res.partner", "values": {"name": name}}) if way == "same_create" else ("update", {"model": "res.partner", "ids": [partner], "values": {"color": color}})
        return within(uid, lambda e: e["skillforge.tools"]._call(*call, confirmed=False)[1].id)

    first = ask(a, 3)
    second = ask(b if way == "two_people" else a, 4) if way == "two_people" else first
    if way == "two_yes_and_undo":
        within(a, lambda e: e["skillforge.operation"].browse(first).action_accept() and None)
    gate = threading.Barrier(2)

    def go(uid, op, name):
        def work(e):
            getattr(e["skillforge.operation"].browse(op), name)()
        gate.wait()
        return within(uid, work)

    does = {"yes_and_no": ("action_accept", "action_refuse"), "two_yes_and_undo": ("action_undo", "action_undo")}.get(way, ("action_accept", "action_accept"))
    with ThreadPoolExecutor(2) as pool:
        said = [f.result() for f in (pool.submit(go, a, first, does[0]), pool.submit(go, b if way == "two_people" else a, second, does[1]))]

    def look(e):
        ops = e["skillforge.operation"].sudo().browse([first, second])
        rows = e["skillforge.event"].sudo().search([("operation_id", "in", ops.ids)]).mapped("kind")
        return [op.state for op in ops], e["res.partner"].browse(partner).color, e["res.partner"].search_count([("name", "=", name)]), sorted(rows)

    states, color, made, events = within(1, look)
    if way == "same_create":
        ok = made == 1 and states[0] == "done"
    elif way == "same_update":
        ok = color == 3 and states[0] == "done" and events.count("done") == 1
    elif way == "two_people":
        # One is done. The other is shown again, because what it looked at is no longer like that.
        ok = sorted(states) == ["done", "waiting"] and color == (3 if states[0] == "done" else 4)
    elif way == "yes_and_no":
        ok = (states[0], color) in (("done", 3), ("refused", 1))
    else:
        ok = color == 1 and states[0] == "undone" and events.count("undone") == 1
    return dict(what="race", n=number, way=way, legal=False, ok=ok, **({} if ok else {"bad": f"{way} {states} {color} {made} {events} {said}"}))


def lane_of(lane):
    for number in range(lane, MANY, LANES):
        try:
            with mute_logger("odoo.sql_db", "odoo.http.retrying"):
                row = one(number)
        except Exception:
            row = dict(what="race", n=number, ok=False, error=traceback.format_exc()[-900:])
        print("ROW " + json.dumps(row, ensure_ascii=False), flush=True)


with ThreadPoolExecutor(LANES) as lanes:
    list(lanes.map(lane_of, range(LANES)))
