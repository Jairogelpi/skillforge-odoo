"""Controlled ERP field tasks. The catalog defines requests and grading, never planner code."""

import json
import random

# Model, first field, second field, optional arithmetic for the second value.
CATALOG = """product.supplierinfo product_code min_qty product
product.supplierinfo product_name delay sum
product.supplierinfo product_code price difference
product.template name list_price sum
product.template description_sale weight product
product.template description_purchase volume product
crm.lead name expected_revenue product
crm.lead partner_name recurring_revenue difference
hr.job name no_of_recruitment sum
stock.location name cyclic_inventory_frequency sum
res.partner name ref
res.partner street city
res.partner street2 zip
res.partner email phone
res.partner function email
res.partner website phone
res.partner city zip
res.partner ref barcode
res.partner name function
res.partner street street2
crm.lead name partner_name
crm.lead contact_name function
crm.lead email_from phone
crm.lead website referred
crm.lead city zip
crm.lead street street2
crm.lead contact_name email_from
crm.lead partner_name website
crm.lead name referred
crm.lead expected_revenue recurring_revenue
product.supplierinfo product_code product_name
product.supplierinfo delay discount
product.supplierinfo min_qty price
product.supplierinfo product_code delay
product.supplierinfo product_name min_qty
product.supplierinfo price discount
product.template name description_sale
product.template description_sale description_purchase
product.template weight volume
product.template sequence list_price
product.template name sequence
product.template description_sale list_price
product.template description_purchase weight
stock.location name barcode
stock.location barcode cyclic_inventory_frequency
hr.job name requirements
hr.job sequence no_of_recruitment
hr.job requirements no_of_recruitment
account.move ref payment_reference
account.move ref incoterm_location""".splitlines()

LABELS = {
    "name": "nombre",
    "ref": "referencia",
    "street": "calle",
    "street2": "segunda línea de dirección",
    "city": "ciudad",
    "zip": "código postal",
    "email": "correo",
    "phone": "teléfono",
    "function": "puesto",
    "website": "sitio web",
    "barcode": "código de barras",
    "contact_name": "persona de contacto",
    "partner_name": "empresa",
    "email_from": "correo del contacto",
    "referred": "recomendado por",
    "expected_revenue": "ingreso esperado",
    "recurring_revenue": "ingreso recurrente",
    "description_sale": "descripción de venta",
    "description_purchase": "descripción de compra",
    "list_price": "precio de venta",
    "weight": "peso",
    "volume": "volumen",
    "sequence": "secuencia",
    "product_code": "código del proveedor",
    "product_name": "nombre del proveedor para el producto",
    "min_qty": "cantidad mínima",
    "price": "precio unitario",
    "delay": "plazo de entrega",
    "discount": "descuento",
    "cyclic_inventory_frequency": "frecuencia de inventario",
    "no_of_recruitment": "vacantes",
    "requirements": "requisitos",
    "payment_reference": "referencia de pago",
    "incoterm_location": "lugar del incoterm",
}
NUM = {
    "expected_revenue",
    "recurring_revenue",
    "list_price",
    "weight",
    "volume",
    "sequence",
    "min_qty",
    "price",
    "delay",
    "discount",
    "cyclic_inventory_frequency",
    "no_of_recruitment",
}
SYSTEM = (
    "Devuelve solo un objeto JSON plano con los dos campos técnicos solicitados y sus valores finales. "
    "Respeta el orden, copia el texto exacto, calcula las operaciones y usa números sin comillas. "
    "No incluyas el id ni el modelo."
)


def trial(family, turn):
    model, one, two, *calc = CATALOG[family].split()
    uid = turn * 50 + family + 1
    rng = random.Random(uid)
    a, b = [(12, 2), (36, 9), (24, 6)][turn] if turn < 3 else (rng.randint(13, 35), rng.randint(3, 8))

    def literal(field, number):
        if field in NUM:
            return number
        if field in ("email", "email_from"):
            return f"demo{uid}@example.invalid"
        if field == "website":
            return f"https://demo{uid}.example.invalid"
        if field == "phone":
            return f"555{uid:06}"
        if field == "zip":
            return str(20000 + uid)
        return f"{LABELS[field].capitalize()} {uid}"

    x, y = literal(one, a), literal(two, b)
    expression = json.dumps(y, ensure_ascii=False)
    if calc:
        symbol, y = {"sum": ("+", a + b), "difference": ("-", a - b), "product": ("*", a * b)}[calc[0]]
        expression = f"{a} {symbol} {b}"
    text = (
        f"En {model} #{uid} actualiza {LABELS[one]} a {json.dumps(x, ensure_ascii=False)} "
        f"y después {LABELS[two]} a {expression}."
    )
    fields = sorted({f for line in CATALOG if line.split()[0] == model for f in line.split()[1:3]})
    return {
        "uid": uid,
        "family": family,
        "turn": turn,
        "text": text,
        "model": model,
        "schema": {f: LABELS[f] for f in fields},
        "expected": {one: x, two: y},
    }


def prompt(t, compact=True):
    fields = t["schema"]
    if compact:
        desc = json.dumps(fields, ensure_ascii=False, separators=(",", ":"))
    else:
        desc = json.dumps(
            [
                {
                    "technical_name": f,
                    "label": v,
                    "model": t["model"],
                    "writable": True,
                    "type": "number" if f in NUM else "string",
                }
                for f, v in fields.items()
            ],
            ensure_ascii=False,
            indent=2,
        )
    return desc + "\n" + t["text"]


def proposal(t, response):
    values = response["values"]
    if not isinstance(values, dict):
        return {}
    # JSON object order is not execution order. Bind only explicit field labels
    # from the request and discard exact catalog echoes, never additional values.
    schema = t["schema"]
    labels = {label: field for field, label in schema.items()}
    text = t["text"]
    pairs = []
    for key, value in values.items():
        field = labels.get(key, key)
        if field not in schema:
            return {}
        pos = text.find(" " + schema[field] + " a ")
        if pos < 0:
            if value == schema[field]:
                continue
            return {}
        if field not in NUM and type(value) is int:
            value = str(value)
        pairs.append((pos, field, value))
    if len(pairs) != 2 or pairs[0][0] == pairs[1][0]:
        return {}
    return {f: v for _, f, v in sorted(pairs)}
