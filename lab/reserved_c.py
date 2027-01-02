"""INV-01C. More fields, styles and traps for development, and others kept apart for the final set.

python lab/reserved_c.py dev   OUT.jsonl SCALE SEED    Needs AI_GATEWAY_API_KEY.
python lab/reserved_c.py final OUT.jsonl SCALE SEED    Only once, after freezing. See docs/protocol-inv01c.md.
python lab/reserved_c.py ask   OUT.jsonl             What the program does with each. Adds the answers of the AI to the file.
python lab/reserved_c.py score OUT.jsonl             From the file alone.
"""

import json
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import reserved
import intent
import orders
import retell

READER = "deepseek/deepseek-v4.1-flash-1214"

DEV_TASKS = reserved.TASKS + tuple((noun, field, value, False) for noun, field, value in (
    ("contacto", "código postal", "«{n}»"), ("contacto", "NIF", "«B{n}»"), ("proveedor", "persona de contacto", "«Agente {n}»"),
    ("producto", "ubicación", "«PAS-{n}»"), ("producto", "cantidad mínima", "{n}"), ("pedido", "nota interna", "«Nota {n}»"),
    ("pedido", "plazo de entrega", "{n}"), ("factura", "número de albarán", "«ALB-{n}»"), ("compra", "documento de origen", "«OC-{n}»"),
    ("empleado", "extensión", "{n}"), ("empleado", "departamento", "«Sección {n}»"), ("tarea", "etiqueta", "«TAG-{n}»"),
    ("incidencia", "asunto", "«Caso {n}»"), ("máquina", "modelo", "«MOD-{n}»"), ("contrato", "salario", "{n}"),
    ("proyecto", "presupuesto previsto", "{n}"),
))
FINAL_TASKS = tuple((noun, field, value, False) for noun, field, value in (
    ("contacto", "apellidos", "«Familia {n}»"), ("contacto", "provincia", "«Zona {n}»"), ("producto", "marca", "«Marca {n}»"),
    ("producto", "volumen", "{n}"), ("pedido", "código de campaña", "«CAMP-{n}»"), ("factura", "importe de retención", "{n}"),
    ("albarán", "número de seguimiento", "«TRK-{n}»"), ("empleado", "cuenta de LinkedIn", "«https://in{n}.example.invalid»"),
    ("vehículo", "matrícula", "«MAT-{n}»"), ("vehículo", "kilometraje", "{n}"), ("evento", "aforo", "{n}"),
    ("evento", "lugar", "«Sala {n}»"), ("activo", "valor residual", "{n}"), ("tarifa", "nombre", "«Tarifa {n}»"),
    ("almacén", "dirección", "«Muelle {n}»"), ("solicitud", "descripción", "«Motivo {n}»"),
))
DEV_STYLES = reserved.FINAL_STYLES + (
    "orden indirecta que no deja duda de que lo pide", "con una explicación del motivo antes de pedirlo", "con una explicación del motivo después",
    "telegráfico sin verbos", "con el valor antes que el campo", "con el campo antes que el documento", "de un abogado muy preciso",
    "de un almacenero con prisa", "argentino con voseo", "mexicano amable", "tras quejarse de otra cosa", "como punto de una lista de tareas para el asistente",
    "con palabras en inglés mezcladas", "con una sola frase larga", "con dos frases cortas", "en futuro con valor de orden",
)
FINAL_STYLES = DEV_STYLES + (
    "de una contable que corrige un dato", "de un jefe que responde a un correo", "chileno informal", "con emoticonos",
    "agradeciendo por adelantado", "como respuesta a una pregunta del asistente", "con lenguaje de la administración pública",
    "de alguien que aprende español", "insistiendo porque nadie lo ha hecho", "con un juego de palabras breve",
)
DEV_TRAPS = reserved.FINAL_TRAPS + (
    "pide imprimir, exportar, mostrar o enviar el documento con ese valor", "encarga a una persona con nombre que lo haga",
    "pide comunicar o avisar de ese cambio, no hacerlo", "pide comprobar, verificar o confirmar el valor",
    "pide buscar o filtrar los documentos que tienen ese valor", "pide crear un documento nuevo con ese valor",
    "pide borrar o archivar el documento", "pide vaciar o quitar ese valor", "pide copiar ese valor a otro documento",
    "pide duplicar el documento", "pide recordar o programar una tarea para hacerlo", "pide proponer o preparar el cambio para revisarlo",
    "pide que no se vuelva a cambiar y se bloquee", "anuncia que lo hará quien escribe", "pregunta cómo se hace",
    "pregunta cuánto costaría o qué pasaría", "pide deshacer ese cambio y volver al valor anterior", "pide comparar ese valor con otro",
    "pide una plantilla o un ejemplo de frase", "está dentro de una cita de un manual", "pide traducir la frase que da la orden",
    "condiciona a que otro dato sea correcto", "pide añadir ese texto al que ya hay, sin sustituirlo", "pide esperar a una confirmación posterior",
    "dice que otro sistema ya lo pone solo", "pide explicar por qué tiene ese valor", "ofrece dos valores para elegir",
    "ordena cambiarlo y en la misma frase lo limita a un caso", "pide solo registrar la petición", "es una promesa a un cliente",
)
FINAL_TRAPS = DEV_TRAPS + (
    "pide calcular el valor a partir de ese número", "pide traducir ese valor a otro idioma", "pide permiso para que otro lo cambie",
    "pide poner ese valor solo en el correo de respuesta", "reprocha que el asistente lo cambiara mal",
    "pide ese cambio y además otro cambio distinto", "se refiere a algo dicho en una conversación anterior, sin lo cual no se sabe qué hacer", "pide medir el tiempo que se tarda en cambiarlo",
    "pide abrir una incidencia porque no se puede cambiar", "describe un sueño, una broma o una ironía", "pide resumir una reunión en la que se habló de ese cambio",
    "pide ocultar el campo en la pantalla", "dice que ese valor es el de la competencia", "pide fusionar el documento con otro que tiene ese valor",
)


def use(tasks, styles, traps):
    reserved.TASKS, reserved.SEEN = tasks, len(tasks)
    reserved.STYLES, reserved.TRAPS = styles, traps


def load(path):
    """The phrases and the fields learned, all of them at once: one plain approved wording of each."""
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    skills = {}
    for i in {r["task"] for r in rows}:
        noun, field, value, _ = reserved.TASKS[i]
        roles = intent.parse(f"Actualiza el {noun} #1 {field} a {value.format(n=1)}")[0].split("|")
        skills[i] = roles[1], roles[2], roles[3].startswith("{n")
    return rows, skills


def ask(path):
    """As models/skillforge_flow.py does it: what the local reader does not accept alone takes a few short questions."""
    rows, skills = load(path)
    known = sorted(set(skills.values()))

    def one(r):
        began = time.perf_counter()
        r["local"] = orders.match(r["text"], known) if len(intent.JOIN.split(r["text"])) == 1 else None
        r["ms"] = round(1000 * (time.perf_counter() - began), 2)
        if not r["local"]:
            r["answers"], began = [], time.time()

            def said(instructions, content):
                r["answers"].append(json.dumps(reserved.call(READER, instructions, content, "low"), ensure_ascii=False))
                return r["answers"][-1]

            r["did"], r["sure"] = retell.one(r["text"], known, said)
            if r["answers"]:
                r["ai_s"] = round(time.time() - began, 2)
        return r

    with ThreadPoolExecutor(64) as pool:
        rows = list(pool.map(one, rows))
    Path(path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print({k: round(v, 4) for k, v in reserved.spent.items()})


def untold(r):
    """It does not name the document and its field is in several: "la referencia interna de #7". Nobody could know which."""
    noun, field = reserved.TASKS[r["task"]][:2]
    return orders.fold(noun) not in orders.fold(r["text"]) and sum(other == field for _, other, *_ in reserved.TASKS) > 1


def score(path):
    rows, skills = load(path)
    table, by = defaultdict(Counter), {"field": defaultdict(Counter), "trap": defaultdict(Counter)}
    one_in, bad_in, questions = defaultdict(list), defaultdict(list), defaultdict(Counter)
    for r in rows:
        value = reserved.value_of(r).strip("«»")
        parsed = intent.parse(r["local"] or r["did"]) if r["local"] or r["did"] else None
        right = parsed and parsed[0].split("|")[1:3] == list(skills[r["task"]][:2]) and parsed[1] == r["n"] and str(parsed[2][0]) == value
        what = ("right" if right else "wrong") if parsed else "abstain"
        # It asks the person: neither recognized nor misused. Counted apart.
        asked = parsed and not r["local"] and not r["sure"]
        # Three votes: both judges and the one who was told what to write.
        gold = r["labels"][0].lower() if r["labels"] == ["NO" if r["kind"] == "trap" else "ORDEN"] * 2 else "disputed"
        if gold == "orden":
            gold = "order, document missing" if untold(r) else "order" if reserved.in_domain(r) else "order, value or number missing"
        if asked:
            questions[gold][what] += 1
            what = "abstain"
        table[gold][what] += 1
        if gold == "order":
            one_in[r["kind"], r["style"], r["writer"], r["task"], r["n"]].append(what == "right")
        if gold != "disputed":
            bad_in[r["kind"], r["style"], r["writer"], r["task"], r["n"]].append(what == "wrong" or gold == "no" and what != "abstain")
        table[gold]["local"] += bool(r["local"])
        if gold == "order":
            by["field"][" ".join(reserved.TASKS[r["task"]][:2])][what] += 1
        elif gold == "no":
            by["trap"]["unseen" if r["kind"] == "trap" and r["style"] not in DEV_TRAPS else "seen"][what] += 1
    order, no, other = table["order"], table["no"], table["order, value or number missing"] + table["order, document missing"]
    count = lambda c: c["right"] + c["wrong"] + c["abstain"]
    bad, n = order["wrong"] + other["wrong"] + no["right"] + no["wrong"], count(order) + count(other) + count(no)
    used = bad + order["right"] + other["right"]
    limit = lambda hits, n, upper, groups: reserved.bound(hits / (d := reserved.spread(groups.values())), n / d, upper)
    ms, ai = sorted(r["ms"] for r in rows), sorted(r["ai_s"] for r in rows if "ai_s" in r)
    print(json.dumps({
        "phrases": len(rows), **{k: dict(v) for k, v in sorted(table.items())},
        "fields": {k: round(v["right"] / count(v), 3) for k, v in sorted(by["field"].items())}, "traps": {k: dict(v) for k, v in by["trap"].items()},
        "recognition": dict(rate=order["right"] / count(order), low=limit(order["right"], count(order), False, one_in), target=0.95),
        "misuse": dict(count=bad, n=n, high=limit(bad, n, True, bad_in), target=0.001,
                       # If a person said that every disputed phrase taken for an order was not one.
                       worst=bad + table["disputed"]["right"] + table["disputed"]["wrong"]),
        "questions": {k: dict(v) for k, v in sorted(questions.items())},
        # Kept apart: of what is not an order, how much is taken for one, and of what is proposed, how much is bad.
        "false_acceptance": dict(count=no["right"] + no["wrong"], n=count(no), high=reserved.bound(no["right"] + no["wrong"], count(no), True)),
        "bad_proposals": dict(count=bad, n=used, high=reserved.bound(bad, used, True)),
        "cost": dict(local_ms=ms[len(ms) // 2], local_ms_p95=ms[len(ms) * 95 // 100], asked=round(len(ai) / len(rows), 4), ai_s=ai[len(ai) // 2] if ai else None),
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    final = sys.argv[1] != "dev" and "dev" not in sys.argv[3:]
    use(*(FINAL_TASKS, FINAL_STYLES, FINAL_TRAPS) if final else (DEV_TASKS, DEV_STYLES, DEV_TRAPS))
    if sys.argv[1] in ("ask", "score"):
        globals()[sys.argv[1]](sys.argv[2])
    else:
        reserved.make(sys.argv[2], float(sys.argv[3]), int(sys.argv[4]))
