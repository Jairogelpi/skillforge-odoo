"""A learned flow without the company that taught it, and back to a flow in another one.

What belongs to the company leaves holes, {"$setting": "s1"}, that the other company fills in. Like
flow.py, it knows nothing of Odoo: the kind of each field is asked through the function it is given.
"""

import hashlib
import json
import re

from . import flow

FORMAT = "skillforge.process/1"
MAX_SIZE = 200_000
# Numbers that say how to count, not how much the company asks for.
PLAIN = {0, 1, -1, 100}
# A number of the request that never changed, "rounded to 2 decimals", goes with the process if it is one of these.
SMALL = range(11)
X2MANY = ("one2many", "many2many")
# Nothing like this can be part of a process: it is the data of somebody.
PRIVATE = re.compile(r"[\w.+-]+@[\w-]+\.\w+|https?://|\bwww\.|\d[\d .-]{5,}\d|\b[A-Za-z]?\d{7,8}[A-Za-z]?\b")


def digest(content):
    told = {k: v for k, v in content.items() if k != "digest"}
    return hashlib.sha256(json.dumps(told, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sample(pattern):
    """A request with this wording and invented values, or nothing if it is not the wording of one."""
    count = iter(range(2, 100))
    made = re.sub(r"\{(text|id|x|date)\}", lambda found: {
        "text": '"valor {}"', "id": "#{}", "x": "{}", "date": "{:02}/01/2030"}[found[1]].format(next(count)), pattern)
    known = flow.read(made)
    return made if known and known[0] == pattern else None


class Walk:
    """Copy a flow, asking the methods below what to write for each document, field, button and value.

    It follows which document each name holds, as far as the flow itself says it."""

    def __init__(self, kind):
        self.kind = kind  # (model, field) -> {"type", "relation"} or None

    def model(self, name):
        return name

    def field(self, model, name):
        return name

    def button(self, model, name):
        return name

    def value(self, value, about):
        """A value written in the flow. about: the (model, field) it is for, or None if it is not known."""
        return value

    def text(self, value):
        """Words that the flow says or joins."""
        return value

    def name(self, model, name):
        return self.field(model, name) if model and name != "id" else name

    def about(self, e, env):
        """The field that a path reads: "$row.state"."""
        found = flow.PATH.fullmatch(e) if type(e) is str and e.startswith("$") else None
        path = found[2].split(".")[1:] if found else []
        model = env.get(found[1]) if found else None
        return (model, path[0]) if len(path) == 1 and type(model) is str and path[0] != "id" else None

    def path(self, e, env):
        found = flow.PATH.fullmatch(e)
        name, parts = found[1], found[2].split(".")[1:]
        model = env.get(name)
        if type(model) is tuple:
            # A group: its rows are the documents.
            return e, model[0] if parts == ["rows"] else None
        if not parts:
            return e, model
        return ".".join([f"${name}", self.name(model, parts[0]), *parts[1:]]), None

    def expr(self, e, env, about=None, size=False):
        if type(e) is str and e.startswith("$"):
            return self.path(e, env)
        if type(e) is str:
            return (self.value(e, about) if about else self.text(e)), None
        if type(e) in (int, float):
            return (e if size else self.value(e, about)), None
        if type(e) is list:
            return [self.give(x, env, about) for x in e], None
        if type(e) is not dict or "$setting" in e:
            return e, None
        name = flow._operation(e)
        if name in flow.LISTS:
            rows, model = self.expr(e[name], env)
            inner, out = {**env, "it": model}, {name: rows}
            for key in sorted(set(e) - {name, "desc"}):
                out[key] = self.give(e[key], inner, about) if key == "give" else self.expr(e[key], inner)[0]
            if "desc" in e:
                out["desc"] = e["desc"]
            same = name == "sort" or name == "each" and e["give"] == "$it"
            return out, model if same else (model,) if name == "group" else None
        args = e[name]
        if name in ("count", "first", "range", "today"):
            new, model = self.expr(args, env, size=True)
            return {name: new}, model if name == "first" else None
        if name in ("round", "take"):
            first, model = self.expr(args[0], env)
            return {name: [first, *(self.expr(x, env, size=True)[0] for x in args[1:])]}, model if name == "take" else None
        if name in flow.COMPARE or name == "in":
            about = next(filter(None, (self.about(x, env) for x in args)), None)
        elif name not in ("if",):
            about = None
        told = [self.expr(x, env, None if name == "if" and not i else about) for i, x in enumerate(args)]
        return {name: [new for new, _ in told]}, told[1][1] if name == "if" else None

    def give(self, e, env, about):
        if type(e) is dict and "$setting" not in e and not flow._is_operation(e):
            kind = about and self.kind(*about)
            return self.values(e, env, kind["relation"] if kind and kind["type"] in X2MANY else None)
        return self.expr(e, env, about)[0]

    def values(self, given, env, model):
        return {self.name(model, name): self.give(e, env, model and (model, name)) for name, e in sorted(given.items())}

    def steps(self, steps, env=()):
        env, out = dict(env), []
        for step in steps:
            kind = next(k for k in ("find", "set", "need", "if", "for", "create", "copy", "update", *flow.ACTIONS) if k in step)
            new, holds = dict(step), None
            if kind in ("set", "need", "if", "for"):
                new[kind], holds = self.expr(step[kind], env)
            else:
                holds = model = step[kind]
                new[kind] = self.model(model)
                if kind == "find":
                    if "where" in step:
                        new["where"] = [[self.name(model, f), op, self.expr(v, env, (model, f))[0]] for f, op, v in step["where"]]
                    if "fields" in step:
                        new["fields"] = [self.name(model, f) for f in step["fields"]]
                    if "order" in step:
                        parts = [part.split() for part in step["order"].split(",")]
                        new["order"] = ", ".join(" ".join([self.name(model, f), *way]) for f, *way in parts)
                    if "top" in step:
                        new["top"] = self.expr(step["top"], env, size=True)[0]
                for key in ("id", "text", "date"):
                    if key in step:
                        new[key] = self.expr(step[key], env, (model, "id") if key == "id" else None)[0]
                if "button" in step:
                    new["button"] = self.button(model, step["button"])
                if "values" in step:
                    new["values"] = self.values(step["values"], env, model)
            if kind == "need" and "else" in step:
                # It is only said, never calculated.
                new["else"] = self.text(str(step["else"]))
            if kind == "if":
                new.update({way: self.steps(step[way], env) for way in ("then", "else") if way in step})
            if kind == "for":
                new["do"] = self.steps(step.get("do", []), {**env, step["as"]: holds})
            elif "as" in step:
                env[step["as"]] = holds
            out.append(new)
        return out


class _Lift(Walk):
    """Take out what belongs to the company, and write down what the flow needs."""

    def __init__(self, kind):
        super().__init__(kind)
        self.needs, self.settings, self.texts = {}, {}, set()

    def model(self, name):
        self.needs.setdefault(name, {"fields": {}, "buttons": []})
        return name

    def field(self, model, name):
        self.model(model)
        # Only the options that it uses: the others can be those of the company.
        self.needs[model]["fields"].setdefault(name, {k: v for k, v in (self.kind(model, name) or {"type": "?"}).items() if k != "options"})
        return name

    def button(self, model, name):
        self.model(model)
        if name not in self.needs[model]["buttons"]:
            self.needs[model]["buttons"].append(name)
        return name

    def hole(self, value, about, kind):
        place = [*about] if about else []
        told = json.dumps([value, place])
        if told not in self.settings:
            self.settings[told] = {"key": f"s{len(self.settings) + 1}", "about": place, "kind": kind}
        return {"$setting": self.settings[told]["key"]}

    def value(self, value, about):
        if about and about[1] == "id":
            # One record of this company. Nobody else has it.
            return self.hole(value, about, "record")
        known = about and self.kind(*about)
        if known and known["type"] == "selection" and value in (known.get("options") or []):
            self.field(*about)
            used = self.needs[about[0]]["fields"][about[1]].setdefault("options", [])
            if value not in used:
                used.append(value)
            return value
        if known and known["type"] in ("many2one", *X2MANY):
            return self.hole(value, about, "record") if value else value
        if type(value) is str:
            return self.hole(value, about, "text") if value.strip() else value
        return value if value in PLAIN else self.hole(value, about, "number")

    def text(self, value):
        self.texts.add(value)
        return value


def conditions(steps):
    """Every condition that chooses a way, always in the same order."""
    def look(e):
        if type(e) is list:
            for x in e:
                yield from look(x)
        elif type(e) is dict:
            if "if" in e:
                yield e["if"][0] if type(e["if"]) is list else e["if"]
            for key in sorted(e):
                yield from look(e[key])
    return list(look(steps))


def _ways(steps):
    return [(f"{i}{'+' if way else '-'}", hashlib.sha256(json.dumps([c, way], sort_keys=True).encode()).hexdigest()[:16])
            for i, c in enumerate(conditions(steps)) for way in (True, False)]


def lift(content, kind, taken):
    """The flow without the company: its steps with holes, what it needs, and which ways somebody reviewed."""
    walk = _Lift(kind)
    steps = walk.steps(content["steps"])
    return {
        "steps": steps, "needs": walk.needs, "settings": list(walk.settings.values()),
        "reviewed": [name for name, told in _ways(content["steps"]) if told in taken],
    }, sorted(walk.texts)


class _Land(Walk):
    def __init__(self, kind, settings, names):
        super().__init__(kind)
        self.settings, self.names = settings, names

    def model(self, name):
        return self.names.get(name, name)

    def field(self, model, name):
        return self.names.get(f"{model}.{name}", name)

    def button(self, model, name):
        return self.names.get(f"{model}:{name}", name)

    def expr(self, e, env, about=None, size=False):
        if type(e) is dict and "$setting" in e:
            return self.settings[e["$setting"]], None
        return super().expr(e, env, about, size)


def land(content, settings, names):
    """The flow of this company, and the ways of it that were reviewed where it was learned.

    settings: what fills each hole. names: the local name of a model, "model.field" or "model:button"."""
    def kind(model, name):
        return content["needs"].get(model, {"fields": {}})["fields"].get(name)

    steps = _Land(kind, settings, names).steps(content["steps"])
    reviewed = set(content["reviewed"])
    return {"steps": steps}, [told for name, told in _ways(steps) if name in reviewed]


def check(content):
    """Raise FlowError unless a file says a whole process. It comes from outside: nothing in it is believed."""
    if type(content) is not dict or content.get("format") != FORMAT:
        raise flow.FlowError("It is not a SkillForge process")
    if content.get("digest") != digest(content):
        raise flow.FlowError("The file is damaged or somebody changed it")
    if type(content.get("version")) is not int or not re.fullmatch(r"[0-9a-f]{32}", str(content.get("uid"))) or not content["version"] > 0:
        raise flow.FlowError("It has no version")
    if content.get("revoked") is True:
        return
    text = sample(content["pattern"]) if type(content.get("pattern")) is str else None
    if not text or type(content.get("name")) is not str:
        raise flow.FlowError("It does not say which request it is for")
    fixed = content.get("fixed", {})
    if type(fixed) is not dict or not all(
        re.fullmatch(r"[1-9][0-9]?", str(i)) and int(i) <= len(flow.read(text)[1]) and type(v) is int and v in SMALL for i, v in fixed.items()):
        raise flow.FlowError("It does not say which request it is for")
    settings, needs, reviewed = content.get("settings"), content.get("needs"), content.get("reviewed")
    if (type(settings) is not list or type(needs) is not dict or type(reviewed) is not list
            or not all(type(s) is dict and set(s) == {"key", "about", "kind"} and re.fullmatch(r"s[1-9][0-9]?", str(s["key"]))
                       and type(s["about"]) is list and len(s["about"]) in (0, 2) and all(type(x) is str for x in s["about"])
                       and s["kind"] in ("record", "text", "number") for s in settings)
            or not all(type(n) is dict and type(n.get("fields")) is dict and type(n.get("buttons")) is list
                       and all(type(f) is dict and type(f.get("type")) is str for f in n["fields"].values()) for n in needs.values())):
        raise flow.FlowError("The file is not complete")
    try:
        filled, _ = land(content, {s["key"]: 7 for s in settings}, {})
        flow.check(filled, flow.read(text)[1])
        kind = lambda model, name: needs.get(model, {"fields": {}})["fields"].get(name)  # noqa: E731
        found, _ = lift(content, kind, [])
    except (KeyError, TypeError, ValueError, AttributeError, StopIteration, IndexError, RecursionError) as err:
        raise err if isinstance(err, flow.FlowError) else flow.FlowError("The file is not complete") from err
    if found["settings"]:
        raise flow.FlowError("The file has data of a company inside")
    # What it says that it needs has to be what it uses.
    if {m: (set(n["fields"]), set(n["buttons"])) for m, n in found["needs"].items()} != {m: (set(n["fields"]), set(n["buttons"])) for m, n in needs.items()}:
        raise flow.FlowError("The file uses more than it says")
