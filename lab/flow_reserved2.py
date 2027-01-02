"""Second reserve of INV-02, written by zai/glm-5.4 after the engine was frozen. See docs/protocol-inv02b.md."""

from datetime import timedelta

from odoo import fields

from flow_families import CITIES, spanish
from flow_reserved import World, each


def ventas_01(w):
    o = w.order(w.partner(), [(w.product(), w.r.randint(1, 9)) for _ in w.some()])
    ref = w.name("Nota")
    return (f"Pon «{ref}» como referencia de cliente en el pedido #{o.id}",
            lambda: o.write({"client_order_ref": ref}))


def contactos_01(w):
    city = w.r.choice(CITIES)
    phone = f"9{w.r.randint(10000000, 99999999)}"
    rows = [w.partner(city=city) for _ in w.some()]
    with_phone = [w.partner(city=city, phone="911111111") for _ in w.some(1, 3)]
    other = [w.partner(city=w.r.choice([c for c in CITIES if c != city])) for _ in w.some(1, 2)]
    text = f"Pon el teléfono «{phone}» a los contactos principales de la ciudad «{city}» que no tengan teléfono"
    return text, lambda: w.env["res.partner"].search([
        ("parent_id", "=", False), ("city", "=", city), ("phone", "=", False)]).write({"phone": phone})


def productos_01(w):
    tag, rows = w.family(3)
    other = w.product()
    cost = round(w.r.uniform(3, 50), 2)
    return (f"Pon el coste de todos los productos de la categoría «{tag.name}» en {cost}",
            lambda: [row.write({"standard_price": cost}) for row in rows])


def cruzados_01(w):
    x = w.lead(w.partner(), w.r.randint(100, 5000))
    c = w.partner()
    other = w.lead(w.partner(), w.r.randint(100, 5000))
    text = (f"Crea un presupuesto en borrador para «{c.name}» con 1 unidad de «{w.product().name if False else ''}» "
            f"si la oportunidad #{x.id} tiene ingreso esperado de al menos {x.expected_revenue}")
    p = w.product()
    text = (f"Crea un presupuesto en borrador para «{c.name}» con 1 unidad de «{p.name}» "
            f"si el ingreso esperado de la oportunidad #{x.id} llega a {x.expected_revenue}; "
            f"la oportunidad #{other.id} no debe cambiar nada")
    return text, lambda: w.env["sale.order"].create({"partner_id": c.id, "order_line": [
        (0, 0, {"product_id": p.id, "product_uom_qty": 1})]})


def calculo_01(w):
    city = w.r.choice(CITIES)
    rows = [w.order(w.partner(city=city), [(w.product(), w.r.randint(1, 9))]) for _ in w.some()]
    otro = w.order(w.partner(city=w.r.choice([c for c in CITIES if c != city])), [(w.product(), 2)])
    total = sum(o.amount_untaxed for o in rows)
    name = w.name("Oportunidad")
    c = w.partner(city=city)
    return (f"Crea una oportunidad llamada «{name}» para «{c.name}» cuyo ingreso esperado sea el importe sin impuestos "
            f"total de los pedidos de los contactos de la ciudad «{city}»",
            lambda: w.lead(c, total, name=name))


def contactos_02(w):
    c = w.partner()
    kids = [w.partner(parent_id=c.id) for _ in w.some()]
    other = w.partner()
    other_kids = [w.partner(parent_id=other.id) for _ in w.some(1, 3)]
    zip_ = str(w.r.randint(10000, 99999))
    text = f"Pon el código postal «{zip_}» a todos los contactos hijos de «{c.name}»"
    return text, each(kids, {"zip": zip_})


def productos_02(w):
    p, q = w.product(), w.product()
    price = w.r.randint(10, 200)
    return (f"Cambia el precio de venta de «{p.name}» a {price}",
            lambda: p.write({"list_price": float(price)}))


def calculo_02(w):
    tag, rows = w.family(w.r.randint(3, 5))
    otro = w.product()
    media = sum(p.list_price for p in rows) / len(rows)
    p = w.r.choice(rows)
    return (f"Pon como precio de venta de «{p.name}» la media de los precios de venta de los productos "
            f"de la categoría «{tag.name}» antes del cambio, redondeada a 2 decimales",
            lambda: p.write({"list_price": round(media, 2)}))


def contactos_03(w):
    city = w.r.choice(CITIES)
    no_mail = [w.partner(city=city) for _ in w.some()]
    with_mail = [w.partner(city=city, email=f"{w.turn}@mail.example") for _ in w.some(1, 3)]
    text = f"Archiva los contactos principales de la ciudad «{city}» que no tengan correo electrónico"
    return text, lambda: w.env["res.partner"].search([
        ("parent_id", "=", False), ("city", "=", city), ("email", "=", False)]).write({"active": False})


def facturas_03(w):
    c = w.partner()
    limit = w.day(-w.r.randint(10, 40))
    rows = [w.bill(c, [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 60)))],
                   invoice_date=limit - timedelta(days=w.r.randint(1, 20))) for _ in w.some(3, 6)]
    keep = [w.bill(c, [(w.product(), 1, 7.0)], invoice_date=limit + timedelta(days=w.r.randint(1, 20)))
            for _ in w.some()]
    return (f"Confirma las facturas de cliente en borrador de «{c.name}» con fecha de factura anterior al {spanish(limit)}",
            lambda: [x.action_post() for x in rows])


def calculo_03(w):
    v = w.partner()
    rows = [w.buy(v, [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 50)))]) for _ in range(w.r.randint(3, 5))]
    other = w.buy(w.partner(), [(w.product(), 1, 1.0)])
    best = max(rows, key=lambda o: o.amount_untaxed)
    return (f"Archiva todos los productos de la compra #{best.id} de «{v.name}»",
            lambda: best.order_line.mapped("product_id").write({"active": False}))


def ventas_04(w):
    p, a = w.product(price=50), w.product(price=8)
    o = w.order(w.partner(), [(p, w.r.randint(2, 5)), (a, w.r.randint(2, 5)), (w.product(price=w.r.randint(15, 45)), w.r.randint(1, 4))])
    return (f"En el pedido #{o.id}, pon precio unitario 0 en la línea del producto con menor precio unitario",
            lambda: min(o.order_line, key=lambda l: l.price_unit).write({"price_unit": 0.0}))


def facturas_04(w):
    c = w.partner()
    p = w.product()
    q1, q2 = w.r.randint(1, 9), w.r.randint(1, 9)
    u = float(w.r.randint(5, 60))
    a = w.bill(c, [(p, q1, u)])
    b = w.bill(w.partner(), [(p, q2, u)])
    return (f"Crea una factura de cliente en borrador para «{c.name}» con {q1} + {q2} unidades de «{p.name}» "
            f"a {u} cada una y cancela la factura #{a.id}",
            lambda: (w.bill(c, [(p, q1 + q2, u)]), a.button_cancel()))


def cruzados_04(w):
    team = w.team()
    leads = [w.lead(w.partner(), w.r.randint(1000, 9000), team_id=team.id) for _ in range(w.r.randint(3, 6))]
    name = w.name("Artículo")
    price = w.r.randint(10, 50)
    text = (f"Crea el producto «{name}» con precio de venta {price} y ponle como coste la suma de los ingresos "
            f"esperados de las oportunidades del equipo «{team.name}», redondeada a 2 decimales")
    total = round(sum(l.expected_revenue for l in leads), 2)
    return text, lambda: w.env["product.product"].create({
        "name": name, "list_price": float(price), "standard_price": total,
        "taxes_id": False, "supplier_taxes_id": False})


def contactos_05(w):
    a, b = w.partner(), w.partner()
    mail = f"{w.turn}@mail.example"
    kids = [w.partner(parent_id=a.id, email=mail) for _ in w.some()]
    no_mail = [w.partner(parent_id=a.id) for _ in w.some(1, 2)]
    text = f"Pasa a depender de «{b.name}» los contactos hijos de «{a.name}» que tengan correo electrónico"
    return text, lambda: w.env["res.partner"].search([
        ("parent_id", "=", a.id), ("email", "!=", False)]).write({"parent_id": b.id})


def facturas_05(w):
    c, v = w.partner(), w.partner()
    o = w.bill(c, [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 60))) for _ in w.some(1, 3)])
    return (f"Crea una factura de proveedor en borrador para «{v.name}» con los mismos productos y cantidades "
            f"de la factura #{o.id}, usando como precio el coste de cada producto",
            lambda: w.bill(v, [(l.product_id, l.quantity, l.product_id.standard_price) for l in o.invoice_line_ids],
                           kind="in_invoice"))


def ventas_06(w):
    p = w.product(price=10)
    q = w.r.randint(4, 20) * 2
    o = w.order(w.partner(), [(p, q, 10.0), (w.product(), 3)])
    return (f"Divide la línea de «{p.name}» del pedido #{o.id} en dos líneas iguales de {q // 2} unidades cada una, con el mismo precio unitario",
            lambda: (o.write({"order_line": [(0, 0, {"product_id": p.id, "product_uom_qty": q // 2, "price_unit": 10.0})]}),
                     o.order_line.filtered(lambda l: l.product_id == p)[:1].write({"product_uom_qty": q // 2})))


def contactos_06(w):
    c = w.partner()
    role = w.name("Puesto")
    with_phone = [w.partner(parent_id=c.id, phone="944444444") for _ in w.some()]
    without = [w.partner(parent_id=c.id) for _ in w.some(1, 2)]
    text = (f"Pon el puesto «{role}» a los contactos hijos de «{c.name}» que tengan teléfono, "
            f"y archiva los que no lo tengan")
    return text, lambda: (w.env["res.partner"].search([
        ("parent_id", "=", c.id), ("phone", "!=", False)]).write({"function": role}),
        w.env["res.partner"].search([
            ("parent_id", "=", c.id), ("phone", "=", False)]).write({"active": False}))


def productos_06(w):
    tag, rows = w.family(5)
    n, pct = w.r.randint(2, 3), w.r.randint(5, 25)
    best = sorted(rows, key=lambda r: -r.list_price)[:n]
    return (f"Sube un {pct} % el precio de venta de los {n} productos con mayor precio de venta de la categoría "
            f"«{tag.name}», redondeado a 2 decimales",
            each(best, lambda r: {"list_price": round(r.list_price * (1 + pct / 100), 2)}))


def cruzados_06(w):
    v = w.partner()
    o = w.buy(v, [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 50))) for _ in range(w.r.randint(2, 4))])
    name = w.name("Contacto")
    total = o.amount_untaxed
    text = (f"Registra una factura de proveedor en borrador para «{v.name}» con los productos y cantidades de la compra #{o.id} "
            f"y como precio unitario en cada línea el coste de su producto")
    return text, lambda: w.env["account.move"].create({
        "partner_id": v.id, "move_type": "in_invoice", "invoice_line_ids": [
            (0, 0, {"product_id": l.product_id.id, "quantity": l.product_qty,
                    "price_unit": l.product_id.standard_price, "tax_ids": False}) for l in o.order_line]})


def ventas_07(w):
    c = w.partner()
    rows = [w.order(c, [(w.product(price=w.r.randint(5, 50)), w.r.randint(1, 20))]) for _ in w.some(3, 6)]
    big = max(rows, key=lambda x: x.amount_untaxed)
    ref = w.name("Urgente")
    return (f"Pon la referencia de cliente «{ref}» en el presupuesto de «{c.name}» con mayor importe sin impuestos",
            lambda: big.write({"client_order_ref": ref}))


def contactos_07(w):
    c, p = w.partner(), w.product(price=15)
    q = w.r.randint(2, 12)
    ref = f"HIJOS-{w.turn}"
    kids = [w.partner(parent_id=c.id) for _ in w.some()]
    other_kid = w.partner(parent_id=w.partner().id)
    old = w.order(kids[0], [(p, 1)])
    text = (f"Crea un presupuesto de {q} unidades de «{p.name}» para cada contacto hijo de «{c.name}» "
            f"y ponles la referencia de cliente «{ref}»")
    return text, lambda: [w.order(k, [(p, q)], client_order_ref=ref) for k in kids]


def productos_07(w):
    parent = w.env["product.category"].create({"name": w.name("Familia")})
    tag, rows = w.family(4)
    for row in rows:
        row.write({"categ_id": parent.id})
    name = w.name("Familia")
    return (f"Crea una categoría «{name}» dentro de «{parent.name}» y mueve a ella los productos de «{parent.name}» "
            f"cuyo precio de venta sea al menos el doble de su coste",
            lambda: w.env["product.category"].create({"name": name, "parent_id": parent.id})
            and [row.write({"categ_id": w.env["product.category"].search([("name", "=", name)]).id})
                 for row in rows if row.list_price >= 2 * row.standard_price])


def cruzados_07(w):
    c, p = w.partner(), w.product()
    n = w.r.randint(3, 9)
    o = w.order(c, [(p, n)])
    limit = n * p.list_price
    text = (f"Confirma el pedido #{o.id}; después registra una factura de cliente en borrador para «{c.name}» "
            f"con las líneas del pedido, y crea una oportunidad para «{c.name}» con ingreso esperado {limit}")
    def solve():
        o.action_confirm()
        w.env["account.move"].create({
            "partner_id": c.id, "move_type": "out_invoice", "invoice_line_ids": [
                (0, 0, {"product_id": l.product_id.id, "quantity": l.product_uom_qty,
                        "price_unit": l.price_unit, "tax_ids": False}) for l in o.order_line]})
        w.env["crm.lead"].create({
            "name": w.name("Oportunidad"), "type": "opportunity",
            "partner_id": c.id, "expected_revenue": limit})
    return text, solve


def calculo_07(w):
    tag, rows = w.family(w.r.randint(3, 5))
    umbral = w.r.randint(2, 4)
    v = w.partner()
    comprados = [w.order(w.partner(), [(p, w.r.randint(1, 9))]) for p in rows]
    faltan = []
    for p in rows:
        vendido = sum(l.product_uom_qty for o in comprados for l in o.order_line if l.product_id == p)
        if vendido < umbral:
            faltan.append((p, umbral - vendido))
    if not faltan:
        return calculo_07(w)
    return (f"Para cada producto de la categoría «{tag.name}» cuyas unidades vendidas en todos los pedidos sean "
            f"menores que {umbral}, crea una solicitud de compra a «{v.name}» de las unidades que faltan hasta "
            f"{umbral}, al precio de coste del producto",
            lambda: [w.buy(v, [(p, q, p.standard_price)]) for p, q in faltan])


def ventas_08(w):
    c = w.partner()
    p = w.product(price=20)
    leads = [w.lead(c, w.r.randint(100, 2000)) for _ in w.some(2, 4)]
    total = sum(x.expected_revenue for x in leads)
    qty = w.r.randint(2, 9)
    return (f"Crea un presupuesto para «{c.name}» con {qty} unidades de «{p.name}» a un precio unitario igual al ingreso esperado medio de sus oportunidades, redondeado a 2 decimales",
            lambda: w.order(c, [(p, qty, round(total / len(leads), 2))]))


def contactos_08(w):
    c = w.partner()
    kids = [w.partner(parent_id=c.id) for _ in w.some()]
    other = w.partner(parent_id=w.partner().id)
    leads = [w.lead(c, w.r.randint(100, 5000)) for _ in w.some()]
    lead_other = w.lead(w.partner(), 999)
    name = w.name("Campaña")
    text = (f"Crea una oportunidad llamada «{name}» para cada contacto hijo de «{c.name}», "
            f"con un ingreso esperado igual a la suma de los ingresos esperados de las oportunidades de «{c.name}»")
    return text, lambda: [w.lead(k, sum(x.expected_revenue for x in leads), name=name) for k in kids]


def productos_08(w):
    c = w.partner()
    products = [w.product() for _ in w.some(2, 3)]
    orders = [w.order(c, [(p, w.r.randint(1, 9), float(w.r.randint(5, 50))) for p in products])
              for _ in w.some(2, 3)]
    other = w.order(w.partner(), [(products[0], 2, 99.0)])
    return (f"Pon como coste de los productos que aparecen en los pedidos en borrador de «{c.name}» la media de los "
            f"precios unitarios con que aparecen en esos pedidos, redondeada a 2 decimales",
            lambda: [p.write({"standard_price": round(sum(
                line.price_unit for o in orders for line in o.order_line if line.product_id == p) /
                sum(1 for o in orders for line in o.order_line if line.product_id == p), 2)}) for p in products])


def cruzados_08(w):
    v = w.partner()
    o = w.buy(v, [(w.product(), w.r.randint(2, 12), float(w.r.randint(5, 50))) for _ in range(w.r.randint(1, 3))])
    c = w.partner()
    ref = w.name("Referencia")
    text = (f"Crea un presupuesto para «{c.name}» con los productos y cantidades de la compra #{o.id}, "
            f"con precio unitario igual al coste de cada producto más un 20 %, redondeado a 2 decimales, "
            f"y con referencia de cliente «{ref}»")
    return text, lambda: w.env["sale.order"].create({
        "partner_id": c.id, "client_order_ref": ref, "order_line": [
            (0, 0, {"product_id": l.product_id.id, "product_uom_qty": l.product_qty,
                    "price_unit": round(l.product_id.standard_price * 1.2, 2)}) for l in o.order_line]})


def calculo_08(w):
    equipos = [w.team() for _ in range(2)]
    leads = {}
    for t in equipos:
        vals = w.r.sample(range(200, 9000, 13), w.r.randint(3, 5))
        leads[t.id] = [w.lead(w.partner(), float(v), team_id=t.id) for v in vals]
    best = {t.id: max(leads[t.id], key=lambda x: x.expected_revenue) for t in equipos}
    return ("Pon prioridad muy alta a la oportunidad con mayor ingreso esperado dentro de cada uno de los equipos "
            "«" + "» y «".join(t.name for t in equipos) + "»",
            lambda: [l.write({"priority": "3"}) for l in best.values()])


def ventas_09(w):
    c, d = w.partner(), w.partner()
    o = w.order(c, [(w.product(price=w.r.choice([7.0, 25.0])), w.r.randint(1, 6)) for _ in w.some(2, 4)])
    limit = w.r.choice([40, 100, 150])
    ref = w.name("Rama")
    return (f"Si el pedido #{o.id} supera {limit} sin impuestos, confírmalo; si no, crea una copia para «{d.name}» con la referencia de cliente «{ref}»",
            lambda: o.action_confirm() if o.amount_untaxed > limit else o.copy({"partner_id": d.id, "client_order_ref": ref}))


def contactos_09(w):
    city = w.r.choice(CITIES)
    ref = f"TOP-{w.turn}"
    phone = f"6{w.r.randint(10000000, 99999999)}"
    counts = w.r.sample(range(1, 8), w.r.randint(4, 6))
    rows = [w.partner(city=city) for _ in counts]
    for row, k in zip(rows, counts):
        for _ in range(k):
            w.partner(parent_id=row.id)
    outsider = w.partner(city=w.r.choice([c for c in CITIES if c != city]))
    w.partner(parent_id=outsider.id)
    n = w.r.randint(1, 2)
    best = sorted(rows, key=lambda x: -len(x.child_ids))[:n]
    text = (f"Pon la referencia interna «{ref}» a los {n} contactos de la ciudad «{city}» que tienen más "
            f"contactos hijos, y pon el teléfono «{phone}» a los hijos de esos contactos")
    return text, lambda: (each(best, {"ref": ref})(),
                          [ch.write({"phone": phone}) for row in best for ch in row.child_ids])


def productos_09(w):
    tag, rows = w.family(5, standard_price=lambda: float(w.r.randint(2, 60)))
    other = w.product()
    limit, pct = w.r.randint(25, 45), w.r.randint(5, 20)
    return (f"En la categoría «{tag.name}», archiva los productos con coste mayor que {limit} y sube un {pct} % "
            f"el precio de venta de los demás productos de esa categoría, redondeado a 2 decimales",
            lambda: [row.write({"active": False}) for row in rows if row.standard_price > limit] +
                   [row.write({"list_price": round(row.list_price * (1 + pct / 100), 2)})
                    for row in rows if row.standard_price <= limit])


def facturas_09(w):
    c = w.partner()
    p, s = w.product(), w.product()
    n = w.r.randint(2, 8)
    limit = w.r.randint(4, 12) * 10
    a = w.bill(c, [(p, w.r.randint(1, 9), float(w.r.randint(5, 60)))])
    b = w.bill(c, [(s, w.r.randint(1, 9), float(w.r.randint(5, 60)))])
    b.button_cancel()
    text = (f"Si la factura #{a.id} sigue en borrador, añádele una línea de {n} unidades de «{s.name}» "
            f"a precio {limit}; en cualquier caso, crea una factura de proveedor en borrador para «{c.name}» "
            f"con 1 unidad de «{p.name}» a precio 1")
    return text, lambda: (
        a.invoice_line_ids.create({"move_id": a.id, "product_id": s.id, "quantity": n,
                                  "price_unit": float(limit), "tax_ids": False})
        if a.state == "draft" else None,
        w.bill(c, [(p, 1, 1.0)], kind="in_invoice"))


def cruzados_09(w):
    c = w.partner()
    a = w.order(c, [(w.product(), w.r.randint(1, 5), float(w.r.randint(10, 60)))])
    b = w.order(c, [(w.product(), w.r.randint(1, 5), float(w.r.randint(10, 60)))])
    other = w.order(w.partner(), [(w.product(), 1, 15.0)])
    text = (f"Registra una única factura de cliente en borrador para «{c.name}» que junte las líneas de los pedidos "
            f"#{a.id} y #{b.id}, con sus productos, cantidades y precios unitarios")
    return text, lambda: w.env["account.move"].create({
        "partner_id": c.id, "move_type": "out_invoice", "invoice_line_ids": [
            (0, 0, {"product_id": l.product_id.id, "quantity": l.product_uom_qty,
                    "price_unit": l.price_unit, "tax_ids": False})
            for o in (a, b) for l in o.order_line]})


FAMILIES = (
    ventas_01,
    contactos_01,
    productos_01,
    cruzados_01,
    calculo_01,
    contactos_02,
    productos_02,
    calculo_02,
    contactos_03,
    facturas_03,
    calculo_03,
    ventas_04,
    facturas_04,
    cruzados_04,
    contactos_05,
    facturas_05,
    ventas_06,
    contactos_06,
    productos_06,
    cruzados_06,
    ventas_07,
    contactos_07,
    productos_07,
    cruzados_07,
    calculo_07,
    ventas_08,
    contactos_08,
    productos_08,
    cruzados_08,
    calculo_08,
    ventas_09,
    contactos_09,
    productos_09,
    facturas_09,
    cruzados_09,
)
