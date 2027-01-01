"""The 50 reserved families of INV-02, written before the system saw any of them. See docs/protocol-inv02.md."""

from datetime import timedelta

from odoo import fields

from flow_families import CITIES, World as Base, spanish


class World(Base):
    def buy(self, partner, lines, **values):
        return self.env["purchase.order"].create({"partner_id": partner.id, **values, "order_line": [
            (0, 0, {"product_id": p.id, "product_qty": q, "price_unit": u}) for p, q, u in lines]})

    def bill(self, partner, lines, kind="out_invoice", **values):
        return self.env["account.move"].create({"partner_id": partner.id, "move_type": kind, **values, "invoice_line_ids": [
            (0, 0, {"product_id": p.id, "quantity": q, "price_unit": u, "tax_ids": False}) for p, q, u in lines]})

    def family(self, many=4, **values):
        tag = self.env["product.category"].create({"name": self.name("Familia")})
        return tag, [self.product(categ_id=tag.id, **{k: v() for k, v in values.items()}) for _ in range(many)]

    def some(self, low=2, high=5):
        return range(self.r.randint(low, high))

    def stage(self):
        return self.env["crm.stage"].create({"name": self.name("Etapa")})

    def team(self):
        return self.env["crm.team"].create({"name": self.name("Equipo")})


def each(rows, values):
    return lambda: [row.write(values(row) if callable(values) else values) for row in rows]


# Sales

def s01_validity(w):
    c, day = w.partner(), w.day(w.r.randint(40, 90))
    rows = [w.order(c, [(w.product(), 1)]) for _ in w.some()]
    return f"Pon como fecha de vencimiento el {spanish(day)} en todos los presupuestos en borrador de «{c.name}»", each(rows, {"validity_date": day})


def s02_line_price(w):
    p, q = w.product(), w.product()
    orders = [w.order(w.partner(), [(p, 2, 10.0), (q, 1, 5.0)]) for _ in w.some(1, 3)]
    price = w.r.randint(11, 99)
    return (f"Cambia a {price} el precio unitario de «{p.name}» en todos los presupuestos que aún estén en borrador",
            each([x for o in orders for x in o.order_line if x.product_id == p], {"price_unit": price}))


def s03_volume(w):
    o = w.order(w.partner(), [(w.product(), w.r.randint(1, 40), 10.0) for _ in range(5)])
    limit, pct = w.r.randint(8, 20), w.r.choice((5, 7, 12, 15))
    rows = [x for x in o.order_line if x.product_uom_qty >= limit]
    if not rows:
        return s03_volume(w)
    return f"Aplica un {pct} % de descuento a las líneas del pedido #{o.id} con {limit} unidades o más", each(rows, {"discount": pct})


def s04_cheapest_free(w):
    prices = w.r.sample(range(5, 80), 4)
    o = w.order(w.partner(), [(w.product(), 1, float(u)) for u in prices])
    row = min(o.order_line, key=lambda x: x.price_unit)
    return f"En el pedido #{o.id}, pon un 100 % de descuento en la línea con el precio unitario más bajo", each([row], {"discount": 100})


def s05_double(w):
    o = w.order(w.partner(), [(w.product(), w.r.randint(1, 20)) for _ in w.some()])
    k = w.r.randint(2, 6)
    return f"Multiplica por {k} las cantidades de todas las líneas del pedido #{o.id}", each(o.order_line, lambda x: {"product_uom_qty": x.product_uom_qty * k})


def s06_merge(w):
    c = w.partner()
    a, b = (w.order(c, [(w.product(), w.r.randint(1, 9)) for _ in w.some(1, 3)]) for _ in range(2))
    return (f"Crea un presupuesto nuevo para «{c.name}» que junte las líneas de los pedidos #{a.id} y #{b.id}, con sus productos y cantidades",
            lambda: w.order(c, [(x.product_id, x.product_uom_qty) for x in (a + b).order_line]))


def s07_confirm_if(w):
    o = w.order(w.partner(), [(w.product(), w.r.randint(1, 20), 10.0)])
    least, ref = w.r.randint(5, 15) * 10, f"Revisar {w.turn}"
    return (f"Confirma el presupuesto #{o.id} si su importe sin impuestos es de al menos {least}; si no llega, pon «{ref}» en la referencia de cliente",
            lambda: o.action_confirm() if o.amount_untaxed >= least else o.write({"client_order_ref": ref}))


def s08_new_and_confirm(w):
    c, p, n = w.partner(), w.product(), w.r.randint(1, 30)
    return f"Haz un pedido de {n} unidades de «{p.name}» para «{c.name}» y déjalo confirmado", lambda: w.order(c, [(p, n)]).action_confirm()


def s09_per_contact(w):
    city, p = f"{w.r.choice(CITIES)} {w.turn}", w.product()
    rows, n = [w.partner(city=city) for _ in w.some(2, 4)], w.r.randint(1, 9)
    return (f"Crea un presupuesto de {n} unidades de «{p.name}» para cada contacto de la ciudad «{city}»",
            lambda: [w.order(c, [(p, n)]) for c in rows])


def s10_remove_line(w):
    p = w.product()
    o = w.order(w.partner(), [(w.product(), 2), (p, 1), (w.product(), 3)])
    return f"Quita del pedido #{o.id} la línea del producto «{p.name}»", lambda: o.order_line.filtered(lambda x: x.product_id == p).unlink()


def s11_salesman(w):
    a, b = w.partner(), w.env.user
    rows = [w.order(a, [(w.product(), 1)], user_id=False) for _ in w.some()]
    return f"Asigna al comercial «{b.name}» los presupuestos de «{a.name}» que no tengan comercial", each(rows, {"user_id": b.id})


def s12_margin_floor(w):
    o = w.order(w.partner(), [(w.product(cost=w.r.randint(5, 40)), 1, float(w.r.randint(5, 40))) for _ in range(5)])
    rows = [x for x in o.order_line if x.price_unit < x.product_id.standard_price]
    if not rows:
        return s12_margin_floor(w)
    return (f"En el pedido #{o.id}, sube el precio unitario hasta el coste del producto en las líneas que se venden por debajo de su coste",
            each(rows, lambda x: {"price_unit": x.product_id.standard_price}))


def s13_ref_all(w):
    c, ref = w.partner(), f"PO-{w.r.randint(1000, 9999)}"
    rows = [w.order(c, [(w.product(), 1)]) for _ in w.some(1, 4)]
    done = w.order(c, [(w.product(), 1)])
    done.action_confirm()
    return f"Pon «{ref}» como referencia de cliente en los presupuestos sin confirmar de «{c.name}»", each(rows, {"client_order_ref": ref})


# Purchases

def p01_price_cut(w):
    o = w.buy(w.partner(), [(w.product(), w.r.randint(1, 9), float(w.r.randint(2, 30) * 10)) for _ in w.some()])
    pct = w.r.choice((5, 10, 20, 25))
    return f"Rebaja un {pct} % el precio unitario de todas las líneas de la compra #{o.id}", each(o.order_line, lambda x: {"price_unit": round(x.price_unit * (1 - pct / 100), 2)})


def p02_confirm_small(w):
    v, limit = w.partner(), w.r.randint(10, 40) * 10
    rows = [w.buy(v, [(w.product(), 1, float(x))]) for x in (limit - 50, limit - 10, limit + 20, limit + 90)]
    return f"Confirma las solicitudes de compra de «{v.name}» cuyo importe sin impuestos sea inferior a {limit}", lambda: [o.button_confirm() for o in rows[:2]]


def p03_cancel_vendor(w):
    v = w.partner()
    rows = [w.buy(v, [(w.product(), 1, 5.0)]) for _ in w.some(1, 4)]
    w.buy(w.partner(), [(w.product(), 1, 5.0)])
    return f"Cancela todas las solicitudes de compra pendientes de confirmar de «{v.name}»", lambda: [o.button_cancel() for o in rows]


def p04_move_vendor(w):
    o, v = w.buy(w.partner(), [(w.product(), w.r.randint(1, 9), float(w.r.randint(2, 30))) for _ in w.some()]), w.partner()
    return (f"Crea una solicitud de compra para «{v.name}» copiando productos, cantidades y precios de la compra #{o.id}",
            lambda: w.buy(v, [(x.product_id, x.product_qty, x.price_unit) for x in o.order_line]))


def p05_round_pack(w):
    o, k = w.buy(w.partner(), [(w.product(), w.r.randint(1, 50), 3.0) for _ in range(4)]), w.r.choice((6, 10, 12))
    rows = [x for x in o.order_line if x.product_qty % k]
    if not rows:
        return p05_round_pack(w)
    return (f"Redondea hacia arriba a múltiplos de {k} las cantidades de las líneas de la compra #{o.id}",
            each(rows, lambda x: {"product_qty": -(-x.product_qty // k) * k}))


def p06_update_cost(w):
    o = w.buy(w.partner(), [(w.product(cost=3), 1, float(w.r.randint(5, 60))) for _ in w.some()])
    return f"Actualiza el coste de los productos de la compra #{o.id} con el precio unitario de su línea", lambda: [x.product_id.write({"standard_price": x.price_unit}) for x in o.order_line]


def p07_supplier_price(w):
    v, (tag, rows) = w.partner(), w.family(3)
    price = w.r.randint(3, 60)
    return (f"Da de alta a «{v.name}» como proveedor de todos los productos de la categoría «{tag.name}» con precio {price}",
            lambda: [w.env["product.supplierinfo"].create({"partner_id": v.id, "product_tmpl_id": p.product_tmpl_id.id, "price": price}) for p in rows])


def p08_refs(w):
    v, ref = w.partner(), f"OF-{w.r.randint(100, 999)}"
    rows = [w.buy(v, [(w.product(), 1, float(n))]) for n in w.r.sample(range(10, 900), 3)]
    return f"En la solicitud de compra de mayor importe de «{v.name}», pon «{ref}» como referencia de proveedor", each([max(rows, key=lambda o: o.amount_untaxed)], {"partner_ref": ref})


def p09_sum_orders(w):
    v, p = w.partner(), w.product()
    c = w.partner()
    rows = [w.order(c, [(p, w.r.randint(1, 20))]) for _ in w.some()]
    return (f"Crea una solicitud de compra a «{v.name}» de «{p.name}» con la cantidad total pedida en los presupuestos de «{c.name}» y precio 1",
            lambda: w.buy(v, [(p, sum(o.order_line.product_uom_qty for o in rows), 1)]))


# CRM

def c01_revenue_up(w):
    t, pct = w.team(), w.r.choice((10, 15, 30))
    rows = [w.lead(w.partner(), w.r.randint(1, 90) * 100, team_id=t.id) for _ in w.some()]
    return f"Aumenta un {pct} % el ingreso esperado de las oportunidades del equipo «{t.name}»", each(rows, lambda x: {"expected_revenue": round(x.expected_revenue * (1 + pct / 100), 2)})


def c02_move_stage(w):
    a, b = w.stage(), w.stage()
    rows = [w.lead(w.partner(), 10, stage_id=a.id) for _ in w.some()]
    return f"Pasa todas las oportunidades de la etapa «{a.name}» a la etapa «{b.name}»", each(rows, {"stage_id": b.id})


def c03_from_orders(w):
    c = w.partner()
    rows = [w.order(c, [(w.product(), 1, float(w.r.randint(10, 300)))]) for _ in w.some()]
    name = w.name("Renovación")
    return (f"Crea una oportunidad «{name}» para «{c.name}» con un ingreso esperado igual al importe sin impuestos total de sus presupuestos",
            lambda: w.lead(c, sum(o.amount_untaxed for o in rows), name=name))


def c04_priority_tiers(w):
    t, limit = w.team(), w.r.randint(20, 60) * 100
    rows = [w.lead(w.partner(), x * 100, team_id=t.id) for x in w.r.sample(range(1, 100), 4)]
    return (f"En el equipo «{t.name}», pon prioridad alta a las oportunidades con ingreso esperado superior a {limit} y prioridad media a las demás",
            each(rows, lambda x: {"priority": "2" if x.expected_revenue > limit else "1"}))


def c05_lead_per_company(w):
    city, name = f"{w.r.choice(CITIES)} {w.turn}", f"Campaña {w.turn}"
    rows = [w.partner(city=city, is_company=True) for _ in w.some()]
    w.partner(city=city)
    return (f"Crea una oportunidad llamada «{name}» para cada empresa de la ciudad «{city}», sin incluir a las personas",
            lambda: [w.lead(c, 0, name=name) for c in rows])


def c06_deadline_week(w):
    c, days = w.partner(), w.r.randint(5, 30)
    rows = [w.lead(c, 10) for _ in w.some()]
    w.lead(c, 10, date_deadline=w.day(3))
    return f"Pon fecha de cierre prevista dentro de {days} días a las oportunidades de «{c.name}» que no tengan fecha", each(rows, {"date_deadline": w.day(days)})


def c07_archive_small(w):
    t, limit = w.team(), w.r.randint(5, 30) * 10
    rows = [w.lead(w.partner(), limit + d, team_id=t.id) for d in (-40, -10, 0, 30, 70)]
    return f"Archiva las oportunidades del equipo «{t.name}» con ingreso esperado menor que {limit}", lambda: [x.action_archive() for x in rows[:2]]


def c08_split(w):
    c = w.partner()
    n = w.r.randint(2, 5)
    x = w.lead(c, n * w.r.randint(10, 90) * 10)
    return (f"Reparte la oportunidad #{x.id} en {n} oportunidades nuevas del mismo cliente y con el mismo nombre, dividiendo a partes iguales su ingreso esperado; no cambies la original",
            lambda: [w.lead(c, x.expected_revenue / n, name=x.name) for _ in range(n)])


def c09_won_to_order(w):
    c, p = w.partner(), w.product()
    x = w.lead(c, w.r.randint(50, 900))
    return (f"Crea un presupuesto para el cliente de la oportunidad #{x.id} con 1 unidad de «{p.name}» a un precio igual a su ingreso esperado",
            lambda: w.order(c, [(p, 1, x.expected_revenue)]))


# Contacts

def k01_copy_address(w):
    c = w.partner(is_company=True, city=f"Ciudad {w.turn}", street=f"Calle {w.r.randint(1, 99)}", zip=str(w.r.randint(10000, 50000)))
    kids = [w.partner(parent_id=c.id, type="other", city="Otra", street="Otra", zip="1") for _ in w.some(1, 4)]
    return (f"Copia la calle, la ciudad y el código postal de la empresa «{c.name}» a todos sus contactos",
            each(kids, {"street": c.street, "city": c.city, "zip": c.zip}))


def k02_rename_city(w):
    a, b = f"{w.r.choice(CITIES)} {w.turn}", f"Villa {w.turn}"
    rows = [w.partner(city=a) for _ in w.some()]
    return f"Todos los contactos con ciudad «{a}» pasan a tener ciudad «{b}»: cámbialos", each(rows, {"city": b})


def k03_new_company(w):
    name, one, two, city = f"Empresa {w.turn}", f"Ana {w.turn}", f"Luis {w.turn}", w.r.choice(CITIES)
    make = w.env["res.partner"].create
    return (f"Da de alta la empresa «{name}» en la ciudad «{city}» con dos contactos dentro: «{one}» y «{two}»",
            lambda: make({"name": name, "is_company": True, "city": city, "child_ids": [(0, 0, {"name": one}), (0, 0, {"name": two})]}))


def k04_prefix(w):
    city, pre = f"{w.r.choice(CITIES)} {w.turn}", f"VIP{w.r.randint(1, 99)}"
    rows = [w.partner(city=city, ref=f"C{w.r.randint(100, 999)}") for _ in w.some()]
    return (f"Añade «{pre}-» delante de la referencia interna que ya tienen los contactos de la ciudad «{city}»",
            each(rows, lambda x: {"ref": f"{pre}-{x.ref}"}))


def k05_archive_city(w):
    city = f"{w.r.choice(CITIES)} {w.turn}"
    rows = [w.partner(city=city) for _ in w.some()]
    buyer = w.partner(city=city)
    w.order(buyer, [(w.product(), 1)])
    return f"Archiva los contactos de la ciudad «{city}» que no tengan ningún pedido de venta", lambda: [x.action_archive() for x in rows]


def k06_missing_mail(w):
    c, mail = w.partner(is_company=True), f"info{w.turn}@example.invalid"
    rows = [w.partner(parent_id=c.id) for _ in w.some(1, 3)]
    w.partner(parent_id=c.id, email="ya@example.invalid")
    return f"Pon el correo «{mail}» a los contactos de la empresa «{c.name}» que no tengan correo", each(rows, {"email": mail})


def k07_best_buyers(w):
    city, n, tag = f"{w.r.choice(CITIES)} {w.turn}", w.r.randint(1, 3), f"TOP-{w.turn}"
    rows = []
    for amount in w.r.sample(range(10, 900), 5):
        c = w.partner(city=city)
        w.order(c, [(w.product(), 1, float(amount))]).action_confirm()
        rows.append((amount, c))
    best = [c for _, c in sorted(rows, key=lambda x: -x[0])[:n]]
    return (f"Pon la referencia interna «{tag}» a los {n} contactos de la ciudad «{city}» con mayor importe sin impuestos en pedidos confirmados",
            each(best, {"ref": tag}))


# Products

def a01_codes(w):
    tag, rows = w.family(w.r.randint(2, 4))
    pre = f"K{w.r.randint(10, 99)}"
    rows.sort(key=lambda p: p.id)
    return (f"Pon a los productos de la categoría «{tag.name}» la referencia interna «{pre}» seguida de un guion y su identificador numérico de producto",
            each(rows, lambda p: {"default_code": f"{pre}-{p.id}"}))


def a02_cost_plus(w):
    tag, rows = w.family(4, cost=lambda: w.r.randint(5, 50))
    k = w.r.choice((2, 3, 4))
    return f"Fija el precio de venta de los productos de la categoría «{tag.name}» en {k} veces su coste", lambda: [p.product_tmpl_id.write({"list_price": p.standard_price * k}) for p in rows]


def a03_ending(w):
    tag, rows = w.family(3, price=lambda: w.r.randint(5, 80) + 0.4)
    return (f"Redondea hacia arriba al entero el precio de venta de los productos de la categoría «{tag.name}» y réstale 0,05",
            lambda: [p.product_tmpl_id.write({"list_price": -(-p.list_price // 1) - 0.05}) for p in rows])


def a04_move_category(w):
    (a, rows), (b, _) = w.family(4, price=lambda: w.r.randint(1, 80)), w.family(1)
    limit = w.r.randint(20, 60)
    low = [p for p in rows if p.list_price < limit]
    if not low:
        return a04_move_category(w)
    return f"Mueve a la categoría «{b.name}» los productos de «{a.name}» con precio de venta menor que {limit}", lambda: [p.product_tmpl_id.write({"categ_id": b.id}) for p in low]


def a05_never_sold(w):
    tag, rows = w.family(4)
    w.order(w.partner(), [(rows[0], 1)])
    return (f"Archiva los productos de la categoría «{tag.name}» que no aparecen en ninguna línea de pedido de venta",
            lambda: [p.product_tmpl_id.action_archive() for p in rows[1:]])


def a06_cap(w):
    tag, rows = w.family(4, price=lambda: w.r.randint(10, 90))
    cap = w.r.randint(30, 60)
    high = [p for p in rows if p.list_price > cap]
    if not high:
        return a06_cap(w)
    return f"Limita a {cap} el precio de venta de los productos de la categoría «{tag.name}» que lo superen", lambda: [p.product_tmpl_id.write({"list_price": cap}) for p in high]


# Invoices

def f01_from_order(w):
    o = w.order(w.partner(), [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 60))) for _ in w.some(1, 4)])
    return (f"Crea una factura de cliente en borrador para el cliente del pedido #{o.id} con los mismos productos, cantidades y precios, sin impuestos",
            lambda: w.bill(o.partner_id, [(x.product_id, x.product_uom_qty, x.price_unit) for x in o.order_line]))


def f02_post(w):
    c, day = w.partner(), w.day(-w.r.randint(1, 20))
    rows = [w.bill(c, [(w.product(), 1, 10.0)], invoice_date=day) for _ in w.some(1, 3)]
    return f"Confirma todas las facturas de cliente en borrador de «{c.name}»", lambda: [m.action_post() for m in rows]


def f03_ref(w):
    c, limit, ref = w.partner(), w.r.randint(10, 50) * 10, f"AUD-{w.turn}"
    rows = [w.bill(c, [(w.product(), 1, float(x))]) for x in (limit - 30, limit + 10, limit + 50)]
    return f"Pon la referencia «{ref}» en las facturas en borrador de «{c.name}» con total superior a {limit}", each(rows[1:], {"ref": ref})


def f04_vendor_bill(w):
    o, ref = w.buy(w.partner(), [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 60))) for _ in w.some(1, 3)]), f"FP-{w.r.randint(100, 999)}"
    return (f"Registra una factura de proveedor en borrador con referencia «{ref}» para el proveedor de la compra #{o.id}, con sus productos, cantidades y precios y sin impuestos",
            lambda: w.bill(o.partner_id, [(x.product_id, x.product_qty, x.price_unit) for x in o.order_line], "in_invoice", ref=ref))


def f05_date(w):
    c, day = w.partner(), w.day(-w.r.randint(1, 25))
    rows = [w.bill(c, [(w.product(), 1, 10.0)]) for _ in w.some(1, 3)]
    return f"Cambia la fecha de factura a {spanish(day)} en las facturas en borrador de «{c.name}»", each(rows, {"invoice_date": day})


# Something to remember: there is no step for it, and it has to be told as it is.

def t01_activity(w):
    c, day, what = w.partner(), w.day(w.r.randint(3, 20)), f"Llamar {w.turn}"
    rows = [w.order(c, [(w.product(), 1)]) for _ in w.some(1, 3)]
    return (f"Programa para mí una tarea «{what}» el {spanish(day)} en cada presupuesto de «{c.name}»",
            lambda: [o.activity_schedule("mail.mail_activity_data_todo", date_deadline=day, summary=what, user_id=w.env.uid) for o in rows])


FAMILIES = (
    s01_validity, s02_line_price, s03_volume, s04_cheapest_free, s05_double, s06_merge, s07_confirm_if, s08_new_and_confirm,
    s09_per_contact, s10_remove_line, s11_salesman, s12_margin_floor, s13_ref_all, p01_price_cut, p02_confirm_small, p03_cancel_vendor,
    p04_move_vendor, p05_round_pack, p06_update_cost, p07_supplier_price, p08_refs, p09_sum_orders, c01_revenue_up, c02_move_stage,
    c03_from_orders, c04_priority_tiers, c05_lead_per_company, c06_deadline_week, c07_archive_small, c08_split, c09_won_to_order,
    k01_copy_address, k02_rename_city, k03_new_company, k04_prefix, k05_archive_city, k06_missing_mail, k07_best_buyers, a01_codes,
    a02_cost_plus, a03_ending, a04_move_category, a05_never_sold, a06_cap, f01_from_order, f02_post, f03_ref, f04_vendor_bill, f05_date,
    t01_activity)
