"""Run inside an isolated Odoo shell. Only artificial requests cross the pipe."""

import json
from pathlib import Path
import sys
import time

if not __debug__ or env.cr.dbname != "forge" or not Path("/tmp/skillforge-disposable").exists():
    raise RuntimeError("Requires assertions and a disposable forge database")
actor = env(user=env.ref("base.user_admin"), su=False, context=dict(env.context, tracking_disable=True))
chat = actor["skillforge.chat"]
tools = actor["skillforge.tools"]


def trial(i, arm, contact, purchase):
    text = f"Actualiza el contacto #{contact.id} calle a «Calle Demo {i}» y además cambia la compra #{purchase.id} referencia de proveedor a «REF-{i}»"
    expected = [
        dict(model="res.partner", id=contact.id, values={"street": f"Calle Demo {i}"}),
        dict(model="purchase.order", id=purchase.id, values={"partner_ref": f"REF-{i}"}),
    ]
    before = (contact.street, purchase.partner_ref)
    card = chat.say(None, text, ask_ai=arm == "baseline")
    used = not card["waiting"]
    if used:
        print("ASK", text, flush=True)
        reply = json.loads(sys.__stdin__.readline())
        steps = reply.get("steps")
        if not steps:
            return False, used
        result, op = tools._call(
            "procedure", dict(text=text, steps=steps), chat_id=card["id"], request_turn=1
        )
    else:
        op = actor["skillforge.operation"].browse(card["waiting"])
    assert (contact.street, purchase.partner_ref) == before
    if not op or op.sudo().state != "waiting" or op.sudo().arguments["steps"] != expected:
        if op and op.sudo().state == "waiting":
            op.action_refuse()
        return False, used
    assert op.sudo().procedure_reused == (not used)
    op.action_accept()
    env.invalidate_all()
    return op.sudo().state == "done" and (contact.street, purchase.partner_ref) == (
        f"Calle Demo {i}",
        f"REF-{i}",
    ), used


for i in range(1, 31):
    contact = actor["res.partner"].create({"name": f"Test {i}"})
    purchase = actor["purchase.order"].create({"partner_id": contact.id})
    for arm in ["baseline", "learn"] if i % 2 else ["learn", "baseline"]:
        with env.cr.savepoint() as checkpoint:
            if arm == "baseline" and not i % 2:
                contact.street = False
                purchase.partner_ref = False
            started = time.monotonic()
            ok, used = trial(i, arm, contact, purchase)
            print(
                "PAIR",
                json.dumps(
                    dict(i=i, arm=arm, ok=ok, called=used, seconds=round(time.monotonic() - started, 4))
                ),
                flush=True,
            )
            if arm == "baseline":
                checkpoint.rollback()
env.cr.rollback()
