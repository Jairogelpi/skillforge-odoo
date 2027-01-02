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

from odoo.exceptions import UserError

from odoo.addons.odoo_ai_skillforge.tools import llm_client, retell, values
from odoo.addons.odoo_ai_skillforge.tools.acting import Acting, working
from odoo.addons.odoo_ai_skillforge.models.skillforge_operation import RehearsalError

sys.path.insert(0, "/mnt/lab")
if env.cr.dbname not in ("forge", "forge_erp", *(f"forge_t{i}" for i in range(1, 6)), *(f"forge_{x}{i}" for x in "cgh" for i in range(6))) or not Path("/tmp/skillforge-disposable").exists():
    raise RuntimeError("Requires a disposable forge database")
SPEC = json.loads(os.environ["FLOW_BENCH"])
KEY = os.environ.get("AI_GATEWAY_API_KEY")
module = importlib.import_module(SPEC["module"])
if SPEC.get("transfer") or SPEC.get("written"):
    import transfer
if SPEC.get("prepare"):
    module.prepare(env)
    env.cr.commit()
    print("ROW {}", flush=True)
    sys.exit()
if SPEC.get("phrases"):
    sys.path.append("/mnt/sf/odoo_ai_skillforge/tools")
    import flow_phrases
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
    "stock.picking": "partner_id picking_type_id state origin scheduled_date location_id location_dest_id priority user_id",
    "stock.move": "product_id product_uom_qty picking_id location_id location_dest_id",
    "stock.warehouse.orderpoint": "product_id product_min_qty product_max_qty location_id",
    "stock.location": "name location_id usage",
    "stock.lot": "name product_id",
    "mrp.bom": "product_tmpl_id product_qty type code",
    "mrp.bom.line": "bom_id product_id product_qty",
    "mrp.production": "product_id product_qty bom_id state origin date_start priority user_id",
    "resource.resource": "name",
    "hr.employee": "name department_id job_id parent_id work_phone work_email mobile_phone coach_id",
    "hr.version": "employee_id department_id job_id job_title",
    "hr.department": "name manager_id parent_id",
    "hr.job": "name department_id no_of_recruitment",
    "project.project": "name partner_id user_id date_start date allocated_hours",
    "project.task": "name project_id partner_id user_ids stage_id state priority date_deadline allocated_hours tag_ids parent_id",
    "project.task.type": "name project_ids",
    "account.analytic.line": "name unit_amount project_id task_id employee_id date",
    "mail.activity": "res_model res_id summary date_deadline user_id",
}
if hasattr(module, "keep"):
    KEEP.update(module.keep(env.cr.dbname))
MIRRORED = {"active", "default_code", "barcode", "standard_price", "weight", "volume"}
# Odoo writes these on its own, with the time of the run.
IGNORED = {"last_modified_date", "last_modified_uid", "date_last_stage_update", "date_assign", "is_manually_modified", "write_date", "date_order", "access_token", "last_seen", "name"}
params = env["ir.config_parameter"].sudo()
params.set_str("skillforge.ai_url", "https://ai-gateway.vercel.sh/v1")
params.set_str("skillforge.ai_model", SPEC["model"])
params.set_str("skillforge.ai_quick_model", "")
if SPEC.get("transfer"):
    # Several processes share the database: a setting left open would make them wait for each other.
    env.cr.commit()
actor = env(user=env.ref("base.user_admin"), su=False, context=dict(env.context, tracking_disable=True, lang="es_ES" if env["res.lang"]._lang_get("es_ES") else "en_US"))
spent = Counter()
send = llm_client._send


def paid(provider, path, method="POST", **kw):
    kw["json"] = {**kw["json"], "max_tokens": 9000, **({"reasoning_effort": SPEC["effort"]} if SPEC.get("effort") else {}), **({} if SPEC.get("any_provider") else {"providerOptions": {"gateway": {"only": ["token-pass"]}}})}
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
        usage = data.get("usage") or {}
        spent["out"] += usage.get("completion_tokens") or 0
        spent["in"] += usage.get("prompt_tokens") or 0
        spent["cached"] += (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        spent["usd"] += float((data.get("usage") or {}).get("cost") or 0)
        return data


def one_variant(rows):
    """A product with one variant keeps these values in both places. They are told in the variant."""
    out, changed = [], {}
    for r in rows:
        if r["kind"] != "changed":
            out.append(r)
            continue
        template = env["product.template"].with_context(active_test=False).browse(r["id"]) if r["model"] == "product.template" else None
        for name, value in r["after"].items():
            where = (r["model"], r["id"])
            if template and name in MIRRORED and len(template.product_variant_ids) == 1:
                where = ("product.product", template.product_variant_ids.id)
            changed.setdefault(where, {})[name] = value
    return out + [dict(model=m, id=i, kind="changed", after=after) for (m, i), after in changed.items()]


def fingerprint(rows):
    """What changed, without the numbers of the new records."""
    rows = [r for r in rows if values.is_worth_telling(env[r["model"]])]
    new = {(r["model"], r["id"]) for r in rows if r["kind"] == "created"}
    rows = one_variant(rows)
    out = []
    for r in rows:
        model, told = env[r["model"]], {}
        after = r["after"]
        record = model.sudo().browse(r["id"]).exists()
        if r["kind"] == "created":
            # How it was left, also in what nobody mentioned: a default is the same as saying it.
            after = values.keep(record, KEEP.get(r["model"], "").split()) if record else {}
        for name, value in after.items():
            field = model._fields[name]
            if (field.inherited or not field.store) and r["kind"] == "changed":
                continue
            if name in IGNORED and r["kind"] == "changed" and not (name == "name" and r["model"] != "sale.order"):
                continue
            if r["kind"] == "created" and name not in KEEP.get(r["model"], "").split():
                continue
            if field.type == "one2many":
                continue
            if field.type == "datetime":
                # The reference and the system do not run in the same second.
                value = value and str(value)[:10]
            if field.type == "many2many":
                value = sorted("new" if (field.comodel_name, v) in new else str(v) for v in value or [])
            if field.type == "many2one" and (field.comodel_name, value) in new:
                value = "new"
            if field.type == "many2one_reference" and (after.get(field.model_field) or record[field.model_field], value) in new:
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


def worded(make, rng, row, notes):
    """INV-02C: the wordings of flow_phrases.py with new values, through the real chat. What the AI said of each is replayed."""
    data = json.loads(Path(SPEC["phrases"]).read_text(encoding="utf-8"))
    Operation, Ai = type(env["skillforge.operation"]), type(env["skillforge.ai"])
    chats, passed = actor["skillforge.chat"], {"text": "I pass", "calls": [], "stop": "done"}
    for turn, r in enumerate(r for r in data["rows"] if (r["module"], r["family"]) == (SPEC["module"], make.__name__)):
        said = {retell.WHICH: r.get("which"), retell.SAME: r.get("same")}

        def converse(ai, instructions, *args, **kw):
            return {**passed, "text": said[instructions] or ""} if instructions in said else passed

        try:
            with env.cr.savepoint(), patch.object(Operation, "_flow_wordings", lambda self, parts=False: data["learned"]), patch.object(Ai, "_converse", converse):
                text, solution = make(module.World(actor, rng, 200 + turn))
                card = chats.say(None, flow_phrases.fill(r["template"], text))
                if card["working"]:
                    card = chats.step(card["id"])
                op = actor["skillforge.operation"].browse(card["waiting"] or [])
                good, why = judge(op, solution) if op else (False, None)
                row[f"{r['gold']}/{'right' if good else 'wrong' if op and why['done'] else 'not_done' if op else 'passed_on'}"] += 1
                if op and not good or good and r["gold"] != "same":
                    notes.append(dict(phrase=r["template"], gold=r["gold"], text=text, why=why))
                raise RehearsalError
        except RehearsalError:
            env.invalidate_all()


def family(make):
    row = Counter(family=0)
    if SPEC.get("check"):
        # Only that the reference solutions work. The system is not asked anything.
        made = [make(module.World(actor, random.Random(f"check{i}"), i)) for i in range(12)]
        effects = [expected(solution) for _, solution in made]
        return {"family": make.__name__, "empty": sum(not e for e in effects), "texts": [text for text, _ in made], "first": effects[0][:6]}
    notes = []
    rng = random.Random(f"{SPEC['seed']}{make.__name__}")
    chats = actor["skillforge.chat"]
    if SPEC.get("written"):
        # The flow is already written: a regression of the engine, without AI.
        flow_of = json.loads(Path(SPEC["written"]).read_text(encoding="utf-8"))[f"{SPEC['module']}.{make.__name__}"]
        row["taught_good"] = len(transfer.teach(globals(), make, flow_of, notes))
    for turn in range(0 if SPEC.get("written") else TRAIN):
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
                          **({"flow": op.sudo()._flow_content()} if op and op.sudo()._flow_content() and not free else {}),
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
    if SPEC.get("phrases"):
        worded(make, rng, row, notes)
    assert spent["calls"] == used
    return {"family": make.__name__, **{k: v for k, v in row.items() if k != "family"}, "notes": notes}


with patch.object(llm_client, "_send", side_effect=paid):
    if SPEC.get("goals"):
        module.run(globals())
    for make in module.FAMILIES if not SPEC.get("goals") else ():
        if SPEC.get("only") and make.__name__ not in SPEC["only"]:
            continue
        spent.clear()
        try:
            with env.cr.savepoint():
                result = transfer.run(globals(), make) if SPEC.get("transfer") else family(make)
                raise RehearsalError
        except RehearsalError:
            pass
        except Exception:
            result = {"family": make.__name__, "error": traceback.format_exc()[-1500:]}
        env.invalidate_all()
        print("ROW " + json.dumps({**result, "calls": spent["calls"], "usd": round(spent["usd"], 6), "llm_s": round(spent["seconds"]), "out": spent["out"]}, ensure_ascii=False, default=str), flush=True)
env.cr.rollback()
