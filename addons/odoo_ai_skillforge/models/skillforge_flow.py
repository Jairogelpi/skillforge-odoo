# Copyright 2026 jairogelpi

"""Whole procedures that an AI writes once and Odoo repeats without it.

A flow is reused only after it has foreseen, on its own, exactly what a person approved for two
later requests with other data. What it proposes always goes back to a person.
"""

import hashlib
import json
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from ..tools import flow, values
from ..tools.acting import Acting
from .skillforge_operation import KEPT_DAYS
from .skillforge_tools import SECRET

_logger = logging.getLogger(__name__)
MIN_REQUESTS = 3
MAX_COMPARED = 5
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
                raise flow.FlowError(f"{name} has no field {', '.join(wrong)}")
            # Two records that tie would come in any order, and the plan would not be the same.
            order = order if order.split(",")[-1].split()[:1] == ["id"] else f"{order}, id"
            records = model.search(Domain([tuple(rule) for rule in where]), limit=limit, order=order)
            return [{"id": r.id, **{n: me._flow_value(r, n) for n in names if n != "id"}} for r in records]

        def create(name, values):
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

        for name in _written(args["flow"]):
            model = me._model(name)
            last[name] = model.sudo().with_context(active_test=False).search([], order="id desc", limit=1).id
        plan, taken = flow.run(
            args["flow"], known[1], find, create, update, act,
            is_new=lambda name, number: number > last.get(name, 0),
            today=fields.Date.context_today(self),
        )
        return {"changes": len(plan), "plan": json.loads(json.dumps(plan)), "taken": taken}


def _written(content):
    """The documents that the steps of a flow change, also inside others."""
    if isinstance(content, list):
        return set().union(*map(_written, content))
    if not isinstance(content, dict):
        return set()
    mine = {content[k] for k in ("update", "create", *flow.ACTIONS) if isinstance(content.get(k), str)}
    return mine.union(*(_written(content.get(k)) for k in ("steps", "then", "else", "do")))


class FlowOperation(models.Model):
    _inherit = "skillforge.operation"

    flow_key = fields.Char(index="btree_not_null", copy=False)
    flow_plan = fields.Json(copy=False)
    flow_meta = fields.Json(copy=False)
    flow_reused = fields.Boolean(copy=False)

    @api.model
    def _flow_key(self, text):
        known = flow.read(text)
        return known and hashlib.sha256(known[0].encode()).hexdigest()

    @api.model
    def _flow_history(self, key):
        """The approved requests with this wording, back to the last one that somebody did not want."""
        recent = self.sudo().search(
            [
                ("user_id", "=", self.env.uid),
                ("company_id", "=", self.env.company.id),
                ("flow_key", "=", key),
                ("state", "not in", ["waiting", "asked"]),
                ("create_date", ">=", fields.Datetime.now() - timedelta(days=KEPT_DAYS)),
            ],
            order="id desc",
            limit=80,
        )
        usable = self.sudo().browse()
        for op in recent:
            if op.state != "done":
                # What an AI wrote wrongly says nothing of the flows that foresaw another thing.
                if op.flow_reused or op.flow_meta["agreed"]:
                    break
                continue
            if op.decided_by and not op.example and not op.flow_reused:
                usable |= op
        return usable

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
        flows = self._flow_history(self._flow_key(text)).filtered(lambda op: op.tool == "flow")
        agreed = {}
        for op in flows[:MAX_COMPARED] if flow_tool else []:
            other = self._flow_foresee(flow_tool, {"text": text, "flow": op.arguments["flow"]})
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
        if not key or not self._flow_history(key):
            return {}
        mine = self._flow_foresee(tool, arguments)
        agreed = self._flow_agreed(text, mine) if mine else {}
        return {"flow_key": key, "flow_meta": {"text": text, "taken": [], "agreed": agreed}} if agreed else {}

    @api.model
    def _flow_learned(self, text):
        """The flow that has earned this request, if there is one."""
        if not self.env["skillforge.usage"]._is_saving():
            return
        known = flow.read(text)
        history = self._flow_history(self._flow_key(text)) if known else self.browse()
        for op in history.filtered(lambda o: o.tool == "flow"):
            backing = history.filtered(lambda o, op=op: o == op or str(op.id) in o.flow_meta["agreed"])
            inputs = [flow.read(o.flow_meta["text"])[1] for o in backing]
            if len({json.dumps(values) for values in inputs}) < MIN_REQUESTS:
                continue
            # A value that has never varied is only known to work as it was.
            if any(
                len({str(v) for v in seen}) == 1 and seen[0] != now
                for *seen, now in zip(*inputs, known[1], strict=True)
            ):
                continue
            seen = set(op.flow_meta["taken"]).union(
                *(o.flow_meta["agreed"].get(str(op.id), []) for o in backing)
            )
            tool = self.env["skillforge.tools"]._find("flow")
            result = self._flow_foresee(tool, {"text": text, "flow": op.arguments["flow"]})
            if result and set(result["taken"]) <= seen:
                return op.arguments["flow"]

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
            if chat.user_id != self.env.user or chat.company_id != self.env.company or text != last:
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
        origin.update(
            from_data=from_data,
            flow_key=self._flow_key(text),
            flow_reused=reused,
            flow_meta={"text": text, "taken": taken, "agreed": agreed},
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
        return super(FlowOperation, self.with_context(skillforge_flow_plan=op.flow_plan))._make()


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
            and Operation._flow_history(key)
            and self.env["skillforge.ai"]._can_chat()
        ):
            try:
                with self.env.cr.savepoint():
                    _, op = self.env["skillforge.tools"]._call(
                        "flow", {"text": text}, source=self.env._("Learned flow"),
                        chat_id=chat.id, request_turn=chat.turn,
                    )
                    if op:
                        chat.entries = [*chat.entries, {"kind": "operation", "id": op.id}]
                        chat.messages = [*chat.messages, {
                            "role": "assistant", "calls": [],
                            "text": f"Flow {op.id} proposed. Check its status before continuing.",
                        }]
                        return
            except UserError:
                _logger.info("No applicable learned flow")
        return super()._try_chat(chat, text)
