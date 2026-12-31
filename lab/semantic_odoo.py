"""Run in two separate Odoo shell processes on a fresh disposable forge database."""

import json
import re
from pathlib import Path
from odoo.addons.odoo_ai_skillforge.tools import program

if not __debug__ or env.cr.dbname != "forge" or not Path("/tmp/skillforge-disposable").exists():
    raise RuntimeError("Requires assertions and a disposable forge database")
actor = env(user=env.ref("base.user_admin"), su=False, context=dict(env.context, tracking_disable=True))
chat = actor["skillforge.chat"]
kinds = [
    ("res.partner", "city", "Actualiza el contacto #{} ciudad a «Vigo {}»", "Vigo {}"),
    (
        "res.partner",
        "email",
        "Modifica el contacto #{} correo electrónico a «demo{}@example.invalid»",
        "demo{}@example.invalid",
    ),
    ("sale.order", "client_order_ref", "Cambia el pedido #{} referencia a «Cliente {}»", "Cliente {}"),
    ("product.template", "list_price", "Establece el producto #{} precio de venta a {}", None),
    ("res.partner", "phone", "Actualiza el contacto #{} teléfono a «555{}»", "555{}"),
]


def fixture(i, n):
    model, field, template, value = kinds[i % 5]
    values = {"partner_id": actor.user.partner_id.id} if model == "sale.order" else {"name": f"Demo {n}"}
    record = actor[model].create(values)
    step = {"model": model, "id": record.id, "values": {field: value.format(n) if value else n}}
    return record, field, step, template.format(record.id, n)


def train():
    params = env["ir.config_parameter"].sudo()
    params.set_str("skillforge.ai_url", "https://example.invalid/v1")
    params.set_str("skillforge.ai_model", "unused")
    for i in range(5):
        for n in [2, 2000, 300, 400, 500, 600]:
            record, field, step, text = fixture(i, n)
            result, op = actor["skillforge.tools"]._call("procedure", {"text": text, "steps": [step]})
            assert op and op.sudo().state == "waiting", (text, result)
            op.action_accept()
            assert op.sudo().state == "done" and record[field] == step["values"][field], text
    env.cr.commit()
    print("TRAINED", flush=True)


def rows(source):
    return [json.loads(s) for s in Path("/tmp/" + source + ".jsonl").read_text().splitlines()]


def pattern(row):
    parsed = program.parse(row["text"] or "")
    return parsed[0] if parsed else None


def evaluate():
    seen = {pattern(row) for row in rows("phrases")}
    sources = ["deepseek-holdout", "glm-holdout"]
    if Path("/tmp/deepseek-confirm.jsonl").exists():
        seen.update(pattern(row) for prior in sources for row in rows(prior))
        sources = ["deepseek-confirm", "glm-confirm"]
    for source in sources:
        for i, row in enumerate(rows(source)):
            n = int(re.search(r"#([0-9]+)", row["original"])[1])
            record, field, step, text = fixture(i, n)
            assert text.replace(f"#{record.id}", f"#{n}", 1) == row["original"]
            request = re.sub(rf"#{n}\b", f"#{record.id}", row["text"] or "")
            before = record[field]
            card = chat.say(None, request) if request else {}
            status = "abstain"
            assert record[field] == before
            if card.get("waiting"):
                op = env["skillforge.operation"].browse(card["waiting"])
                status = "wrong"
                if len(op) == 1 and op.procedure_reused and op.arguments["steps"] == [step]:
                    chat.decide(card["id"], card["waiting"], True)
                    env.invalidate_all()
                    if op.state == "done" and record[field] == step["values"][field]:
                        status = "correct"
            key = pattern(row)
            print(
                "RESULT",
                json.dumps(
                    dict(source=source, index=i, status=status, novel=bool(key and key not in seen))
                ),
                flush=True,
            )
            seen.add(key)
    env.cr.rollback()


if env["skillforge.operation"].search_count([("tool", "=", "procedure")]):
    evaluate()
else:
    train()
