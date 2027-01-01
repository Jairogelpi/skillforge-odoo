"""Development families for INV-02. Each one makes its own data and returns the request and the right result, done with the ORM.

These were used to improve the engine, so they prove nothing about new ones.
"""

from datetime import timedelta

from odoo import fields

CITIES = ("Lugo", "Vigo", "Soria", "Jaca", "Ronda", "Olot", "Baza", "Tudela", "Haro", "Loja")
WORDS = ("Norte", "Sur", "Roble", "Delta", "Prisma", "Faro", "Nogal", "Cobre", "Ancla", "Brisa")


class World:
    def __init__(self, env, rng, turn):
        self.env, self.r, self.turn = env, rng, turn
        self.n = 0

    def name(self, kind):
        self.n += 1
        return f"{kind} {self.r.choice(WORDS)} {self.turn}-{self.n}"

    def partner(self, **values):
        return self.env["res.partner"].create({"name": self.name("Cliente"), **values})

    def product(self, price=None, cost=None, **values):
        return self.env["product.product"].create({
            "name": self.name("Artículo"), "list_price": price or self.r.randint(5, 90), "taxes_id": False,
            "supplier_taxes_id": False, "standard_price": cost or self.r.randint(2, 40), **values})

    def order(self, partner, lines, **values):
        return self.env["sale.order"].create({"partner_id": partner.id, **values, "order_line": [
            (0, 0, {"product_id": p.id, "product_uom_qty": q, **({"price_unit": u[0]} if u else {})}) for p, q, *u in lines]})

    def lead(self, partner, revenue, **values):
        return self.env["crm.lead"].create({
            "name": self.name("Oportunidad"), "type": "opportunity", "partner_id": partner.id, "expected_revenue": revenue, **values})

    def day(self, days):
        return fields.Date.context_today(self.env.user) + timedelta(days=days)


def spanish(day):
    return day.strftime("%d/%m/%Y")


def quote_two(w):
    c, a, b = w.partner(), w.product(), w.product()
    x, y = w.r.randint(1, 20), w.r.randint(1, 20)
    text = f"Crea un presupuesto para «{c.name}» con {x} unidades de «{a.name}» y {y} de «{b.name}»"
    return text, lambda: w.order(c, [(a, x), (b, y)])


def city_colour(w):
    city = w.turn_city = f"{w.r.choice(CITIES)} {w.turn}"
    rows = [w.partner(city=city) for _ in range(w.r.randint(2, 5))]
    w.partner(city=f"{city} Alto")
    ref = f"ZONA-{w.r.randint(10, 999)}"
    return f"Pon la referencia «{ref}» a todos los contactos de la ciudad «{city}»", lambda: [p.write({"ref": ref}) for p in rows]


def raise_prices(w):
    tag = w.env["product.category"].create({"name": w.name("Familia")})
    rows = [w.product(price=w.r.randint(4, 80) * 5, categ_id=tag.id) for _ in range(w.r.randint(2, 5))]
    pct = w.r.choice((5, 10, 15, 20, 25, 12, 8))
    return (f"Sube un {pct} % el precio de venta de los productos de la categoría «{tag.name}», redondeado a 2 decimales",
            lambda: [p.product_tmpl_id.write({"list_price": round(p.list_price * (1 + pct / 100) + 1e-9, 2)}) for p in rows])


def copy_order(w):
    c, d = w.partner(), w.partner()
    o = w.order(c, [(w.product(), w.r.randint(1, 9)) for _ in range(w.r.randint(1, 4))])
    text = f"Crea un presupuesto para «{d.name}» con los mismos productos y cantidades que el pedido #{o.id}"
    return text, lambda: w.order(d, [(line.product_id, line.product_uom_qty) for line in o.order_line])


def discount_tier(w):
    c, p = w.partner(), w.product(price=10)
    limit = w.r.randint(20, 60) * 10
    o = w.order(c, [(p, w.r.randint(5, 80), 10.0), (w.product(price=20), 1, 20.0)])
    text = (f"Si el importe sin impuestos del pedido #{o.id} supera {limit}, pon un 10 % de descuento en todas sus líneas; "
            f"si no, pon un 5 %")
    return text, lambda: o.order_line.write({"discount": 10 if o.amount_untaxed > limit else 5})


def confirm_all(w):
    c = w.partner()
    rows = [w.order(c, [(w.product(), 2)]) for _ in range(w.r.randint(1, 4))]
    w.order(w.partner(), [(w.product(), 1)])
    return f"Confirma todos los presupuestos en borrador de «{c.name}»", lambda: [o.action_confirm() for o in rows]


def buy_for_order(w):
    v = w.partner()
    o = w.order(w.partner(), [(w.product(), w.r.randint(1, 15)) for _ in range(w.r.randint(1, 4))])
    text = (f"Crea una solicitud de compra a «{v.name}» con los productos y cantidades del pedido #{o.id}, "
            f"usando como precio el coste de cada producto")
    return text, lambda: w.env["purchase.order"].create({"partner_id": v.id, "order_line": [
        (0, 0, {"product_id": line.product_id.id, "product_qty": line.product_uom_qty, "price_unit": line.product_id.standard_price})
        for line in o.order_line]})


def top_leads(w):
    team = w.env["crm.team"].create({"name": w.name("Equipo")})
    values = w.r.sample(range(100, 9000, 7), w.r.randint(4, 8))
    rows = [w.lead(w.partner(), v, team_id=team.id) for v in values]
    best = sorted(rows, key=lambda x: -x.expected_revenue)[:3]
    return (f"Marca con prioridad muy alta las 3 oportunidades con mayor ingreso esperado del equipo «{team.name}»",
            lambda: [x.write({"priority": "3"}) for x in best])


def lead_total(w):
    c = w.partner()
    rows = [w.lead(c, w.r.randint(1, 90) * 100) for _ in range(w.r.randint(2, 5))]
    name = w.name("Resumen")
    return (f"Crea una oportunidad llamada «{name}» para «{c.name}» cuyo ingreso esperado sea la suma de sus oportunidades actuales",
            lambda: w.lead(c, sum(x.expected_revenue for x in rows), name=name))


def postpone(w):
    c = w.partner()
    limit = w.day(w.r.randint(5, 40))
    rows = [w.lead(c, 100, date_deadline=limit + timedelta(days=d)) for d in w.r.sample(range(-20, 21), 5)]
    new = w.day(w.r.randint(60, 90))
    return (f"Cambia a {spanish(new)} la fecha de cierre prevista de las oportunidades de «{c.name}» que cierran antes del {spanish(limit)}",
            lambda: [x.write({"date_deadline": new}) for x in rows if x.date_deadline < limit])


def cheap_supplier(w):
    p, q = w.product(), w.r.randint(5, 50)
    sellers = [w.env["product.supplierinfo"].create({
        "partner_id": w.partner().id, "product_tmpl_id": p.product_tmpl_id.id, "price": price, "min_qty": 0})
        for price in w.r.sample(range(3, 60), 3)]
    best = min(sellers, key=lambda s: s.price)
    return (f"Crea una solicitud de compra de {q} unidades de «{p.name}» al proveedor que tenga el precio más bajo, con ese precio",
            lambda: w.env["purchase.order"].create({"partner_id": best.partner_id.id, "order_line": [
                (0, 0, {"product_id": p.id, "product_qty": q, "price_unit": best.price})]}))


def by_vendor(w):
    vendors, lines = [w.partner() for _ in range(2)], []
    o = w.order(w.partner(), [(w.product(), w.r.randint(1, 9)) for _ in range(4)])
    for i, line in enumerate(o.order_line):
        v = vendors[i % 2]
        w.env["product.supplierinfo"].create({
            "partner_id": v.id, "product_tmpl_id": line.product_id.product_tmpl_id.id, "price": 5 + i, "min_qty": 0})
        lines.append((v, line, 5 + i))

    def gold():
        for v in vendors:
            w.env["purchase.order"].create({"partner_id": v.id, "order_line": [
                (0, 0, {"product_id": x.product_id.id, "product_qty": x.product_uom_qty, "price_unit": u}) for s, x, u in lines if s == v]})
    return (f"Para los productos del pedido #{o.id}, crea una solicitud de compra por cada proveedor, "
            f"con la cantidad pedida y el precio de ese proveedor", gold)


def child_contacts(w):
    c, role, city = w.partner(is_company=True), f"Compras {w.turn}", f"{w.r.choice(CITIES)} {w.turn}"
    n = w.r.randint(1, 4)
    kids = [w.partner(parent_id=c.id) for _ in range(n)]
    w.partner()
    return (f"Pon el puesto «{role}» a los contactos que pertenecen a la empresa «{c.name}» y deja a la empresa con ciudad «{city}»",
            lambda: [k.write({"function": role}) for k in kids] + [c.write({"city": city})])


def minimum_price(w):
    tag = w.env["product.category"].create({"name": w.name("Familia")})
    rows = [w.product(price=w.r.randint(5, 60), cost=w.r.randint(5, 40), categ_id=tag.id) for _ in range(5)]
    m = w.r.choice((20, 30, 40, 50))
    low = [p for p in rows if p.list_price < p.standard_price * (1 + m / 100)]
    if not low:
        return minimum_price(w)
    return (f"En la categoría «{tag.name}», a los productos cuyo precio de venta esté por debajo del coste más un {m} %, "
            f"ponles como precio exactamente el coste más ese {m} %",
            lambda: [p.product_tmpl_id.write({"list_price": round(p.standard_price * (1 + m / 100) + 1e-9, 2)}) for p in low])


def cancel_old(w):
    c, limit = w.partner(), w.day(-w.r.randint(20, 60))
    rows = [w.order(c, [(w.product(), 1)], date_order=fields.Datetime.to_datetime(limit) + timedelta(days=d, hours=10))
            for d in (-9, -3, 2, w.r.randint(4, 12))]
    return (f"Cancela los presupuestos en borrador de «{c.name}» con fecha anterior al {spanish(limit)}",
            lambda: [o.action_cancel() for o in rows[:2]])


def credit_note_line(w):
    c, s = w.partner(), w.product(price=w.r.randint(5, 30))
    base = w.r.randint(3, 40) * 10
    o = w.order(c, [(w.product(price=base), 1, float(base))])
    least = w.r.randint(10, 25) * 10
    return (f"Añade al pedido #{o.id} una línea de «{s.name}» con cantidad 1 solo si su importe sin impuestos es menor que {least}; "
            f"en otro caso pon «Portes gratis {w.turn}» como referencia de cliente",
            lambda: o.write({"order_line": [(0, 0, {"product_id": s.id, "product_uom_qty": 1})]} if base < least
                            else {"client_order_ref": f"Portes gratis {w.turn}"}))


FAMILIES = (quote_two, city_colour, raise_prices, copy_order, discount_tier, confirm_all, buy_for_order, top_leads, lead_total,
            postpone, cheap_supplier, by_vendor, child_contacts, minimum_price, cancel_old, credit_note_line)
