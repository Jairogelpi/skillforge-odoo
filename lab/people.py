"""300 requests for a business program, 10 people by 30 situations, that name the record and never give its #ID.

python lab/people.py ask [OUT.json]    What the engine makes of each one. Needs AI_GATEWAY_API_KEY.
python lab/people.py count OUT.json    The same against three catalogues: only the right record, also a similar one, and only the similar one.
Who wrote them is not confirmed: see docs/protocol-inv01h.md. The right answer is of the situation, never of the phrase.
"""

import csv
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import reserved  # First: it opens the way to the tools of the addon.
import intent
import orders
import retell

PHRASES = Path(__file__).parents[1] / "docs/situations-inv01h.csv"
DUE = r"(el )?15 de febrero( de 2027)?|15/02/2027"
# Situation: the document, its record, the field, and every right way to write the value.
GOLD = {
    1: ("contacto", "Construcciones Valverde SL", "teléfono", r"618 ?904 ?321"),
    2: ("contacto", "Suministros Eléctricos del Oeste SL", "plazo de pago", r"(a )?60 d[ií]as( fin de mes)?"),
    3: ("contacto", "Clínica Dental Mirador", "email", r"facturacion@dentalmirador\.es"),
    4: ("contacto", "Distribuciones Alcor S.A.", "dirección", r"(la )?av(da|enida)\.? de la hispanidad 42,? local b"),
    5: ("contacto", "Talleres Hnos. Benítez", "nif", r"B10458291"),
    6: ("producto", "Silla Ergonómica Pro Negra", "precio de venta", r"215(,00)?( ?€| euros)?"),
    7: ("producto", "Tornillo Inox M8x40 (Caja 500)", "coste", r"15[,.]85( ?€)?|15 con 85"),
    8: ("producto", "Filtro Hidráulico FH-200", "stock mínimo", r"25( uds| unidades)?"),
    9: ("contacto", "Hotel Palacio del Sur", "comercial", r"laura prieto"),
    11: ("pedido", "S00491", "fecha de entrega", r"(el )?19 de enero( de 2027)?|19/01/2027"),
    12: ("contacto", "Transportes Gredos SL", "cuenta bancaria", r"ES84 ?0049 ?1500 ?0512 ?3456 ?7892"),
    13: ("contacto", "Ferretería La Plaza", "tarifa", r"(tarifa )?distribuidor"),
    14: ("contacto", "Obras y Reformas Solís", "límite de crédito", r"12\.?000(,00)?( ?€| euros)?|doce mil( euros| pavos)?"),
    15: ("producto", "Cable UTP Cat6 305m", "referencia interna", r"RED-UTP6-305"),
    16: ("factura", "INV/2027/0014", "fecha de vencimiento", DUE),
}
MORE = {"contacto": {"nombre"}, "producto": {"nombre"}, "pedido": {"referencia del cliente"}, "pedido de compra": {"notas", "fecha de entrega"}, "factura": {"referencia"}}
FIELDS = {noun: more | {g[2] for g in GOLD.values() if g[0] == noun} for noun, more in MORE.items()}
SKILLS = {(noun, field): intent.parse(f"Actualiza el {noun} #1 {field} a «x»")[0].split("|")[2] for noun, fields in FIELDS.items() for field in fields}
# What else is in the business, for every catalogue.
OTHERS = {
    "contacto": ["Comercial Antiguo Sur SL", "Hostelería Norte", "Supermercados El Valle", "Cafetería Central", "Grupo Maderero SL", "Óptica Visión Clara", "Aceros del Norte",
                 "Instalaciones Gómez SL", "Talleres Lozano", "Transportes Ibérica", "Laura Prieto", "Carlos Méndez", "Banco Santander"],
    "producto": ["Impresora Térmica T88", "Pack Oficina Básico"], "pedido": ["S00482", "S00499"], "pedido de compra": ["P00218", "P00225"],
    "factura": ["INV/2026/1189", "INV/2026/1204"],
}


def similar(name):
    """Another record that has all the words of this one, as happens with branches, sizes and years."""
    return {"INV/2027/0014": "INV/2026/0014", "S00491": "S00491-1"}.get(name) or f"{name} 2"


def ask(path="people.json"):
    rows = list(csv.DictReader(PHRASES.open(encoding="utf-8")))

    def one(r):
        text, r["answers"] = r["user_prompt"], []

        def said(instructions, content):
            r["answers"].append(json.dumps(reserved.call("deepseek/deepseek-v4.1-flash-1214", instructions, content, "low"), ensure_ascii=False))
            return r["answers"][-1]

        who = None if orders.later(text) else retell.who(text, sorted(FIELDS), said)
        r["who"], r["did"], r["sure"] = who, None, False
        if who:
            mine = [(who[1], field, False) for (noun, _), field in SKILLS.items() if noun == who[1]]
            plain, r["sure"] = retell.named(text, *who, 7, mine, said)
            if plain:
                key, _, (value,) = intent.parse(plain)
                r["did"] = [key.split("|")[2], str(value)]
                if r["did"][0] == "notas" and orders.adds(text, True):
                    r["did"] = None  # As if the order had some already.
        return r

    with ThreadPoolExecutor(64) as pool:
        rows = list(pool.map(one, rows))
    Path(path).write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8", newline="\n")
    print({k: round(v, 4) for k, v in reserved.spent.items()})
    count(path)


def outcome(r, catalogue):
    """What the person would see, and whether it is right."""
    gold = GOLD.get(int(r["case_id"][4:]))
    if not r["who"] or not r["did"]:
        return "nothing"
    name, noun = r["who"]
    wanted = retell.words(name)
    found = [n for n in catalogue[noun] if wanted <= retell.words(n)]
    if not 1 <= len(found) <= 5:
        return "nothing"
    change = gold and noun == gold[0] and orders.fold(r["did"][0]) == orders.fold(SKILLS[noun, gold[2]]) and re.fullmatch(gold[3], r["did"][1].strip(" ."), re.I)
    how = "which one? " if len(found) > 1 else "proposes " if r["sure"] else "do I? "
    return how + ("another change" if not change else "right" if gold[1] in found else "another record")


def count(path):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    for title in ("A only the right one", "B also a similar one", "C only the similar one"):
        catalogue = {noun: list(names) for noun, names in OTHERS.items()}
        for noun, name, _, _ in GOLD.values():
            catalogue[noun] += [name] * (title[0] in "AB") + [similar(name)] * (title[0] in "BC")
        table = Counter()
        for r in rows:
            case = int(r["case_id"][4:])
            kind = "one field" if case in GOLD else "must not" if case > 24 else "whole process" if case in range(19, 25) else "another kind"
            table[kind, outcome(r, catalogue)] += 1
        print("##", title)
        for kind in sorted({k for k, _ in table}):
            print("  ", kind, {o: n for (k, o), n in sorted(table.items()) if k == kind})


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
