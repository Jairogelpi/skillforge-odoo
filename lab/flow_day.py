"""INV-03: the same day of work with each technique on and off. Runs inside flow_odoo.py, see day_bench.py.

36 requests through the real chat with the real AI: 12 that depend on rules of the company or not (flow_life.py), each with
the words that were taught and with others, and 12 goals of several steps. The history of approved work is always there; what
changes is which techniques use it. Everything is accepted, and then compared with the same work done with the ORM.
"""

import json
import random
from pathlib import Path
from unittest.mock import patch

import flow_goals
import flow_life
from flow_reserved import World

# What a person says when it is wrong. It is the only place where the rules of the company are written.
RULES = {
    "discount": "El descuento por volumen es del 10 % en todas las líneas si la base imponible del pedido llega a 300, y si no llega, del 2 %.",
    "margin": "El margen habitual es multiplicar el coste por 1,3 y dejarlo en dos decimales, en el precio de venta.",
    "responsible": "La zona la lleva Persona 0: es quien tiene que quedar como comercial de la oportunidad.",
    "follow": "El seguimiento de un pedido es una actividad pendiente «Llamar», para dentro de 3 días, a mi nombre.",
    "stage": "Propuesta quiere decir la etapa «Propuesta 0».",
    "call_later": "El título del aviso es solo «Llamar».",
    "reference": "La referencia de un pedido va en la referencia de cliente.",
}
# The same with words that nobody has taught. {0} is the first value of the request, {1} the second.
OTHER = {
    "discount": "Al pedido #{0} le toca el descuento por volumen, aplícaselo",
    "margin": "¿Le pones a «{0}» el precio de venta que sale con el margen habitual?",
    "responsible": "La oportunidad #{0}, para quien lleve la zona",
    "follow": "Déjame programado el seguimiento que hacemos siempre del pedido #{0}",
    "stage": "La oportunidad #{0} ya está en propuesta, muévela",
    "reference": "En el pedido #{1} hay que apuntar «{0}» como referencia",
    "quote": "«{0}» quiere {1} unidades de «{2}»: hazle un presupuesto",
    "confirm": "El pedido #{0} ya se puede confirmar, confírmalo",
    "city": "A los contactos de «{1}» ponles «{0}» de referencia",
    "retire": "Ya no vendemos «{0}», archívalo",
    "call_later": "Dentro de {1} días tengo que llamar por la oportunidad #{0}, recuérdamelo",
    "raise_lead": "Del ingreso esperado de la oportunidad #{1}, súbelo un {0} %",
}
LIFE = {make.__name__: make for make in flow_life.LIFE}
NEEDS = {  # Tools for each word of a request, for the technique that shows only the ones that are needed.
    "archiv": {"archive"}, "confirm": {"press_button"}, "public": {"press_button"}, "actividad": {"schedule_activity"}, "recu": {"schedule_activity"}, "seguimiento": {"schedule_activity"},
    "crea": {"create"}, "presupuesto": {"create"}, "factura": {"create"}, "solicitud": {"create"}, "añad": {"create"},
}
ALWAYS = {"search", "describe_document", "read", "update", "flow", "procedure", "calculate"}


def switches(g, on, spec):
    """Patches that turn off what is not in `on`. What the product does in any case is the same for all."""
    from odoo.addons.odoo_ai_skillforge.tools import compact, fence

    actor = g["actor"]
    kind = lambda name: type(actor[name])
    Tools, Operation, Program, Question, Ai = (kind(f"skillforge.{x}") for x in ("tools", "operation", "program", "question", "ai"))
    allowed, find, converse, provider, hand, call, compose, known = Tools._allowed, Tools._find, Ai._converse, Ai._provider, Tools._hand_over, Tools._call, Operation._flow_compose, Operation._flow_wordings
    said = {"text": ""}
    out = []

    def has(tool):
        if tool.name == "calculate" and "monty" not in on or tool.name == "flow" and "batching" not in on:
            return False
        if "tool_choice" in on and said["text"]:
            wanted = ALWAYS.union(*(tools for word, tools in NEEDS.items() if word in said["text"].lower()))
            return tool.name in wanted
        return True

    out.append(patch.object(Tools, "_allowed", lambda self, *a, **k: [t for t in allowed(self, *a, **k) if has(t)]))

    def asked(self, instructions, messages, tools, level="main", chat=None):
        said["text"] = next((m["text"] for m in reversed(messages) if m["role"] == "user"), "")
        if tools:
            # Without the cache the start is never the same twice.
            instructions = ("" if "prompt_cache" in on else f"({random.random()})\n") + instructions + "".join(f"\n\n{spec['texts'][t]}" for t in on if t in spec.get("texts", {}))
        return converse(self, instructions, messages, tools, level=level, chat=chat)

    out.append(patch.object(Ai, "_converse", asked))

    def who(self, level="main", chat=None):
        import dataclasses
        found = provider(self, level, chat)
        if "adaptive" not in on and not ("routing" in on and level == "quick"):
            found = dataclasses.replace(found, effort="")
        return found

    out.append(patch.object(Ai, "_provider", who))
    if "routing" in on:
        g["params"].set_str("skillforge.ai_quick_model", spec["small"])
    if "rtk" not in on:
        out.append(patch.object(compact, "slim", lambda value: value))
        out.append(patch.object(compact, "write", lambda value: json.dumps(value, ensure_ascii=False, default=str)))
    if "compiler" not in on:
        out += [patch.object(Operation, "_flow_learned", lambda self, text: None), patch.object(Operation, "_flow_earlier", lambda self, text: "")]
    if "semantic_cache" not in on:
        out += [patch.object(Operation, "_flow_wordings", lambda self, parts=False: known(self, parts) if parts else []), patch.object(Question, "_match", lambda self, text: self)]
    if not {"semantic_cache", "partial"} & on:
        # Neither the short questions that recognize what somebody means.
        out.append(patch.object(Operation, "_flow_retell", lambda self, chat, text: None))
    if "partial" not in on:
        out += [patch.object(Operation, "_flow_compose", lambda self, *a: None), patch.object(Program, "_try_chat", lambda self, *a: None)]
    if "toolfence" not in on:
        out += [patch.object(fence, "sensitive", lambda *a: False), patch.object(Tools, "_call", lambda self, *a, **k: call(self, *a, **{**k, "from_data": False}))]
    if "dedup" not in on:
        before = out[-1] if "toolfence" not in on else None
        inner = (lambda self, *a, **k: call(self, *a, **{**k, "from_data": False})) if before else call
        out.append(patch.object(Tools, "_call", lambda self, *a, **k: inner(self, *a, **{**k, "request_turn": 0})))
    return out


def teach(g, flows):
    """Three approved requests of each thing that has been done before."""
    tools, actor = g["actor"]["skillforge.tools"], g["actor"]
    for place, (name, make) in enumerate(LIFE.items()):
        taught = 0
        for turn in range(6):
            text, solution, flow = make(World(actor, random.Random(f"teach{name}{turn}"), 8000 + 10 * place + turn), 0)
            _, op = tools._call("flow", {"text": text, "flow": flow}, confirmed=True, seen=True)
            # Sometimes the price was already that one and there is nothing to learn.
            if taught < 3 and op and g["judge"](op, solution)[0]:
                op.action_accept()
                taught += 1
                g["taught"].append(f"{text}: {json.dumps(flow['steps'], ensure_ascii=False)}")
        assert taught == 3, f"{name} is not taught well: {text} {_} {op and g["judge"](op, solution)[1]}"
    for place, (name, flow) in enumerate(flows.items()):
        rng = random.Random(f"teach{name}")
        for turn in range(3):
            text, solution = flow_goals.make([name], flow_goals.SKILLS[name][0])(World(actor, rng, 9000 + 10 * place + turn))
            _, op = tools._call("flow", {"text": text, "flow": flow}, confirmed=True, seen=True)
            op.action_accept()


def requests(actor, data, spec):
    """(name, text, solution). The seed gives other values, and never the ones that were taught."""
    from odoo.addons.odoo_ai_skillforge.tools import flow

    for name, make in LIFE.items():
        for way in ("same", "other")[: 1 if spec.get("short") else 2]:
            def one(name=name, make=make, way=way):
                text, solution, _ = make(World(actor, random.Random(f"{spec['seed']}{name}{way}"), 100 + len(way)), 0)
                return (text if way == "same" else OTHER[name].format(*flow.read(text)[1])), solution
            yield f"{name}/{way}", one
    for goal in data["goals"]:
        yield f"goal/{goal['id']}", lambda goal=goal: flow_goals.make(goal["steps"], goal["text"])(World(actor, random.Random(f"{spec['seed']}{goal['id']}"), goal["id"]))


def run(g):
    spec, actor, env = g["SPEC"], g["actor"], g["env"]
    data = json.loads(Path(spec["goals"]).read_text(encoding="utf-8"))
    for i in range(4):
        env["res.users"].create({"name": f"Persona {i}", "login": f"life{i}"})
    g["taught"] = []
    teach(g, data["flows"])
    chats = actor["skillforge.chat"]
    for variant in spec["variants"]:
        on = set(variant["on"])
        g["params"].set_str("skillforge.ai_model", variant.get("model", spec["model"]))
        g["params"].set_str("skillforge.ai_quick_model", "")
        patches = switches(g, on, {**spec, **variant})
        for p in patches:
            p.start()
        try:
            for name, one in requests(actor, data, {**spec, **variant}):
                g["spent"].clear()
                row = dict(variant=variant["name"], repeat=spec.get("repeat", 0), name=name, **({"taught": g.pop("taught")} if spec.get("tell") and "taught" in g else {}))
                try:
                    with env.cr.savepoint():
                        text, solution = one()
                        wanted = g["expected"](solution)
                        card, steps, shown = chats.say(None, text), 0, 0
                        while steps < 24:
                            if card["waiting"]:
                                shown += len(card["waiting"])
                                card = chats.decide(card["id"], card["waiting"], True)
                            elif card["working"] and card["entries"][-1]["kind"] != "failed":
                                card, steps = chats.step(card["id"]), steps + 1
                            else:
                                break
                        ops = actor["skillforge.operation"].sudo().search([("chat_id", "=", card["id"]), ("state", "=", "done")], order="id")
                        rows = [dict(model=r.res_model, id=r.res_id, kind=r.kind, after=r.after or {}) for r in ops.row_ids.sorted("id")]
                        new = {(r["model"], r["id"]) for r in rows if r["kind"] == "created"}
                        got = g["fingerprint"]([r for r in rows if r["kind"] == "created" or (r["model"], r["id"]) not in new])
                        row.update(right=got == wanted and bool(wanted), changes=len(ops), shown=shown, steps=steps, failed=card["entries"][-1]["kind"] == "failed")
                        row.update(text=text, got=got[:8])
                        if not row["right"]:
                            row.update(wanted=wanted[:8], said=str(card["entries"][-1])[:300], rule=RULES.get(name.split("/")[0]))
                        raise g["RehearsalError"]
                except g["RehearsalError"]:
                    env.invalidate_all()
                except Exception:
                    row.update(right=False, error=g["traceback"].format_exc()[-700:])
                    env.invalidate_all()
                row.update({k: round(g["spent"][k], 7) for k in ("calls", "usd", "seconds", "in", "cached", "out")})
                print("ROW " + json.dumps(row, ensure_ascii=False, default=str), flush=True)
        finally:
            for p in reversed(patches):
                p.stop()
