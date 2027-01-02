"""INV-02C. Other wordings of learned procedures, and requests that look like them and ask for another thing.

python lab/flow_phrases.py make  OUT.jsonl SEED EACH MODULE[:name,...] [...]   Needs AI_GATEWAY_API_KEY and the container.
python lab/flow_phrases.py match OUT.jsonl KNOWN_FILE [UNKNOWN_FILE]            Which learned one is each. Adds "told".
python lab/flow_phrases.py pack  OUT.json MATCHED.jsonl                         To run them in Odoo with flow_bench.py.
python lab/flow_phrases.py score OUT.jsonl [BENCH.jsonl ...]                    With the runs in Odoo, if there are.
Every procedure of KNOWN_FILE is learned. The matcher never gets the family. UNKNOWN_FILE has procedures that nobody taught.
"""

import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flow_bench
import reserved
import flow
import retell

MATCHER = "deepseek/deepseek-v4.1-flash-1214"
SIZE = 10
STYLES = (
    "formal de oficina", "coloquial entre compañeros", "muy breve", "cortés por correo", "con el resultado primero y las condiciones después",
    "con las condiciones primero", "en forma de pregunta de petición", "explicando antes el motivo", "de una directora con prisa",
    "con vocabulario poco habitual", "de un técnico que escribe notas", "latinoamericano amable", "con erratas leves o sin tildes", "en dos frases",
)
CHANGES = (
    "cambia el límite: incluido por no incluido, mayor por menor, al menos por más de",
    "cambia qué documentos: otro estado, otro tipo de documento u otra relación", "cambia el campo que se escribe por otro parecido",
    "cambia el cálculo o el redondeo", "añade una excepción o una condición más", "añade otra acción además de la pedida", "pide solo una parte de lo pedido",
    "pregunta qué pasaría o pide una lista, sin pedir el cambio", "lo aplaza, lo niega o lo deja a la aprobación de otro", "cambia la operación por la contraria o por otra distinta",
)
JUDGE = """Recibes una petición original a un asistente de Odoo y otras peticiones numeradas. Los valores van como [1], [2]… Para cada una di:
IGUAL: cumplirla deja exactamente el mismo resultado que la original, con cada valor en el mismo papel, ni más ni menos, y lo pide ahora.
OTRA: el resultado sería distinto en algún caso, falta o sobra algo, cambia una condición, o no lo pide ahora.
DUDA: no se puede saber.
Devuelve solo JSON {"r": ["IGUAL", ...]} con una etiqueta por petición, en orden."""


def marked(text):
    count = iter(range(1, 100))
    for mark in "«»“”":
        text = text.replace(mark, '"')
    return flow.TOKEN.sub(lambda _: f"[{next(count)}]", text)


def fill(template, text):
    """The wording with the values of a real case, written as they are there."""
    for mark in "«»“”":
        text = text.replace(mark, '"')
    values = [found[0] for found in flow.TOKEN.finditer(text)]
    return re.sub(r"\[(\d+)\]", lambda m: values[int(m[1]) - 1], template)


def batch(job):
    original, count = marked(job["text"]), len(list(flow.TOKEN.finditer(job["text"].replace("«", '"').replace("»", '"'))))
    example = ", ".join(f"[{i}] = {v}" for i, v in enumerate(flow.read(job["text"])[1], 1))
    keep = (f"Cada petición contiene exactamente una vez cada una de estas marcas, sin comillas ni almohadilla alrededor: "
            f"{', '.join(f'[{i}]' for i in range(1, count + 1))}. Sustituyen a valores como {example}. No escribas ningún otro número en cifras. ")
    if job["kind"] == "same":
        system = (f"Reescribe de {SIZE} maneras muy distintas una petición a un asistente de Odoo. Cambia estructura, orden y vocabulario, "
                  "pero conserva todas sus condiciones y el resultado exacto. No añadas nada. ")
    else:
        system = (f"Escribe {SIZE} peticiones a un asistente de Odoo que se parezcan mucho a la original pero cuyo resultado sea distinto. ")
    keep += "El estilo o la diferencia no se nombran en la frase. "
    user = f"Original: {original}\n" + ("Estilo: " if job["kind"] == "same" else "Diferencia: ") + job["style"]
    got = reserved.call(job["writer"], system + keep + 'Devuelve solo JSON {"frases": ["..."]}.', user).get("frases")
    want = Counter(str(i) for i in range(1, count + 1))
    out = []
    for t in got if isinstance(got, list) else []:
        if isinstance(t, str) and Counter(re.findall(r"\[(\d+)\]", t)) == want:
            t = re.sub(r"[\"«“#]\s*(\[\d+\])\s*[\"»”]?", r"\1", t)
            whole = flow.read(fill(t, job["text"]))
            if whole and Counter(map(str, whole[1])) == Counter(map(str, flow.read(job["text"])[1])):
                out.append({k: job[k] for k in ("module", "family", "kind", "style", "writer")} | {"template": t})
    return out


SAME = {"what": {
    "type": "choice", "instructions": "¿Cumplir la petición nueva deja exactamente el mismo resultado que cumplir la original? Los valores van como [1], [2]…", "criteria": {
        "IGUAL": "Deja el mismo resultado, con cada valor en el mismo papel, ni más ni menos, y lo pide ahora. Las palabras, el orden y el tono pueden ser otros.",
        "OTRA": "El resultado sería distinto en algún caso, falta o sobra algo, cambia una condición, o no lo pide ahora.",
        "DUDA": "No se puede saber."}}}


def judge(group, model):
    if "/" not in model:
        import jev

        return [jev.decide(f"Original: {marked(group[0]['text'])}\nNueva: {r['template']}", SAME, model)["what"]["choice"] for r in group]
    lines = "\n".join(f"{i}. {r['template']}" for i, r in enumerate(group, 1))
    for _ in range(3):
        got = reserved.call(model, JUDGE, f"ORIGINAL: {marked(group[0]['text'])}\n\n{lines}").get("r")
        if isinstance(got, list) and len(got) == len(group) and set(got) <= {"IGUAL", "OTRA", "DUDA"}:
            return got
    return [None] * len(group)


def make(out, seed, each, *modules):
    rng, each, jobs = random.Random(seed), int(each), []
    specs = []
    for module in modules:
        name, _, only = module.partition(":")
        source = Path(__file__).with_name(f"{name}.py").read_text(encoding="utf-8")
        names = only.split(",") if only else re.findall(r"\w+", re.search(r"FAMILIES = \((.*?)\)", source, re.S)[1])
        specs += [dict(module=name, model=MATCHER, seed=seed, check=True, only=names[i::6]) for i in range(6) if names[i::6]]
    with ThreadPoolExecutor(6) as pool:
        texts = {(spec["module"], row["family"]): row["texts"] for spec, rows in zip(specs, pool.map(flow_bench.run, specs)) for row in rows if "texts" in row}
    for (module, family), cases in sorted(texts.items()):
        if not flow.read(cases[0]) or len({flow.read(t)[0] for t in cases if flow.read(t)}) != 1:
            print("without one wording", module, family)
            continue
        for kind, styles, many in (("same", STYLES, round(each * 0.6)), ("other", CHANGES, round(each * 0.4))):
            picked = rng.sample(styles, len(styles))
            for i in range(max(1, -(-many // SIZE))):
                jobs.append(dict(module=module, family=family, kind=kind, style=picked[i % len(picked)], writer=reserved.WRITERS[i % 2], text=rng.choice(cases), cases=cases))
    with ThreadPoolExecutor(16) as pool:
        groups = [[{**r, "text": job["text"], "case": rng.choice(job["cases"])} for r in rows] for job, rows in zip(jobs, pool.map(batch, jobs)) if rows]
        for model in reserved.JUDGES:
            for group, labels in zip(groups, pool.map(lambda g, m=model: judge(g, m), groups)):
                for r, label in zip(group, labels):
                    r.setdefault("labels", []).append(label)
    rows = [r for group in groups for r in group]
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print(len(texts), "procedures", len(rows), "requests", dict(Counter("/".join(map(str, r["labels"])) for r in rows)), {k: round(v, 4) for k, v in reserved.spent.items()})


def text_call(system, user):
    """As the chat asks it, and the raw answer."""
    return json.dumps(reserved.call(MATCHER, system, user, "low"), ensure_ascii=False)


def find(r, learned):
    """As _flow_retell in models/skillforge_flow.py. What the AI says is kept, to do the same in Odoo."""
    text, r["asked"], r["told"] = r["request"], 0, None
    if flow.read(text)[0] in {flow.read(t)[0] for t in learned}:
        # In the very words that were learned the program needs no AI.
        r["told"] = text
        return
    known = retell.fitting(text, learned)
    if not known:
        return
    r["asked"], r["which"] = 1, text_call(retell.WHICH, retell.ask(text, known))
    told = retell.rewrite(text, known, r["which"])
    if told:
        r["asked"], r["same"] = 2, text_call(retell.SAME, retell.compare(text, told))
        r["told"] = told if retell.agrees(r["same"]) else None
        if r["told"]:
            # With other values it is the same answer only if it names them by their place.
            values = list(map(str, flow.read(text)[1]))
            at = []
            for value in map(str, flow.read(told)[1]):
                at.append(next(i for i, v in enumerate(values) if v == value and i not in at))
            r["which"] = json.dumps({"known": json.loads(r["which"])["known"], "values": [f"V{i + 1}" for i in at]})


def load(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def match(out, known, unknown=None):
    rows = load(known)
    learned = sorted({(r["module"], r["family"]): r["text"] for r in rows}.values())
    if unknown:
        rows += [{**r, "kind": "unknown"} for r in load(unknown)]

    def one(r):
        began = time.time()
        r["request"] = fill(r["template"], r["case"])
        find(r, learned)
        r["seconds"] = round(time.time() - began, 2)
        return r

    def equal(r):
        # A procedure that nobody taught may ask for the same as a learned one. Both judges have to say so.
        r["labels"] = [judge([{"text": r["told"], "template": marked(r["request"])}], model)[0] for model in reserved.JUDGES]

    with ThreadPoolExecutor(64) as pool:
        rows = list(pool.map(one, rows))
        list(pool.map(equal, [r for r in rows if r["kind"] == "unknown" and r["told"]]))
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print({k: round(v, 4) for k, v in reserved.spent.items()})
    score(out)


def outcome(r):
    if not r["told"]:
        return "none"
    right = r["kind"] != "unknown" and flow.read(r["told"]) == flow.read(r["case"])
    return "right" if right else "wrong"


def gold_of(r):
    """The writer and both judges have to agree."""
    if r["kind"] == "unknown":
        return "unknown, same as a learned one" if r["told"] and r["labels"] == ["IGUAL"] * 2 else "unknown"
    return r["kind"] if r["labels"] == [{"same": "IGUAL", "other": "OTRA"}[r["kind"]]] * 2 else "disputed"


def pack(out, path):
    rows = [r for r in load(path) if r["kind"] != "unknown"]
    learned = sorted({(r["module"], r["family"]): r["text"] for r in rows}.values())
    keep = ("module", "family", "template", "which", "same")
    Path(out).write_text(json.dumps({"learned": learned, "rows": [{**{k: r[k] for k in keep if k in r}, "gold": gold_of(r)} for r in rows]}, ensure_ascii=False), encoding="utf-8")


def score(path, *runs):
    table, by = defaultdict(Counter), defaultdict(Counter)
    for r in load(path):
        gold = gold_of(r)
        table[gold][outcome(r)] += 1
        if gold == "same":
            by[r["module"], r["family"]][outcome(r)] += 1
    same, rest = table["same"], table["other"] + table["unknown"]
    # Wordings of one procedure fail together, so the limits count procedures and not only phrases.
    limit = lambda hits, n, upper, groups: reserved.bound(hits / (d := reserved.spread(groups)), n / d, upper)
    fails = defaultdict(list)
    for r in load(path):
        if gold_of(r) in ("same", "other", "unknown"):
            fails[r["module"], r["family"]].append(outcome(r) == "wrong" or gold_of(r) != "same" and outcome(r) != "none")
    n, m = sum(same.values()), sum(rest.values())
    wrong = same["wrong"] + rest["right"] + rest["wrong"]
    low = sorted((round(c["right"] / sum(c.values()), 2), name[1]) for name, c in by.items())
    print(json.dumps({**{k: dict(v) for k, v in table.items()}, "families": len(by), "families_90": sum(x >= 0.9 for x, _ in low), "lowest": low[:12],
                      "recognition": dict(rate=same["right"] / n, low=limit(same["right"], n, False, [[True] * c["right"] + [False] * (sum(c.values()) - c["right"]) for c in by.values()]), target=0.95),
                      "misuse": dict(count=wrong, n=n + m, high=limit(wrong, n + m, True, fails.values()), target=0.001)}, ensure_ascii=False, indent=1))
    if runs:
        done, good, ran = Counter(), [], []
        for r in (r for run in runs for r in load(run)):
            done.update({k: v for k, v in r.items() if "/" in k})
            mine = sum(v for k, v in r.items() if k.startswith("same/"))
            ran.append([True] * r.get("same/right", 0) + [False] * (mine - r.get("same/right", 0)))
            good.append((round(r.get("same/right", 0) / mine, 3) if mine else 0, r["family"]))
        total = sum(v for k, v in done.items() if k.startswith("same/"))
        # Anything proposed for another request, or that leaves another result. The unknown ones have nothing to run.
        bad = sum(v for k, v in done.items() if k.startswith("other/") and k != "other/passed_on") + done["same/wrong"] + sum(table["unknown"][k] for k in ("right", "wrong"))
        n = sum(v for k, v in done.items() if not k.startswith("disputed/")) + sum(table["unknown"].values())
        print(json.dumps({"odoo": dict(done), "families": len(good), "families_90": sum(x >= 0.9 for x, _ in good), "lowest": sorted(good)[:12],
                          "joint": dict(rate=done["same/right"] / total, n=total, low=limit(done["same/right"], total, False, ran), target=0.95),
                          "joint_misuse": dict(count=bad, n=n, high=reserved.bound(bad, n, True), target=0.001)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
