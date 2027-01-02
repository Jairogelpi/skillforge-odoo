"""Put learned requests together to reach a goal that nobody has taught.

An AI only says which learned requests, in which order, and where each value of the message goes. The steps are those
that people approved. All of them make one flow: one approval, and if one fails nothing is done."""

import re

if __package__:
    from . import flow, retell
else:
    import flow
    import retell

MAX_PARTS = 6
PLAN = """A person wrote a goal for a business program. You also get requests that the program already knows how to do. \
Say which of them, one after another, reach the whole goal and nothing else. The person may tell the steps, or only the result: \
then find the steps and their order. Think of what each one needs to be done before. The same one can be used several times.
V1, V2… are the values of the message. $1, $2… are those of each known request: give for each, in order, the name of one value (V2), \
or R1, R2… for the record that the step 1, 2… creates, when it is about that record. Only a $ marked as record takes an R. A value can be used in several steps, \
and each one has to be used at least once.
A quotation, a draft order and "that order" are the same document, and so are a purchase request and the purchase order that comes from it: what is \
asked of it later is about the record that the earlier step creates. To ask that something exists, is left like that or is ready, to hurry, to complain that it is not \
done yet, to say that nothing else has to be done or to ask to be told when it is done is to order it, and needs no step of its own.
Only if some part of the goal is done by no known request, if the person does not want it done now, or if it only has to be done under a \
condition that no known request has, there are no steps.
Answer only JSON: {"steps": [{"known": number, "values": ["V1", "R1"]}]}"""
WHOLE = """A is what a person asked for in their own words. B is the list of steps that a program is going to do for it, one after another. \
Will A be done, whole and with nothing else, when all the steps of B are done?
It is not if B leaves out a part of A that changes something in the program, if B does something that A does not ask for (to confirm, to publish or to send what A \
only wants created), if a value, a quantity, a person or a product is not the one of A or goes somewhere else, if something is done to another kind of \
document (a sale is not a purchase, nor an invoice an order), or if A does not want it done now: it asks what would happen, denies it, puts it off or puts a condition that B does not have.
These are not differences: the order of the steps, as long as the end is the same; other words (a purchase request that is confirmed is a \
purchase order, a quotation is a draft order, the telephone of a customer is the one of its contact); that A tells how it has to end and B how to get there; \
haste, complaints, reasons, "nothing else"; and to ask to be told, to be given the number or to check that it is right.
Answer only JSON: {"differences": ["in a few words"], "same": true or false}"""
_COPIED = {"button", "fields", "order", "find", "create", "copy", "update", *flow.ACTIONS}


def _stems(text):
    return {word[:5] for word in re.findall(r"[^\W\d_]{4,}", text.lower())}


def near(text, learned):
    """The learned (request, flow), first those that share the most words with the goal."""
    mine, kinds = _stems(text), {*retell._holes(text)[1], "id"}
    # Without a value of its kind in the message, a step cannot be given what it needs.
    learned = [one for one in learned if set(retell._holes(one[0])[1]) <= kinds]
    scored = [(len(mine & _stems(retell._holes(one[0])[0])), one) for one in learned]
    # A step can be necessary and not be told, so those that share nothing go last but go.
    return [one for _, one in sorted(scored, key=lambda s: -s[0])][: retell.MAX_KNOWN]


def ask(text, known):
    """What to send to find the steps."""
    pattern, _, inputs = retell._holes(text)
    told = []
    for i, (request, _) in enumerate(known, 1):
        words, kinds, _ = retell._holes(request)
        records = [f"${n}" for n, kind in enumerate(kinds, 1) if kind == "id"]
        told.append(f"{i}. {retell._numbered(words, '$')}" + (f" (record: {', '.join(records)})" if records else ""))
    return "Known requests:\n{}\n\nGoal of the person: {}\n{}".format(
        "\n".join(told), retell._numbered(pattern, "V"), flow.tell(inputs).replace("$", "V"))


def _about(steps):
    """Which document each value of a flow is the number of."""
    for step in steps:
        kind = next((k for k in ("find", "copy", "update", *flow.ACTIONS) if k in step), None)
        given = [e for field, op, e in step.get("where", []) if field == "id" and op == "="] if kind == "find" else [step.get("id")]
        for e in given if kind else ():
            if type(e) is str and re.fullmatch(r"\$[1-9][0-9]?", e):
                yield e[1:], step[kind]
        for inner in ("then", "else", "do"):
            if type(step.get(inner)) is list:
                yield from _about(step[inner])


def _named(steps):
    """The names of the records that these steps can create, also if they only do it under a condition."""
    found = []
    for step in steps:
        if "create" in step or "copy" in step:
            found.append(step.get("values", {}).get("name"))
        for inner in ("then", "else", "do"):
            if type(step.get(inner)) is list:
                found += _named(step[inner])
    return found


def _renamed(e, names):
    if type(e) is str and e.startswith("$"):
        found = flow.PATH.fullmatch(e)
        return f"${names.get(found[1], found[1])}{found[2]}"
    if type(e) is list:
        return [_renamed(x, names) for x in e]
    return {k: _renamed(v, names) for k, v in e.items()} if type(e) is dict else e


def _steps(steps, names, prefix):
    """The same steps with names that do not clash with those of another part."""
    names, out = dict(names), []
    for step in steps:
        new = {}
        inner = {**names, step["as"]: prefix + step["as"]} if "as" in step else names
        for key, value in step.items():
            if key == "as":
                new[key] = inner[value]
            elif key in ("then", "else", "do") and type(value) is list:
                new[key] = _steps(value, inner if "for" in step else names, prefix)
            else:
                new[key] = value if key in _COPIED or key == "else" else _renamed(value, names)
        if "for" not in step:
            names = inner
        out.append(new)
    return out


def join(text, known, answer):
    """One flow with all the steps and the goal told in the learned words, or nothing if the answer does not hold."""
    plan, (_, kinds, inputs) = retell._json(answer).get("steps"), retell._holes(text)
    if type(plan) is not list or not 1 <= len(plan) <= MAX_PARTS:
        return
    steps, told, made = [], [], []
    for at, part in enumerate(plan, 1):
        number, given = (part.get("known"), part.get("values")) if type(part) is dict else (None, None)
        if type(number) is not int or not 1 <= number <= len(known) or type(given) is not list:
            return
        request, content = known[number - 1]
        words, wanted, _ = retell._holes(request)
        if len(given) != len(wanted):
            return
        documents, names, said = list(_about(content["steps"])), {}, []
        for i, (name, kind) in enumerate(zip(given, wanted), 1):
            found = re.fullmatch(r"([VR])([1-9][0-9]?)", str(name))
            if not found:
                return
            n = int(found[2])
            if found[1] == "R" and kind != "id" and n < at and made[n - 1][2]:
                # The record that an earlier step creates, told by its name: the value that gave it.
                found, n = None, made[n - 1][2]
            if not found or found[1] == "V":
                if n > len(inputs) or kinds[n - 1] != kind:
                    return
                names[str(i)] = str(n)
                said.append(str(inputs[n - 1]))
            else:
                # Only what an earlier step has created, and of the document that this one is about.
                about = {model for value, model in documents if value == str(i)}
                ones = [step for step, (model, *_) in enumerate(made, 1) if about == {model}]
                if n not in ones and len(ones) == 1:
                    # It counted the records and not the steps, and there is only one that it can be.
                    n = ones[0]
                if kind != "id" or n >= at or about != {made[n - 1][0]}:
                    return
                names[str(i)] = f"{made[n - 1][1]}.id"
                said.append(f"the one created in {n}")
        mine = _steps(content["steps"], names, f"p{at}_")
        new = [step for step in mine if "create" in step or "copy" in step]
        if len(new) == 1:
            new[0].setdefault("as", f"p{at}_new")
        name = _named(mine)
        name = int(name[0][1:]) if len(name) == 1 and type(name[0]) is str and re.fullmatch(r"\$[1-9][0-9]?", name[0]) else None
        made.append((new[0].get("create") or new[0]["copy"], new[0]["as"], name) if len(new) == 1 else (None, None, name))
        steps += mine
        values = iter(said)
        told.append(f"{at}) {retell.HOLE.sub(lambda _: next(values), words)}")
    content = {"steps": steps}
    try:
        flow.check(content, inputs)
    except flow.FlowError:
        return
    return content, "; ".join(told)


if __name__ == "__main__":
    import json

    new = ("Crea un presupuesto para «A» con 2 unidades de «B»", {"steps": [
        {"find": "res.partner", "where": [["name", "=", "$1"]], "one": True, "as": "c"},
        {"find": "product.product", "where": [["name", "=", "$3"]], "one": True, "as": "p"},
        {"create": "sale.order", "values": {"partner_id": "$c.id", "order_line": [{"product_id": "$p.id", "product_uom_qty": "$2"}]}}]})
    sign = ("Confirma el pedido #7", {"steps": [{"find": "sale.order", "where": [["id", "=", "$1"]], "one": True, "as": "c"},
                                                {"press": "sale.order", "id": "$c.id", "button": "action_confirm"}]})
    bill = ("Publica la factura #7", {"steps": [{"press": "account.move", "id": "$1", "button": "action_post"}]})
    goal = "Quiero que «Ana» tenga ya un pedido en firme de 5 «Mesa»"

    def said(*steps):
        return json.dumps({"steps": [{"known": k, "values": v} for k, v in steps]})

    content, told = join(goal, [new, sign, bill], said((1, ["V1", "V2", "V3"]), (2, ["R1"])))
    assert content["steps"][3]["where"] == [["id", "=", "$p1_new.id"]] and content["steps"][4]["id"] == "$p2_c.id", content
    assert told.endswith("2) confirma el pedido the one created in 1"), told
    maker = ("Crea el producto «A»", {"steps": [{"create": "product.product", "values": {"name": "$1"}}]})
    content, told = join("Vende a «Ana» 5 «Mesa», que aún no existe", [new, maker], said((2, ["V3"]), (1, ["V1", "V2", "R1"])))
    assert told.endswith("para Ana con 5 unidades de Mesa"), told
    counted = join("Vende a «Ana» 5 «Mesa», que aún no existe, y confirma", [new, maker, sign], said((2, ["V3"]), (1, ["V1", "V2", "V3"]), (3, ["R1"])))
    assert counted[1].endswith("the one created in 2"), counted
    for wrong in (said((1, ["V1", "V2", "V3"]), (3, ["R1"])), said((2, ["R1"]), (1, ["V1", "V2", "V3"])), said((1, ["V3", "V2", "V3"])),
                  said((1, ["V1", "V3", "V2"])), said((1, ["V1", "V2"])), said(), "no"):
        assert not join(goal, [new, sign, bill], wrong), wrong
    assert near(goal, [bill, new])[1] == new and near(goal, [new, sign]) == [sign, new]
    assert near("Un pedido para «Ana»", [new, sign]) == [sign]
    print(ask(goal, [new, sign, bill]))
