"""Replay the exact 36 cases of a reserve with the reference solutions only. SkillForge is never asked.

It shows defects of the test itself: a case with nothing to change, or a solution that does not do what the text says.
LITERAL holds a second solution, written from the text alone, for the families under suspicion.
"""

from pathlib import Path

exec(Path("/mnt/lab/flow_odoo.py").read_text(encoding="utf-8").split("def family(make)")[0])


def orders_of_city(w, text):
    name, customer, city = text.split("«")[1].split("»")[0], text.split("«")[2].split("»")[0], text.split("«")[3].split("»")[0]
    orders = w.env["sale.order"].search([("partner_id.city", "=", city)])
    return lambda: w.lead(w.env["res.partner"].search([("name", "=", customer)], limit=1), sum(orders.mapped("amount_untaxed")), name=name)


def most_children(w, text):
    ref, city, phone = (part.split("»")[0] for part in text.split("«")[1:4])
    many = int(text.split(" a los ")[1].split()[0])
    people = w.env["res.partner"].search([("city", "=", city)]).sorted(lambda p: -len(p.child_ids))[:many]
    return lambda: (people.write({"ref": ref}), people.child_ids.write({"phone": phone}))


LITERAL = {("flow_reserved2", "calculo_01"): orders_of_city, ("flow_reserved2", "contactos_09"): most_children}

for make in module.FAMILIES:
    if SPEC.get("only") and make.__name__ not in SPEC["only"]:
        continue
    row = Counter()
    literal = LITERAL.get((SPEC["module"], make.__name__))
    try:
        with env.cr.savepoint():
            rng = random.Random(f"{SPEC['seed']}{make.__name__}")
            for turn in range(TRAIN + TEST):
                try:
                    with env.cr.savepoint():
                        world = module.World(actor, rng, turn + 1 if turn < TRAIN else 100 + turn - TRAIN)
                        text, solution = make(world)
                        first = expected(solution)
                        row["empty"] += not first
                        row["undetermined"] += bool(first) and expected(solution) != first
                        if literal:
                            row["not_literal"] += expected(literal(world, text)) != first
                        if turn >= TRAIN:
                            raise RehearsalError
                        solution()
                except RehearsalError:
                    env.invalidate_all()
            raise RehearsalError
    except RehearsalError:
        pass
    except Exception:
        row["error"] = traceback.format_exc()[-600:]
    env.invalidate_all()
    print("ROW " + json.dumps({"module": SPEC["module"], "family": make.__name__, "empty": 0, **row}, ensure_ascii=False), flush=True)
env.cr.rollback()
