"""INV-05: another nine processes about the fields and the document of flow_own.py. Written with the engine frozen, and run once."""

from datetime import timedelta

from flow_families import CITIES, spanish
from flow_own import World, answers, fits, keep, prepare  # noqa: F401


def sin_zona(w):
    city, zone = f"{w.r.choice(CITIES)} {w.turn}", w.name("Zona")
    rows = [w.client(city) for _ in range(w.r.randint(1, 4))]
    w.client(city, x_zona="Otra")
    w.client(f"{city} Alto")
    return (f"Pon la zona de reparto «{zone}» a los contactos de la ciudad «{city}» que no tengan ninguna",
            lambda: [r.write(w.own("res.partner", x_zona=zone)) for r in rows])


def cercanos(w):
    c, limit = w.partner(), w.r.randint(30, 300)
    rows = [w.order(c, [(w.product(), 1)], **w.own("sale.order", x_km=limit + d, x_envio="urgente")) for d in (-9, -1, 0, 15)]
    w.order(w.partner(), [(w.product(), 1)], **w.own("sale.order", x_km=1, x_envio="urgente"))
    return (f"Pon envío normal a los presupuestos en borrador de «{c.name}» que estén a menos de {limit} kilómetros",
            lambda: [r.write(w.own("sale.order", x_envio="normal")) for r in rows[:2]])


def alargar(w):
    v, more = w.visit(w.partner(), w.day(3), x_minutos=w.r.randint(10, 90)), w.r.randint(5, 60)
    w.visit(w.partner(), w.day(3), x_minutos=30)
    name = v[w.mine["x_visita.x_name"]]
    return (f"Alarga {more} minutos la visita «{name}»",
            lambda: v.write(w.own("x_visita", x_minutos=v[w.mine["x_visita.x_minutos"]] + more)))


def reprogramar(w):
    c, day = w.partner(), w.day(w.r.randint(10, 50))
    rows = [w.visit(c, w.day(w.r.randint(1, 8)), x_estado="pendiente") for _ in range(w.r.randint(1, 4))]
    w.visit(c, w.day(2), x_estado="hecha")
    return (f"Pasa al {spanish(day)} todas las visitas pendientes de «{c.name}»",
            lambda: [r.write(w.own("x_visita", x_fecha=day)) for r in rows])


def limpiar(w):
    c, limit = w.partner(), w.day(-w.r.randint(30, 90))
    rows = [w.visit(c, limit - timedelta(days=w.r.randint(1, 40)), x_estado="hecha") for _ in range(w.r.randint(1, 3))]
    w.visit(c, limit - timedelta(days=4), x_estado="pendiente")
    w.visit(c, limit + timedelta(days=4), x_estado="hecha")
    return (f"Borra las visitas hechas de «{c.name}» anteriores al {spanish(limit)}",
            lambda: [r.unlink() for r in rows])


def subir_limite(w):
    city, pct = f"{w.r.choice(CITIES)} {w.turn}", w.r.choice((3, 5, 8, 12))
    rows = [w.client(city, x_nivel="oro", x_limite=round(w.r.uniform(100, 9000), 2)) for _ in range(w.r.randint(1, 4))]
    w.client(city, x_nivel="plata", x_limite=500)
    field = w.mine["res.partner.x_limite"] if "res.partner.x_limite" in w.mine else None
    return (f"Sube un {pct} % el límite de riesgo de los contactos de nivel oro de la ciudad «{city}», redondeado a 2 decimales",
            lambda: [r.write({field: round(r[field] * (1 + pct / 100) + 1e-9, 2)}) for r in rows])


def poca_vida(w):
    tag, rows = w.family(4)
    limit = w.r.randint(20, 300)
    for r, d in zip(rows, (-7, -1, 0, 30), strict=True):
        r.product_tmpl_id.write(w.own("product.template", x_vida=limit + d))
    return (f"Archiva los productos de la categoría «{tag.name}» con menos de {limit} días de vida útil",
            lambda: [r.product_tmpl_id.action_archive() for r in rows[:2]])


def ruta(w):
    t, day, n, name = w.partner(), w.day(w.r.randint(2, 30)), w.r.randint(20, 90), w.name("Ronda")
    rows = [w.client(x_tecnico_id=t.id) for _ in range(w.r.randint(1, 4))]
    w.client(x_tecnico_id=w.partner().id)
    return (f"Crea una visita pendiente «{name}» de {n} minutos el {spanish(day)} para cada contacto que tenga asignado al técnico «{t.name}»",
            lambda: [w.env[w.mine["x_visita"]].create(w.own("x_visita", x_name=name, x_partner_id=r.id, x_fecha=day, x_minutos=n, x_estado="pendiente")) for r in rows])


def mejor(w):
    city = f"{w.r.choice(CITIES)} {w.turn}"
    rows = [w.client(city, x_limite=v, x_nivel="bronce") for v in w.r.sample(range(100, 9000, 7), w.r.randint(2, 5))]
    w.client(f"{city} Alto", x_limite=99999)
    field = w.mine.get("res.partner.x_limite")
    return (f"Pasa a nivel plata al contacto de la ciudad «{city}» con mayor límite de riesgo",
            lambda: max(rows, key=lambda r: r[field]).write(w.own("res.partner", x_nivel="plata")))


FAMILIES = (sin_zona, cercanos, alargar, reprogramar, limpiar, subir_limite, poca_vida, ruta, mejor)
NAMED = {"find": "res.partner", "where": [["name", "=", "$1"]], "one": True, "as": "client"}
SOME = {"need": {"count": "$rows"}}
FLOWS = {
    "sin_zona": [
        {"find": "res.partner", "where": [["city", "=", "$2"], ["x_zona", "=", False]], "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"x_zona": "$1"}}]}],
    "cercanos": [
        NAMED, {"find": "sale.order", "where": [["partner_id", "=", "$client.id"], ["state", "=", "draft"], ["x_km", "<", "$2"]], "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"update": "sale.order", "id": "$row.id", "values": {"x_envio": "normal"}}]}],
    "alargar": [
        {"find": "x_visita", "where": [["x_name", "=", "$2"]], "fields": ["x_minutos"], "one": True, "as": "visit"},
        {"update": "x_visita", "id": "$visit.id", "values": {"x_minutos": {"+": ["$visit.x_minutos", "$1"]}}}],
    "reprogramar": [
        {**NAMED, "where": [["name", "=", "$2"]]}, {"find": "x_visita", "where": [["x_partner_id", "=", "$client.id"], ["x_estado", "=", "pendiente"]], "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"update": "x_visita", "id": "$row.id", "values": {"x_fecha": "$1"}}]}],
    "limpiar": [
        NAMED, {"find": "x_visita", "where": [["x_partner_id", "=", "$client.id"], ["x_estado", "=", "hecha"], ["x_fecha", "<", "$2"]], "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"delete": "x_visita", "id": "$row.id"}]}],
    "subir_limite": [
        {"find": "res.partner", "where": [["city", "=", "$2"], ["x_nivel", "=", "oro"]], "fields": ["x_limite"], "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {
            "x_limite": {"round": [{"*": ["$row.x_limite", {"+": [1, {"/": ["$1", 100]}]}]}, "$3"]}}}]}],
    "poca_vida": [
        {"find": "product.category", "where": [["name", "=", "$1"]], "one": True, "as": "tag"},
        {"find": "product.template", "where": [["categ_id", "=", "$tag.id"], ["x_vida", "<", "$2"]], "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"archive": "product.template", "id": "$row.id"}]}],
    "ruta": [
        {**NAMED, "where": [["name", "=", "$4"]], "as": "who"}, {"find": "res.partner", "where": [["x_tecnico_id", "=", "$who.id"]], "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"create": "x_visita", "values": {
            "x_name": "$1", "x_partner_id": "$row.id", "x_fecha": "$3", "x_minutos": "$2", "x_estado": "pendiente"}}]}],
    "mejor": [
        {"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["x_limite"], "order": "x_limite desc", "top": 1, "as": "rows"}, SOME,
        {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"x_nivel": "plata"}}]}],
}
