"""To work on the engine. Written by zai/glm-5.4. See docs/protocol-inv02d.md."""

from datetime import timedelta

from odoo import fields

from flow_erp import World
from flow_families import CITIES, spanish
from flow_reserved import each


def fabricacion_02(w):
    p = w.product(is_storable=True)
    rows = [w.make(p, w.r.randint(1, 20)) for _ in w.some()]
    done = w.make(p, 3)
    done.action_confirm()
    text = f"Confirma todas las órdenes de fabricación en borrador del producto «{p.name}»"
    return text, lambda: [x.action_confirm() for x in rows]


def fabricacion_03(w):
    p = w.product(is_storable=True)
    day = w.day(w.r.randint(5, 30))
    ref = w.name("Origen")
    rows = [w.make(p, w.r.randint(1, 9), origin="viejo") for _ in w.some()]
    other = w.make(w.product(is_storable=True), 1, origin="viejo")
    return (f"Pon {spanish(day)} como fecha de inicio y «{ref}» como documento de origen en todas las órdenes "
            f"de fabricación en borrador del producto «{p.name}»",
            lambda: [x.write({"date_start": day, "origin": ref}) for x in rows])


def fabricacion_04(w):
    p = w.product(is_storable=True)
    values = w.r.sample(range(5, 60), w.r.randint(3, 5))
    rows = [w.make(p, v) for v in values]
    best = max(rows, key=lambda x: x.product_qty)
    ref = w.name("Lote")
    return (f"Pon «{ref}» como documento de origen en la orden de fabricación en borrador de «{p.name}» "
            f"con mayor cantidad a fabricar",
            lambda: best.write({"origin": ref}))


def fabricacion_07(w):
    p, s = w.product(is_storable=True), w.product(is_storable=True)
    limit = w.r.randint(5, 15)
    rows = [w.make(p, w.r.randint(1, 20)) for _ in w.some(3, 5)]
    done = w.make(s, 1)
    done.action_confirm()
    ref = w.name("Pendiente")
    return (f"Confirma las órdenes de fabricación en borrador de «{p.name}» con cantidad {limit} o más; "
            f"a las que tengan menos, ponles «{ref}» como documento de origen y déjalas en borrador",
            lambda: [x.write({"origin": ref}) if x.product_qty < limit else x.action_confirm() for x in rows])


def fabricacion_08(w):
    a = w.product(is_storable=True)
    part = w.product(is_storable=True)
    bom = w.bom(a, [(part, w.r.randint(2, 6))])
    other = w.bom(w.product(is_storable=True), [(part, 1)])
    qty = w.r.randint(2, 10)
    ref = w.name("Lote")
    day = w.day(w.r.randint(3, 20))
    return (f"Crea una orden de fabricación en borrador de {qty} unidades de «{a.name}» usando su lista de materiales, "
            f"con «{ref}» como documento de origen y fecha de inicio {spanish(day)}",
            lambda: w.make(a, qty, bom=bom, origin=ref, date_start=day))


FAMILIES = (
    fabricacion_02,
    fabricacion_03,
    fabricacion_04,
    fabricacion_07,
    fabricacion_08,
)
