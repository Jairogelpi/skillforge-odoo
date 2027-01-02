# Copyright 2026 jairogelpi
"""The cheapest way of having what is needed, buying and making within limits. Worked out by an exact solver, not by an AI.

It knows nothing of Odoo. It needs ortools, which is optional.
"""

from fractions import Fraction

MAX_WAYS = 200
MAX_UNITS = 10**6
# shortcut: one answer for each request of a person. What takes longer needs a job of its own.
SECONDS = 10
# Money is counted in ten-thousandths, and what each unit uses too, so that adding them up has no error.
EXACT = 10000
# Before and after any day.
FIRST, LAST = "", "9999-12-31"


class NoPlan(ValueError):
    """It cannot be worked out. The message is for whoever asked."""


def _number(value, about, whole=True):
    if type(value) not in (int, float) or not 0 <= value <= 10**9 or whole and (value != int(value) or value > MAX_UNITS):
        raise NoPlan(f"{about} has to be a {'whole ' if whole else ''}number, zero or more")
    return int(value) if whole else round(value * EXACT)


def _most(item, asked, ways, known, path=()):
    """More than this of an article is never needed: what is asked for, what is made with it, and the least that they sell."""
    if item in path:
        raise NoPlan(f"{item} is made of itself")
    if item not in known:
        total = Fraction(asked.get(item, 0))
        for made in {way["item"] for way in ways if item in way["uses"]}:
            each = max(way["uses"].get(item, 0) for way in ways if way["item"] == made)
            total += Fraction(each, EXACT) * _most(made, asked, ways, known, (*path, item))
        known[item] = int(total) + 1 + max((way["least"] for way in ways if way["item"] == item), default=0)
    return known[item]


def plan(needs, ways, stock=None, limits=None, worth=None, fewest=False):
    """needs: [{item, quantity, day}]. ways: [{item, name, price, least, most, day, uses: {part: each}, starts, takes: {limit: each}, supplier}].

    day is when it is there, or when it is needed, and starts when the parts have to be there, all as YYYY-MM-DD.
    limits: {name: how much there is}, such as the minutes of a workcenter.
    worth: {item: the most that each unit bought or made may cost on average, all together}, for a margin. fewest: first the fewest suppliers, and then the cost.
    Returns {"cost", "best", "steps": [{item, name, quantity}]}."""
    from ortools.sat.python import cp_model

    if not needs or len(ways) > MAX_WAYS:
        raise NoPlan(f"Say what is needed, and at most {MAX_WAYS} ways")
    ready, asked = [], {}
    for way in ways:
        about = f"{way['item']}, {way['name']}"
        ready.append({
            "item": way["item"], "name": way["name"], "day": way.get("day") or FIRST, "starts": way.get("starts") or LAST,
            "supplier": None if way.get("uses") else way.get("supplier") or way["name"],
            "price": _number(way.get("price"), f"The price of {about}", whole=False),
            "least": _number(way.get("least") or 0, f"The least of {about}"),
            "most": None if way.get("most") is None else _number(way["most"], f"The most of {about}"),
            "uses": {part: _number(each, f"What {about} uses", whole=False) for part, each in (way.get("uses") or {}).items()},
            "takes": {name: _number(each, f"What {about} takes", whole=False) for name, each in (way.get("takes") or {}).items()},
        })
        missing = set(ready[-1]["takes"]) - set(limits or {})
        if missing:
            raise NoPlan(f"Say the limit of {', '.join(sorted(missing))}")
    for need in needs:
        asked[need["item"]] = asked.get(need["item"], 0) + _number(need["quantity"], f"The quantity of {need['item']}")
    model, known = cp_model.CpModel(), {}
    for way in ready:
        top = min(_most(way["item"], asked, ready, known), MAX_UNITS)
        top = top if way["most"] is None else min(top, way["most"])
        way["used"] = model.new_bool_var("")
        way["q"] = model.new_int_var(0, top, "")
        model.add(way["q"] <= top * way["used"])
        model.add(way["q"] >= max(1, way["least"]) * way["used"])
    for name, most in (limits or {}).items():
        model.add(sum(way["q"] * way["takes"][name] for way in ready if name in way["takes"]) <= _number(most, f"The limit {name}", whole=False))
    for item in {*asked, *(part for way in ready for part in way["uses"])}:
        users = [way for way in ready if item in way["uses"]]
        mine = [need for need in needs if need["item"] == item]
        # What arrives later cannot cover what was needed before.
        for day in {*(need.get("day") or LAST for need in mine), *(way["starts"] for way in users)}:
            model.add(
                sum(way["q"] * EXACT for way in ready if way["item"] == item and way["day"] <= day) + int((stock or {}).get(item, 0) * EXACT)
                >= sum(int(need["quantity"]) * EXACT for need in mine if (need.get("day") or LAST) <= day)
                + sum(way["q"] * way["uses"][item] for way in users if way["starts"] <= day))
    suppliers = {name: model.new_bool_var("") for name in sorted({way["supplier"] for way in ready} - {None})}
    for way in ready:
        if way["supplier"]:
            model.add_implication(way["used"], suppliers[way["supplier"]])
    cost = sum(way["q"] * way["price"] for way in ready)
    if worth:
        model.add(cost <= sum(way["q"] * _number(worth.get(way["item"], 0), "What a unit may cost", whole=False) for way in ready if way["item"] in asked))
    solver, best = cp_model.CpSolver(), True
    solver.parameters.num_search_workers = 4
    solver.parameters.max_time_in_seconds = SECONDS / 3
    # One after another: what is already the best does not get worse for the next.
    for goal in ([sum(suppliers.values())] if fewest else []) + [cost, sum(way["used"] for way in ready)]:
        model.minimize(goal)
        found = solver.solve(model)
        if found == cp_model.INFEASIBLE:
            raise NoPlan("It cannot be covered in time with these ways and limits")
        if found not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            raise NoPlan("It is too much to work out here. Divide it")
        best = best and found == cp_model.OPTIMAL
        model.add(goal <= round(solver.objective_value))
        model.clear_hints()
        for way in ready:
            model.add_hint(way["q"], solver.value(way["q"]))
    steps = [{"item": way["item"], "name": way["name"], "quantity": solver.value(way["q"])} for way in ready if solver.value(way["used"])]
    return {"cost": solver.value(cost) / EXACT, "best": best, "steps": steps}


if __name__ == "__main__":
    offers = [dict(item="leg", name="A", price=2, least=10, most=30), dict(item="leg", name="B", price=3), dict(item="leg", name="Late", price=1, day="2030-02-01"),
              dict(item="table", name="Make", price=5, uses={"leg": 4}, takes={"bench": 45}, starts="2030-01-05", day="2030-01-08"), dict(item="table", name="Bought", price=16)]
    # With the legs of A there are for 8 tables. With those of B, making costs 17 and buying 16.
    assert plan([dict(item="table", quantity=13, day="2030-01-09")], offers, {"leg": 3}, {"bench": 540})["cost"] == 8 * 5 + 29 * 2 + 5 * 16
    assert plan([dict(item="table", quantity=13)], offers, {"leg": 3}, {"bench": 90})["cost"] == 5 + 3 + 12 * 16
    assert plan([dict(item="table", quantity=13)], offers, {"leg": 3}, {"bench": 540}, fewest=True)["steps"] == [dict(item="table", name="Bought", quantity=13)]
    # What is needed before is not covered by what comes after.
    two = [dict(item="x", quantity=5, day="2030-01-01"), dict(item="x", quantity=5, day="2030-03-01")]
    assert plan(two, [dict(item="x", name="soon", price=9), dict(item="x", name="late", price=1, day="2030-02-01")])["cost"] == 50
    # Three at 90 cost too much for that margin. Ten at 50 cost more in all, but not each.
    dear = [dict(item="x", name="few", price=90), dict(item="x", name="many", price=50, least=10)]
    assert [plan([dict(item="x", quantity=3)], dear, worth=w)["cost"] for w in (None, {"x": 80})] == [270, 500]
    for wrong in ([dict(item="x", name="late", price=1, day="2030-02-01")], [dict(item="x", name="few", price=1, most=3)], [dict(item="x", name="itself", price=1, uses={"x": 1})]):
        try:
            plan(two, wrong)
        except NoPlan:
            continue
        raise AssertionError(wrong)
    print("ok")
