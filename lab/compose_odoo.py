"""Fifty distinct compositions of individually demonstrated field changes, disposable Odoo only."""

from itertools import product
import json
from pathlib import Path
import random

if not __debug__ or env.cr.dbname != "forge" or not Path("/tmp/skillforge-disposable").exists():
    raise RuntimeError("Requires assertions and a disposable forge database")
actor = env(user=env.ref("base.user_admin"), su=False, context=dict(env.context, tracking_disable=True))
chat = actor["skillforge.chat"]
catalog = {
    "res.partner": {
        "city": "contacto #{} ciudad",
        "email": "contacto #{} correo electrónico",
        "phone": "contacto #{} teléfono",
        "street": "contacto #{} calle",
    },
    "sale.order": {"client_order_ref": "pedido #{} referencia", "origin": "pedido de venta #{} origen"},
    "purchase.order": {
        "partner_ref": "compra #{} referencia de proveedor",
        "origin": "compra #{} origen",
    },
    "crm.lead": {"referred": "oportunidad #{} recomendado por"},
}


def make(model, name, n, partner=None):
    vals = {"partner_id": partner.id} if partner else {}
    if model in ("crm.lead", "res.partner"):
        vals["name"] = f"Demo {n}"
    record = actor[model].create(vals)
    value = {"email": f"a{n}@example.invalid", "phone": f"555{n}"}.get(name, f"Demo {name} {n}")
    text = (
        ("Actualiza la " if model in ("crm.lead", "purchase.order") else "Actualiza el ")
        + catalog[model][name].format(record.id)
        + f" a «{value}»"
    )
    return record, text, dict(model=model, id=record.id, values={name: value})


def run():
    partner = actor["res.partner"].create({"name": "Training"})
    for model, fields in catalog.items():
        for name in fields:
            for n in range(6):
                rec, text, step = make(model, name, n, partner if model != "res.partner" else None)
                result, op = actor["skillforge.tools"]._call("procedure", dict(text=text, steps=[step]))
                assert op and op.sudo().state == "waiting", (text, result)
                op.action_accept()
                assert op.sudo().state == "done" and rec[name] == step["values"][name], text
    candidates = [
        c
        for c in product(*(list(v) + ([None] if i else []) for i, v in enumerate(catalog.values())))
        if any(c[1:])
    ]
    rng = random.Random(31)
    for i, combo in enumerate(rng.sample(candidates, 50)):
        with env.cr.savepoint() as checkpoint:
            items = []
            for model, field in zip(catalog, combo, strict=True):
                if field:
                    items.append(make(model, field, 1000 + i, items[0][0] if items else None))
            rng.shuffle(items)
            before = [rec[next(iter(step["values"]))] for rec, _, step in items]
            card = chat.say(None, " y además ".join(t for _, t, _ in items))
            assert len(card["waiting"]) == 1, (combo, card)
            op = env["skillforge.operation"].browse(card["waiting"])
            assert op.procedure_reused and op.arguments["steps"] == [s for _, _, s in items]

            def actual():
                env.invalidate_all()
                return [rec[next(iter(step["values"]))] for rec, _, step in items]

            assert actual() == before
            chat.decide(card["id"], card["waiting"], True)
            assert (
                actual() == [next(iter(s["values"].values())) for _, _, s in items]
                and op.state == "done"
            )
            op.with_user(actor.user).action_undo()
            assert actual() == before
            print(
                "COMPOSED",
                json.dumps([s["model"] + "." + next(iter(s["values"])) for _, _, s in items]),
                flush=True,
            )
            # Undo is a negative learning signal. Isolate each case from the next one.
            checkpoint.rollback()


run()
env.cr.rollback()
