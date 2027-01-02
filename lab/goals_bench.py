"""INV-07 on the host. Needs AI_GATEWAY_API_KEY. The database is forge, disposable, and nothing is committed.

python lab/goals_bench.py learn FLOWS.json MODEL        The real chat learns each request alone, with an AI.
python lab/goals_bench.py write GOALS.json HOW_MANY SEED  Goals told by one AI and kept only if two others read the same in them.
python lab/goals_bench.py run GOALS.json FLOWS.json OUT.jsonl MODEL learned|agent
python lab/goals_bench.py report LEARNED.jsonl AGENT.jsonl
"""

import json
import os
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

import flow_bench
import reserved

WRITER, JUDGES = "zai/glm-5.3-flash", ("amazon/ergo-1.0", "zai/glm-5.4")
SAMPLE = dict(c="Cliente Alfa", v="Proveedor Beta", p="Artículo Gamma", q="Accesorio Delta", city="Toledo", tel="911222333", price=151, n=4, m=13, k=27, ref="REF-777",
              todo="Llamar mañana temprano", title="Proyecto Omega", revenue=4321, order=812345, purchase=823456, invoice=834567, lead=845678)
STYLES = ("solo el resultado final que quiere, sin decir los pasos", "el resultado final y el motivo por el que corre prisa", "lo último que tiene que quedar hecho lo dice al principio",
          "coloquial, como a un compañero", "formal y breve", "como queja de que aún no está hecho, pidiéndolo ya")
WRITE = """Escribe un mensaje en español de alguien de una oficina a su asistente de Odoo. Quiere que queden hechas todas estas cosas, y ninguna más:
{}
Que no sea una lista ni numere pasos, y que no copie esas frases: di cómo tiene que quedar. Estilo: {}.
Los textos entre « » y los números se copian igual, con sus « » o su #, cada uno al menos una vez. No escribas ningún otro número, comilla, llave ni salto de línea. \
Lo que se crea aquí no tiene número todavía: nómbralo como «ese pedido» o de otra forma natural. Menos de 450 letras.
Devuelve solo JSON {{"mensaje": "..."}}."""
JUDGE = """Lee un mensaje a un asistente de Odoo y una lista de tareas. ¿Pide el mensaje que quede hecho ya exactamente eso: todas las tareas, con esos valores y sobre \
esos documentos, y nada más? Que lo diga como resultado, en otro orden o sin nombrar un paso que es imprescindible para el resultado vale. Un presupuesto sin confirmar no es un pedido confirmado, ni un borrador de factura una factura publicada.
Devuelve solo JSON {"falta_o_sobra": ["..."], "igual": true o false}"""


def skills():
    """The table of flow_goals.py, which cannot be imported outside Odoo."""
    source = Path(__file__).with_name("flow_goals.py").read_text(encoding="utf-8")
    return eval(re.search(r"^SKILLS = (\{.*?^\})", source, re.S | re.M)[1])


def plans(rng, many):
    """Orders of steps that make sense: nothing is used before it is made, and only one of each."""
    table, out = skills(), set()
    while len(out) < many:
        size, steps, made = rng.choice((2, 3, 3, 4, 4, 5)), [], set()
        made_by = {v[2]: k for k, v in table.items() if v[2]}
        while len(steps) < size:
            left = [name for name in table if name not in steps and not (table[name][2] and any(table[name][2] in table[s][1].split() for s in steps))]
            # It is a goal and not loose errands: after the first, each step is about something of the ones before.
            things = {w for s in steps for w in (table[s][1] + " " + table[s][2]).split()}
            near = [name for name in left if not steps or things & set((table[name][1] + " " + table[name][2]).split())]
            if not near:
                break
            steps.append(rng.choice(near))
        made = {table[s][2] for s in steps} - {""}
        # At least one thing that a step makes and another uses, and nothing confirmed before it is complete.
        order = {name: i for i, name in enumerate(steps)}
        late = [order[x] > order[y] for x, y in (("line", "confirm"), ("quote", "confirm")) if x in order and y in order]
        if len(steps) == size and any(made & set(table[s][1].split()) for s in steps) and not any(late) and made_by:
            out.add(tuple(steps))
    return sorted(out)


def write(path, many, seed):
    rng, table = random.Random(seed), skills()
    jobs = [(i, steps, rng.choice(STYLES)) for i, steps in enumerate(rng.sample(plans(rng, int(many)), int(many)))]

    def one(job):
        number, steps, style = job
        made = {table[s][2] for s in steps}
        told = [re.sub(r" ?#\{(\w+)\}", lambda m: f" que se crea en esta lista" if m[1] in made else m[0], table[s][0]).format(**SAMPLE) for s in steps]
        said = {k: str(v) for k, v in SAMPLE.items() if any("{%s}" % k in table[s][0] for s in steps) and k not in made - {"c", "p"}}
        why = ""
        for attempt in range(4):
            text = reserved.call(WRITER, "Eres una persona de oficina que escribe a su asistente.", WRITE.format("\n".join("- " + t for t in told), style) + "\n" * attempt).get("mensaje")
            if type(text) is not str or len(text) > 560 or any(c in text for c in "{}\n"):
                why = "form"
                continue
            # Some put the # of a document before an amount.
            template = text = re.sub(r"#(?=(?:%s)\b)" % "|".join(str(SAMPLE[k]) for k in ("price", "n", "m", "k", "revenue")), "", text)
            for key, value in sorted(said.items(), key=lambda kv: -len(kv[1])):
                wanted = f"#{value}" if key in ("order", "purchase", "invoice", "lead") else value if key in ("price", "n", "m", "k", "revenue") else f"«{value}»"
                if wanted not in template:
                    why = f"without {key}"
                    break
                template = template.replace(wanted, wanted.replace(value, "{%s}" % key))
            else:
                if re.search(r"\d|\"", re.sub(r"\{\w+\}", "", template)) or template.count("«") != len(re.findall(r"«\{\w+\}»", template)):
                    why = "other values"
                    continue
                votes = [reserved.call(j, JUDGE, f"Mensaje: {text}\nTareas:\n" + "\n".join("- " + t for t in told)).get("igual") is True for j in JUDGES]
                if all(votes):
                    return dict(id=number, steps=steps, style=style, text=template, tries=attempt + 1)
                why = f"judges {votes}"
        return dict(id=number, steps=steps, style=style, dropped=why)

    with ThreadPoolExecutor(12) as pool:
        rows = list(pool.map(one, jobs))
    good = [r for r in rows if "text" in r]
    Path(path).write_text(json.dumps({"goals": good, "dropped": [r for r in rows if "text" not in r]}, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(len(good), "goals of", len(rows), {k: round(v, 4) for k, v in reserved.spent.items()})


def learn(path, model):
    """All of them, or the ones that had no flow the last time."""
    before = json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {"flows": {}, "rows": []}
    names = [name for name in skills() if not before["flows"].get(name)]
    specs = [dict(module="flow_goals", model=model, seed="learn", only=names[i::4], train=5, test=5) for i in range(min(4, len(names)))]
    with ThreadPoolExecutor(4) as pool:
        rows = [row for rows in pool.map(flow_bench.run, specs) for row in rows]
    rows = [r for r in before["rows"] if before["flows"].get(r["family"])] + rows
    flows = before["flows"] | {r["family"]: next((n["flow"] for n in reversed(r.get("notes", [])) if n.get("flow") and n.get("good")), None) for r in rows if not before["flows"].get(r["family"])}
    Path(path).write_text(json.dumps({"flows": flows, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    for r in rows:
        print(r["family"], "flow" if flows[r["family"]] else "NO FLOW", r.get("taught_good"), "right", r.get("right"), "usd", r.get("usd"), (r.get("error") or "")[-300:])


def run(goals, flows, out, model, mode, parts=6):
    # Each part in its own copy of forge: publishing an invoice makes the others wait for its number.
    told = f"/tmp/goals_{mode}.json"
    data = {"goals": json.loads(Path(goals).read_text(encoding="utf-8"))["goals"], "flows": json.loads(Path(flows).read_text(encoding="utf-8"))["flows"]}
    subprocess.run(["docker", "exec", "-i", "sfc-app", "sh", "-c", f"cat > {told}"], input=json.dumps(data).encode(), check=True)
    with ThreadPoolExecutor(parts) as pool:
        rows = [r for rows in pool.map(flow_bench.run, [dict(module="flow_goals", model=model, seed=int(os.environ.get("LAB_SEED", 7)), goals=told, mode=mode, part=i, parts=parts, db=f"forge_h{i}") for i in range(parts)]) for r in rows]
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sorted(rows, key=lambda r: r["id"])), encoding="utf-8", newline="\n")
    tell(out)


def tell(path):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    right = sum(r["right"] for r in rows)
    usd = sum(r.get("usd", 0) for r in rows)
    print(Path(path).name, f"{right}/{len(rows)}", "low", round(reserved.bound(right, len(rows), False), 3), "composed", sum(bool(r.get("composed")) for r in rows), "of them right", sum(bool(r.get("composed") and r["right"]) for r in rows),
          "usd", round(usd, 5), "per success", round(usd / right, 6) if right else None, "median s of AI", median(r.get("ai_s", 0) for r in rows), "errors", sum("error" in r for r in rows))


if __name__ == "__main__":
    step, *args = sys.argv[1:]
    {"learn": learn, "write": write, "run": run, "report": lambda *paths: [tell(p) for p in paths]}[step](*args)
