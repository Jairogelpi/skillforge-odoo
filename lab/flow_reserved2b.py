"""Second reserve of INV-02, written by zai/glm-5.4 after the engine was frozen. See docs/protocol-inv02b.md."""

from datetime import timedelta

from odoo import fields

from flow_families import CITIES, spanish
from flow_reserved import World, each


def crm_01(w):
    a, b = w.stage(), w.stage()
    rows = [w.lead(w.partner(), w.r.randint(100, 5000), stage_id=a.id) for _ in w.some()]
    other = w.lead(w.partner(), 500, stage_id=w.stage().id)
    return (f"Pasa todas las oportunidades de la etapa «{a.name}» a la etapa «{b.name}»",
            lambda: [x.write({"stage_id": b.id}) for x in rows])


def contactos_01(w):
    parent = w.partner()
    kids = [w.partner(parent_id=parent.id, phone=None if w.r.random() < 0.5 else "600000000") for _ in w.some()]
    lone = w.partner()
    tel = f"9{w.r.randint(10000000, 99999999)}"
    return (f"Pon el teléfono «{tel}» a los contactos hijos de «{parent.name}» que no tengan teléfono",
            lambda: [k.write({"phone": tel}) for k in kids if not k.phone])


def productos_01(w):
    tag, rows = w.family(3)
    worst = min(rows, key=lambda x: x.list_price - x.standard_price)
    return (f"En la categoría «{tag.name}», pon al producto con menor diferencia entre precio de venta y coste un precio de venta igual a su coste más 10",
            lambda: worst.write({"list_price": worst.standard_price + 10}))


def facturas_01(w):
    c, p = w.partner(), w.product(price=15)
    other = w.partner()
    inv = w.bill(c, [(p, w.r.randint(2, 9), 15.0), (w.product(price=30), w.r.randint(1, 5), 30.0)])
    w.bill(other, [(p, w.r.randint(1, 4), 15.0)])
    pct = w.r.choice([5, 10, 15])
    return (f"Aplica un {pct} % de descuento a todas las líneas de la factura #{inv.id} en borrador",
            lambda: inv.invoice_line_ids.write({"discount": pct}))


def ventas_02(w):
    c, p, q = w.partner(), w.product(), w.r.randint(2, 40)
    o = w.order(c, [(p, q, 12.5), (w.product(price=30), 3, 30.0)])
    text = (f"Pon la descripción «{w.name('Nota')}» en la línea de «{p.name}» del pedido #{o.id}")
    return text, lambda: o.order_line.filtered(lambda l: l.product_id == p).write({"name": text.split("«")[1].split("»")[0]})


def compras_02(w):
    p, v = w.product(), w.partner()
    price, qty = float(w.r.randint(5, 60)), w.r.randint(5, 50)
    return (f"Da de alta a «{v.name}» como proveedor de «{p.name}» con precio {price} a partir de una cantidad mínima de {qty}",
            lambda: w.env["product.supplierinfo"].create({
                "partner_id": v.id, "product_tmpl_id": p.product_tmpl_id.id,
                "price": price, "min_qty": qty}))


def crm_02(w):
    t = w.team()
    pct = w.r.randint(5, 25)
    rows = [w.lead(w.partner(), float(w.r.randint(100, 8000)), team_id=t.id) for _ in w.some()]
    other = w.lead(w.partner(), 1000.0, team_id=w.team().id)
    return (f"Aumenta un {pct} % el ingreso esperado de las oportunidades del equipo «{t.name}»",
            lambda: [x.write({"expected_revenue": round(x.expected_revenue * (1 + pct / 100), 2)}) for x in rows])


def contactos_02(w):
    parent = w.partner()
    city, other = w.r.sample(CITIES, 2)
    rows = [w.partner(parent_id=parent.id, city=w.r.choice([city, other])) for _ in w.some()]
    top = w.partner(city=city)
    return (f"Archiva los contactos hijos de «{parent.name}» que tengan como ciudad «{city}»",
            lambda: [k.write({"active": False}) for k in rows if k.city == city])


def facturas_02(w):
    c = w.partner()
    limit = w.r.randint(100, 900)
    ref = w.name("Referencia")
    rows = [w.bill(c, [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 60)))]) for _ in w.some(2, 5)]
    w.bill(w.partner(), [(w.product(), 2, 20.0)])
    small = [x for x in rows if x.amount_untaxed < limit]
    return (f"Pon la referencia «{ref}» a las facturas en borrador de «{c.name}» cuyo importe sin impuestos sea inferior a {limit}",
            lambda: [x.write({"ref": ref}) for x in small])


def cruzados_02(w):
    c = w.partner()
    b = w.bill(c, [(w.product(), w.r.randint(1, 6), float(w.r.randint(5, 60))) for _ in range(w.r.randint(2, 3))])
    w.bill(w.partner(), [(w.product(), 2, 30.0)])  # factura que no debe afectar
    text = (f"Pon como precio de venta de los productos de la factura #{b.id} "
            f"el precio unitario que tienen en sus líneas")
    return text, lambda: [line.product_id.write({"list_price": line.price_unit}) for line in b.invoice_line_ids]


def calculo_02(w):
    tag, rows = w.family(w.r.randint(3, 6))
    caro = max(rows, key=lambda p: p.list_price)
    return (f"Archiva todos los productos de la categoría «{tag.name}» salvo «{caro.name}»",
            lambda: [p.write({"active": False}) for p in rows if p != caro])


def ventas_03(w):
    ref = w.name("Referencia")
    c = w.partner()
    rows = [w.order(c, [(w.product(), w.r.randint(1, 9))]) for _ in w.some(2, 4)]
    w.order(w.partner(), [(w.product(), 1)])
    return (f"Pon la referencia de cliente «{ref}» en todos los pedidos de «{c.name}» que no tengan referencia de cliente",
            lambda: [r.write({"client_order_ref": ref}) for r in rows])


def compras_03(w):
    v, ref = w.partner(), w.name("Ref")
    rows = [w.buy(v, [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 50)))]) for _ in w.some()]
    w.buy(w.partner(), [(w.product(), 1, 10.0)])
    return (f"Pon «{ref}» como referencia de proveedor en todas las compras en borrador de «{v.name}»",
            lambda: [o.write({"partner_ref": ref}) for o in rows])


def facturas_03(w):
    c, a, b = w.partner(), w.product(price=12), w.product(price=25)
    inv = w.bill(c, [(a, w.r.randint(2, 8), 12.0), (b, w.r.randint(1, 4), 25.0)])
    q = w.r.randint(2, 6)
    return (f"Pon {q} unidades en todas las líneas de la factura #{inv.id} en borrador",
            lambda: inv.invoice_line_ids.write({"quantity": q}))


def cruzados_03(w):
    v, c = w.partner(), w.partner()
    rows = [w.buy(v, [(w.product(), w.r.randint(1, 8), float(w.r.randint(4, 50)))]) for _ in range(w.r.randint(1, 3))]
    w.buy(w.partner(), [(w.product(), 3, 20.0)])  # compra de otro proveedor
    text = (f"Para cada solicitud de compra en borrador de «{v.name}», crea un presupuesto para «{c.name}» "
            f"con los mismos productos y cantidades, usando como precio el precio unitario de la línea de compra")
    return text, lambda: [w.env["sale.order"].create({
        "partner_id": c.id,
        "order_line": [(0, 0, {"product_id": l.product_id.id, "product_uom_qty": l.product_qty,
                               "price_unit": l.price_unit}) for l in po.order_line]}) for po in rows]


def compras_04(w):
    tag, rows = w.family()
    v = w.partner()
    m = w.r.randint(5, 25)
    def make(p):
        return lambda: w.env["product.supplierinfo"].create({
            "partner_id": v.id, "product_tmpl_id": p.product_tmpl_id.id,
            "price": round(p.standard_price * (1 + m / 100.0), 2), "min_qty": 1})
    return (f"Da de alta a «{v.name}» como proveedor de cada producto de la categoría «{tag.name}» "
            f"con cantidad mínima 1 y precio igual a su coste más un {m} %, redondeado a 2 decimales",
            lambda: [make(p)() for p in rows])


def crm_04(w):
    t = w.team()
    limit = w.r.randint(500, 3000)
    rows = [w.lead(w.partner(), float(w.r.randint(100, 6000)), team_id=t.id) for _ in w.some(3, 6)]
    other = w.lead(w.partner(), 9000.0, team_id=w.team().id)
    return (f"En el equipo «{t.name}», pon prioridad alta a las oportunidades con ingreso esperado superior a {limit} "
            f"y prioridad baja al resto",
            lambda: [x.write({"priority": "2" if x.expected_revenue > limit else "0"}) for x in rows])


def facturas_04(w):
    c = w.partner()
    a = w.bill(c, [(w.product(), w.r.randint(1, 5), 20.0)])
    b = w.bill(c, [(w.product(), w.r.randint(1, 5), 35.0)])
    w.bill(w.partner(), [(w.product(), 1, 10.0)])
    return (f"Crea una factura de cliente en borrador para «{c.name}» que junte las líneas de las facturas #{a.id} y #{b.id}, "
            f"con sus productos, cantidades y precios unitarios",
            lambda: w.bill(c, [(line.product_id, line.quantity, line.price_unit)
                               for inv in (a, b) for line in inv.invoice_line_ids]))


def cruzados_04(w):
    city = w.r.choice(CITIES)
    ref = f"VIP {w.turn}"
    with_orders = [w.partner(city=city) for _ in range(w.r.randint(1, 3))]
    without = [w.partner(city=city) for _ in range(w.r.randint(1, 2))]
    orders = [w.order(c, [(w.product(), 2)]) for c in with_orders]
    for o in orders:
        o.action_confirm()
    w.order(w.partner(), [(w.product(), 1)])  # cliente de otra ciudad
    text = (f"Pon la referencia interna «{ref}» a los contactos de la ciudad «{city}» "
            f"que tengan al menos un pedido de venta confirmado; los demás contactos de esa ciudad no deben cambiar")
    return text, lambda: w.env["res.partner"].search([
        ("city", "=", city), ("sale_order_ids.state", "=", "sale")]).write({"ref": ref})


def calculo_04(w):
    c = w.partner()
    total = w.r.randint(100, 900) * 10
    x = w.lead(c, total)
    n = w.r.randint(3, 5)
    parte = round(total / n, 2)
    return (f"Reparte la oportunidad #{x.id} en {n} oportunidades nuevas para «{c.name}», cada una con ingreso esperado {parte} y nombre «Parte {w.turn}» más su número del 1 al {n}; deja la original con ingreso 0",
            lambda: ([w.env["crm.lead"].create({"name": f"Parte {w.turn} {i}", "type": "opportunity", "partner_id": c.id, "expected_revenue": parte}) for i in range(1, n + 1)], x.write({"expected_revenue": 0})))


def compras_05(w):
    v = w.partner()
    p = w.product()
    price = float(w.r.randint(5, 60))
    w.env["product.supplierinfo"].create({"partner_id": v.id, "product_tmpl_id": p.product_tmpl_id.id,
                                          "price": price, "min_qty": 1})
    o = w.buy(v, [(p, w.r.randint(1, 9), float(w.r.randint(50, 90)))])
    other = w.product()
    w.env["product.supplierinfo"].create({"partner_id": v.id, "product_tmpl_id": other.product_tmpl_id.id,
                                          "price": price + 10, "min_qty": 1})
    o2 = w.buy(w.partner(), [(other, 2, 30.0)])
    return (f"En las compras en borrador de «{v.name}», pon en cada línea de «{p.name}» como precio unitario "
            f"el precio que ese proveedor tiene dado de alta para ese producto",
            lambda: o.order_line.filtered(lambda l: l.product_id == p).write({"price_unit": price}))


def crm_05(w):
    c = w.partner()
    day = w.day(w.r.randint(5, 40))
    empty = [w.lead(c, float(w.r.randint(100, 900))) for _ in w.some(1, 3)]
    dated = [w.lead(c, 500.0, date_deadline=w.day(-3)) for _ in w.some(1, 2)]
    other = w.lead(w.partner(), 500.0)
    return (f"Pon como fecha de cierre prevista el {spanish(day)} a las oportunidades de «{c.name}» que no tengan fecha",
            lambda: [x.write({"date_deadline": day}) for x in empty])


def contactos_05(w):
    parent = w.partner()
    other = w.partner()
    rows = [w.partner(parent_id=parent.id) for _ in w.some()]
    extra = [w.partner(parent_id=other.id) for _ in w.some()]
    return (f"Añade al final del nombre de cada contacto hijo de «{parent.name}» el texto « · {parent.name}»",
            lambda: [k.write({"name": f"{k.name} · {parent.name}"}) for k in rows])


def productos_05(w):
    tag, rows = w.family(5)
    best = sorted(rows, key=lambda x: -x.list_price)[:2]
    return (f"De la categoría «{tag.name}», sube un 20 % el precio de venta, redondeado a 2 decimales, a los 2 productos con mayor precio de venta",
            lambda: [p.write({"list_price": round(p.list_price * 1.20, 2)}) for p in best])


def facturas_05(w):
    c = w.partner()
    p = w.product(price=10, cost=8)
    q = w.product(price=6, cost=5)
    inv = w.bill(c, [(p, 3, 6.0), (q, 2, 4.0)])
    return (f"En la factura #{inv.id} en borrador, sube el precio unitario hasta el coste del producto "
            f"en las líneas que se venden por debajo del coste",
            lambda: [line.write({"price_unit": line.product_id.standard_price})
                     for line in inv.invoice_line_ids if line.price_unit < line.product_id.standard_price])


def cruzados_05(w):
    tag, rows = w.family(w.r.randint(3, 5), list_price=lambda: float(w.r.randint(5, 90)))
    c = w.partner()
    limit = w.r.randint(30, 60)
    text = (f"Crea un presupuesto para «{c.name}» con una línea por cada producto de la categoría «{tag.name}» "
            f"cuyo precio de venta sea inferior a {limit}, con 2 unidades y el precio de venta del producto")
    return text, lambda: w.env["sale.order"].create({
        "partner_id": c.id,
        "order_line": [(0, 0, {"product_id": p.id, "product_uom_qty": 2, "price_unit": p.list_price})
                       for p in rows if p.list_price < limit]})


def ventas_06(w):
    c = w.partner()
    rows = [w.order(c, [(w.product(price=w.r.randint(10, 50)), 2, float(w.r.randint(10, 50)))]) for _ in w.some(3, 5)]
    o = w.order(c, [(w.product(price=20), 1, 20.0)])
    return (f"Añade al pedido #{o.id} una línea del producto «{o.order_line.product_id.name}» con cantidad 1 "
            f"y como precio unitario la media de los importes sin impuestos de los demás pedidos de «{c.name}», redondeada a 2 decimales",
            lambda: o.write({"order_line": [(0, 0, {"product_id": o.order_line[0].product_id.id, "product_uom_qty": 1,
                                                    "price_unit": round(sum(x.amount_untaxed for x in rows) / len(rows), 2)})]}))


def contactos_06(w):
    city, new_parent = w.r.choice(CITIES), w.partner()
    olds = [w.partner(city=city) for _ in w.some()]
    rows = [k for old in olds for k in [w.partner(parent_id=old.id) for _ in w.some()]]
    keep = [w.partner(parent_id=w.partner(city="Sevilla").id) for _ in w.some()]
    return (f"Reasigna los contactos hijos de los contactos de la ciudad «{city}» para que su contacto principal sea «{new_parent.name}»",
            lambda: [k.write({"parent_id": new_parent.id}) for k in rows])


def facturas_06(w):
    c = w.partner()
    o = w.order(c, [(w.product(), w.r.randint(1, 10)) for _ in range(w.r.randint(2, 4))])
    w.order(w.partner(), [(w.product(), 2)])
    return (f"Crea una factura de cliente en borrador para «{c.name}» con los productos, cantidades y precios unitarios del pedido #{o.id}",
            lambda: w.bill(c, [(line.product_id, line.product_uom_qty, line.price_unit) for line in o.order_line]))


def compras_07(w):
    v = w.partner()
    p1, p2, p3 = w.product(), w.product(), w.product()
    a = w.buy(v, [(p1, w.r.randint(1, 5), float(w.r.randint(5, 40)))])
    b = w.buy(v, [(p2, w.r.randint(1, 5), float(w.r.randint(5, 40))), (p3, w.r.randint(1, 5), float(w.r.randint(5, 40)))])
    w.buy(w.partner(), [(p1, 1, 10.0)])
    lines = a.order_line + b.order_line
    return (f"Crea una compra nueva para «{v.name}» que reúna los productos, cantidades y precios de las compras "
            f"#{a.id} y #{b.id}, y cancela esas dos compras",
            lambda: (w.env["purchase.order"].create({"partner_id": v.id, "order_line": [
                (0, 0, {"product_id": l.product_id.id, "product_qty": l.product_qty, "price_unit": l.price_unit})
                for l in lines]}),
                (a + b).write({"state": "cancel"})))


def crm_07(w):
    x = w.lead(w.partner(), float(w.r.randint(200, 2000)))
    p = w.product(price=10)
    other = w.lead(w.partner(), 500.0)
    q = w.r.randint(2, 9)
    return (f"Crea un presupuesto en borrador para el cliente de la oportunidad #{x.id} con {q} unidades de "
            f"«{p.name}» a un precio unitario igual al ingreso esperado de esa oportunidad",
            lambda: w.env["sale.order"].create({"partner_id": x.partner_id.id, "order_line": [
                (0, 0, {"product_id": p.id, "product_uom_qty": q, "price_unit": x.expected_revenue})]}))


def contactos_07(w):
    city = w.r.choice(CITIES)
    parents = [w.partner(city=city) for _ in w.some()]
    kids = {p.id: [w.partner(parent_id=p.id) for _ in w.some()] for p in parents}
    no_kids = w.partner(city=city)
    return (f"En el comentario de cada contacto de la ciudad «{city}» que tenga contactos hijos, escribe «{w.turn} hijos: » "
            f"seguido del número exacto de sus contactos hijos",
            lambda: [p.write({"comment": f"{w.turn} hijos: {len(kids[p.id])}"}) for p in parents])


def productos_07(w):
    tag, rows = w.family(4)
    c = w.partner()
    picked = w.r.sample(rows, 2)
    o1 = w.order(c, [(picked[0], 2, 30.0)])
    o2 = w.order(c, [(picked[1], 3, 45.0)])
    new = round((30 + 45) / 2, 2)
    return (f"Fija en {new} el precio de venta de los productos «{picked[0].name}» y «{picked[1].name}», que es la media de los precios unitarios de las líneas de los pedidos #{o1.id} y #{o2.id}",
            lambda: [p.write({"list_price": new}) for p in picked])


def facturas_07(w):
    c = w.partner()
    day = w.r.randint(5, 60)
    rows = [w.bill(c, [(w.product(), w.r.randint(1, 6), 12.0)]) for _ in w.some(2, 4)]
    w.bill(w.partner(), [(w.product(), 1, 12.0)])
    return (f"Pon como fecha de vencimiento el {spanish(w.day(day))} en todas las facturas de cliente en borrador de «{c.name}»",
            lambda: [x.write({"invoice_date_due": w.day(day)}) for x in rows])


def cruzados_07(w):
    v = w.partner()
    vendors = [v] + [w.partner() for _ in range(w.r.randint(1, 2))]
    prods = [w.product(seller_ids=[(0, 0, {"partner_id": vendors[i % len(vendors)].id,
                                           "price": float(w.r.randint(3, 20))})])
             for i in range(w.r.randint(2, 4))]
    o = w.order(w.partner(), [(p, w.r.randint(2, 10)) for p in prods])
    text = (f"Confirma el pedido #{o.id} y crea una solicitud de compra por cada proveedor distinto de sus productos, "
            f"con las líneas de los productos que suministra, la cantidad pedida y como precio el de su ficha de proveedor")
    def solve():
        o.action_confirm()
        for vnd in vendors:
            lines = o.order_line.filtered(lambda l: vnd in l.product_id.seller_ids.partner_id)
            if lines:
                w.env["purchase.order"].create({"partner_id": vnd.id, "order_line": [
                    (0, 0, {"product_id": l.product_id.id, "product_qty": l.product_uom_qty,
                            "price_unit": l.product_id.seller_ids.filtered(
                                lambda s: s.partner_id == vnd)[:1].price}) for l in lines]})
    return text, solve


def ventas_08(w):
    c = w.partner()
    least = w.r.randint(100, 500)
    ref = w.name("Pedido")
    o = w.order(c, [(w.product(price=w.r.randint(20, 60)), w.r.randint(1, 10), float(w.r.randint(20, 60))) for _ in w.some(2, 4)])
    other = w.order(w.partner(), [(w.product(), 2, 25.0)])
    def solve():
        if o.amount_untaxed >= least:
            o.action_confirm()
        else:
            o.write({"client_order_ref": ref})
    return (f"Confirma el presupuesto #{o.id} si su importe sin impuestos es de al menos {least}; "
            f"si no llega, ponle la referencia de cliente «{ref}» y déjalo en borrador", solve)


def compras_08(w):
    v = w.partner()
    ps = [w.product() for _ in range(3)]
    o = w.buy(v, [(p, w.r.randint(1, 9), float(w.r.randint(5, 60))) for p in ps])
    w.buy(w.partner(), [(ps[0], 1, 2.0)])
    return (f"Para cada producto de la compra #{o.id}, da de alta a «{v.name}» como proveedor con cantidad mínima 1 "
            f"y el precio unitario que tiene ese producto en la compra",
            lambda: [w.env["product.supplierinfo"].create({
                "partner_id": v.id, "product_tmpl_id": l.product_id.product_tmpl_id.id,
                "price": l.price_unit, "min_qty": 1}) for l in o.order_line])


def crm_08(w):
    x = w.lead(w.partner(), float(w.r.randint(300, 900)))
    n = w.r.randint(2, 4)
    other = w.lead(w.partner(), 500.0)
    part = round(x.expected_revenue / n, 2)
    last = round(x.expected_revenue - part * (n - 1), 2)
    return (f"Reparte la oportunidad #{x.id} en {n} oportunidades nuevas para el mismo cliente y con el mismo nombre, "
            f"dividiendo el ingreso esperado a partes iguales redondeadas a 2 decimales (la última se queda con el resto), "
            f"y archiva la original",
            lambda: [
                x.write({"active": False}),
                [w.env["crm.lead"].create({"name": x.name, "type": "opportunity", "partner_id": x.partner_id.id,
                                           "expected_revenue": part}) for _ in range(n - 1)],
                w.env["crm.lead"].create({"name": x.name, "type": "opportunity", "partner_id": x.partner_id.id,
                                          "expected_revenue": last}),
            ])


def productos_08(w):
    tag, rows = w.family(4)
    v = w.partner()
    picked = w.r.sample(rows, 2)
    price = float(w.r.randint(4, 30))
    o = w.buy(v, [(picked[0], 5, price), (picked[1], 2, price + 5)])
    return (f"Actualiza el coste de los productos de la compra #{o.id} con el precio unitario de su línea",
            lambda: [line.product_id.write({"standard_price": line.price_unit}) for line in o.order_line])


def facturas_08(w):
    v = w.partner()
    o = w.buy(v, [(w.product(), w.r.randint(1, 8), 9.0), (w.product(), w.r.randint(1, 8), 21.0)])
    w.buy(w.partner(), [(w.product(), 1, 5.0)])
    ref = w.name("Referencia")
    return (f"Registra una factura de proveedor en borrador con referencia «{ref}» para «{v.name}» "
            f"copiando productos, cantidades y precios unitarios de la compra #{o.id}",
            lambda: w.bill(v, [(line.product_id, line.product_qty, line.price_unit)
                               for line in o.order_line], kind="in_invoice", ref=ref))


def calculo_08(w):
    tag, rows = w.family(w.r.randint(3, 5))
    c = w.partner()
    o = w.order(c, [(p, w.r.randint(1, 6)) for p in rows])
    vmin = w.partner()
    vother = w.partner()
    return (f"Por cada línea del pedido #{o.id}, crea una solicitud de compra a «{vmin.name}» con el mismo producto y el doble de la cantidad, a precio igual al coste del producto",
            lambda: [w.buy(vmin, [(l.product_id, l.product_uom_qty * 2, l.product_id.standard_price)]) for l in o.order_line])


def crm_09(w):
    city = w.r.choice(CITIES)
    here = [w.partner(city=city) for _ in w.some(2, 4)]
    there = [w.partner(city=w.r.choice([c for c in CITIES if c != city])) for _ in w.some(1, 3)]
    child = w.env["res.partner"].create({"name": w.name("Contacto"), "parent_id": here[0].id, "city": city})
    name = w.name("Oportunidad")
    rev = float(w.r.randint(100, 900))
    return (f"Crea una oportunidad llamada «{name}» con ingreso esperado {rev} para cada contacto principal "
            f"de la ciudad «{city}», sin incluir los contactos hijos",
            lambda: [w.env["crm.lead"].create({"name": name, "type": "opportunity", "partner_id": p.id,
                                               "expected_revenue": rev}) for p in here])


def contactos_09(w):
    city = w.r.choice(CITIES)
    with_kids = [w.partner(city=city) for _ in w.some()]
    kids = {p.id: [w.partner(parent_id=p.id) for _ in w.some()] for p in with_kids}
    with_orders = [w.partner(city=city) for _ in w.some()]
    for c in with_orders:
        w.order(c, [(w.product(), w.r.randint(1, 5))])
    free = [w.partner(city=city) for _ in w.some()]
    other = w.partner(city=w.r.choice([x for x in CITIES if x != city]))
    return (f"Archiva los contactos de la ciudad «{city}» que no tengan ni contactos hijos ni presupuestos de venta",
            lambda: [c.write({"active": False}) for c in free
                     if not c.child_ids and not w.env["sale.order"].search([("partner_id", "=", c.id)])])


def productos_09(w):
    tag, rows = w.family(4)
    c = w.partner()
    p = w.r.choice(rows)
    q = w.r.randint(2, 8)
    o = w.order(c, [(p, q)], state="draft")
    other = w.r.choice([x for x in rows if x != p])
    new = float(w.r.randint(10, 80))
    return (f"Confirma el pedido #{o.id} y afterwards pon {new} como precio de venta del producto «{other.name}»".replace("afterwards", "después"),
            lambda: [o.action_confirm(), other.write({"list_price": new})])


def cruzados_09(w):
    c, other = w.partner(), w.partner()
    confirmed = [w.order(c, [(w.product(), w.r.randint(1, 5), float(w.r.randint(10, 60)))]) for _ in range(w.r.randint(2, 3))]
    for o in confirmed:
        o.action_confirm()
    drafts = [w.order(c, [(w.product(), 1, 15.0)]) for _ in range(w.r.randint(1, 2))]
    other_o = w.order(other, [(w.product(), 1, 15.0)])
    other_o.action_confirm()
    text = (f"Por cada pedido confirmado de «{c.name}», crea una factura de cliente en borrador con sus productos, "
            f"cantidades y precios unitarios, y con referencia «F» seguida del identificador del pedido. "
            f"Los presupuestos aún en borrador no deben tocar facturas")
    return text, lambda: [w.env["account.move"].create({
        "partner_id": c.id, "move_type": "out_invoice", "ref": f"F{o.id}",
        "invoice_line_ids": [(0, 0, {"product_id": l.product_id.id, "quantity": l.product_uom_qty,
                                     "price_unit": l.price_unit, "tax_ids": False}) for l in o.order_line]})
        for o in confirmed]


def calculo_09(w):
    c = w.partner()
    limite = w.r.randint(5, 15) * 10
    pedidos = [w.order(c, [(w.product(), w.r.randint(1, 20)) for _ in w.some(1, 3)]) for _ in w.some(3, 5)]
    fuera = w.order(w.partner(), [(w.product(), 3)])
    return (f"Confirma los pedidos de «{c.name}» cuyo importe sin impuestos sea de {limite} o más, y pon la referencia de cliente «BAJA-{w.turn}» a los que no lleguen",
            lambda: ([o.action_confirm() for o in pedidos if o.amount_untaxed >= limite],
                     [o.write({"client_order_ref": f"BAJA-{w.turn}"}) for o in pedidos if o.amount_untaxed < limite]))


def ventas_10(w):
    c = w.partner()
    rows = [w.order(c, [(w.product(), w.r.randint(1, 9), float(w.r.randint(5, 50)))]) for _ in w.some(3, 6)]
    def solve():
        lines = rows[0].order_line.union(*[r.order_line for r in rows[1:]])
        best = max(lines.product_id, key=lambda p: sum(l.product_uom_qty for l in lines.filtered(lambda l: l.product_id == p)))
        w.env["sale.order"].create({"partner_id": c.id, "order_line": [(0, 0, {"product_id": best.id, "product_uom_qty": 1, "price_unit": best.list_price})]})
    return (f"Entre todos los pedidos en borrador de «{c.name}», crea un presupuesto nuevo para «{c.name}» "
            f"con 1 unidad del producto con más unidades pedidas en total, a su precio de venta", solve)


def facturas_10(w):
    c, p, q = w.partner(), w.product(price=10), w.product(price=50)
    inv = w.bill(c, [(p, w.r.randint(1, 4), 10.0), (q, w.r.randint(2, 9), 50.0)])
    w.bill(w.partner(), [(p, 1, 10.0)])
    big = max(inv.invoice_line_ids, key=lambda x: x.price_subtotal)
    return (f"En la factura #{inv.id} en borrador, pon un 50 % de descuento en la línea con mayor importe sin impuestos",
            lambda: big.write({"discount": 50}))


FAMILIES = (
    crm_01,
    contactos_01,
    productos_01,
    facturas_01,
    ventas_02,
    compras_02,
    crm_02,
    contactos_02,
    facturas_02,
    cruzados_02,
    calculo_02,
    ventas_03,
    compras_03,
    facturas_03,
    cruzados_03,
    compras_04,
    crm_04,
    facturas_04,
    cruzados_04,
    calculo_04,
    compras_05,
    crm_05,
    contactos_05,
    productos_05,
    facturas_05,
    cruzados_05,
    ventas_06,
    contactos_06,
    facturas_06,
    compras_07,
    crm_07,
    contactos_07,
    productos_07,
    facturas_07,
    cruzados_07,
    ventas_08,
    compras_08,
    crm_08,
    productos_08,
    facturas_08,
    calculo_08,
    crm_09,
    contactos_09,
    productos_09,
    cruzados_09,
    calculo_09,
    ventas_10,
    facturas_10,
)
