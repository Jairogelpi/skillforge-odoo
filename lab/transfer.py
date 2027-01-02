"""INV-05: processes learned in one Odoo, used in five others. Runs inside flow_odoo.py, see transfer_bench.py.

out: the flows that an AI wrote in INV-02B are taught again with new data and approved against the ORM solution.
     The product exports them by itself, or says why not.
in:  the file goes in a company that has learned nothing. One approval and then cases that nobody has seen.
"""

import base64
import json
import random
from pathlib import Path

from odoo.exceptions import UserError

CASES = 6


def teach(g, make, written, notes=None):
    """What a company does to prove a process: three approved requests with its flow. Here the flow is already written."""
    tools, rng, op = g["actor"]["skillforge.tools"], random.Random(f"{g['SPEC']['seed']}{make.__name__}"), []
    for turn in range(6):
        text, solution = make(g["module"].World(g["actor"], rng, turn + 1))
        told, one = tools._call("flow", {"text": text, "flow": written}, confirmed=True, seen=True)
        good, why = g["judge"](one, solution) if one else (False, told)
        if not good and notes is not None:
            notes.append({"turn": turn, "why": str(why)[:600]})
        if good:
            one.action_accept()
            op.append(one)
        elif one:
            one.action_refuse()
    return op


def answers(content, written):
    """What the person who knows the company would fill in: the values that did not travel."""
    from odoo.addons.odoo_ai_skillforge.tools import share

    found = {}

    class Ask(share._Lift):
        def hole(self, value, about, kind):
            hole = super().hole(value, about, kind)
            found[hole["$setting"]] = value
            return hole

    Ask(lambda model, name: g_kind(model, name)).steps(json.loads(json.dumps(written, sort_keys=True))["steps"])
    return found


def g_kind(model, name):
    return KIND(model, name)


def out(g, make, written):
    global KIND
    Process = g["actor"]["skillforge.process"]
    KIND = Process._kind
    done = teach(g, make, written)
    told, content = {"family": make.__name__, "module": g["SPEC"]["module"], "approved": len(done)}, None
    for op in done:
        # As action_share_learned does it: the first one is the one that the others agree with.
        try:
            content = Process._share(op.sudo())
            break
        except UserError as err:
            told["refused"] = str(err)
    if not content:
        return told
    told.pop("refused", None)
    process = Process.create({"state": "ours", "uid": (make.__name__.encode().hex() + g["SPEC"]["module"].encode().hex() + "0" * 32)[:28] + "0000"})
    process._put(content)
    filled = answers(content, op.sudo().arguments["flow"])
    for hole in content["settings"]:
        if hole["kind"] == "record":
            model, name = hole["about"]
            relation = model if name == "id" else g["env"][model]._fields[name].comodel_name
            value = filled[hole["key"]]
            filled[hole["key"]] = g["env"][relation].browse(value).display_name if type(value) is int else value
    return {**told, "content": process.content, "answers": filled, "names": [
        n for n in g["env"]["res.partner"].search([]).mapped("name") if n and len(n) > 3 and n.lower() in json.dumps(process.content, ensure_ascii=False).lower()]}


def into(g, make, given):
    Process, row = g["actor"]["skillforge.process"], {"family": make.__name__, "module": g["SPEC"]["module"], "right": 0, "wrong": 0, "not_done": 0, "passed_on": 0}
    began = dict(g["spent"])
    process = Process.create({"received": base64.b64encode(json.dumps(given["content"]).encode()).decode()})
    for line in process.line_ids.filtered(lambda line: line.key in given["answers"]):
        line.value = str(given["answers"][line.key])
    row["filled"] = len(process.line_ids.filtered(lambda line: line.key in given["answers"]))
    # The names that this company gives to what it has added. What the product proposes is only right if the person would say the same.
    known, seen = getattr(g["module"], "answers", lambda db: {})(g["env"].cr.dbname), set()
    for _ in range(3):
        try:
            process.action_start()
        except UserError as err:
            process.problem = str(err)
        for line in process.line_ids.filtered(lambda line: line.kind in ("model", "field", "button")):
            right = known.get(line.key)
            if line.key not in seen:
                seen.add(line.key)
                name = "not_proposed" if not line.value else "proposed_right" if line.value == right else "proposed_wrong"
                row[name] = row.get(name, 0) + 1
            if right and line.value != right:
                line.value = right
        if process.state == "trial" or not known:
            break
    # A name that fits by chance and is another thing would be used without asking.
    row["used_wrong"] = [key for need, one in given["content"]["needs"].items() for key in (need, *(f"{need}.{f}" for f in one["fields"]))
                         if process.state == "trial" and known.get(key) and process._names().get(key, key.rsplit(".", 1)[-1] if key != need else key) != known[key]]
    if hasattr(g["module"], "fits"):
        row["fits"] = g["module"].fits(g["env"], given["content"]["needs"])
    row.update(state=process.state, problem=process.problem or "", needs=sorted(given["content"]["needs"]))
    missing = [m for m in row["needs"] if m not in g["env"]]
    row["missing"] = missing
    if process.state != "trial":
        return row
    rng, why = random.Random(f"{g['SPEC']['seed']}{g['env'].cr.dbname}{make.__name__}"), []
    for turn in range(CASES):
        text, solution = make(g["module"].World(g["actor"], rng, turn + 1))
        card = g["actor"]["skillforge.chat"].say(None, text)
        op = g["actor"]["skillforge.operation"].browse(card["waiting"] or [])
        if not op:
            row["passed_on"] += 1
            continue
        good, told = g["judge"](op, solution)
        row["right" if good else "wrong" if told["done"] else "not_done"] += 1
        if turn == 0:
            row["first"] = good
        if good:
            op.action_accept()
        else:
            why.append({"text": text, **told})
            op.action_refuse()
            process.action_start()
    return {**row, "ready": process.state, "why": why[:3], "ai_calls": g["spent"]["calls"] - began.get("calls", 0)}


def run(g, make):
    data = json.loads(Path(g["SPEC"]["transfer"]).read_text(encoding="utf-8"))[f"{g['SPEC']['module']}.{make.__name__}"]
    return out(g, make, data["flow"]) if "flow" in data else into(g, make, data)
