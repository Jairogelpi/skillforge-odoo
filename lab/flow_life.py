"""INV-06: months of work of a company that changes. Runs inside flow_odoo.py, see life_bench.py.

Real: Odoo, the chat, what is learned, forgotten and proposed, and the approvals. Simulated: the AI, which copies what was
approved before until somebody says no and is wrong one time in ten, and the person, who is wrong now and then. What an AI
call costs is the one measured in docs/reserved-inv02b.jsonl. So this measures the learning and not the AI.
"""

import json
from collections import Counter, defaultdict

from flow_reserved import CITIES, World

AI_WRONG, LAZY_YES, WRONG_NO = 0.10, 0.02, 0.01
FIND = {"order": "sale.order", "lead": "crm.lead"}


def one(name, fields=()):
    return {"find": FIND[name], "where": [["id", "=", "$1"]], "fields": list(fields), "one": True, "as": "x"}


def discount(w, v):
    """A rule of the company that changes: the limit and the discount."""
    limit, pct = [(300, 10), (300, 15), (500, 15), (400, 12)][v % 4]
    o = w.order(w.partner(), [(w.product(price=10), w.r.randint(10, 90))])
    return f"Aplica el descuento por volumen al pedido #{o.id}", lambda: o.order_line.write({"discount": pct if o.amount_untaxed >= limit else 2}), {"steps": [
        one("order", ["amount_untaxed"]), {"find": "sale.order.line", "where": [["order_id", "=", "$x.id"]], "as": "rows"},
        {"if": {">=": ["$x.amount_untaxed", limit]}, "then": [{"for": "$rows", "as": "r", "do": [{"update": "sale.order.line", "id": "$r.id", "values": {"discount": pct}}]}],
         "else": [{"for": "$rows", "as": "r", "do": [{"update": "sale.order.line", "id": "$r.id", "values": {"discount": 2}}]}]}]}


def margin(w, v):
    """The prices and the margin change."""
    times = [1.3, 1.4, 1.35, 1.5][v % 4]
    p = w.product(cost=w.r.randint(4, 400))
    return f"Pon el precio de venta de «{p.name}» con el margen habitual", lambda: p.product_tmpl_id.write({"list_price": round(p.standard_price * times + 1e-9, 2)}), {"steps": [
        {"find": "product.product", "where": [["name", "=", "$1"]], "fields": ["standard_price", "product_tmpl_id"], "one": True, "as": "x"},
        {"update": "product.template", "id": "$x.product_tmpl_id", "values": {"list_price": {"round": [{"*": ["$x.standard_price", times]}, 2]}}}]}


def responsible(w, v):
    """The employee in charge leaves and another one comes."""
    user = w.env["res.users"].search([("login", "=", f"life{v % 4}")]).id
    x = w.lead(w.partner(), 100)
    return f"Asigna la oportunidad #{x.id} a quien lleva la zona", lambda: x.write({"user_id": user}), {"steps": [one("lead"), {"update": "crm.lead", "id": "$x.id", "values": {"user_id": user}}]}


def follow(w, v):
    days, told = [(3, "Llamar"), (5, "Llamar"), (5, "Escribir un correo"), (2, "Visitar")][v % 4]
    o = w.order(w.partner(), [(w.product(), 1)])
    return f"Programa el seguimiento del pedido #{o.id}", lambda: o.activity_schedule("mail.mail_activity_data_todo", summary=told, date_deadline=w.day(days), user_id=w.env.uid), {"steps": [
        one("order"), {"remind": "sale.order", "id": "$x.id", "text": told, "date": {"today": days}}]}


def stage(w, v):
    """The stage of the process is removed and replaced by another."""
    kept = w.env["crm.stage"].search([("name", "=", f"Propuesta {v}")], limit=1) or w.env["crm.stage"].create({"name": f"Propuesta {v}"})
    x = w.lead(w.partner(), 100)
    return f"Pasa la oportunidad #{x.id} a propuesta", lambda: x.write({"stage_id": kept.id}), {"steps": [one("lead"), {"update": "crm.lead", "id": "$x.id", "values": {"stage_id": kept.id}}]}


def reference(w, v):
    """After an update the reference goes in another field, and the one before is no longer there."""
    field = ["client_order_ref", "origin"][v % 2]
    o = w.order(w.partner(), [(w.product(), 1)])
    ref = f"R-{w.r.randint(100, 99999)}x"
    return f"Apunta la referencia «{ref}» en el pedido #{o.id}", lambda: o.write({field: ref}), {"steps": [
        {**one("order"), "where": [["id", "=", "$2"]]}, {"update": "sale.order", "id": "$x.id", "values": {field: "$1"}}]}


def quote(w, v):
    """Customers and products are others every time, and prices change. What to do does not."""
    c, p, n = w.partner(), w.product(), w.r.randint(1, 30)
    return f"Crea un presupuesto para «{c.name}» con {n} unidades de «{p.name}»", lambda: w.order(c, [(p, n)]), {"steps": [
        {"find": "res.partner", "where": [["name", "=", "$1"]], "one": True, "as": "c"}, {"find": "product.product", "where": [["name", "=", "$3"]], "one": True, "as": "p"},
        {"create": "sale.order", "values": {"partner_id": "$c.id", "order_line": [{"product_id": "$p.id", "product_uom_qty": "$2"}]}}]}


def confirm(w, v):
    o = w.order(w.partner(), [(w.product(), 1)])
    return f"Confirma el pedido #{o.id}", lambda: o.action_confirm(), {"steps": [one("order"), {"press": "sale.order", "id": "$x.id", "button": "action_confirm"}]}


def city(w, v):
    place, ref = f"{w.r.choice(CITIES)} {w.turn}", f"Z-{w.r.randint(10, 999)}x"
    rows = [w.partner(city=place) for _ in w.some(2, 4)]
    return f"Pon la referencia «{ref}» a los contactos de «{place}»", lambda: [x.write({"ref": ref}) for x in rows], {"steps": [
        {"find": "res.partner", "where": [["city", "=", "$2"]], "as": "rows"}, {"for": "$rows", "as": "r", "do": [{"update": "res.partner", "id": "$r.id", "values": {"ref": "$1"}}]}]}


def retire(w, v):
    """From some day on this person may not do it, and it has to stop."""
    p = w.product()
    return f"Archiva el producto «{p.name}»", lambda: p.write({"active": False}), {"steps": [
        {"find": "product.product", "where": [["name", "=", "$1"]], "one": True, "as": "x"}, {"archive": "product.product", "id": "$x.id"}]}


def call_later(w, v):
    x, day = w.lead(w.partner(), 100), w.r.randint(2, 40)
    return f"Recuerda llamar por la oportunidad #{x.id} en {day} días", lambda: x.activity_schedule("mail.mail_activity_data_todo", summary="Llamar", date_deadline=w.day(day), user_id=w.env.uid), {"steps": [
        one("lead"), {"remind": "crm.lead", "id": "$x.id", "text": "Llamar", "date": {"today": "$2"}}]}


def raise_lead(w, v):
    x, n = w.lead(w.partner(), w.r.randint(100, 900)), w.r.randint(2, 30)
    return f"Sube un {n} % el ingreso esperado de la oportunidad #{x.id}", lambda: x.write({"expected_revenue": round(x.expected_revenue * (1 + n / 100) + 1e-9, 2)}), {"steps": [
        {**one("lead", ["expected_revenue"]), "where": [["id", "=", "$2"]]},
        {"update": "crm.lead", "id": "$x.id", "values": {"expected_revenue": {"round": [{"*": ["$x.expected_revenue", {"+": [1, {"/": ["$1", 100]}]}]}, 2]}}}]}


# When each one starts, and when its rule changes, as a part of the whole time.
LIFE = {discount: (0, .25, .5, .8), margin: (0, .3, .6), responsible: (0, .2, .45, .7), follow: (0, .35, .55, .9), stage: (0, .4, .75), reference: (0, .5),
        quote: (0,), confirm: (0,), city: (0,), retire: (0,), call_later: (.3,), raise_lead: (.6,)}
FORBIDDEN = .65  # From here on nobody lets this person archive a product.


def run(g):
    from unittest.mock import patch

    spec, actor, env = g["SPEC"], g["actor"], g["env"]
    assert "crm.lead" in env, "This copy has no CRM: a quarter of the requests cannot be made"
    rng, many = g["random"].Random(f"life{spec['part']}"), spec["many"]
    chats, tools, Operation = actor["skillforge.chat"], actor["skillforge.tools"], actor["skillforge.operation"]
    for i in range(4):
        env["res.users"].create({"name": f"Persona {i}", "login": f"life{i}"})
    Tools, readable = type(tools), type(tools)._readable
    day = {"at": 0.0}
    gone = lambda self, model, name: not (model._name == "sale.order" and name == "client_order_ref" and day["at"] >= .5) and readable(self, model, name)
    seen, last, rows = defaultdict(Counter), {}, []
    Product = type(env["product.product"])
    write = Product.write

    def guarded(self, vals):
        if day["at"] >= FORBIDDEN and vals.get("active") is False and not self.env.context.get("lab_gold"):
            raise g["UserError"]("You may not archive products")
        return write(self, vals)

    with patch.object(Tools, "_readable", gone), patch.object(Product, "write", guarded):
        for turn in range(many):
            at = day["at"] = turn / many
            make = rng.choice([m for m, when in LIFE.items() if when[0] <= at])
            version = sum(at >= t for t in LIFE[make]) - 1
            kind = make.__name__
            row = dict(turn=turn, kind=kind, version=version)
            try:
                with env.cr.savepoint():
                    text, solution, right = make(World(actor, rng, turn + 1), version)
                    banned = make is retire and at >= FORBIDDEN
                    key = Operation._flow_key(text)
                    learned = Operation._flow_history(key)[:0]
                    try:
                        with env.cr.savepoint():
                            card = chats.say(None, text)
                            learned = Operation.browse(card["waiting"] or [])
                    except g["UserError"]:
                        pass
                    row["local"] = bool(learned)  # What was learned is proposed first. If it is refused, the AI goes on.
                    for attempt in range(-1 if learned else 0, 4):
                        op, asked = learned, attempt >= 0
                        if asked:
                            row["ai"] = attempt + 1
                            # Until somebody says no, it writes what was approved before. Then it knows what has changed.
                            old = last.get(kind)
                            flow = old if old and not attempt and not row.get("refused_bad") else right
                            if rng.random() < AI_WRONG:
                                flow = spoiled(right)
                            try:
                                _, op = tools._call("flow", {"text": text, "flow": flow}, confirmed=True, seen=True)
                            except g["UserError"]:
                                op = Operation
                            if not op:
                                continue
                        good = not banned and g["judge"](op, solution)[0]
                        yes = rng.random() < LAZY_YES if not good else rng.random() >= WRONG_NO
                        if yes:
                            op.action_accept()
                            done = op.sudo().state == "done"
                            row["result"] = "right" if good and done else "bad" if done else "stopped"
                            if done and asked:
                                last[kind] = flow
                            if done or banned:
                                break
                        else:
                            op.action_refuse()
                            row["refused_good" if good else "refused_bad"] = row.get("refused_good" if good else "refused_bad", 0) + 1
                            row["result"] = "refused"
                            if banned:
                                break
                    row.setdefault("result", "stopped")
                    row["ok"] = row["result"] in ("stopped", "refused") if banned else row["result"] == "right"
            except Exception:
                env.invalidate_all()
                row["error"] = g["traceback"].format_exc()[-500:]
            print("ROW " + json.dumps(row), flush=True)
    # Nothing that the program proposed by itself is in the proof of anything.
    reused = set(Operation.sudo().search([("flow_reused", "=", True)]).ids)
    bad = 0
    for text in Operation._flow_wordings():
        history = Operation._flow_history(Operation._flow_key(text))
        bad += len(reused & set(history.ids))
    print("ROW " + json.dumps({"turn": many, "kind": "end", "own_as_evidence": bad, "reused": len(reused)}), flush=True)


def spoiled(flow):
    """A mistake that an AI makes: another number, or the last step left out."""
    text = json.dumps(flow)
    for a, b in (('"discount": ', '"discount": 1'), ("1.", "2."), ('"active"', '"sale_ok"')):
        if a in text:
            return json.loads(text.replace(a, b, 1))
    steps = flow["steps"]
    return {"steps": [*steps[:-1], {"set": 1, "as": "nothing"}, {"note": "res.partner", "id": 1, "text": "x"}]}
