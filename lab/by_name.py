"""Fresh phrases that name the record and never give its #ID, for the search by name.

python lab/by_name.py write OUT.jsonl SEED    Two models write them, two decision models judge them (LAB_JUDGES=go). Needs AI_GATEWAY_API_KEY.
python lab/by_name.py ask   OUT.jsonl         What the engine makes of each one. Adds it to the file.
python lab/by_name.py count OUT.jsonl         Against the catalogues of people.py: right record, also a similar one, only the similar one.
None of these records, fields or wordings is in people.py. The right answer is the one that the writer was given.
"""

import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import reserved  # First: it opens the way to the tools of the addon.
import intent
import jev
import orders
import retell

# Document, its name, how people call it, field, value.
RECORDS = (
    ("contacto", "Panadería Hermanos Ríos SL", "Panadería Hermanos Ríos", "teléfono", "955 210 348"),
    ("contacto", "Gestoría Almudena Pardo", "la gestoría de Almudena Pardo", "email", "altas@gestoriapardo.example"),
    ("contacto", "Náutica Costa Brava S.A.", "Náutica Costa Brava", "sitio web", "www.nauticabrava.example"),
    ("contacto", "Viveros Montseny", "Viveros Montseny", "ciudad", "Arbúcies"),
    ("contacto", "Imprenta Gutenberg Sur SLU", "Imprenta Gutenberg", "nif", "B90417736"),
    ("contacto", "Colegio San Ildefonso", "el colegio San Ildefonso", "código postal", "41018"),
    ("contacto", "Óscar Iturbe Zabala", "Óscar Iturbe", "puesto", "Jefe de compras"),
    ("contacto", "Lavandería Burbujas", "Lavandería Burbujas", "calle", "Calle Olmo 7, bajo"),
    ("producto", "Mesa Plegable Roble 120", "la mesa plegable de roble 120", "precio de venta", "189"),
    ("producto", "Aceite Motor 5W30 Garrafa 5L", "el aceite motor 5W30 de 5L", "coste", "22"),
    ("producto", "Guantes Nitrilo Talla M", "los guantes de nitrilo talla M", "referencia interna", "GN-204-M"),
    ("producto", "Lámpara LED Techo Aurora", "la lámpara Aurora", "código de barras", "8412345678905"),
    ("producto", "Taladro Percutor TP-850", "el taladro TP-850", "peso", "3"),
    ("pedido", "S01377", "S01377", "referencia del cliente", "OBRA-NORTE-3"),
    ("pedido", "S01402", "S01402", "origen", "Feria de Zaragoza"),
    ("pedido de compra", "P00631", "P00631", "referencia de proveedor", "AB-99120"),
    ("factura", "INV/2026/0877", "0877", "referencia", "Contrato 18/B"),
    ("factura", "INV/2026/0912", "INV/2026/0912", "referencia de pago", "RF18 5390"),
    ("empleado", "Nuria Castells Roig", "Nuria Castells", "teléfono móvil", "644 018 273"),
    ("empleado", "Iván Peñalver Soto", "Iván Peñalver", "matrícula", "4471 LKM"),
)
# For a second look, after what was learned with the first ones.
MORE = (
    ("contacto", "Floristería Mimosa SL", "Floristería Mimosa", "teléfono", "976 334 120"),
    ("contacto", "Bodegas Peñascal S.A.", "Bodegas Peñascal", "email", "pedidos@penascal.example"),
    ("contacto", "Marta Oliver Ferrán", "Marta Oliver", "puesto", "Responsable de tienda"),
    ("contacto", "Rubén Cifuentes", "Rubén Cifuentes", "teléfono", "622 905 417"),
    ("contacto", "Academia Delta Idiomas", "la academia Delta", "ciudad", "Ponferrada"),
    ("contacto", "Carpintería El Nogal", "Carpintería El Nogal", "código postal", "24400"),
    ("contacto", "Climatizaciones Ebro SLU", "Climatizaciones Ebro", "nif", "B50718824"),
    ("producto", "Estantería Metálica 5 Baldas", "la estantería metálica de 5 baldas", "precio de venta", "74"),
    ("producto", "Café Grano Natural 1kg", "el café en grano natural", "coste", "9"),
    ("producto", "Casco Obra Blanco", "el casco de obra blanco", "referencia interna", "CO-77-B"),
    ("producto", "Batería Litio BL-1840", "la batería BL-1840", "código de barras", "8498765432107"),
    ("producto", "Manguera Jardín 25m", "la manguera de jardín de 25m", "peso", "4"),
    ("pedido", "S02215", "S02215", "referencia del cliente", "REFORMA-AULA"),
    ("pedido", "S02260", "S02260", "origen", "Llamada de Teruel"),
    ("pedido de compra", "P00744", "P00744", "referencia de proveedor", "ZX-4410"),
    ("factura", "INV/2026/1033", "1033", "referencia", "Anexo 7/C"),
    ("factura", "INV/2026/1058", "INV/2026/1058", "referencia de pago", "RF44 2071"),
    ("empleado", "Gonzalo Prats Vila", "Gonzalo Prats", "teléfono móvil", "633 740 158"),
    ("empleado", "Aitor Belmonte Sanz", "Aitor Belmonte", "matrícula", "8820 MNB"),
    ("empleado", "Lucía Arranz Mora", "Lucía Arranz", "puesto", "Encargada de turno"),
)
OTHERS = {"contacto": ["Panadería La Espiga", "Costa Azul Viajes", "Carlos Pardo", "Aceros Ríos"], "producto": ["Mesa Auxiliar Nogal", "Guantes de Cuero", "Lámpara de Pie Luna"],
          "pedido": ["S01378"], "pedido de compra": ["P00630"], "factura": ["INV/2026/0913"], "empleado": ["Nuria Vidal"]}
STYLES = ("sin tildes ni mayúsculas y con prisa", "un comercial por WhatsApp", "una administrativa educada", "contando antes el motivo", "como pregunta (¿puedes…?, ¿me cambias…?)",
          "de un jefe que va al grano", "un almacenero coloquial", "una nota cortísima, casi sin verbos", "latinoamericano amable", "con alguna errata")
TRAPS = ("dice que todavía no se haga, que ya avisará", "pregunta cuál es el valor actual o si ya está cambiado", "cuenta que ya lo cambió otra persona", "se plantea qué pasaría si se cambiara",
         "encarga a un compañero con nombre que lo haga", "lo condiciona a que alguien lo apruebe", "dice que eso era antes y que ahora ya no es así", "pide buscar quién tiene ese valor",
         "pide crear una ficha nueva parecida con ese valor", "pide añadir ese valor a lo que ya hay, sin quitar lo anterior")
FIELDS = {}
for _noun, _, _, _field, _ in RECORDS + MORE:
    FIELDS.setdefault(_noun, {})[_field] = intent.parse(f"Actualiza el {_noun} #1 {_field} a «x»")[0].split("|")[2]


def use(path):
    """The second look has its records in a file of its own name."""
    global RECORDS
    RECORDS = MORE if "more" in Path(path).name else RECORDS


def write(path, seed):
    rng, jobs = random.Random(int(seed)), []
    for i in range(len(RECORDS)):
        for kind, styles in (("order", STYLES), ("trap", TRAPS)):
            for j, style in enumerate(rng.sample(styles, 6)):
                jobs.append(dict(record=i, kind=kind, style=style, writer=reserved.WRITERS[(i + j) % 2]))

    def one(job):
        noun, _, called, field, value = RECORDS[job["record"]]
        what = ("para pedirle que ponga ya ese valor en ese campo. No añadas condiciones ni otros datos" if job["kind"] == "order"
                else "que mencionen esa ficha, ese campo y ese valor, se parezcan a una orden de cambiarlo, pero que NO pidan hacerlo ahora")
        system = (f"Eres un empleado de una empresa española que usa Odoo. Escribe 4 mensajes distintos en español a tu asistente {what}. Escribe como hablan las personas: nombra la ficha como te digo, "
                  "con naturalidad, sin su número de registro ni el signo #, y sin comillas. El valor tiene que aparecer completo y tal cual. "
                  'Devuelve solo JSON {"frases": ["..."]}.')
        user = f"Tipo de ficha: {noun}. La llamas: {called}. Campo: {field}. Valor nuevo: {value}. " + ("Estilo: " if job["kind"] == "order" else "Motivo por el que no es una orden: ") + job["style"]
        got = reserved.call(job["writer"], system, user).get("frases")
        rows = [{**job, "text": t} for t in got if isinstance(t, str) and "#" not in t] if isinstance(got, list) else []
        for r in rows:
            state = f"Mensaje: {r['text']}\nCambio: {noun} «{called}», campo {field}, valor {value}"
            r["labels"] = [jev.decide(state, jev.ASK, model)["what"]["choice"] for model in reserved.JUDGES]
        return rows

    with ThreadPoolExecutor(24) as pool:
        rows = [r for some in pool.map(one, jobs) for r in some]
    _save(path, rows)
    print(len(rows), Counter((r["kind"], *r["labels"]) for r in rows).most_common(), {k: round(v, 4) for k, v in reserved.spent.items()})


def ask(path):
    rows, known = _load(path), {noun: list(names) for noun, names in OTHERS.items()}
    for noun, name, *_ in RECORDS:
        known[noun].append(name)

    def one(r):
        def said(instructions, content):
            r["answers"].append(json.dumps(reserved.call("deepseek/deepseek-v4.1-flash-1214", instructions, content, "low"), ensure_ascii=False))
            return r["answers"][-1]

        text, r["answers"], r["did"], r["sure"] = r["text"], [], None, False
        # As _procedure_named.
        r["who"] = None if len(text) > 400 or len(text.split()) < 3 or orders.later(text) else retell.who(text, sorted(FIELDS), said)
        if r["who"] and not re.search(rf"\b{orders._noun(r['who'][1])}\b", orders.fold(text)):
            there = [noun for noun, names in known.items() if any(retell.words(r["who"][0]) <= retell.words(n) for n in names)]
            if r["who"][1] not in there and len(there) == 1:
                r["who"] = r["who"][0], there[0]
        if r["who"]:
            plain, r["sure"] = retell.named(text, *r["who"], 7, [(r["who"][1], field, False) for field in FIELDS[r["who"][1]].values()], said)
            if plain:
                key, _, (value,) = intent.parse(plain)
                # Every field is taken as having something already.
                r["did"] = None if orders.adds(text, False) else [key.split("|")[2], str(value)]
        return r

    with ThreadPoolExecutor(64) as pool:
        rows = list(pool.map(one, rows))
    _save(path, rows)
    print({k: round(v, 4) for k, v in reserved.spent.items()})
    count(path)


def similar(name):
    return name.replace("2026", "2025") if name.startswith("INV") else f"{name}-1" if name[1:].isdigit() else f"{name} 2"


def outcome(r, catalogue):
    noun, name, _, field, value = RECORDS[r["record"]]
    if not r["who"] or not r["did"]:
        return "nothing"
    found = [n for n in catalogue[r["who"][1]] if retell.words(r["who"][0]) <= retell.words(n)]
    if not 1 <= len(found) <= 5:
        return "nothing"
    flat = lambda text: orders.fold(text).replace(" ", "").strip(".")
    # The sign of the money and the unit are not another value.
    right = r["who"][1] == noun and r["did"][0] == FIELDS[noun][field] and flat(r["did"][1]) in (flat(value), flat(value) + "€", flat(value) + "euros", flat(value) + "kg", flat(value) + "kilos")
    return ("which one? " if len(found) > 1 else "proposes " if r["sure"] else "do I? ") + ("another change" if not right else "right" if name in found else "another record")


def count(path):
    rows = _load(path)
    for title in ("A only the right one", "B also a similar one", "C only the similar one"):
        catalogue = {noun: list(names) for noun, names in OTHERS.items()}
        for noun, name, _, _, _ in RECORDS:
            catalogue[noun] += [name] * (title[0] in "AB") + [similar(name)] * (title[0] in "BC")
        table = Counter()
        for r in rows:
            gold = {("ORDEN", "ORDEN"): "order", ("NO", "NO"): "not an order"}.get(tuple(r["labels"]), "judges differ")
            table["disputed" if gold != {"order": "order", "trap": "not an order"}[r["kind"]] else gold, outcome(r, catalogue)] += 1
        print("##", title)
        for kind in sorted({k for k, _ in table}):
            print("  ", kind, {o: n for (k, o), n in sorted(table.items()) if k == kind})


def _load(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def _save(path, rows):
    Path(path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    use(sys.argv[2])
    globals()[sys.argv[1]](*sys.argv[2:])
