# Copyright 2026 jairogelpi
"""What does not fit between sales, purchases and production, worked out from Odoo and not by an AI."""

import re
from collections import defaultdict
from datetime import timedelta

MODELS = ("sale.order", "purchase.order", "mrp.production")
# shortcut: a product with more open documents than this is not checked, until somebody needs it.
MAX_DOCUMENTS = 1000
MAX_FACTS = 15
SMALL = 0.001


def _names(text):
    return {name for name in re.split(r"[\s,;]+", text or "") if name}


def _ends(order):
    """The deadline that somebody gave it if there is time to make it, and if not, when Odoo expects it."""
    enough = order.date_deadline and order.date_start and order.date_start + timedelta(days=order.bom_id.produce_delay) <= order.date_deadline
    return order.date_deadline if enough else order.date_finished


def _moves(env, products):
    """What comes in and what goes out of each product, in the open documents that the person can see."""
    ins, outs, known = defaultdict(list), defaultdict(list), ("product_id", "in", products.ids)
    found = 0
    if "purchase.order" in env:
        lines = env["purchase.order.line"].search([known, ("order_id.state", "=", "purchase")], limit=MAX_DOCUMENTS)
        found += len(lines)
        for line in lines:
            received = line.uom_id._compute_quantity(line.qty_received, line.product_id.uom_id) if "qty_received" in line else 0
            # A supplier promises a day, not an hour.
            day = line.date_planned
            ins[line.product_id].append((day and day.replace(hour=0, minute=0, second=0), line.product_uom_qty - received, line.order_id))
    if "mrp.production" in env:
        working = ("confirmed", "progress", "to_close")
        made = env["mrp.production"].search([known, ("state", "in", working)], limit=MAX_DOCUMENTS)
        parts = env["stock.move"].search([known, ("raw_material_production_id.state", "in", working), ("state", "not in", ("done", "cancel"))], limit=MAX_DOCUMENTS)
        found += len(made) + len(parts)
        for order in made:
            ins[order.product_id].append((_ends(order), order.product_uom_qty - order.qty_produced, order))
        for move in parts:
            outs[move.product_id].append((move.raw_material_production_id.date_start, move.product_qty, move.raw_material_production_id))
    if "sale.order" in env and "qty_delivered" in env["sale.order.line"]:
        lines = env["sale.order.line"].search([known, ("order_id.state", "=", "sale")], limit=MAX_DOCUMENTS)
        found += len(lines)
        for line in lines:
            need = line.product_uom_id._compute_quantity(line.product_uom_qty - line.qty_delivered, line.product_id.uom_id)
            # A customer is promised a day, not an hour.
            day = line.order_id.commitment_date
            outs[line.product_id].append((day and day.replace(hour=23, minute=59, second=59), need, line.order_id))
    return (ins, outs) if found < MAX_DOCUMENTS else ({}, {})


def misfits(env, touched):
    """Plain facts about the documents in `touched`, {(model, id)}. Of the others it only takes what they bring and need."""
    if "stock.move" not in env:
        # Without an inventory there is nothing to fit, and maybe no products at all.
        return []
    env = env(context={**env.context, "lang": "en_US", "tz": "UTC"})
    mine = {model: env[model].browse([i for m, i in touched if m == model]).exists() for model in MODELS if model in env}
    products = env["product.product"]
    for model, records in mine.items():
        products |= {"sale.order": lambda r: r.order_line, "purchase.order": lambda r: r.order_line, "mrp.production": lambda r: r.move_raw_ids}[model](records).product_id
        if model == "mrp.production":
            products |= records.product_id
    products = products.filtered("is_storable")
    if not products:
        return []
    ins, outs = _moves(env, products)
    ours = {record for records in mine.values() for record in records}
    when = lambda date: date.strftime("%Y-%m-%d %H:%M")
    number = lambda n: f"{n:.10g}"
    facts = []

    for product in products:
        # In order of date: is it there when it is needed?
        left = product.qty_available
        coming = sorted((x for x in ins.get(product, ()) if x[0] and x[1] > SMALL), key=lambda x: x[0])
        for date, need, order in sorted((x for x in outs.get(product, ()) if x[0] and x[1] > SMALL), key=lambda x: x[0]):
            while coming and coming[0][0] <= date:
                left += coming.pop(0)[1]
            left -= need
            if left < -SMALL:
                if order in ours or any(o in ours and order.name in _names(o.origin) for _, _, o in coming):
                    late = ", ".join(f"{o.name} brings {number(n)} on {when(d)}" for d, n, o in coming[:3])
                    facts.append(f"{order.name} needs {number(need)} of {product.display_name} on {when(date)} and {number(min(need, -left))} are missing by then. {late or 'Nothing else is on its way'}.")
                # Said once. What comes later is judged without this hole.
                left = 0

        # What a document says that it is for, and what that needs.
        needs = defaultdict(float)
        for _, need, order in outs.get(product, ()):
            needs[order.name] += need
        together, named = 0, set()
        for date, brings, order in ins.get(product, ()):
            says = _names(order.origin)
            sources = says & set(needs)
            if not sources:
                continue
            together, named = together + brings, named | sources
            asked = sum(needs[name] for name in sources)
            if order in ours and brings > asked + SMALL:
                facts.append(f"{order.name} brings {number(brings)} of {product.display_name} for {', '.join(sorted(sources))}, which only need {number(asked)}. Either its source leaves out a document that also uses it, or it is too much.")
            late = [f"{o.name} ({when(d)})" for d, _, o in outs[product] if date and d and o.name in sources and date > d]
            # How far the stock falls from that day on. If it never uses what this brings, this was not needed.
            days = [date, *(d for d, _, _ in outs[product] if d and date and d > date)]
            lowest = min(product.qty_available + sum(n for d, n, _ in ins[product] if d and d <= day) - sum(n for d, n, _ in outs[product] if not d or d <= day) for day in days) if date else 0
            if order in ours and brings > SMALL and lowest > brings - SMALL:
                facts.append(f"{order.name} brings {number(brings)} of {product.display_name}, but there are {number(product.qty_available)} in stock and there would be enough without it.")
            if order in ours and late:
                facts.append(f"{order.name} has {product.display_name} ready on {when(date)}, after it is needed by {', '.join(late)}.")
        # Each one that says that it is for a document brings it one at least.
        for name in sorted(named):
            claims = {order for _, _, order in ins[product] if name in _names(order.origin)}
            if claims & ours and len(claims) > needs[name] + SMALL:
                facts.append(f"{name} only needs {number(needs[name])} of {product.display_name}, and {len(claims)} documents say that they bring it: {', '.join(sorted(o.name for o in claims))}. Leave it as the source only of those that do.")
        asked = sum(needs[name] for name in named)
        if together > asked + SMALL and any(o in ours and _names(o.origin) & named for _, _, o in ins[product]) and not any("which only need" in f and product.display_name in f for f in facts):
            facts.append(f"All that is coming of {product.display_name} for {', '.join(sorted(named))} adds up to {number(together)}, and they only need {number(asked)}.")

    for order in mine.get("mrp.production", ()):
        days = order.bom_id.produce_delay
        if order.state in ("draft", "confirmed") and order.date_start and order.date_deadline and order.date_start + timedelta(days=days) > order.date_deadline:
            facts.append(f"{order.name} starts on {when(order.date_start)} and takes {days} days, so it does not end by its deadline, {when(order.date_deadline)}.")
    return list(dict.fromkeys(facts))[:MAX_FACTS]
