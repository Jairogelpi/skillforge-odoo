"""INV-07: goals that need several learned requests. See goals_bench.py.

The program learns each request of SKILLS alone. Nobody teaches it any of the goals, nor that they can be put together.
"""

import json
import time
from pathlib import Path

from flow_reserved import CITIES, World

# What is asked, what it needs to exist already and what it leaves: (wording, uses, makes). The numbers of documents are order, purchase, invoice and lead.
SKILLS = {
    "person": ("Crea el contacto «{c}» en la ciudad «{city}»", "", "c"),
    "phone": ("Pon el teléfono «{tel}» al contacto «{c}»", "c", ""),
    "product": ("Crea el producto «{p}» con precio de venta {price}", "", "p"),
    "quote": ("Crea un presupuesto para «{c}» con {n} unidades de «{p}»", "c p", "order"),
    "line": ("Añade {m} unidades de «{q}» al pedido #{order}", "q order", ""),
    "ref": ("Pon la referencia de cliente «{ref}» en el pedido #{order}", "order", ""),
    "confirm": ("Confirma el pedido #{order}", "order", ""),
    "todo": ("Crea una actividad «{todo}» para hoy en el pedido #{order}", "order", ""),
    "opportunity": ("Crea la oportunidad «{title}» para «{c}» con un ingreso esperado de {revenue}", "c", "lead"),
    "urgent": ("Marca con prioridad muy alta la oportunidad #{lead}", "lead", ""),
    "buy": ("Crea una solicitud de compra a «{v}» con {k} unidades de «{p}»", "v p", "purchase"),
    "buyok": ("Confirma la compra #{purchase}", "purchase", ""),
    "bill": ("Crea una factura de cliente en borrador para «{c}» con {n} unidades de «{p}»", "c p", "invoice"),
    "post": ("Publica la factura #{invoice}", "invoice", ""),
}


def values(w):
    """New values for everything that a request can say."""
    return dict(c=w.name("Cliente"), v=w.name("Proveedor"), p=w.name("Artículo"), q=w.name("Accesorio"), city=w.r.choice(CITIES), tel=f"9{w.r.randint(10000000, 99999999)}",
                price=w.r.randint(101, 199), n=w.r.randint(2, 9), m=w.r.randint(11, 19), k=w.r.randint(21, 29), ref=f"REF-{w.r.randint(100, 999)}",
                todo=w.name("Llamar"), title=w.name("Proyecto"), revenue=w.r.randint(1000, 9000))


def before(w, names, s):
    """What the goal takes for granted: it uses it and none of its steps makes it. Something else like it is always there."""
    made = {SKILLS[name][2] for name in names}
    used = {what for name in names for what in SKILLS[name][1].split()} - made
    for what in sorted(used & {"c", "v"}):
        w.partner(name=s[what])
    for what in sorted(used & {"p", "q"}):
        w.product(name=s[what])
    other = w.partner(), w.product()
    w.order(other[0], [(other[1], 1)])
    if "order" in used:
        s["order"] = w.order(w.partner(), [(w.product(), 1)]).id
    if "purchase" in used:
        s["purchase"] = w.buy(w.partner(), [(w.product(), 1, 5.0)]).id
    if "invoice" in used:
        s["invoice"] = w.bill(w.partner(), [(w.product(), 1, 5.0)], invoice_date=w.day(0)).id
    if "lead" in used:
        s["lead"] = w.lead(w.partner(), 100).id


def do(env, name, s):
    """The same with the ORM."""
    def find(model, what):
        return env[model].search([("name", "=", s[what])]).ensure_one()

    def lines(field, amount="n"):
        return [(0, 0, {"product_id": find("product.product", "p").id, field: s[amount]})]

    if name == "person":
        env["res.partner"].create({"name": s["c"], "city": s["city"]})
    elif name == "phone":
        find("res.partner", "c").phone = s["tel"]
    elif name == "product":
        env["product.product"].create({"name": s["p"], "list_price": s["price"]})
    elif name == "quote":
        s["order"] = env["sale.order"].create({"partner_id": find("res.partner", "c").id, "order_line": lines("product_uom_qty")}).id
    elif name == "line":
        env["sale.order.line"].create({"order_id": s["order"], "product_id": find("product.product", "q").id, "product_uom_qty": s["m"]})
    elif name == "ref":
        env["sale.order"].browse(s["order"]).client_order_ref = s["ref"]
    elif name == "confirm":
        env["sale.order"].browse(s["order"]).action_confirm()
    elif name == "todo":
        env["sale.order"].browse(s["order"]).activity_schedule("mail.mail_activity_data_todo", summary=s["todo"], user_id=env.uid)
    elif name == "opportunity":
        s["lead"] = env["crm.lead"].create({"name": s["title"], "type": "opportunity", "partner_id": find("res.partner", "c").id, "expected_revenue": s["revenue"]}).id
    elif name == "urgent":
        env["crm.lead"].browse(s["lead"]).priority = "3"
    elif name == "buy":
        s["purchase"] = env["purchase.order"].create({"partner_id": find("res.partner", "v").id, "order_line": lines("product_qty", "k")}).id
    elif name == "buyok":
        env["purchase.order"].browse(s["purchase"]).button_confirm()
    elif name == "bill":
        s["invoice"] = env["account.move"].create({"move_type": "out_invoice", "partner_id": find("res.partner", "c").id, "invoice_line_ids": lines("quantity")}).id
    elif name == "post":
        env["account.move"].browse(s["invoice"]).action_post()


def make(names, wording):
    def one(w):
        s = values(w)
        before(w, names, s)
        text = wording.format(**s)
        return text, lambda: [do(w.env, name, run) for run in [dict(s)] for name in names]
    return one


def family(name):
    one = make([name], SKILLS[name][0])
    one.__name__ = name
    return one


FAMILIES = tuple(family(name) for name in SKILLS)


def run(g):
    """Each goal from the same start, until the chat ends. Everything is accepted, as somebody who trusts it would, and then compared."""
    spec, actor, env = g["SPEC"], g["actor"], g["env"]
    data = json.loads(Path(spec["goals"]).read_text(encoding="utf-8"))
    chats, tools = actor["skillforge.chat"], actor["skillforge.tools"]
    if spec["mode"] == "learned":
        for place, (name, flow) in enumerate(data["flows"].items()):
            rng = g["random"].Random(f"teach{name}")
            for turn in range(3):
                text, solution = make([name], SKILLS[name][0])(World(actor, rng, 9000 + 10 * place + turn))
                _, op = tools._call("flow", {"text": text, "flow": flow}, confirmed=True, seen=True)
                good, why = g["judge"](op, solution) if op else (False, _)
                assert good, f"{name} is not taught well: {text} {why}"
                op.action_accept()
        known = [text for text, _ in actor["skillforge.operation"]._flow_known()]
        assert len(known) == len(data["flows"]), f"Only {len(known)} requests are learned"
    else:
        env["ir.config_parameter"].sudo().set_bool("skillforge.no_saving", True)
    for goal in data["goals"][spec["part"] :: spec["parts"]]:
        g["spent"].clear()
        try:
            with env.cr.savepoint():
                text, solution = make(goal["steps"], goal["text"])(World(actor, g["random"].Random(f"{spec['seed']}{goal['id']}"), goal["id"]))
                wanted, began = g["expected"](solution), time.monotonic()
                card, steps = chats.say(None, text), 0
                while steps < 60:
                    if card["waiting"]:
                        card = chats.decide(card["id"], card["waiting"], True)
                    elif card["working"] and card["entries"][-1]["kind"] != "failed":
                        card, steps = chats.step(card["id"]), steps + 1
                    else:
                        break
                took = time.monotonic() - began
                ops = actor["skillforge.operation"].sudo().search([("chat_id", "=", card["id"]), ("state", "=", "done")], order="id")
                rows = [dict(model=r.res_model, id=r.res_id, kind=r.kind, after=r.after or {}) for r in ops.row_ids.sorted("id")]
                new = {(r["model"], r["id"]) for r in rows if r["kind"] == "created"}
                got = g["fingerprint"]([r for r in rows if r["kind"] == "created" or (r["model"], r["id"]) not in new])
                right = got == wanted and bool(wanted)
                row = dict(id=goal["id"], steps=goal["steps"], right=right, composed=len(ops) == 1 and ops.tool == "flow" and g["spent"]["calls"] <= 8 and steps == 1,
                           changes=len(ops), turns=steps, calls=g["spent"]["calls"], usd=round(g["spent"]["usd"], 6), ai_s=round(g["spent"]["seconds"], 1), s=round(took, 1),
                           **({} if right else {"text": text, "wanted": wanted[:8], "got": got[:8], "said": str(card["entries"][-1])[:400]}))
                raise g["RehearsalError"]
        except g["RehearsalError"]:
            env.invalidate_all()
        except Exception:
            row = dict(id=goal["id"], steps=goal["steps"], right=False, error=g["traceback"].format_exc()[-900:])
            env.invalidate_all()
        print("ROW " + json.dumps(row, ensure_ascii=False, default=str), flush=True)
