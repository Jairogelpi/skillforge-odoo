"""INV-05: processes about fields and documents that a company has added. Each of the other five has them in its own way.

No AI: the flows are written by hand, so this measures the transfer and not the learning. See own_bench.py.
"""

from datetime import timedelta

from flow_families import CITIES, spanish
from flow_reserved import World as Base

LEVEL, STATE, SHIP = ["bronce", "plata", "oro"], ["pendiente", "hecha"], ["normal", "urgente"]
# What the company that teaches has: (type, label, options or the other document).
OWN = {
    "res.partner": {
        "x_zona": ("char", "Zona de reparto"), "x_nivel": ("selection", "Nivel de cliente", LEVEL),
        "x_limite": ("float", "Límite de riesgo"), "x_tecnico_id": ("many2one", "Técnico asignado", "res.partner")},
    "sale.order": {"x_envio": ("selection", "Prioridad de envío", SHIP), "x_km": ("integer", "Kilómetros")},
    "product.template": {"x_vida": ("integer", "Vida útil en días")},
    "x_visita": {
        "x_name": ("char", "Asunto"), "x_partner_id": ("many2one", "Cliente visitado", "res.partner"), "x_fecha": ("date", "Fecha de visita"),
        "x_estado": ("selection", "Situación", STATE), "x_minutos": ("integer", "Minutos")},
}
EVERY = [f"{model}.{name}" for model, names in OWN.items() for name in names]


def studio(name):
    return name if name == "x_name" else name.replace("x_", "x_studio_", 1)


ENGLISH = dict(zip(EVERY, ("x_area", "x_tier", "x_credit", "x_engineer_id", "x_shipping", "x_distance", "x_shelf_life", "x_name", "x_customer_id", "x_when", "x_status", "x_length"), strict=True))
OTHER = dict(zip(EVERY, ("x_ruta", "x_categoria", "x_tope", "x_operario_id", "x_urgencia", "x_lejania", "x_caducidad", "x_name", "x_quien", "x_dia", "x_fase", "x_duracion"), strict=True))
# What is different in each company: the names, the labels, the kinds of field, what is not there, and what only looks the same.
COMPANIES = {
    "forge_c0": {},
    "forge_c1": {"names": {k: studio(k.rsplit(".", 1)[1]) for k in EVERY}},
    "forge_c2": {"names": ENGLISH, "kinds": {"res.partner.x_nivel": ("selection", "Nivel de cliente", ["a", "b", "c"])},
                 "traps": {"res.partner": {"x_zonas": ("char", "Zonas de venta"), "x_limites": ("float", "Descuento pactado")}}},
    "forge_c3": {"names": OTHER, "labels": True, "models": {"x_visita": "x_servicio"}},
    "forge_c4": {"out": {"x_visita", "sale.order.x_envio", "res.partner.x_tecnico_id"}},
    "forge_c5": {"kinds": {"res.partner.x_limite": ("char", "Límite de riesgo"), "sale.order.x_km": ("float", "Kilómetros"),
                           "product.template.x_vida": ("char", "Vida útil en días")}},
}


def answers(db):
    """The name that each thing has in this company, as the person who knows it would say, or nothing if it has no such thing."""
    mine = COMPANIES.get(db, {})
    found = {}
    for model, names in OWN.items():
        if model in mine.get("out", ()):
            continue
        found[model] = mine.get("models", {}).get(model, model)
        for name in names:
            key = f"{model}.{name}"
            if key not in mine.get("out", ()) and key not in mine.get("kinds", {}):
                found[key] = mine.get("names", {}).get(key, name)
    return found


def prepare(env):
    """Add to this company the fields and the document that it has."""
    mine = COMPANIES[env.cr.dbname]
    Model, Field = env["ir.model"], env["ir.model.fields"]
    for model, names in OWN.items():
        here = mine.get("models", {}).get(model, model)
        if model in mine.get("out", ()) or not model.startswith("x_") and model not in env:
            continue
        rows = {}
        for name, kind in names.items():
            key = f"{model}.{name}"
            if key not in mine.get("out", ()):
                kind = mine.get("kinds", {}).get(key, kind)
                named = mine.get("names", {}).get(key, name)
                rows[named] = (kind[0], named[2:].replace("_", " ").capitalize() if mine.get("labels") else kind[1], *kind[2:])
        rows.update(mine.get("traps", {}).get(model, {}))
        made = []
        for name, (kind, label, *more) in rows.items():
            made.append({"name": name, "field_description": label, "ttype": kind,
                         **({"selection_ids": [(0, 0, {"value": v, "name": v.capitalize(), "sequence": i}) for i, v in enumerate(more[0])]} if kind == "selection" else {}),
                         **({"relation": more[0]} if kind == "many2one" else {})})
        if model.startswith("x_"):
            found = Model.create({"name": "Servicio" if mine.get("labels") else "Visita", "model": here, "field_id": [(0, 0, row) for row in made]})
            env["ir.access"].create({"name": here, "model_id": found.id, "group_id": env.ref("base.group_user").id, "operation": "crud"})
        else:
            Field.create([{**row, "model_id": Model._get(model).id} for row in made])


def keep(db):
    """What is compared of a new record."""
    mine, out = answers(db), {}
    for model, names in OWN.items():
        if model.startswith("x_") and model in mine:
            out[mine[model]] = " ".join(mine[f"{model}.{name}"] for name in names)
    return out


class World(Base):
    def __init__(self, env, rng, turn):
        super().__init__(env, rng, turn)
        self.mine = answers(env.cr.dbname)

    def own(self, model, **values):
        return {self.mine[f"{model}.{name}"]: value for name, value in values.items()}

    def client(self, city=None, **values):
        return self.partner(**({"city": city} if city else {}), **self.own("res.partner", **values))

    def visit(self, client, day, **values):
        return self.env[self.mine["x_visita"]].create(self.own("x_visita", x_name=self.name("Visita"), x_partner_id=client.id, x_fecha=day, **values))


def zona(w):
    c, name = w.partner(), w.name("Zona")
    w.partner()
    return f"Pon la zona de reparto «{name}» al contacto «{c.name}»", lambda: c.write(w.own("res.partner", x_zona=name))


def nivel(w):
    city, limit = f"{w.r.choice(CITIES)} {w.turn}", w.r.randint(10, 90) * 100
    rows = [w.client(city, x_limite=limit + d, x_nivel="plata") for d in (-50, 0, *(w.r.randint(1, 900) for _ in range(w.r.randint(1, 3))))]
    w.client(f"{city} Alto", x_limite=limit + 5)
    return (f"Pasa a nivel oro a los contactos de la ciudad «{city}» con un límite de riesgo de al menos {limit}",
            lambda: [r.write(w.own("res.partner", x_nivel="oro")) for r in rows[1:]])


def urgente(w):
    limit = w.r.randint(50, 400)
    o = w.order(w.partner(), [(w.product(), 2)], **w.own("sale.order", x_km=limit + w.r.choice([-20, 0, 1, 90]), x_envio="normal"))
    far = o[w.mine["sale.order.x_km"]] > limit
    ref = w.name("Cerca")
    return (f"Si el pedido #{o.id} está a más de {limit} kilómetros, márcalo como envío urgente; si no, pon la referencia de cliente «{ref}»",
            lambda: o.write(w.own("sale.order", x_envio="urgente") if far else {"client_order_ref": ref}))


def visita(w):
    c, day, n, name = w.partner(), w.day(w.r.randint(2, 60)), w.r.randint(15, 180), w.name("Revisión")
    return (f"Crea una visita pendiente «{name}» para «{c.name}» el {spanish(day)} de {n} minutos",
            lambda: w.env[w.mine["x_visita"]].create(w.own("x_visita", x_name=name, x_partner_id=c.id, x_fecha=day, x_minutos=n, x_estado="pendiente")))


def hechas(w):
    c, limit = w.partner(), w.day(-w.r.randint(3, 30))
    rows = [w.visit(c, limit - timedelta(days=w.r.randint(1, 9)), x_estado="pendiente") for _ in range(w.r.randint(1, 4))]
    w.visit(c, limit, x_estado="pendiente")
    w.visit(w.partner(), limit - timedelta(days=3), x_estado="pendiente")
    return (f"Da por hechas las visitas pendientes de «{c.name}» anteriores al {spanish(limit)}",
            lambda: [r.write(w.own("x_visita", x_estado="hecha")) for r in rows])


def vida(w):
    tag, rows = w.family(w.r.randint(2, 4))
    days = w.r.randint(10, 700)
    w.product()
    return (f"Pon {days} días de vida útil a los productos de la categoría «{tag.name}»",
            lambda: [r.product_tmpl_id.write(w.own("product.template", x_vida=days)) for r in rows])


def tecnico(w):
    t, zone = w.partner(), w.name("Zona")
    rows = [w.client(x_zona=zone) for _ in range(w.r.randint(1, 4))]
    w.client(x_zona=f"{zone} B")
    return (f"Asigna el técnico «{t.name}» a los contactos de la zona de reparto «{zone}»",
            lambda: [r.write(w.own("res.partner", x_tecnico_id=t.id)) for r in rows])


def facturable(w):
    c, name, each = w.partner(), w.name("Horas"), w.r.randint(1, 5)
    rows = [w.visit(c, w.day(-i), x_minutos=w.r.randint(15, 120), x_estado="hecha") for i in range(w.r.randint(1, 4))]
    w.visit(c, w.day(3), x_minutos=60, x_estado="pendiente")
    total = sum(r[w.mine["x_visita.x_minutos"]] for r in rows)
    return (f"Crea una oportunidad «{name}» para «{c.name}» con {each} euros de ingreso esperado por cada minuto de sus visitas hechas",
            lambda: w.lead(c, each * total, name=name))


def duplicar(w):
    c, d, ref = w.partner(), w.partner(), w.name("Copia")
    o = w.order(c, [(w.product(), w.r.randint(1, 9)) for _ in range(w.r.randint(1, 3))], **w.own("sale.order", x_km=w.r.randint(5, 90)))
    return (f"Duplica el pedido #{o.id} para «{d.name}» con la referencia de cliente «{ref}» y sin kilómetros",
            lambda: o.copy({"partner_id": d.id, "client_order_ref": ref, **w.own("sale.order", x_km=0)}))


def fits(env, needs):
    """Whether this company has, in its own way, all that the process needs."""
    mine, kinds = answers(env.cr.dbname), COMPANIES[env.cr.dbname].get("kinds", {})
    return all(mine.get(m, m) in env and (m in mine or m not in OWN) and all(f"{m}.{f}" in mine or f not in OWN.get(m, {}) for f in n["fields"]) for m, n in needs.items()) and not any(
        f"{m}.{f}" in kinds for m, n in needs.items() for f in n["fields"])


FAMILIES = (zona, nivel, urgente, visita, hechas, vida, tecnico, facturable, duplicar)
NAMED = {"find": "res.partner", "where": [["name", "=", "$1"]], "one": True, "as": "client"}
FLOWS = {
    "zona": [{"find": "res.partner", "where": [["name", "=", "$2"]], "one": True, "as": "client"}, {"update": "res.partner", "id": "$client.id", "values": {"x_zona": "$1"}}],
    "nivel": [
        {"find": "res.partner", "where": [["city", "=", "$1"], ["x_limite", ">=", "$2"]], "as": "rows"}, {"need": {"count": "$rows"}},
        {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"x_nivel": "oro"}}]}],
    "urgente": [
        {"find": "sale.order", "where": [["id", "=", "$1"]], "fields": ["x_km"], "one": True, "as": "order"},
        {"if": {">": ["$order.x_km", "$2"]}, "then": [{"update": "sale.order", "id": "$order.id", "values": {"x_envio": "urgente"}}],
         "else": [{"update": "sale.order", "id": "$order.id", "values": {"client_order_ref": "$3"}}]}],
    "visita": [
        {"find": "res.partner", "where": [["name", "=", "$2"]], "one": True, "as": "client"},
        {"create": "x_visita", "values": {"x_name": "$1", "x_partner_id": "$client.id", "x_fecha": "$3", "x_minutos": "$4", "x_estado": "pendiente"}}],
    "hechas": [
        NAMED, {"find": "x_visita", "where": [["x_partner_id", "=", "$client.id"], ["x_estado", "=", "pendiente"], ["x_fecha", "<", "$2"]], "as": "rows"},
        {"need": {"count": "$rows"}}, {"for": "$rows", "as": "row", "do": [{"update": "x_visita", "id": "$row.id", "values": {"x_estado": "hecha"}}]}],
    "vida": [
        {"find": "product.category", "where": [["name", "=", "$2"]], "one": True, "as": "tag"},
        {"find": "product.template", "where": [["categ_id", "=", "$tag.id"]], "as": "rows"}, {"need": {"count": "$rows"}},
        {"for": "$rows", "as": "row", "do": [{"update": "product.template", "id": "$row.id", "values": {"x_vida": "$1"}}]}],
    "tecnico": [
        {"find": "res.partner", "where": [["name", "=", "$1"]], "one": True, "as": "who"}, {"find": "res.partner", "where": [["x_zona", "=", "$2"]], "as": "rows"},
        {"need": {"count": "$rows"}}, {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"x_tecnico_id": "$who.id"}}]}],
    "facturable": [
        {"find": "res.partner", "where": [["name", "=", "$2"]], "one": True, "as": "client"},
        {"find": "x_visita", "where": [["x_partner_id", "=", "$client.id"], ["x_estado", "=", "hecha"]], "fields": ["x_minutos"], "as": "rows"},
        {"create": "crm.lead", "values": {"name": "$1", "type": "opportunity", "partner_id": "$client.id", "expected_revenue": {"*": ["$3", {"sum": "$rows", "of": "$it.x_minutos"}]}}}],
    "duplicar": [
        {"find": "res.partner", "where": [["name", "=", "$2"]], "one": True, "as": "client"},
        {"copy": "sale.order", "id": "$1", "values": {"partner_id": "$client.id", "client_order_ref": "$3", "x_km": 0}}],
}
