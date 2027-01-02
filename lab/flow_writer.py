"""Another model writes the second reserve of INV-02. The engine is frozen before this runs. See docs/protocol-inv02b.md.

python lab/flow_writer.py OUT.py REPORT.json    Needs AI_GATEWAY_API_KEY and the disposable container.
No filter asks SkillForge anything: only whether the reference solution works and the request is clear.
"""

import ast
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib import request

import flow_bench

LAB = Path(__file__).parent
WRITER, JUDGE = "zai/glm-5.4", "amazon/ergo-1.0"
WANTED, EACH = 50, 9
AREAS = {
    "ventas": "presupuestos y pedidos de venta y sus líneas (sale.order, sale.order.line)",
    "compras": "solicitudes de compra, sus líneas y tarifas de proveedor (purchase.order, purchase.order.line, product.supplierinfo)",
    "crm": "oportunidades, etapas y equipos (crm.lead, crm.stage, crm.team)",
    "contactos": "contactos y empresas con sus contactos hijos (res.partner)",
    "productos": "productos, categorías, precios y costes (product.product, product.template, product.category)",
    "facturas": "facturas de cliente y de proveedor en borrador (account.move, account.move.line)",
    "cruzados": "procesos que leen de un tipo de documento y crean o cambian otro distinto (ventas, compras, CRM, facturas, contactos, productos)",
    "calculo": "procesos con totales, medias, máximos, repartos, umbrales o agrupaciones entre varios documentos",
}
ALLOWED = {"timedelta", "fields", "spanish", "each", "CITIES", "len", "sum", "min", "max", "sorted", "round", "range", "float", "int",
           "str", "abs", "any", "all", "zip", "enumerate", "set", "list", "dict", "map", "filter", "bool", "tuple", "reversed"}
RULES = """Escribes pruebas para un asistente de Odoo 20. Cada prueba es una función Python que crea sus propios datos y devuelve
(petición, solución): la petición en español que escribiría un empleado y una función sin argumentos que la cumple con el ORM.

Reglas de la petición:
- Un proceso de empresa realista, con al menos una búsqueda, condición, cálculo, orden, agrupación o varios documentos.
- Los nombres y textos van entre «», los registros como #id y los números y fechas (con spanish()) tal cual.
- La redacción es idéntica en todas las llamadas; solo cambian esos valores.
- Dice todo lo necesario. Nada queda a interpretación: qué documentos, en qué estado, qué campo, límites incluidos o no, redondeo.
- No menciones nombres técnicos ni la solución.
Reglas de la función:
- Recibe w, un World. Usa solo w, sus métodos, w.env, w.r (random.Random), w.turn y: timedelta, fields, spanish, each, CITIES.
  Sin import, sin nombres que empiecen por guion bajo.
- Crea también documentos que NO deben cambiar. Los valores varían con w.r y no empatan.
- La solución siempre cambia algo y cambia solo lo pedido. Si no quedara nada que cambiar, vuelve a llamar a la función.
- Nombres propios únicos con w.name(...) o con w.turn.
- En Odoo 20 res.partner.is_company se calcula solo: no lo uses ni hables de empresa o persona. Usa contactos principales (sin parent_id) o hijos.
- Sin enviar correos, sin adjuntos, sin instalar nada, sin crear usuarios.

"""


def ask(model, system, user, effort="low", size=16000, providers=("token-pass",)):
    body = dict(model=model, max_tokens=size, reasoning_effort=effort, messages=[dict(role="system", content=system), dict(role="user", content=user)],
                **({"providerOptions": {"gateway": {"only": list(providers)}}} if providers else {}))
    for attempt in range(4):
        try:
            req = request.Request("https://ai-gateway.vercel.sh/v1/chat/completions", json.dumps(body).encode(), {
                "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["AI_GATEWAY_API_KEY"]})
            with request.urlopen(req, timeout=600) as res:
                data = json.load(res)
            spent.append(float(data["usage"].get("cost") or 0))
            return data["choices"][0]["message"]["content"] or ""
        except (OSError, ValueError, KeyError) as exc:
            print("retry", model, type(exc).__name__, getattr(exc, "code", ""), flush=True)
    return ""


def safe(node):
    """Only the helpers of the lab. This code runs in the disposable container, but nobody has read it yet."""
    local = {a.arg for n in ast.walk(node) if isinstance(n, ast.arguments) for a in n.args}
    local |= {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    local |= {n.name for n in ast.walk(node) if isinstance(n, ast.FunctionDef)}
    for n in ast.walk(node):
        if isinstance(n, (ast.Import, ast.ImportFrom, ast.Global, ast.ClassDef)):
            return False
        if isinstance(n, ast.Attribute) and (n.attr.startswith("_") or n.attr in ("sudo", "cr", "execute", "commit", "rollback")):
            return False
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in local | ALLOWED:
            return False
    return len(node.args.args) == 1


def write(area):
    helpers = (LAB / "flow_families.py").read_text(encoding="utf-8").split("def quote_two")[0].split("CITIES =")[1]
    more = (LAB / "flow_reserved.py").read_text(encoding="utf-8")
    examples = (LAB / "flow_families.py").read_text(encoding="utf-8")
    sample = "\n\n".join(re.search(rf"def {n}\(.*?(?=\n\n\ndef |\n\n\nFAMILIES)", examples, re.S)[0] for n in ("discount_tier", "top_leads", "buy_for_order"))
    used = re.findall(r'f"([^"]{40,})', examples + more)
    system = (RULES + "Ayudas disponibles:\nCITIES =" + helpers + more.split("class World(Base):")[0].split("from flow_families")[0]
              + "class World(Base):" + more.split("class World(Base):")[1].split("# Sales")[0] + "\nEjemplos de forma:\n" + sample)
    user = (f"Escribe {EACH} funciones distintas sobre: {AREAS[area]}.\nVaría la dificultad: 3 sencillas, 3 medias y 3 con varios pasos o "
            "documentos relacionados. No repitas estos procesos ya usados:\n- " + "\n- ".join(u[:110] for u in used)
            + "\n\nResponde solo con un bloque de código Python con las funciones, sin FAMILIES ni imports.")
    text = ask(WRITER, system, user)
    code = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    source = code[1] if code else text
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    out = []
    for i, node in enumerate(n for n in tree.body if isinstance(n, ast.FunctionDef)):
        name = f"{area}_{i + 1:02d}"
        out.append((name, re.sub(rf"\b{node.name}\b", name, ast.get_source_segment(source, node)), safe(node)))
    return out


def judge(item):
    name, source, texts = item
    said = ask(JUDGE, 'Revisas pruebas de un asistente de Odoo. Recibes una petición y el código que crea los datos y la cumple. Responde solo JSON: '
               '{"clara": bool, "correcta": bool, "motivo": str}. clara: la petición determina por sí sola el resultado, sin suponer nada que no diga. '
               "correcta: la solución hace exactamente lo pedido, ni más ni menos.", f"PETICIÓN:\n{texts[0]}\n\nCÓDIGO:\n{source}", size=6000)
    try:
        data = json.loads(said[said.index("{"): said.rindex("}") + 1])
    except ValueError:
        return name, False, "sin respuesta"
    return name, data.get("clara") is True and data.get("correcta") is True, str(data.get("motivo"))[:300]


def module(items):
    return ('"""Second reserve of INV-02, written by ' + WRITER + ' after the engine was frozen. See docs/protocol-inv02b.md."""\n\n'
            "from datetime import timedelta\n\nfrom odoo import fields\n\nfrom flow_families import CITIES, spanish\n"
            "from flow_reserved import World, each\n\n\n" + "\n\n\n".join(source for _, source in items)
            + "\n\n\nFAMILIES = (\n    " + ",\n    ".join(name for name, _ in items) + ",\n)\n")


def main(out, report):
    told = {}
    with ThreadPoolExecutor(4) as pool:
        written = [item for items in pool.map(write, AREAS) for item in items]
    print("written", len(written), "usd", round(sum(spent), 4), flush=True)
    for name, _, ok in written:
        told[name] = "" if ok else "usa algo no permitido"
    items = [(name, source) for name, source, ok in written if ok]
    draft = LAB / "flow_draft.py"
    draft.write_text(module(items), encoding="utf-8")
    checks = {}
    with ThreadPoolExecutor(6) as pool:
        for rows in pool.map(lambda i: flow_bench.run(dict(module="flow_draft", model="none", seed="x", check=True, only=[n for n, _ in items[i::6]])), range(6)):
            checks.update({row["family"]: row for row in rows})
    for name, _ in items:
        row = checks.get(name, {"error": "no se ejecutó"})
        masks = {re.sub(r"\d+([.,/]\d+)*", "0", re.sub("«.*?»", "«»", text)) for text in row.get("texts", [])}
        told[name] = ("la solución falla: " + row["error"][-160:] if "error" in row else "a veces no cambia nada" if row["empty"]
                      else "la redacción cambia" if len(masks) != 1 else "")
    good = [(name, source) for name, source in items if not told[name]]
    with ThreadPoolExecutor(6) as pool:
        for name, ok, why in pool.map(judge, [(n, s, checks[n]["texts"]) for n, s in good]):
            told[name] = "" if ok else "no clara o no correcta: " + why
    good = [item for item in good if not told[item[0]]]
    # One of each area in turn, in the order in which they were written.
    good.sort(key=lambda item: (item[0].rsplit("_", 1)[1], list(AREAS).index(item[0].rsplit("_", 1)[0])))
    chosen = good[:WANTED]
    draft.unlink()
    Path(out).write_text(module(chosen), encoding="utf-8")
    Path(report).write_text(json.dumps(dict(writer=WRITER, judge=JUDGE, written=len(written), good=len(good), chosen=[n for n, _ in chosen],
                                            discarded={k: v for k, v in told.items() if v}, usd=round(sum(spent), 4)), ensure_ascii=False, indent=1), encoding="utf-8")
    print("good", len(good), "chosen", len(chosen), "usd", round(sum(spent), 4))


spent = []
if __name__ == "__main__":
    main(*sys.argv[1:])
