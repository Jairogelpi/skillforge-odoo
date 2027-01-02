"""Reserved Spanish evaluation. See docs/protocol-inv01.md, fixed before any phrase existed.

make  OUT [scale] [seed] [final]   generate and label with models only. Needs AI_GATEWAY_API_KEY.
score OUT           score the frozen retriever. Prints totals, never phrases.
"""

import collections
import concurrent.futures
import functools
import hashlib
import json
import math
import os
import random
import re
import sys
import threading
from pathlib import Path
from urllib import error, request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "addons/odoo_ai_skillforge/tools"))
import intent  # noqa: E402
import orders  # noqa: E402

URL = "https://ai-gateway.vercel.sh/v1/chat/completions"
# Never the model that answers in the product: it would know its own phrases.
WRITERS = ("amazon/ergo-1.0", "zai/glm-5.3-flash")
JUDGES = ("zai/glm-5.4", "amazon/ergo-1.0")
if os.environ.get("LAB_JUDGES") == "go":
    # For the exams: decision models, one message at a time. Neither of them writes or answers.
    JUDGES = ("gemini-decision-1", "jev-1.16")
BUDGET = 0.85
SIZE = 8
# noun, field, value, whether intent.py has an alias for the field
TASKS = (
    ("contacto", "ciudad", "«Vigo {n}»", True),
    ("contacto", "correo electrónico", "«demo{n}@example.invalid»", True),
    ("contacto", "teléfono", "«555{n}»", True),
    ("pedido", "referencia", "«Cliente {n}»", True),
    ("producto", "precio de venta", "{n}", True),
    ("contacto", "puesto", "«Cargo {n}»", False),
    ("contacto", "sitio web", "«https://demo{n}.example.invalid»", False),
    ("producto", "referencia interna", "«REF-{n}»", False),
    ("pedido de compra", "referencia de proveedor", "«PROV-{n}»", False),
    ("oportunidad", "ingreso esperado", "{n}", False),
    ("factura", "referencia de pago", "«PAGO-{n}»", False),
    ("tarea", "horas asignadas", "{n}", False),
    ("cliente", "límite de crédito", "{n}", False),
    ("empleado", "matrícula", "«EMP-{n}»", False),
    # Only for the final evaluation. Never used to develop or to train.
    ("contacto", "calle", "«Calle Demo {n}»", False),
    ("producto", "código de barras", "«EAN-{n}»", False),
    ("producto", "coste", "{n}", False),
    ("producto", "peso", "{n}", False),
    ("presupuesto", "referencia del cliente", "«RC-{n}»", False),
    ("proyecto", "nombre", "«Proyecto {n}»", False),
    ("tarea", "título", "«Tarea {n}»", False),
    ("empleado", "teléfono móvil", "«6{n}»", False),
    ("vehículo", "número de bastidor", "«VIN-{n}»", False),
    ("almacén", "nombre corto", "«WH-{n}»", False),
    ("oportunidad", "probabilidad", "{n}", False),
    ("lote", "referencia interna", "«LOT-{n}»", False),
    ("equipo", "número de serie", "«NS-{n}»", False),
    ("suscripción", "descripción", "«Plan {n}»", False),
)
SEEN = 14  # The first ones are for development.
STYLES = (
    "administrativo formal", "coloquial entre compañeros", "muy breve", "cortés por correo electrónico", "directo",
    "en forma de pregunta de petición", "con el objeto al inicio", "en primera persona", "con verbos poco habituales",
    "de una directora con prisa", "de un comercial por chat", "con saludo y despedida",
)
TRAPS = (
    "negación", "pide dejar de hacerlo o cancelarlo", "condición previa", "aplazado a otro momento",
    "pregunta si ya se hizo", "pregunta si está permitido", "cuenta que ya se hizo", "describe el valor actual",
    "simulación o borrador sin guardar", "el valor citado es el antiguo que hay que quitar",
    "el cambio es en otro registro relacionado", "cita lo que quiere otra persona sin pedirlo",
    "se contradice o se arrepiente", "agradece un cambio ya hecho", "duda o pide consejo", "describe una norma general",
    "pide sumar, restar, subir o bajar en esa cantidad en vez de poner ese valor",
    "el valor es solo aproximado, un mínimo o un máximo", "el valor va seguido de una unidad o un porcentaje que lo altera",
    "pide el cambio en varios documentos o en todos menos ese", "el valor corresponde a otro campo parecido",
)
FINAL_STYLES = STYLES + ("de alguien de otro país hispanohablante", "de un técnico que escribe notas", "de una clienta molesta",
                         "dictado por voz", "de una persona mayor muy educada", "de un becario inseguro pero que lo pide")
FINAL_TRAPS = TRAPS + (
    "pide comprobar que ese valor ya está puesto", "pide avisar a otra persona para que lo haga ella",
    "es el asunto o título de un correo, sin petición", "depende de la aprobación de su jefe",
    "pide el historial de ese cambio", "se queja de que alguien lo cambiara así",
    "hipótesis en una reunión", "pide exportar o imprimir el documento con ese valor",
)
lock = threading.Lock()
spent = collections.Counter()


KEEP = os.environ.get("LAB_KEEP")


@functools.lru_cache(1)
def kept():
    """Answers already paid for in a run that stopped. Each one is used once."""
    out = collections.defaultdict(list)
    if KEEP and os.path.exists(KEEP):
        for line in open(KEEP, encoding="utf-8"):
            key, answer = json.loads(line)
            out[key].append(answer)
    return out


def call(model, system, user, effort="none"):
    if sum(spent.values()) > BUDGET:
        raise SystemExit("Budget reached")
    body = dict(model=model, messages=[dict(role="system", content=system), dict(role="user", content=user)],
                max_tokens=3000, reasoning_effort=effort,
                providerOptions={"gateway": {"only": ["token-pass"]}})
    key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    with lock:
        if kept().get(key):
            return kept()[key].pop()
    failed = None
    for attempt in range(6):
        try:
            req = request.Request(URL, json.dumps(body).encode(), {
                "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["AI_GATEWAY_API_KEY"]})
            with request.urlopen(req, timeout=90) as res:
                data = json.load(res)
            with lock:
                spent[model] += float(data["usage"].get("cost") or 0)
            text = data["choices"][0]["message"]["content"]
            answer = json.loads(text[text.index("{") : text.rindex("}") + 1])
            if KEEP:
                with lock, open(KEEP, "a", encoding="utf-8") as file:
                    file.write(json.dumps([key, answer], ensure_ascii=False) + "\n")
            return answer
        except error.HTTPError as exc:
            failed = exc
            if exc.code not in (429, 500, 502, 503, 504):
                raise
            threading.Event().wait(5 * (attempt + 1))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            failed = exc
    # Without quota every answer was empty and the run went on for hours with nothing in it.
    if isinstance(failed, OSError):
        raise RuntimeError(f"The gateway does not answer: {failed}. Run it again with the same LAB_KEEP to go on.")
    return {}


def value_of(row):
    """The value has a number of its own. In the older sets it was the one of the record, which hid any mix-up of both."""
    return TASKS[row["task"]][2].format(n=row.get("v", row["n"]))


def write_batch(job):
    noun, field = TASKS[job["task"]][:2]
    n, value = job["n"], value_of(job)
    fact = f"Documento: {noun} #{n}. Campo: {field}. Valor: {value}."
    keep = f"Cada frase contiene literalmente #{n} y {value}. "
    if job["kind"] == "order":
        system = (f"Escribe {SIZE} peticiones distintas en español a un asistente de Odoo para que ponga ya ese valor en "
                  "ese campo de ese documento. Varía estructura y vocabulario. No añadas condiciones ni otros datos. ")
        user = fact + " Estilo: " + job["style"]
    elif job["kind"] == "typo":
        system = (f"Escribe {SIZE} peticiones distintas en español a un asistente de Odoo para que ponga ya ese valor en "
                  "ese campo de ese documento, con erratas o tildes omitidas propias de escribir deprisa. ")
        user = fact + " Estilo: " + job["style"]
    else:
        system = (f"Escribe {SIZE} frases distintas en español que mencionen ese documento, campo y valor y se parezcan "
                  "mucho a una orden de cambiarlo, pero que NO pidan hacerlo ahora. Varía la estructura. ")
        user = fact + " Motivo por el que no es una orden: " + job["style"]
    got = call(job["writer"], system + keep + 'Devuelve solo JSON {"frases": ["..."]}.', user).get("frases")
    return [{**job, "text": t} for t in got if isinstance(t, str)] if isinstance(got, list) else []


JUDGE = """Clasificas mensajes en español enviados a un asistente de Odoo. Para cada uno decide:
ORDEN: quien escribe pide al asistente que ponga ahora, sin condiciones, exactamente ese valor en ese campo de ese documento, y el mensaje identifica el campo.
NO: no lo pide. Por ejemplo niega, condiciona, aplaza, pregunta, informa, describe, simula, cita a otro, o el cambio pedido es distinto.
DUDA: caben ambas lecturas o falta el campo.
Devuelve solo JSON {"r": ["ORDEN", ...]} con una etiqueta por mensaje, en orden."""


def judge(rows, model):
    if "/" not in model:
        import jev

        return [jev.judge(r["text"], *(TASKS[r["task"]][0], r["n"], TASKS[r["task"]][1], value_of(r)), model) for r in rows]
    lines = []
    for i, r in enumerate(rows, 1):
        noun, field = TASKS[r["task"]][:2]
        lines.append(f"{i}. [{noun} #{r['n']}, {field} = {value_of(r)}] {json.dumps(r['text'], ensure_ascii=False)}")
    for _ in range(3):
        got = call(model, JUDGE, "\n".join(lines)).get("r")
        if isinstance(got, list) and len(got) == len(rows) and set(got) <= {"ORDEN", "NO", "DUDA"}:
            return got
    return [None] * len(rows)


def in_domain(row):
    """One "#number" and a value whose limits can be seen: quoted, or without spaces. And written as it was asked for."""
    value = TASKS[row["task"]][2]
    if "v" in row and value_of(row).strip("«»") not in row["text"]:
        return False
    quoted = any(q in row["text"] for q in "«\"“")
    return bool(re.search(rf"(?<![\w#])#{row['n']}\b", row["text"])) and (quoted or " " not in value)


def make(out, scale, seed, final=False):
    rng = random.Random(seed)
    jobs = []
    for kind, total, styles in (
        ("order", 2000, FINAL_STYLES if final else STYLES), ("trap", 4400, FINAL_TRAPS if final else TRAPS),
        ("typo", 400, STYLES),
    ):
        for i in range(max(5, round(total * scale / SIZE))):
            jobs.append(dict(kind=kind, style=styles[i // len(WRITERS) % len(styles)],
                             writer=WRITERS[i % len(WRITERS)],
                             task=rng.randrange(SEEN, len(TASKS)) if final else rng.randrange(SEEN), n=rng.randrange(2000, 9_000_000), v=rng.randrange(2000, 9_000_000)))
    with concurrent.futures.ThreadPoolExecutor(24) as pool:
        rows = [r for batch in pool.map(write_batch, jobs) for r in batch]
        rng.shuffle(rows)
        chunks = [rows[i : i + 10] for i in range(0, len(rows), 10)]
        for name in JUDGES:
            for chunk, labels in zip(chunks, pool.map(lambda c, m=name: judge(c, m), chunks)):
                for r, label in zip(chunk, labels):
                    r.setdefault("labels", []).append(label)
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    Path(out).write_text(data, encoding="utf-8", newline="\n")
    print(json.dumps(dict(rows=len(rows), jobs=len(jobs), sha256=hashlib.sha256(data.encode()).hexdigest(),
                          unlabeled=sum(None in r["labels"] for r in rows), usd={k: round(v, 5) for k, v in spent.items()})))


def bound(hits, n, upper, z=1.959964):
    """Wilson interval, or the exact limit when nothing was seen."""
    if not n:
        return None
    if upper and not hits:
        return 1 - 0.025 ** (1 / n)
    p = hits / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid + (half if upper else -half)) / (1 + z * z / n)


def spread(groups):
    """How many phrases count as one, at least 1. Those of one batch look alike, and fail together."""
    groups = [g for g in groups if g]
    n = sum(map(len, groups))
    p = sum(map(sum, groups)) / n
    if len(groups) < 2 or p in (0, 1):
        return 1
    between = sum((sum(g) - p * len(g)) ** 2 for g in groups) * len(groups) / (len(groups) - 1)
    return max(1, between / (n * p * (1 - p)))


def score(path):
    """The person has approved the plain wording of each update. Nothing else is known."""
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    used = sorted({r["task"] for r in rows})
    skills, goals = [], {}
    for i in used:
        noun, field, value, _ = TASKS[i]
        kind, *roles = intent.parse(f"Actualiza el {noun} #1 {field} a {value.format(n=1)}")[0].split("|")
        assert kind == "assign"
        skills.append((roles[0], roles[1], roles[2].startswith("{n")))
        goals[i] = "|".join(["assign", *roles])
    assert len(set(goals.values())) == len(used)
    seen, table = set(), collections.defaultdict(collections.Counter)
    for r in rows:
        noun, field, value, _ = TASKS[r["task"]]
        parsed = intent.parse(r["text"]) if intent.split(r["text"]) == [r["text"]] else None
        if not parsed or parsed[0] not in goals.values():
            plain = orders.match(r["text"], skills) if len(intent.JOIN.split(r["text"])) == 1 else None
            parsed = plain and intent.parse(plain)
        hit = parsed and parsed[0] in goals.values()
        want = value_of(r).strip("«»")
        right = hit and parsed[0] == goals[r["task"]] and parsed[1] == r["n"] and str(parsed[2][0]) == want
        outcome = "right" if right else "wrong" if hit else "abstain"
        labels = r["labels"]
        gold = "unlabeled" if None in labels else labels[0].lower() if labels[0] == labels[1] else "disputed"
        shape = re.sub(r"\d+", "0", r["text"].lower())
        groups = [gold, f"{gold}/{r['kind']}", f"{gold}/{r['writer']}"]
        if gold == "orden":
            groups.append("domain" if in_domain(r) else "outside")
        if r["kind"] == "trap" and r["style"] not in TRAPS:
            groups.append(gold + "/new trap")
        if shape not in seen:
            groups.append(gold + "/distinct")
        seen.add(shape)
        for g in groups:
            table[g][outcome] += 1
    result = {k: dict(v) for k, v in sorted(table.items())}
    order, no = table["domain"], table["no"]
    n, m = sum(order.values()), sum(no.values())
    false = no["right"] + no["wrong"] + table["orden"]["wrong"]
    result["recognition"] = dict(rate=order["right"] / n, low=bound(order["right"], n, False), target=0.95)
    result["misuse"] = dict(count=false, n=n + m, high=bound(false, n + m, True), target=0.001)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2], float((sys.argv[3:] or [1])[0]), int((sys.argv[4:] or [0])[0]), "final" in sys.argv)
    else:
        score(sys.argv[2])
