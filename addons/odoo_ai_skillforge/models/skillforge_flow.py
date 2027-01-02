# Copyright 2026 jairogelpi

"""Whole procedures that an AI writes once and Odoo repeats without it.

A flow is reused only after it has foreseen, on its own, exactly what a person approved for two
later requests with other data. What it proposes always goes back to a person.
"""

import hashlib
import json
import logging
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from ..tools import compose, flow, llm_client, program, retell, values
from ..tools.acting import Acting
from .skillforge_operation import TAUGHT_DAYS
from .skillforge_tools import SECRET

_logger = logging.getLogger(__name__)
MIN_REQUESTS = 3
MAX_COMPARED = 5
MAX_SHOWN = 6000
TOOLS = {
    "press": "press_button", "archive": "archive", "delete": "delete",
    "remind": "schedule_activity", "note": "write_note",
}


class FlowTools(models.AbstractModel):
    _inherit = "skillforge.tools"

    def _flow_value(self, record, name):
        field, value = record._fields[name], record[name]
        if field.type == "many2one":
            return value.id or None
        if field.type in ("one2many", "many2many"):
            return value.ids
        if field.type in ("date", "datetime"):
            return field.to_string(value) or None
        return value if field.type in ("boolean", "integer", "float", "monetary") else value or None

    def _tool_flow(self, args):
        known = flow.read(args["text"])
        if not known or not args.get("flow"):
            raise UserError(self.env._("There is no learned flow for this request."))
        me = self.with_context(allowed_company_ids=self.env.company.ids)
        # What did not exist before is told by its order: its number changes in every rehearsal.
        last = {}

        def find(name, where, names, order, limit):
            model = me._model(name)
            wrong = [n for n in [*names, *(rule[0] for rule in where)] if n != "id" and not me._readable(model, n)]
            if wrong:
                raise flow.FlowError(f"{name} has no field {', '.join(wrong)}. Use its own fields, and find other documents first")
            # Two records that tie would come in any order, and the plan would not be the same.
            order = order if order.split(",")[-1].split()[:1] == ["id"] else f"{order}, id"
            records = model.search(Domain([tuple(rule) for rule in where]), limit=limit, order=order)
            return [{"id": r.id, **{n: me._flow_value(r, n) for n in names if n != "id"}} for r in records]

        def create(name, values, source=None):
            if source:
                # Odoo knows which fields of each document go in a copy.
                record = me._records(name, [source]).copy(me._to_write(me._model(name, "create"), values))
                return {"id": record.id}
            return {"id": me._tool_create({"model": name, "values": values})["id"]}

        def update(name, number, values):
            me._tool_update({"model": name, "ids": [number], "values": values})

        def act(kind, name, number, more):
            args = {"model": name, "ids": [number], "id": number, **more}
            if kind == "remind":
                args["summary"] = args.pop("text")
            if kind in ("remind", "note") and not args.get("summary", args.get("text")):
                raise flow.FlowError(f"{kind} needs a text")
            getattr(me, f"_tool_{TOOLS[kind]}")(args)

        for name in {model for what, model, _ in _touches(args["flow"]) if what != "find"}:
            model = me._model(name)
            last[name] = model.sudo().with_context(active_test=False).search([], order="id desc", limit=1).id
        plan, taken = flow.run(
            args["flow"], known[1], find, create, update, act,
            is_new=lambda name, number: number > last.get(name, 0),
            today=fields.Date.context_today(self),
        )
        return {"changes": len(plan), "plan": json.loads(json.dumps(plan)), "taken": taken}


def _touches(content):
    """(what, document, fields) of each step of a flow, also of those inside others."""
    if isinstance(content, list):
        return [found for part in content for found in _touches(part)]
    if not isinstance(content, dict):
        return []
    names = [*(content.get("values") or {}), *(content.get("fields") or []), *(rule[0].split(".")[0] for rule in content.get("where") or [])]
    mine = [(what, content[what], list(dict.fromkeys(names)))
            for what in ("find", "create", "copy", "update", *flow.ACTIONS) if isinstance(content.get(what), str)]
    return mine + [found for part in ("steps", "then", "else", "do") for found in _touches(content.get(part))]


class FlowOperation(models.Model):
    _inherit = "skillforge.operation"

    flow_key = fields.Char(index="btree_not_null", copy=False)
    flow_plan = fields.Json(copy=False)
    flow_meta = fields.Json(copy=False)
    flow_reused = fields.Boolean(copy=False)

    @api.model
    def _flow_schema(self, content):
        """What its fields were when it was approved. One that is made again with the same name may mean another thing.

        shortcut: not the fields of the lines inside a document, until somebody changes the type of one of those."""
        told = set()
        for _, name, names in _touches(content):
            for field in (self.env[name]._fields.get(n) for n in names) if name in self.env else ():
                if field:
                    told.add((name, field.name, field.type, getattr(field, "comodel_name", None) or "", bool(field.readonly), bool(field.company_dependent)))
        return hashlib.sha256(json.dumps(sorted(told)).encode()).hexdigest()

    @api.model
    def _flow_key(self, text):
        known = flow.read(text)
        return known and hashlib.sha256(known[0].encode()).hexdigest()

    @api.model
    def _flow_history(self, key):
        """The approved requests with this wording, back to the last one that somebody did not want."""
        mine = [
            ("user_id", "=", self.env.uid),
            ("company_id", "=", self.env.company.id),
            ("flow_key", "=", key),
            ("create_date", ">=", fields.Datetime.now() - timedelta(days=TAUGHT_DAYS)),
        ]
        wrong = self.sudo().search([*mine, ("state", "not in", ["waiting", "asked", "done"])], order="id desc")
        # What an AI wrote wrongly says nothing of the flows that foresaw another thing.
        last = next((op.id for op in wrong if op.flow_reused or op.flow_meta["agreed"]), 0)
        # The uses are not counted in the limit: with many, what was approved would be forgotten.
        return self.sudo().search(
            [*mine, ("state", "=", "done"), ("id", ">", last), ("decided_by", "!=", False), ("example", "=", False), ("flow_reused", "=", False)],
            order="id desc",
            limit=80,
        )

    @api.model
    def _flow_earlier(self, text):
        """What people said of earlier flows with this wording, for the AI that writes the next one."""
        mine = [("user_id", "=", self.env.uid), ("company_id", "=", self.env.company.id),
                ("tool", "=", "flow"), ("flow_key", "=", self._flow_key(text))]
        told = ""
        good = self._flow_history(self._flow_key(text)).filtered(lambda op: op.tool == "flow")[:1]
        bad = self.sudo().search([*mine, ("state", "=", "refused"), ("id", ">", good.id or 0)], order="id desc", limit=1)
        for op, said in (
            (good, "A person approved this flow for an earlier request with this wording. Send the same "
                   "one if it does exactly what is asked now, and correct it if it does not"),
            (bad, "A person did not want what this one did. Look for what it did beyond or against the request"),
        ):
            content = json.dumps(op.arguments["flow"], ensure_ascii=False) if op else ""
            if content and len(content) <= MAX_SHOWN:
                told += f"\n{said}{f' ({op.answer})' if op.answer else ''}: {content}"
        return told

    @api.model
    def _flow_foresee(self, tool, arguments):
        """What it would leave in Odoo, in a way that can be compared. Nothing of it stays."""
        with self._rehearsal():
            outcome, rows = self._run(tool, arguments, Acting(rehearsal=True, trial=True))
            effect = self._flow_effect(rows)
        if outcome["ok"]:
            told = outcome["result"]
            return {"effect": effect, "plan": told.get("plan"), "taken": told.get("taken", [])}

    @api.model
    def _flow_effect(self, rows):
        """Every value that is left. A new record is told by its order, and the time is not told."""
        new = {}
        for row in rows:
            if row["kind"] == "created":
                new[row["model"], row["id"]] = f"new {len(new)}"
        told = []
        for row in rows:
            fields_of = self.env[row["model"]]._fields
            after, left = {}, row["after"]
            if row["kind"] == "created":
                # With what Odoo fills in: writing a default or leaving it out is the same.
                record = self.env[row["model"]].sudo().browse(row["id"])
                left = values.keep(record, [n for n, f in fields_of.items() if f.store and not f.inherited])
            for name, value in left.items():
                field = fields_of[name]
                # The time is not told, and what comes from another record is told there.
                if field.type in ("datetime", "one2many", "many2one_reference") or field.inherited or not field.store:
                    continue
                if name == "parent_path" or SECRET.search(name):
                    continue
                value = value or False
                if field.type == "many2one":
                    value = new.get((field.comodel_name, value), value)
                elif field.type == "many2many":
                    value = [new.get((field.comodel_name, number), number) for number in value or []]
                after[name] = value
            told.append([row["kind"], row["model"], new.get((row["model"], row["id"]), row["id"]), after])
        return json.loads(json.dumps(told, default=str))

    @api.model
    def _flow_agreed(self, text, mine):
        """The approved flows that would have done exactly the same for this request."""
        flow_tool = self.env["skillforge.tools"]._find("flow")
        flows = self._flow_history(self._flow_key(text)).filtered(lambda op: op._flow_content())
        agreed = {}
        for op in flows[:MAX_COMPARED] if flow_tool else []:
            other = self._flow_foresee(flow_tool, {"text": text, "flow": op._flow_content()})
            # A button can leave other traces each time: the same steps on the same records also count.
            if other and (other["effect"] == mine["effect"] or other["plan"] == mine["plan"]):
                agreed[str(op.id)] = other["taken"]
        return agreed

    @api.model
    def _flow_shadow(self, tool, arguments, origin):
        """The AI did it with another tool: what it did still tells whether a flow was right."""
        chat = self.env["skillforge.chat"].sudo().browse(origin.get("chat_id") or [])
        text = next((e["text"] for e in reversed(chat.entries or []) if e["kind"] == "me"), "")
        key = not tool.unlogged and not chat.trying and self._flow_key(text)
        made = key and self._flow_made(text, tool, arguments)
        if not made and (not key or not self._flow_history(key)):
            return {}
        mine = self._flow_foresee(tool, arguments)
        if not mine:
            return {}
        same = made and self._flow_foresee(self.env["skillforge.tools"]._find("flow"), {"text": text, "flow": made})
        made = {"made": made, "schema": self._flow_schema(made)} if same and same["effect"] == mine["effect"] else {}
        agreed = self._flow_agreed(text, mine)
        if agreed or made:
            return {"flow_key": key, "flow_meta": {"text": text, "taken": same["taken"] if made else [], "agreed": agreed, **made}}
        return {}

    @api.model
    def _flow_made(self, text, tool, arguments):
        """The flow that is the same as one change in one record, so that a request of one step is learned too."""
        given, kind = flow.read(text)[1], {"update": "update", "archive": "archive", "press_button": "press"}.get(tool.name)
        steps = (arguments.get("steps") or self.env["skillforge.tools"]._procedure_bind(arguments["text"])) if tool.name == "procedure" else None
        if steps and len(steps) == 1:
            kind, arguments = "update", {**steps[0], "ids": [steps[0]["id"]]}
        ids = arguments.get("ids") or []
        if not kind or len(ids) != 1 or arguments.get("window"):
            return
        record = self.env["skillforge.tools"]._model(arguments["model"]).browse(ids)
        found = [(name, i) for name in ("id", "name") if name in record._fields for i, v in enumerate(given, 1) if type(v) is type(record[name]) and v == record[name]]
        if len(found) != 1:
            return
        (field, place), used = found[0], {found[0][1]}
        step = {kind: record._name, "id": "$x.id"}
        if kind == "press":
            step["button"] = arguments["button"]
        elif kind == "update":
            step["values"] = {}
            for name, value in arguments["values"].items():
                places = [i for i, v in enumerate(given, 1) if i != place and str(v) == str(value)]
                if type(value) not in (str, int, float, bool) or len(places) > 1:
                    return
                step["values"][name] = f"${places[0]}" if places else value
                used.update(places)
        # A value of the request that it does not use tells that something more was asked.
        if len(used) != len(given):
            return
        made = {"steps": [{"find": record._name, "where": [[field, "=", f"${place}"]], "one": True, "as": "x"}, step]}
        try:
            flow.check(made, given)
        except flow.FlowError:
            return
        return made

    def _flow_content(self):
        """The flow of an operation. One made of a single change only counts if nothing else was done for that request."""
        self.ensure_one()
        if self.tool == "flow":
            return self.arguments["flow"]
        made = (self.flow_meta or {}).get("made")
        others = self.sudo().chat_id.operation_ids.filtered(lambda o: o != self and o.request_turn == self.request_turn and o.state not in ("refused", "failed"))
        return made if made and self.request_turn and not others else None

    @api.model
    def _flow_learned(self, text):
        """The flow that has earned this request, if there is one."""
        if not self.env["skillforge.usage"]._is_saving():
            return
        known = flow.read(text)
        key = self._flow_key(text)
        skill = self.env["skillforge.skill"]._of(key) if known else self.env["skillforge.skill"]
        if skill.state == "off":
            return
        history = skill._history() if skill else self._flow_history(key) if known else self.browse()
        tool = self.env["skillforge.tools"]._find("flow")

        def fits(content, seen):
            result = self._flow_foresee(tool, {"text": text, "flow": content})
            return result and set(result["taken"]) <= set(seen)

        for op in skill.version_id or history.filtered(lambda o: o._flow_content()):
            proof = self._flow_proof(op, history)
            # A value that has never varied is only known to work as it was.
            if not proof or any(
                len({str(v) for v in seen}) == 1 and seen[0] != now
                for *seen, now in zip(*proof[0], known[1], strict=True)
            ):
                continue
            # What was approved before this was written down has none.
            if op.flow_meta.get("schema") not in (None, self._flow_schema(op._flow_content())):
                continue
            if fits(op._flow_content(), proof[1]):
                return op._flow_content()
        received = self.env["skillforge.process"]._for_key(key)
        # Where it was learned, some number was always the same: with another one nobody knows if it is right.
        if received and all(known[1][int(i) - 1] == v for i, v in received.content.get("fixed", {}).items()):
            content, seen = received._flow()
            if fits(content, seen):
                return content

    @api.model
    def _flow_proof(self, op, history):
        """The values that were approved with a flow and the ways that it took, once there are enough."""
        backing = history.filtered(lambda o: o == op or str(op.id) in o.flow_meta["agreed"])
        inputs = [flow.read(o.flow_meta["text"])[1] for o in backing]
        if op in history and len({json.dumps(values) for values in inputs}) >= MIN_REQUESTS:
            return inputs, set(op.flow_meta["taken"]).union(*(o.flow_meta["agreed"].get(str(op.id), []) for o in backing))

    def _flow_of_program(self):
        """What a program or a procedure can learn is left to them. As a part of something longer it is used too."""
        return self.tool == "procedure" or self.tool == "update" and bool(program.infer(self.flow_meta["text"], self.arguments))

    @api.model
    def _flow_wordings(self, parts=False):
        """One approved request of each wording that may be learned already."""
        done = self.sudo().search(
            [
                ("user_id", "=", self.env.uid),
                ("company_id", "=", self.env.company.id),
                ("flow_key", "!=", False),
                ("state", "=", "done"),
                ("flow_reused", "=", False),
                ("create_date", ">=", fields.Datetime.now() - timedelta(days=TAUGHT_DAYS)),
            ],
            order="id desc",
            limit=1000,
        )
        off = self.env["skillforge.skill"]._off_keys()
        groups = [ops for key, ops in done.grouped("flow_key").items() if key not in off]
        mine = [ops[0].flow_meta["text"] for ops in groups if len(ops) >= MIN_REQUESTS and any(op._flow_content() and (parts or not op._flow_of_program()) for op in ops)]
        return mine + self.env["skillforge.process"]._wordings()

    @api.model
    def _flow_known(self):
        """Each learned request with its flow."""
        out = []
        for text in self._flow_wordings(parts=True):
            key = self._flow_key(text)
            history = self._flow_history(key)
            version = self.env["skillforge.skill"]._of(key).version_id
            content = version._flow_content() if version else next((op._flow_content() for op in history if op._flow_content() and self._flow_proof(op, history)), None)
            received = content is None and self.env["skillforge.process"]._for_key(key)
            if received:
                content = received._flow()[0]
            if content:
                out.append((text, content))
        return out

    @api.model
    def _flow_compose(self, text, ask, tried):
        """A flow made of the learned ones that reaches a goal nobody has taught, if the AI finds which."""
        known = (flow.read(text) or [None, None])[1] and self._flow_known()
        # One of those, as it was learned, is not a goal made of several.
        if not known or self._flow_key(text) in {self._flow_key(request) for request, _ in known}:
            return
        known = compose.near(text, known)
        if not known or {request for request, _ in known} <= set(tried):
            return
        made = compose.join(text, known, ask(compose.PLAN, compose.ask(text, known)))
        if made and retell.agrees(ask(compose.WHOLE, retell.compare(text, made[1]))):
            return made[0]

    @api.model
    def _flow_retell(self, chat, text):
        """The tool and the same request in the words that were learned, if it asks for that. A few short questions to the AI."""
        if not self.env["skillforge.usage"]._is_saving():
            return
        known = retell.fitting(text, self._flow_wordings())

        def ask(instructions, content):
            messages = [{"role": "user", "text": content}]
            return self.env["skillforge.ai"]._converse(instructions, messages, [], level="quick", chat=chat)["text"]

        try:
            tools = self.env["skillforge.tools"]

            def wipes(plain):
                return any(tools._procedure_wipes(text, step) for step in tools._procedure_bind(plain) or [])

            def whole(change, label=""):
                """Nothing that the person wrote between quotes is left out: one change of a longer request is not the request."""
                told = retell.reader.fold(f"{label} {change}")
                return all(retell.reader.fold(value) in told for value in re.findall(r'[«"“]([^«»"“”]+)[»"”]', text))

            named, sure = tools._procedure_named(text, ask)
            named = [(label, change) for label, change in named or [] if whole(change, label)]
            if named and any(wipes(change) for _, change in named):
                return
            if named:
                return ("named", named[0][1]) if sure and len(named) == 1 else ("which", named)
            plain, sure = retell.one(text, tools._procedure_skills(), ask)
            if plain and wipes(plain):
                return
            if plain and not whole(plain):
                plain, sure = None, False
            if sure:
                return "procedure", plain
            told = known and retell.rewrite(text, known, ask(retell.WHICH, retell.ask(text, known)))
            if told and retell.agrees(ask(retell.SAME, retell.compare(text, told))):
                return "flow", told
            made = not plain and self._flow_compose(text, ask, known)
            if made:
                return "compose", made
            if plain:
                return "ask", plain
        except llm_client.LlmError:
            # The assistant goes on as always, and it tells what is wrong if it is still so.
            _logger.info("No AI to recognize a learned request")

    @api.model
    def _flow_propose(self, chat, text, said, tool="flow", review=False, content=None):
        """Show what was learned for this. True if there is something to decide.

        content: a flow made of learned ones. It is new, so it is shown as one and can be learned as any other."""
        try:
            with self.env.cr.savepoint():
                _, op = self.env["skillforge.tools"].with_context(skillforge_flow_said=said)._call(
                    tool, {"text": text, **({"flow": content} if content else {})}, source=self.env._("Learned flow") if tool == "flow" else self.env._("Learned procedure"),
                    chat_id=chat.id, request_turn=chat.turn, from_data=review,
                )
                if op:
                    chat.entries = [*chat.entries, {"kind": "operation", "id": op.id}]
                    chat.messages = [*chat.messages, {
                        "role": "assistant", "calls": [],
                        "text": f"{tool.capitalize()} {op.id} proposed. Check its status before continuing.",
                    }]
                    return True
        except UserError:
            _logger.info("No applicable learned flow")
        return False

    @api.model
    def _request(self, tool, arguments, confirmed=False, seen=False, from_data=False, **origin):
        if tool.name != "flow":
            if origin.get("chat_id"):
                origin.update(self._flow_shadow(tool, arguments, origin))
            return super()._request(tool, arguments, confirmed, seen, from_data, **origin)
        text = arguments["text"]
        known = flow.read(text)
        if not known:
            raise UserError(self.env._("A flow needs a short request, with its texts in quotes."))
        if origin.get("chat_id"):
            chat = self.env["skillforge.chat"].sudo().browse(origin["chat_id"])
            last = next((e["text"] for e in reversed(chat.entries) if e["kind"] == "me"), None)
            # Said in other words, it goes in the learned ones: only _flow_retell writes them.
            told = self.env.context.get("skillforge_flow_said", text)
            if chat.user_id != self.env.user or chat.company_id != self.env.company or told != last:
                raise UserError(self.env._("Use the exact request from this conversation."))
        content = arguments.get("flow")
        reused = not content
        agreed, taken = {}, []
        # In the chat of SkillForge it is already in the instructions.
        guide = "" if origin.get("chat_id") else f" {flow.GUIDE}\nIn this request: {flow.tell(known[1])}"
        if reused:
            content = self._flow_learned(text)
            if not content:
                raise UserError(f"{self.env._('No flow is learned for this request. Write it.')}{guide}")
        else:
            try:
                flow.check(content, known[1])
            except flow.FlowError as err:
                raise UserError(f"{err}.{guide}") from err
            mine = self._flow_foresee(tool, {"text": text, "flow": content})
            if mine:
                taken, agreed = mine["taken"], self._flow_agreed(text, mine)
        received = self.env["skillforge.process"]._for_key(self._flow_key(text)) if reused else None
        if received and received._flow()[0] != content:
            received = None
        if received and received.state == "trial" and not from_data:
            # Nobody of this company has seen it work: a person decides, whatever the mode.
            from_data = {"request": text}
        origin.update(
            from_data=from_data,
            flow_key=self._flow_key(text),
            flow_reused=reused,
            flow_meta={"text": text, "taken": taken, "agreed": agreed, "schema": self._flow_schema(content), **({"process": received.id} if received else {})},
        )
        return super()._request(tool, {"text": text, "flow": content}, **origin)

    @api.model
    def _seen_values(self, tool, seen):
        vals = super()._seen_values(tool, seen)
        if tool.name == "flow" and "outcome" in seen:
            vals["flow_plan"] = (seen["outcome"].get("result") or {}).get("plan")
        return vals

    @api.model
    def _run(self, tool, arguments, acting):
        outcome, rows = super()._run(tool, arguments, acting)
        shown = self.env.context.get("skillforge_flow_plan")
        if tool.name == "flow" and shown and outcome["ok"] and outcome["result"]["plan"] != shown:
            # The data that it looks at are others now, so it would not do what the person saw.
            return {"ok": False, "changed": True, "error": self._changed_text()}, rows
        return outcome, rows

    def _make(self):
        op = self.sudo()
        if op.tool != "flow":
            return super()._make()
        if not op.flow_plan:
            return {"ok": False, "error": self._changed_text()}
        if op.flow_reused:
            me = op.with_user(op.user_id).with_context(allowed_company_ids=op.company_id.ids)
            if me._flow_learned(op.arguments["text"]) != op.arguments["flow"]:
                return {"ok": False, "error": self._changed_text()}
        outcome = super(FlowOperation, self.with_context(skillforge_flow_plan=op.flow_plan))._make()
        received = op._flow_process()
        if outcome["ok"] and received:
            received.write({"runs": received.runs + 1, "state": "ready"})
        return outcome

    def _flow_process(self):
        meta = self.sudo().flow_meta if self.tool == "flow" else None
        return self.env["skillforge.process"].sudo().browse((meta or {}).get("process") or []).exists()

    def _negative_feedback(self):
        received = self._flow_process()
        if received.state in ("trial", "ready"):
            received.write({"state": "stopped", "problem": self.env._("Somebody did not want what it did: %s", self.sudo().name)})
        return super()._negative_feedback()


class FlowProgram(models.Model):
    _inherit = "skillforge.program"

    def _try_chat(self, chat, text):
        Operation = self.env["skillforge.operation"]
        key = Operation._flow_key(text)
        if (
            key
            and not chat.trying
            and self.env.company == chat.company_id
            and self.env.user == chat.user_id
            and (Operation._flow_history(key).filtered(lambda op: not op._flow_of_program())
                 or self.env["skillforge.skill"]._of(key).version_id
                 or self.env["skillforge.process"]._for_key(key))
            and self.env["skillforge.ai"]._can_chat()
        ):
            if Operation._flow_propose(chat, text, text):
                return
        return super()._try_chat(chat, text)
