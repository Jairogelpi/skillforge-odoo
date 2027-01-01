"""INV-02 inside a disposable Odoo: the real chat learns each family, then 30 new cases run without AI.

The reviewer approves only what is equal to the result of the ORM solution. Nothing is committed.
Needs AI_GATEWAY_API_KEY in the environment only. See flow_bench.py.
"""

import dataclasses
import importlib
import json
import os
import random
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from odoo.addons.odoo_ai_skillforge.tools import llm_client, values
from odoo.addons.odoo_ai_skillforge.tools.acting import Acting, working
from odoo.addons.odoo_ai_skillforge.models.skillforge_operation import RehearsalError

sys.path.insert(0, "/mnt/lab")
if env.cr.dbname != "forge" or not Path("/tmp/skillforge-disposable").exists():
    raise RuntimeError("Requires a disposable forge database")
SPEC = json.loads(os.environ["FLOW_BENCH"])
KEY = os.environ["AI_GATEWAY_API_KEY"]
module = importlib.import_module(SPEC["module"])
TRAIN, TEST = SPEC.get("train", 6), SPEC.get("test", 30)
KEEP = {
    "res.partner": "name city street email phone comment ref function parent_id",
    "sale.order": "partner_id client_order_ref state validity_date user_id team_id",
    "sale.order.line": "order_id product_id product_uom_qty price_unit discount",
    "purchase.order": "partner_id partner_ref origin state",
    "purchase.order.line": "order_id product_id product_qty price_unit",
    "crm.lead": "name partner_id expected_revenue priority date_deadline team_id user_id stage_id",
    "account.move": "partner_id move_type ref state invoice_date",
    "account.move.line": "move_id product_id quantity price_unit",
    "product.template": "name list_price default_code categ_id",
    "product.supplierinfo": "partner_id product_tmpl_id price",
    "mail.activity": "res_model res_id summary date_deadline user_id",
}
IGNORED = {"write_date", "date_order", "access_token", "last_seen", "name"}
params = env["ir.config_parameter"].sudo()
params.set_str("skillforge.ai_url", "https://ai-gateway.vercel.sh/v1")
params.set_str("skillforge.ai_model", SPEC["model"])
params.set_str("skillforge.ai_quick_model", "")
actor = env(user=env.ref("base.user_admin"), su=False, context=dict(env.context, tracking_disable=True, lang="es_ES" if env["res.lang"]._lang_get("es_ES") else "en_US"))
spent = Counter()
send = llm_client._send


def paid(provider, path, method="POST", **kw):
    kw["json"] = {**kw["json"], "max_tokens": 9000, **({"reasoning_effort": SPEC["effort"]} if SPEC.get("effort") else {}), "providerOptions": {"gateway": {"only": ["token-pass"]}}}
    for attempt in range(6):
        started = time.monotonic()
        try:
            data = send(dataclasses.replace(provider, api_key=KEY), path, method, **kw)
        except llm_client.LlmError as err:
            if err.problem not in ("busy", "unreachable") and err.status < 500 or attempt == 5:
                raise
            time.sleep(5 * 2**attempt)
            continue
        spent["calls"] += 1
        spent["seconds"] += time.monotonic() - started
        spent["out"] += (data.get("usage") or {}).get("completion_tokens") or 0
        spent["usd"] += float((data.get("usage") or {}).get("cost") or 0)
        return data


def fingerprint(rows):
    """What changed, without the numbers of the new records."""
    rows = [r for r in rows if values.is_worth_telling(env[r["model"]])]
    new = {(r["model"], r["id"]) for r in rows if r["kind"] == "created"}
    out = []
    for r in rows:
        model, told = env[r["model"]], {}
        for name, value in r["after"].items():
            field = model._fields[name]
            if (field.inherited or not field.store) and r["kind"] == "changed":
                continue
            if name in IGNORED and r["kind"] == "changed" and not (name == "name" and r["model"] != "sale.order"):
                continue
            if r["kind"] == "created" and name not in KEEP.get(r["model"], "").split():
                continue
            if field.type in ("one2many", "many2many", "datetime"):
                continue
            if field.type == "many2one" and (field.comodel_name, value) in new:
                value = "new"
            told[name] = round(value, 4) if isinstance(value, float) else value
        if told or r["kind"] != "changed":
            out.append(json.dumps([r["kind"], r["model"], None if r["kind"] == "created" else r["id"], told], sort_keys=True, default=str))
    return sorted(out)


def expected(solution):
    acting = Acting(source="gold", rehearsal=True, trial=True)
    out = []
    try:
        with env.cr.savepoint():
            with working(actor, acting):
                solution()
                env.flush_all()
            out = fingerprint(values.seal_rows(actor, acting.rows))
            raise RehearsalError
    except RehearsalError:
        env.invalidate_all()
    return out


def judge(op, solution):
    """Accept it for real, compare everything that changed, and leave no trace of that."""
    wanted, got = expected(solution), None
    try:
        with env.cr.savepoint():
            for one in op.sorted("id"):
                one.action_accept()
            told = op.sudo().mapped("state") + op.sudo().mapped("problem")
            if set(op.sudo().mapped("state")) == {"done"}:
                got = fingerprint([dict(model=r.res_model, id=r.res_id, kind=r.kind, after=r.after or {}) for r in op.sudo().row_ids.sorted("id")])
            raise RehearsalError
    except RehearsalError:
        env.invalidate_all()
    return got == wanted and bool(wanted), {"wanted": wanted[:6], "got": (got or told)[:6], "done": got is not None}


def family(make):
    row = Counter(family=0)
    if SPEC.get("check"):
        # Only that the reference solutions work. The system is not asked anything.
        made = [make(module.World(actor, random.Random(f"check{i}"), i)) for i in range(12)]
        effects = [expected(solution) for _, solution in made]
        return {"family": make.__name__, "empty": sum(not e for e in effects), "text": made[0][0], "first": effects[0][:3]}
    notes = []
    rng = random.Random(f"{SPEC['seed']}{make.__name__}")
    chats = actor["skillforge.chat"]
    for turn in range(TRAIN):
        text, solution = make(module.World(actor, rng, turn + 1))
        before = spent["calls"], spent["usd"]
        card = chats.say(None, text)
        steps = 0
        while card["working"] and card["entries"][-1]["kind"] != "failed" and steps < 16:
            card = chats.step(card["id"])
            steps += 1
        op = actor["skillforge.operation"].search([("chat_id", "=", card["id"]), ("state", "=", "waiting")])
        free = spent["calls"] == before[0]
        good, why = judge(op, solution) if op else (False, {"said": [str(e.get("text") or e.get("kind"))[:400] for e in card["entries"][-3:]]})
        if op:
            for one in op.sorted("id"):
                one.action_accept() if good else one.action_refuse()
            op = op[:1]
        row["taught_free" if free else "taught_ai"] += 1
        row["taught_good"] += good
        row["taught_flow"] += bool(op) and op.sudo().tool == "flow"
        notes.append(dict(turn=turn, good=good, free=free, tool=op.sudo().tool if op else None, calls=spent["calls"] - before[0],
                          usd=round(spent["usd"] - before[1], 6), **({} if good else {"why": why, "text": text}),
                          errors=[a["content"][:300] for m in chats.browse(card["id"]).sudo().messages if m["role"] == "tool"
                                  for a in m["answers"] if a.get("failed") or '"ok": false' in a["content"] or '"error"' in a["content"]],
                          **({"flow": op.sudo().arguments.get("flow")} if op and op.sudo().tool == "flow" and not free else {}),
                          agreed=len((op.sudo().flow_meta or {}).get("agreed", {})) if op else 0))
    used = spent["calls"]
    for turn in range(TEST):
        try:
            with env.cr.savepoint():
                text, solution = make(module.World(actor, rng, 100 + turn))
                started = time.monotonic()
                card = chats.say(None, text)
                row["ms"] += int(1000 * (time.monotonic() - started))
                op = actor["skillforge.operation"].browse(card["waiting"] or [])
                if not op:
                    row["passed_on"] += 1
                else:
                    good, why = judge(op, solution)
                    row["right" if good else "wrong" if why["done"] else "not_done"] += 1
                    if not good:
                        notes.append(dict(test=turn, text=text, why=why))
                raise RehearsalError
        except RehearsalError:
            env.invalidate_all()
    assert spent["calls"] == used
    return {"family": make.__name__, **{k: v for k, v in row.items() if k != "family"}, "notes": notes}


with patch.object(llm_client, "_send", side_effect=paid):
    for make in module.FAMILIES:
        if SPEC.get("only") and make.__name__ not in SPEC["only"]:
            continue
        spent.clear()
        try:
            with env.cr.savepoint():
                result = family(make)
                raise RehearsalError
        except RehearsalError:
            pass
        except Exception:
            result = {"family": make.__name__, "error": traceback.format_exc()[-1500:]}
        env.invalidate_all()
        print("ROW " + json.dumps({**result, "calls": spent["calls"], "usd": round(spent["usd"], 6), "llm_s": round(spent["seconds"]), "out": spent["out"]}, ensure_ascii=False, default=str), flush=True)
env.cr.rollback()
