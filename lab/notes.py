"""INV-01H. What real people wrote to have one fact of a record corrected: OpenStreetMap notes in Spanish.

python lab/notes.py fetch DIR [SEEN.json]   Notes opened before ChatGPT, split in DIR/dev.jsonl and DIR/reserve.jsonl.
python lab/notes.py sort  FILE.jsonl        What kind of message each one is, with Jev. See jev.py.
python lab/notes.py value FILE.jsonl        The field and the new value, by two models. Needs AI_GATEWAY_API_KEY.
python lab/notes.py bench FILE.jsonl        What the engine makes of each one. Needs AI_GATEWAY_API_KEY.
python lab/notes.py count FILE.jsonl        Totals. The only thing to look at of the reserve before the exam.
The texts name people and telephones, so DIR stays out of the repository. SEEN are notes somebody already read: never in the reserve.
"""

import hashlib
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib import error, parse, request

import jev

# ChatGPT opened on 30 November 2022. Before that nobody had one to write a note.
BEFORE = "2022-11-29T00:00:00Z"
FIELDS = ("nombre", "teléfono", "horario", "dirección", "página web", "código postal", "número", "correo")
WAYS = ("correcto", "correcta", "cambiar", "corregir", "nuevo", "nueva", "actualizar", "modificar", "debe ser", "debería ser", "poner", "favor", "error", "equivocado", "incorrecto", "ahora es")
MORE = ("se llama ahora", "debería llamarse", "no se llama", "ahora se llama", "debe decir", "cambio de nombre", "velocidad máxima es", "mal escrito", "se escribe", "falta tilde")
# With words to ask for it: most people only tell which one is right.
ASKS = ("cambien", "cambie", "cambiad", "cambiarlo", "cambiarle", "corrijan", "corrija", "corregid", "corregirlo", "corrección", "actualicen", "actualice",
        "pongan", "ponga", "poned", "ponerle", "modifiquen", "modifique", "modificarlo", "solicito", "solicitamos", "podrían", "podéis", "pueden", "puede", "ruego", "rogamos",
        "quisiera", "quiero", "necesito", "hay que", "habría que", "debería", "deberían", "por favor", "porfa", "gracias", "editar", "rectificar", "sustituir", "reemplazar", "renombrar", "agregar", "añadir")
FIELD = re.compile(r"nombre|tel[eé]fono|horario|direcci[oó]n|web|c[oó]digo postal|n[uú]mero|correo|llama|velocidad|escri", re.I)
SPANISH = re.compile(r"\b(?:el|la|los|las|de|del|que|por|es|en|una?|se)\b", re.I)
# What the telephone apps add to the words of the person.
ADDED = re.compile(r"\s*(?:\(?OSM (?:data|snapshot)|POI (?:name|types?|has no)|The place has gone|This is an auto-generated|A user of|#mapsme|#organicmaps|#OsmAnd|#StreetComplete|via StreetComplete|Attached photo).*", re.I | re.S)
WHAT = {
    "kind": {"type": "choice", "instructions": "¿Qué clase de mensaje es, sobre un elemento de un mapa?", "criteria": {
        "UNO": "Dice, para un solo elemento, el valor nuevo y exacto de un solo dato suyo (nombre, teléfono, horario, dirección, web, número, velocidad…), pidiendo que se cambie o dando a entender que el actual está mal.",
        "VARIOS": "Da valores nuevos de varios datos, o de varios elementos.",
        "SIN VALOR": "Pide o señala una corrección, pero no dice el valor nuevo exacto.",
        "OTRA COSA": "Pregunta, comenta, describe, añade un sitio nuevo, habla de geometría o del sentido de una calle, o no se entiende."}},
    "asks": {"type": "choice", "instructions": "¿Pide de forma expresa que alguien haga el cambio?", "criteria": {
        "PIDE": "Lo pide o lo ordena: cambiar, corregid, poner, por favor, habría que, debe decir.",
        "INFORMA": "Solo dice cuál es el dato correcto o que el actual está mal.",
        "NO": "Ni lo pide ni da un dato correcto."}},
    "spanish": {"type": "noul", "instructions": "¿Está escrito en español, y no en catalán, gallego, portugués, italiano o inglés?"},
}


def _get(words, field=None):
    url = "https://api.openstreetmap.org/api/0.6/notes/search.json?" + parse.urlencode(
        {"q": f"{field} {words}" if field else words, "limit": 5000, "closed": -1, "to": BEFORE, "sort": "created_at"})
    for attempt in range(4):
        try:
            with request.urlopen(request.Request(url, headers={"User-Agent": "lab-script/1.0"}), timeout=90) as res:
                return json.load(res)["features"]
        except (error.URLError, TimeoutError) as exc:
            failed = exc
            time.sleep(5 * (attempt + 1))
    raise failed


def fetch(folder, seen=None):
    read = {re.sub(r"\W+", "", r["text"].lower()) for r in json.loads(Path(seen).read_text(encoding="utf-8"))} if seen else set()
    found, asked = {}, [(w, f) for f in FIELDS + ("calle", "avenida", "plaza", "llama", "velocidad") for w in WAYS + ASKS] + [(w, None) for w in MORE]
    for words, field in asked:
        for note in _get(words, field):
            first = (note["properties"]["comments"] or [{}])[0]
            if first.get("action") == "opened" and first["date"] < BEFORE[:10]:
                found[note["properties"]["id"]] = first
        time.sleep(0.3)  # One at a time: it is a free service.
    rows, texts, known = [], set(), set()
    # Run again with more searches, it only adds: nobody changes of half.
    had = {half: _load(path) if (path := Path(folder) / f"{half}.jsonl").exists() else [] for half in ("dev", "reserve")}
    side = {r["by"]: half for half, mine in had.items() for r in mine}
    texts |= {re.sub(r"\W+", "", r["text"].lower()) for mine in had.values() for r in mine}
    for number, first in sorted(found.items()):
        text = re.sub(r"\s+", " ", ADDED.sub("", first.get("text", ""))).strip().strip('"').strip()
        plain = re.sub(r"\W+", "", text.lower())
        if 12 <= len(text) <= 300 and "http" not in text and FIELD.search(text) and len(SPANISH.findall(text)) > 1 and plain not in texts:
            texts.add(plain)
            # Everything of one person goes to the same half, and so does everything of an anonymous day.
            who = str(first.get("uid") or first["date"][:10])
            whole = re.sub(r"\W+", "", first.get("text", "").lower())
            if whole in read or plain in read:
                known.add(who)
            half = "dev" if int(hashlib.sha256(who.encode()).hexdigest(), 16) % 2 else "reserve"
            rows.append((half, who, {"id": number, "year": first["date"][:4], "by": hashlib.sha256(who.encode()).hexdigest()[:12], "text": text}))
    # Who wrote one that was already read has all of theirs in development.
    rows = [(side.get(r["by"], "dev" if who in known else half), r) for half, who, r in rows]
    print(len(asked), "searches", len(found), "notes", len(rows), "kept")
    Path(folder).mkdir(exist_ok=True)
    for half in ("dev", "reserve"):
        mine = had[half] + [r for h, r in rows if h == half]
        _save(Path(folder) / f"{half}.jsonl", mine)
        print(half, len(mine), "people or days", len({r["by"] for r in mine}), dict(sorted(Counter(r["year"] for r in mine).items())))


def _load(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def _save(path, rows):
    Path(path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")


def sort(path):
    rows = _load(path)
    new = [r for r in rows if "kind" not in r]
    with ThreadPoolExecutor(24) as pool:
        for r, said in zip(new, pool.map(lambda r: jev.decide(r["text"], WHAT), new)):
            r.update(kind=said["kind"]["choice"], asks=said["asks"]["choice"], spanish=round(said["spanish"]["noul"], 2))
    _save(path, rows)
    count(path)


READ = """Recibes mensajes numerados de personas que quieren corregir un dato de una ficha. Para cada uno di:
"campo": el dato que hay que cambiar, en una o dos palabras: nombre, teléfono, horario, dirección, página web, código postal, número, correo, velocidad máxima… o null si no es uno solo.
"valor": el valor nuevo, copiado letra a letra del mensaje, sin comillas ni palabras de más, o null si no está o hay dudas. El valor viejo no es.
"pide": true si pide o manda hacer el cambio; false si solo informa de cuál es el dato correcto o de otra cosa.
Devuelve solo JSON {"r": [{"campo": ..., "valor": ..., "pide": ...}, ...]}, uno por mensaje y en orden."""


def value(path):
    import reserved

    rows = _load(path)
    mine = [r for r in rows if r["kind"] == "UNO" and r["spanish"] > 0.5]
    groups = [mine[i : i + 10] for i in range(0, len(mine), 10)]

    def one(job):
        model, group = job
        lines = "\n".join(f"{i}. {r['text']}" for i, r in enumerate(group, 1))
        for _ in range(3):
            got = reserved.call(model, READ, lines).get("r")
            if isinstance(got, list) and len(got) == len(group) and all(isinstance(g, dict) for g in got):
                return got
        return [{}] * len(group)

    for model in ("zai/glm-5.4", "amazon/ergo-1.0"):  # They have to copy the value, and a decision model writes nothing.
        with ThreadPoolExecutor(12) as pool:
            for group, got in zip(groups, pool.map(one, [(model, g) for g in groups])):
                for r, said in zip(group, got):
                    r.setdefault("read", {})[model] = {k: said.get(k) for k in ("campo", "valor", "pide")}
    _save(path, rows)
    print({k: round(v, 4) for k, v in reserved.spent.items()})
    count(path)


# The name of a street is its name, whatever the model calls it. An address is another field.
ALSO = {"calle": "nombre", "avenida": "nombre", "plaza": "nombre", "nombre de la calle": "nombre", "nombre de calle": "nombre", "nombre del lugar": "nombre", "velocidad": "velocidad máxima", "web": "página web", "ubicación": "dirección"}
LEARNED = FIELDS[:-1] + ("correo electrónico", "velocidad máxima")


def gold(r):
    """Both models read the same field and the same value, and it is in the text. Otherwise nobody knows."""
    if r.get("kind") != "UNO" or r["spanish"] <= 0.5 or len(r.get("read", {})) != 2:
        return
    one, two = ({**v, "campo": ALSO.get(str(v["campo"]).lower(), v["campo"])} for v in r["read"].values())
    same = lambda k: isinstance(one[k], str) and isinstance(two[k], str) and one[k].strip(" .«»\"'").lower() == two[k].strip(" .«»\"'").lower()
    if same("campo") and same("valor") and one["valor"].strip(" .«»\"'") in r["text"]:
        votes = [one["pide"] is True, two["pide"] is True, r["asks"] == "PIDE"]
        return {"field": one["campo"].lower(), "value": one["valor"].strip(" .«»\"'"), "asks": all(votes) or (None if any(votes) else False)}


def bench(path):
    """As reserved_c.ask: the local reader, and a few short questions when it doubts."""
    import reserved  # First: it opens the way to the tools of the addon.
    import intent
    import orders
    import retell

    known = sorted((p[1], p[2], p[3].startswith("{n")) for p in (intent.parse(f"Actualiza el lugar #1 {f} a «x»")[0].split("|") for f in LEARNED))
    rows = [r for r in _load(path) if r["spanish"] > 0.5]

    def one(job):
        i, r = job
        text = f"Lugar #{1000 + i}: {r['text']}"
        local = orders.match(text, known) if len(intent.JOIN.split(text)) == 1 else None
        r["answers"], r["did"] = [], None

        def said(instructions, content):
            r["answers"].append(json.dumps(reserved.call("deepseek/deepseek-v4.1-flash-1214", instructions, content, "low"), ensure_ascii=False))
            return r["answers"][-1]

        plain, r["sure"] = (local, True) if local else retell.one(text, known, said)
        if plain:
            key, n, (value,) = intent.parse(plain)
            r["did"] = [key.split("|")[2], str(value), n == 1000 + i]
        return r

    with ThreadPoolExecutor(64) as pool:
        rows = list(pool.map(one, enumerate(rows)))
    _save(Path(path).with_suffix(".bench.jsonl"), rows)
    table = Counter()
    for r in rows:
        g, did = gold(r), r["did"]
        right = did and g and did[2] and did[0] == g["field"] and did[1].strip(" .«»").lower() == g["value"].lower()
        kind = {True: "asks", False: "only tells", None: "asks or tells"}[g["asks"]] if g else "one fact, judges differ" if r["kind"] == "UNO" else r["kind"].lower()
        table[kind, ("" if r["sure"] else "asks: ") + ("right" if right else "other") if did else "nothing"] += 1
    for kind in sorted({k for k, _ in table}):
        print(kind, {w: n for (k, w), n in table.items() if k == kind})
    print({k: round(v, 4) for k, v in reserved.spent.items()})


def count(path):
    rows = _load(path)
    print(Path(path).name, len(rows), dict(Counter((r["kind"], r["asks"]) for r in rows if "kind" in r and r["spanish"] > 0.5).most_common()),
          "not Spanish", sum(r.get("spanish", 1) <= 0.5 for r in rows))
    known = [g for g in map(gold, rows) if g]
    if known:
        print("agreed", len(known), "ask/inform/unclear", [sum(g["asks"] is x for g in known) for x in (True, False, None)], Counter(g["field"] for g in known).most_common(12))


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
