"""A small language for whole procedures: look, decide, repeat within a limit, add up, create, change.

A flow is data, never code. An AI writes it once, a person approves what it does, and from then
on it runs without AI. Whatever is not listed here does not exist. It only touches Odoo through
the functions that it is given, which check the permissions of the person.
"""

import hashlib
import json
import math
import operator
import re
from datetime import date, timedelta

# A record, a quoted text, a day, or a number. "1.500" is refused: it can be two different numbers.
TOKEN = re.compile(
    r'(?<![\w#])#([1-9][0-9]{0,8})(?!\w)'
    r'|"([^"]{1,120})"'
    r'|(?<![\w/])([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})(?![\w/])'
    r'|(?<![\w#.,+/-])((?:0|[1-9][0-9]{0,8})(?:[.,][0-9]{1,2})?)(?!\w|[.,/][0-9])'
)
MAX_TEXT = 600
MAX_ROWS = 500
MAX_WRITES = 60
MAX_WORK = 20000
MAX_DEPTH = 12
NAME = re.compile(r"[a-z][a-z0-9_]{0,30}")
PATH = re.compile(r"\$([a-z][a-z0-9_]{0,30}|[1-9][0-9]?)((?:\.[a-z_][a-z0-9_]*){0,2})")
FIELD = re.compile(r"[a-z_][a-z0-9_]*")
ACTIONS = ("press", "archive", "delete", "remind", "note")
WITH = {"press": {"button"}, "archive": set(), "delete": set(), "remind": {"text", "date"}, "note": {"text"}}
FIXED = {"id", "state", "company_id", "active"}
WHERE = {"=", "!=", "<", "<=", ">", ">=", "in", "not in", "ilike", "child_of"}
GUIDE = """A flow is {"steps": [...]}. The quoted texts, #numbers and whole numbers of the request are \
$1, $2, $3… in the order in which they appear, and each one must be used. Steps:
{"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["name"], "order": "id", "as": "rows"}: \
every record that fits (it stops if there are more than 500). Add "one": true when there must be exactly one, \
which gives the record itself, or "top": NUMBER with "order" to keep the first ones. Each record has id and the fields asked for; a relation is its number
{"set": EXPR, "as": "name"}
{"need": CONDITION, "else": "why it stops"}: a CONDITION is a comparison; an empty list, 0 and null count as false
{"if": CONDITION, "then": [steps], "else": [steps]}
{"for": "$rows", "as": "row", "do": [steps]}
{"create": "sale.order", "values": {"partner_id": "$c.id", "order_line": LIST OF RECORDS}, "as": "new"}
{"copy": "sale.order", "id": "$order.id", "values": {...}, "as": "new"}: a duplicate as Odoo makes it, with its lines; values has only what is different in the copy
{"update": "sale.order", "id": "$order.id", "values": {...}}
{"press": "sale.order", "id": "$new.id", "button": "action_confirm"}: a button of its form
{"archive": "res.partner", "id": "$row.id"}, {"delete": "sale.order.line", "id": "$row.id"}
{"remind": "sale.order", "id": "$row.id", "text": EXPR, "date": EXPR}: an activity for the person; {"note": "sale.order", "id": "$row.id", "text": EXPR}
An EXPR is a number, true, false, null, a text, "$name", "$name.field", or an object with one operation: \
{"+": [a, b]}, "-", "*", "/", "min", "max", "round": [x, digits], "ceil": [x], "floor": [x], \
"join": [texts], "==", "!=", "<", "<=", ">", ">=", "in": [x, list], "and", "or", "not": [x], "if": [condition, a, b], \
{"count": "$rows"}, {"first": "$rows"}, {"today": days to add}, \
{"sum": "$rows", "of": EXPR with $it}, {"each": "$rows", "when": CONDITION with $it, "give": EXPR or {field: EXPR}}, \
{"group": "$rows", "by": EXPR with $it} (a list of records with key and rows), \
{"sort": "$rows", "by": EXPR with $it, "desc": true}, {"take": ["$rows", how many]}, {"range": N} (the list 1, 2… N, to repeat N times). \
The lines of a new document go inside its values, as a list of objects. A day is a text such as 2027-01-31. Records are not reached through a relation: find them. A relation can be written with its number or its exact name. Never write the values of the request inside the flow. Write only the fields that the request names and the ones that Odoo needs: no date, origin, salesperson, team or note of your own."""


class FlowError(ValueError):
    """The flow is not valid, or stops here. The message is for whoever asked."""


def read(text):
    """The wording of a request without its values, and the values in order."""
    if not text or len(text) > MAX_TEXT or any(c in text for c in "{}\r\n"):
        return
    for mark in "«»“”":
        text = text.replace(mark, '"')
    inputs = []

    def take(found):
        record, quoted, day, month, year, number = found.groups()
        if quoted is not None:
            inputs.append(quoted)
            return "{text}"
        if day:
            inputs.append(date(int(year), int(month), int(day)).isoformat())
            return "{date}"
        number = record or number.replace(",", ".")
        inputs.append(float(number) if "." in number else int(number))
        return "{id}" if record else "{x}"

    try:
        pattern = " ".join(TOKEN.sub(take, text).lower().split()).rstrip(".")
    except ValueError:
        return
    # An open quote or a digit that is left is a value that would be lost.
    if '"' in pattern or re.search(r"\d", pattern) or len(inputs) > 12:
        return
    return pattern, inputs


def tell(inputs):
    """The values of a request by the name that they have in its flow."""
    return ", ".join(f"${i} = {json.dumps(value, ensure_ascii=False)}" for i, value in enumerate(inputs, 1))


def _ratio(a, b):
    if not b:
        raise FlowError("It divides by zero")
    return a / b


def _round(x, digits=0):
    # Half away from zero, as people and invoices do.
    scale = 10 ** int(digits)
    return math.copysign(math.floor(abs(x) * scale + 0.5 + 1e-9), x) / scale


MATH = {
    "-": (operator.sub, 2, 2), "/": (_ratio, 2, 2), "round": (_round, 1, 2),
    "ceil": (lambda x: math.ceil(x - 1e-9), 1, 1), "floor": (lambda x: math.floor(x + 1e-9), 1, 1),
    "+": (lambda *a: sum(a), 2, 12), "*": (lambda *a: math.prod(a), 2, 12),
    "min": (min, 2, 12), "max": (max, 2, 12),
}
COMPARE = {
    "==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
    ">": operator.gt, ">=": operator.ge,
}
OTHER = {"join", "in", "and", "or", "not", "if", "take"}
ONE = {"count", "first", "today", "range"}
LISTS = {"sum": {"of"}, "each": {"when", "give"}, "group": {"by"}, "sort": {"by", "desc"}}
NEEDED = {"sum": "of", "each": "give", "group": "by", "sort": "by"}


def _operation(e):
    # PostgreSQL gives the keys back in another order, so the first one says nothing.
    return next((name for name in LISTS if name in e), next(iter(e), None))


def _is_operation(e):
    name = _operation(e)
    return name in LISTS or len(e) == 1 and name in {*MATH, *COMPARE, *OTHER, *ONE}


def _is_number(x):
    return type(x) in (int, float) and math.isfinite(x)


class _Checker:
    """Everything is checked before anything runs, also the branches that will not be taken."""

    def __init__(self, inputs):
        self.known = {str(i + 1) for i in range(inputs)}
        self.used = set()
        self.writes = False

    def expr(self, e, names, depth=0):
        if depth > MAX_DEPTH:
            raise FlowError("It is too deep")
        if e is None or type(e) in (bool, int, float):
            return
        if type(e) is str:
            if e.startswith("$"):
                found = PATH.fullmatch(e)
                if not found or found[1] not in names and found[1] not in self.known:
                    raise FlowError(f"Nothing is called {e[:60]} here")
                self.used.add(found[1])
            elif len(e) > 300:
                raise FlowError("A text is too long")
            return
        if type(e) is list:
            for item in e[:50]:
                self.give(item, names, depth + 1)
            if len(e) > 50:
                raise FlowError("A list is too long")
            return
        if type(e) is not dict or not e:
            raise FlowError("That is not an expression")
        name = _operation(e)
        if name in LISTS:
            if not set(e) <= {name, *LISTS[name]} or NEEDED[name] not in e or type(e.get("desc", False)) is not bool:
                raise FlowError(f"{name} is not written like that")
            self.expr(e[name], names, depth + 1)
            inner = names | {"it"}
            for key in LISTS[name] & set(e):
                (self.give if key == "give" else self.expr)(e[key], inner, depth + 1)
            return
        if len(e) != 1:
            raise FlowError("An expression has one operation")
        args = e[name]
        if name in ONE:
            return self.expr(args, names, depth + 1)
        if name not in MATH and name not in COMPARE and name not in OTHER:
            raise FlowError(f"There is no operation {str(name)[:30]}")
        if type(args) is not list:
            raise FlowError(f"{name} needs a list")
        low, high = MATH[name][1:] if name in MATH else {
            "not": (1, 1), "if": (3, 3), "in": (2, 2), "take": (2, 2)}.get(name, (2, 2) if name in COMPARE else (1, 12))
        if not low <= len(args) <= high:
            raise FlowError(f"{name} has another number of parts")
        for item in args:
            self.expr(item, names, depth + 1)

    def give(self, e, names, depth):
        """An expression, or a whole record: only where a list of records can go."""
        if type(e) is dict and not _is_operation(e):
            self.values(e, names, depth)
        else:
            self.expr(e, names, depth)

    def values(self, given, names, depth=0):
        if depth > MAX_DEPTH:
            raise FlowError("It is too deep")
        if type(given) is not dict or not 1 <= len(given) <= 40:
            raise FlowError("The values are fields with what they get")
        for field, e in given.items():
            if not FIELD.fullmatch(str(field)) or field in FIXED:
                raise FlowError(f"A flow cannot write {str(field)[:40]}")
            self.expr(e, names, depth + 1)

    def steps(self, steps, names, depth=0):
        if type(steps) is not list or len(steps) > 40 or depth > 4:
            raise FlowError("The steps are a list, not too long nor too deep")
        names = set(names)
        for step in steps:
            if type(step) is not dict:
                raise FlowError("A step is an object")
            kind = next((k for k in ("find", "set", "need", "if", "for", "create", "copy", "update", *ACTIONS) if k in step), None)
            allowed = {
                "find": {"find", "where", "fields", "order", "one", "top", "as"}, "set": {"set", "as"},
                "need": {"need", "else"}, "if": {"if", "then", "else"}, "for": {"for", "as", "do"},
                "create": {"create", "values", "as"}, "copy": {"copy", "id", "values", "as"}, "update": {"update", "id", "values"},
                **{k: {k, "id", *more} for k, more in WITH.items()}, None: set(),
            }[kind]
            if not kind or not set(step) <= allowed:
                raise FlowError(f"This step is not known: {', '.join(map(str, step))[:80]}")
            new = step.get("as")
            if (kind in ("find", "set", "for") or new is not None) and (
                type(new) is not str or not NAME.fullmatch(new) or new == "it"):
                raise FlowError(f"{kind} needs a name in «as»")
            if kind in ("find", "create", "copy", "update", *ACTIONS) and type(step[kind]) is not str:
                raise FlowError("The document is a technical name")
            if kind == "find":
                where = step.get("where", [])
                if type(where) is not list or len(where) > 12:
                    raise FlowError("«where» is a list of conditions")
                for rule in where:
                    if type(rule) is not list or len(rule) != 3 or type(rule[0]) is not str or rule[1] not in WHERE:
                        raise FlowError("A condition is [field, operator, value]")
                    self.expr(rule[2], names)
                fields = step.get("fields", [])
                if type(fields) is not list or len(fields) > 30 or not all(
                    type(f) is str and FIELD.fullmatch(f) for f in fields):
                    raise FlowError("«fields» are names of fields of that document")
                if type(step.get("one", False)) is not bool or type(step.get("order", "")) is not str or (
                    "top" in step and not step.get("order")):
                    raise FlowError("«top» needs a number and an «order»")
                self.expr(step.get("top"), names)
            elif kind in ("set", "need"):
                self.expr(step[kind], names)
            elif kind == "if":
                self.expr(step["if"], names)
                self.steps(step.get("then", []), names, depth + 1)
                self.steps(step.get("else", []), names, depth + 1)
            elif kind == "for":
                self.expr(step["for"], names)
                self.steps(step.get("do", []), names | {new}, depth + 1)
                continue
            else:
                self.writes = True
                if kind != "create":
                    self.expr(step.get("id"), names)
                if kind in ("create", "update") or "values" in step:
                    self.values(step.get("values"), names)
                elif kind == "press" and type(step.get("button")) is not str:
                    raise FlowError("«button» is the technical name of the button")
                elif kind in ("remind", "note"):
                    self.expr([step.get(k) for k in sorted(WITH[kind])], names)
            if new:
                names.add(new)


def check(flow, inputs):
    """Raise FlowError unless it is a flow that uses every value of the request and changes something."""
    if type(flow) is not dict or set(flow) != {"steps"}:
        raise FlowError('A flow is {"steps": [...]}')
    checker = _Checker(len(inputs))
    checker.steps(flow["steps"], set())
    missing = sorted(checker.known - checker.used, key=int)
    if missing:
        raise FlowError(f"The flow does not use ${', $'.join(missing)} of the request")
    if not checker.writes:
        raise FlowError("The flow changes nothing")
    kept = {str(v) for v in inputs if len(str(v)) > 2}
    if kept & set(_constants(flow["steps"])):
        raise FlowError("The flow has a value of the request written inside. Use $1, $2…")


def _constants(e):
    if type(e) is dict:
        for key, value in e.items():
            if key not in ("find", "create", "copy", "update", *ACTIONS, "button", "fields", "order", "as", "else") or type(value) is list and key == "else":
                yield from _constants(value)
    elif type(e) is list:
        for value in e:
            yield from _constants(value)
    elif type(e) in (str, int, float):
        yield str(e)


class _Runner:
    def __init__(self, inputs, find, create, update, act, today):
        self.inputs = {str(i + 1): value for i, value in enumerate(inputs)}
        self.find, self.create, self.update, self.act, self.today = find, create, update, act, today
        self.work = 0
        self.plan = []
        self.taken = set()

    def tick(self):
        self.work += 1
        if self.work > MAX_WORK:
            raise FlowError("It is too much work for one flow")

    def rows(self, e, names):
        found = self.expr(e, names)
        if type(found) is not list:
            raise FlowError("That is not a list")
        return found

    def give(self, e, names):
        if type(e) is dict and not _is_operation(e):
            return self.values(e, names)
        return self.expr(e, names)

    def decide(self, condition, names):
        """Which way it goes, writing it down: a way that nobody has reviewed is not a learned one."""
        way = self.truth(self.expr(condition, names))
        told = json.dumps([condition, way], sort_keys=True)
        self.taken.add(hashlib.sha256(told.encode()).hexdigest()[:16])
        return way

    def expr(self, e, names):
        self.tick()
        if type(e) is str and e.startswith("$"):
            name, path = PATH.fullmatch(e).groups()
            value = names[name] if name in names else self.inputs[name]
            for part in path.split(".")[1:]:
                if type(value) is not dict or part not in value:
                    raise FlowError(f"{e} is not there. Ask for that field in find")
                value = value[part]
            return value
        if type(e) is list:
            return [self.give(item, names) for item in e]
        if type(e) is not dict:
            return e
        name = _operation(e)
        if name in LISTS:
            out = []
            total = 0
            for item in self.rows(e[name], names):
                inner = {**names, "it": item}
                if name == "sum":
                    total += self.number(self.expr(e["of"], inner))
                elif name == "group":
                    key = self.expr(e["by"], inner)
                    group = next((g for g in out if g["key"] == key), None)
                    if not group:
                        out.append(group := {"key": key, "rows": []})
                    group["rows"].append(item)
                elif name == "sort":
                    out.append(item)
                elif "when" not in e or self.truth(self.expr(e["when"], inner)):
                    out.append(self.give(e["give"], inner))
            if name == "sort":
                keys = [self.expr(e["by"], {**names, "it": item}) for item in out]
                if not (all(map(_is_number, keys)) or all(type(k) is str for k in keys)):
                    raise FlowError("sort needs a number or a text in every record")
                order = sorted(range(len(out)), key=keys.__getitem__, reverse=e.get("desc", False))
                return [out[i] for i in order]
            return total if name == "sum" else out
        if name == "count":
            return len(self.rows(e[name], names))
        if name == "first":
            found = self.rows(e[name], names)
            if not found:
                raise FlowError("There is nothing to take the first of")
            return found[0]
        if name == "range":
            many = self.expr(e[name], names)
            if type(many) is not int or not 0 <= many <= MAX_WRITES:
                raise FlowError(f"range needs a whole number up to {MAX_WRITES}")
            return list(range(1, many + 1))
        if name == "today":
            days = self.expr(e[name], names)
            if type(days) is not int or abs(days) > 3660:
                raise FlowError("today needs a whole number of days")
            return (self.today + timedelta(days=days)).isoformat()
        if name in ("and", "or"):
            stop = name == "or"
            return stop if any(self.truth(self.expr(x, names)) is stop for x in e[name]) else not stop
        if name == "if":
            return self.expr(e[name][1 if self.decide(e[name][0], names) else 2], names)
        args = [self.expr(x, names) for x in e[name]]
        if name == "not":
            return not self.truth(args[0])
        if name == "join":
            return "".join(str(int(x) if type(x) is float and x.is_integer() else x) for x in args if x not in (None, False))
        if name == "take":
            if type(args[0]) is not list or type(args[1]) is not int or args[1] < 0:
                raise FlowError("take needs a list and a whole number")
            return args[0][:args[1]]
        if name == "in":
            if type(args[1]) is not list:
                raise FlowError("in needs a list")
            return args[0] in args[1]
        if name in ("==", "!="):
            return COMPARE[name](args[0], args[1])
        if name in COMPARE:
            # Dates are texts written year first, so they compare well with each other.
            if not (all(map(_is_number, args)) or all(type(x) is str for x in args)):
                raise FlowError(f"{name} compares two numbers or two dates")
            return COMPARE[name](*args)
        return self.number(MATH[name][0](*map(self.number, args)))

    @staticmethod
    def number(x):
        if not _is_number(x):
            raise FlowError("That is not a number")
        return x

    @staticmethod
    def truth(x):
        return bool(x)

    def values(self, given, names):
        return {field: self.expr(e, names) for field, e in given.items()}

    def write(self, entry):
        self.plan.append(entry)
        if len(self.plan) > MAX_WRITES:
            raise FlowError(f"It would change more than {MAX_WRITES} documents")

    def steps(self, steps, names):
        names = dict(names)
        for step in steps:
            self.tick()
            new = step.get("as")
            if "find" in step:
                where = [[f, op, self.expr(e, names)] for f, op, e in step.get("where", [])]
                top = self.expr(step.get("top"), names)
                if "top" in step and not (type(top) is int and 1 <= top <= MAX_ROWS):
                    raise FlowError(f"«top» is a whole number up to {MAX_ROWS}")
                found = self.find(step["find"], where, step.get("fields", []), step.get("order", "id"), top or MAX_ROWS + 1)
                if not top and len(found) > MAX_ROWS:
                    raise FlowError(f"There are more than {MAX_ROWS} {step['find']}")
                if step.get("one"):
                    if len(found) != 1:
                        raise FlowError(f"There should be one {step['find']}, and there are {len(found)}")
                    found = found[0]
                names[new] = found
            elif "set" in step:
                names[new] = self.expr(step["set"], names)
            elif "need" in step:
                if not self.truth(self.expr(step["need"], names)):
                    raise FlowError(str(step.get("else") or "A condition of the flow is not met"))
            elif "if" in step:
                self.steps(step.get("then" if self.decide(step["if"], names) else "else", []), names)
            elif "for" in step:
                for item in self.rows(step["for"], names):
                    self.steps(step.get("do", []), {**names, new: item})
            elif "create" in step:
                values = self.values(step["values"], names)
                record = self.create(step["create"], values)
                self.write(["create", step["create"], record["id"], values])
                if new:
                    names[new] = record
            else:
                number = self.expr(step["id"], names)
                if type(number) is not int or number < 1:
                    raise FlowError("It needs the id of one record")
                if "copy" in step:
                    values = self.values(step.get("values", {}), names)
                    record = self.create(step["copy"], values, number)
                    self.write(["copy", step["copy"], record["id"], {**values, "copy_of_id": number}])
                    if new:
                        names[new] = record
                    continue
                kind = next((k for k in ACTIONS if k in step), None)
                if kind:
                    more = {k: step[k] if k == "button" else self.expr(step.get(k), names) for k in sorted(WITH[kind])}
                    self.act(kind, step[kind], number, more)
                    self.write([kind, step[kind], number, more])
                    continue
                values = self.values(step["values"], names)
                self.update(step["update"], number, values)
                self.write(["update", step["update"], number, values])


def run(flow, inputs, find, create, update, act, is_new=lambda model, number: False, today=None):
    """Do it. Return all that it wrote, with new records told by order, and the ways it took."""
    check(flow, inputs)
    runner = _Runner(inputs, find, create, update, act, today or date.today())
    runner.steps(flow["steps"], {})
    if not runner.plan:
        raise FlowError("With these data there is nothing to do")
    new = {}
    for kind, m, number, _ in runner.plan:
        if kind in ("create", "copy") or is_new(m, number):
            new.setdefault((m, number), f"new {len(new)}")
    numbers = {number: name for (_, number), name in new.items()}

    def told(value, field=""):
        if type(value) is dict:
            return {k: told(v, k) for k, v in value.items()}
        if type(value) is list:
            return [told(v, field) for v in value]
        # Only relations carry the number of a record.
        return numbers.get(value, value) if type(value) is int and field.endswith(("_id", "_ids")) else value

    plan = [[kind, m, new.get((m, number), number), told(values)] for kind, m, number, values in runner.plan]
    return plan, sorted(runner.taken)
