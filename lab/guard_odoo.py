"""Exercise local retrieval only against the five persisted semantic fixtures."""

import json
from pathlib import Path
from collections import Counter

if not __debug__ or env.cr.dbname != "forge" or not Path("/tmp/skillforge-disposable").exists():
    raise RuntimeError("Requires assertions and a disposable forge database")

actor = env(user=env.ref("base.user_admin"), su=False, context=dict(env.context, tracking_disable=True))
bind = actor["skillforge.tools"]._procedure_bind
cases = [
    ("contacto", "res.partner", "ciudad", "city", "Vigo"),
    ("contacto", "res.partner", "correo electrónico", "email", "test@example.invalid"),
    ("contacto", "res.partner", "teléfono", "phone", "555123"),
    ("pedido", "sale.order", "referencia", "client_order_ref", "Cliente"),
    ("producto", "product.template", "precio de venta", "list_price", 842),
]
guards = {
    "negative": ["No {}", "Nunca {}", "Cancela la orden de {}", "Evita hacer esto: {}"],
    "conditional": [
        "Si hay stock, {}",
        "{} salvo que esté cerrado",
        "{} si te autorizo",
        "{} solo mañana",
    ],
    "preview": ["Simula: {}", "Solo explica cómo: {}", "¿Qué pasaría si digo: {}?", "{} sin guardar"],
    "conflict": ["{} o no", "{} pero espera", "{} excepto en este registro", "{} y luego deshazlo"],
}
seen = set()
counts = Counter()
for doc, model, label, field, value in cases:
    record = actor[model].create(
        {"partner_id": actor.user.partner_id.id} if model == "sale.order" else {"name": "Guard"}
    )
    literal = f"«{value}»" if isinstance(value, str) else value
    for verb in ("actualiza", "cambia", "establece", "modifica", "asigna", "ajusta", "pon", "fija"):
        for form in (
            "el {d} {f} a {v}",
            "el {d} {f} en {v}",
            "{f} del {d} a {v}",
            "{f} del {d} en {v}",
            "el {d} con {f} a {v}",
        ):
            text = verb + " " + form.format(d=f"{doc} #{record.id}", f=label, v=literal)
            assert bind(text) == [dict(model=model, id=record.id, values={field: value})], text
            counts["positive"] += 1
            for family, variants in guards.items():
                for variant in variants:
                    request = variant.format(text)
                    assert request not in seen
                    seen.add(request)
                    assert not bind(request), request
                    counts[family] += 1
env.cr.rollback()
print(json.dumps(dict(controls=counts, rejected=len(seen)), sort_keys=True))
