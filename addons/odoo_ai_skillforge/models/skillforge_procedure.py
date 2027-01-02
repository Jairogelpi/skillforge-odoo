"""Reviewed procedures shared by chat, native agents and MCP.

Approved operations are the durable evidence. No arbitrary code, SQL or RPC
method is learned. A prediction always returns through the normal review queue.
"""

import hashlib
import json
import logging
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from ..tools import intent, orders, retell, trace_plan
from .skillforge_operation import KEPT_DAYS, TAUGHT_DAYS

_logger = logging.getLogger(__name__)
MAX_NAMED = 5
LINKS = ("partner_id", "order_id", "move_id", "product_id", "picking_id", "product_tmpl_id")


def as_action(step):
    return {"model": step["model"], "ids": [step["id"]], "values": step["values"]}


class ProcedureTools(models.AbstractModel):
    _inherit = "skillforge.tools"

    def _procedure_schema(self, step):
        model = self._model(step["model"], "write")
        names = sorted(step["values"])
        if model._name != step["model"] or not 1 <= len(names) <= 5:
            raise UserError(self.env._("Use one to five fields of a known document."))
        meta = model.with_context(lang=None).fields_get(
            names, attributes=["type", "readonly", "required", "size", "digits", "selection"]
        )
        for name in names:
            field = model._fields.get(name)
            value = step["values"][name]
            if (
                not field
                or name not in meta
                or not self._readable(model, name)
                or not model.has_field_access(field, "write")
                or name in {"id", "state", "company_id"}
                or not field.store
                or field.related
                or field.compute
                or field.readonly
                or field.company_dependent
                or field.type not in ("char", "integer", "float", "monetary", "text")
                or type(value) not in (str, int, float)
                or len(str(value)) > 120
            ):
                raise UserError(self.env._("This field is unavailable for procedures."))
        return hashlib.sha256(
            json.dumps([model._name, model._table, meta], sort_keys=True).encode()
        ).hexdigest()

    def _procedure_skills(self):
        """The nouns and fields of single updates that this person approved, never of a guess."""
        return sorted(self._procedure_models())

    def _procedure_models(self):
        """The documents that each of those skills was approved for."""
        done = self.env["skillforge.operation"].sudo().search(
            [
                ("user_id", "=", self.env.uid),
                ("company_id", "=", self.env.company.id),
                ("tool", "=", "procedure"),
                ("state", "=", "done"),
                ("procedure_keys", "!=", False),
                ("procedure_reused", "=", False),
                ("create_date", ">=", fields.Datetime.now() - timedelta(days=TAUGHT_DAYS)),
            ],
            order="id desc",
            limit=500,
        )
        skills = {}
        for op in done:
            for part, step in zip(intent.split(op.arguments["text"]), op.arguments["steps"]):
                kind, *roles = intent.parse(part)[0].split("|")
                if kind == "assign":
                    skills.setdefault((roles[0], roles[1], roles[2].startswith("{n")), set()).add(step["model"])
        return skills

    def _procedure_find(self, name, model):
        """The records that this person sees with all the words of a name in their own name or code."""
        records = self._model(model)
        names = [f for f in dict.fromkeys((records._rec_name, "default_code", "ref"))
                 if f in records._fields and records._fields[f].store and records._fields[f].type == "char" and self._readable(records, f)]
        wanted = retell.words(name)
        if not names or not wanted:
            return records
        # Any letter that may have an accent, and then the words are compared whole: not every database has unaccent.
        domain = Domain.AND(
            Domain.OR(Domain(f, "ilike", re.sub("[aeiounc]", "_", word)) for f in names) for word in wanted
        )
        limit = 200
        found = records.search(domain, limit=limit)
        if len(found) == limit:
            # Too many to know that there is only one.
            return records
        return found.filtered(
            lambda r: any(wanted <= retell.words(r[f] or "") for f in names)
            and ("company_id" not in r._fields or not r.company_id or r.company_id == self.env.company)
        )

    def _procedure_named(self, text, ask):
        """The change that a request without #ID orders, for each record it may be: [(name, change)], and whether it is sure."""
        if orders.RECORD.search(text) or len(text) > 400 or len(text.split()) < 3 or orders.later(text):
            return [], False
        skills = self._procedure_models()
        known = skills and retell.who(text, sorted({noun for noun, _, _ in skills}), ask)
        if not known:
            return [], False
        name, noun = known
        kept = {}
        for skill, on in skills.items():
            kept.setdefault(skill[0], set()).update(on)
        if len(kept[noun]) != 1:
            return [], False
        models = kept[noun]
        records = self._procedure_find(name, *models)
        if not records and not re.search(rf"\b{orders._noun(noun)}\b", orders.fold(text)):
            # A person may be a contact or an employee. But "the order of Ana" is never the one of Ana.
            found = [(other, on) for other, on in sorted(kept.items())
                     if len(on) == 1 and on != models and self._procedure_find(name, *on)]
            if len({model for _, on in found for model in on}) != 1:
                return [], False
            noun, models = found[0]
            records = self._procedure_find(name, *models)
        if not 1 <= len(records) <= MAX_NAMED:
            return [], False
        # A field learned for the "cliente" is the one of the "contacto". With its own noun it finds its history.
        mine = {}
        for skill, on in skills.items():
            if on == models and (skill[1] not in mine or skill[0] == noun):
                mine[skill[1]] = skill
        skills = [(noun, field, number) for field, (_, _, number) in mine.items()]
        plain, sure = retell.named(text, name, noun, records[0].id, skills, ask)
        if not plain:
            return [], False
        about = f"{noun} #{records[0].id}"
        learned = mine[intent.parse(plain)[0].split("|")[2]][0]
        labels = records.mapped("display_name")
        return [
            (label if labels.count(label) == 1 else f"{label} (#{record.id})", plain.replace(about, f"{learned} #{record.id}", 1))
            for record, label in zip(records, labels)
        ], sure

    def _procedure_parts(self, text):
        """The clauses of a request, with free wording rewritten as the skill that it asks for."""
        clauses = intent.JOIN.split(text or "")
        if not 1 <= len(clauses) <= 5 or not all(orders.RECORD.search(clause) for clause in clauses):
            return []
        Operation = self.env["skillforge.operation"]
        skills = None
        parts = []
        for clause in clauses:
            known = intent.split(clause)
            if not known or not Operation._procedure_history(intent.key(clause)):
                skills = self._procedure_skills() if skills is None else skills
                rewritten = orders.match(clause, skills)
                known = [rewritten] if rewritten else known
            if len(known) != 1:
                return []
            parts += known
        return parts

    def _procedure_bind(self, text):
        parts = self._procedure_parts(text)
        if not parts or not self.env["skillforge.usage"]._is_saving():
            return
        keys = [intent.key(part) for part in parts]
        # Turned off as a whole, or some of its parts.
        if len(set(keys)) != len(keys) or self.env["skillforge.skill"]._off_keys() & {f"|{'|'.join(keys)}|", *(f"|{key}|" for key in keys)}:
            return
        history = [self.env["skillforge.operation"]._procedure_history(key) for key in keys]
        # Joint approval only teaches the entire ordered sequence. If there is
        # joint evidence, never bypass it by combining individual predictions.
        joint = len(keys) > 1 and any(op.procedure_meta["keys"] == keys for op in history[0])
        if joint:
            shared = set.intersection(*(set(ops.ids) for ops in history))
            evidence = history[0].filtered(
                lambda op: op.id in shared and op.procedure_meta["keys"] == keys
            )[:6]
            history = [evidence] * len(parts)
        steps = []
        said = intent.JOIN.split(text)
        for i, (clause, ops) in enumerate(zip(parts, history, strict=True)):
            if not joint:
                ops = ops.filtered(lambda op: len(op.arguments["steps"]) == 1)
            step = self._predict_clause(ops, clause)
            if not step or clause != said[i] and self._procedure_wipes(said[i], step):
                return
            steps.append(step)
        return steps

    def _procedure_wipes(self, text, step):
        """Whether it was asked to add something, and this would take the place of what the field already says."""
        record = self._records(step["model"], [step["id"]])
        return any(record[name] and orders.adds(text, record._fields[name].type == "text") for name in step["values"])

    def _predict_clause(self, evidence, clause):
        digest = intent.key(clause)
        examples = {}
        signature = None
        for op in evidence:
            idx = op.procedure_meta["keys"].index(digest)
            old = intent.split(op.arguments["text"])[idx]
            step = op.arguments["steps"][idx]
            schema = op.procedure_meta["schemas"][idx]
            if signature and schema != signature:
                break
            signature = schema
            examples.setdefault(step["id"], (old, [as_action(step)]))
            if len(examples) == 6:
                break
        if len(examples) < 6:
            return
        cases = list(reversed(examples.values()))
        plan = trace_plan.fit(cases[:3], parse=intent.parse)
        if not plan or any(plan.predict(text, intent.parse) != expected for text, expected in cases[3:]):
            return
        actions = plan.predict(clause, intent.parse)
        if actions:
            action = actions[0]
            step = {"model": action["model"], "id": action["ids"][0], "values": action["values"]}
            if self._procedure_schema(step) == signature:
                return step

    def _procedure_records(self, text, steps):
        parts = intent.split(text) or self._procedure_parts(text)
        if not steps or len(steps) != len(parts):
            raise UserError(self.env._("Use one explicit #ID per clause and one update per clause."))
        records = {}
        for clause, step in zip(parts, steps, strict=True):
            self._procedure_schema(step)
            key = step["model"], step["id"]
            if key in records or intent.parse(clause)[1] != step["id"]:
                raise UserError(self.env._("Each document must match its clause exactly once."))
            record = self._records(key[0], [key[1]], "write")
            record.check_access("read")
            if (
                "company_id" in record._fields
                and record.company_id
                and record.company_id != self.env.company
            ):
                raise UserError(self.env._("Use documents in the active company."))
            records[key] = record
        for key in sorted(records):
            records[key].lock_for_update()
        # A connected graph of visible, stored relations is mandatory across models.
        if len({model for model, _ in records}) > 1:
            edges = {key: set() for key in records}
            for key, record in records.items():
                for name in LINKS:
                    field = record._fields.get(name)
                    if (
                        field
                        and field.type == "many2one"
                        and field.store
                        and self._readable(record, name)
                    ):
                        other = field.comodel_name, record[name].id
                        if other in records:
                            edges[key].add(other)
                            edges[other].add(key)
            connected = {next(iter(records))}
            for _ in records:
                connected |= set().union(*(edges[k] for k in connected))
            if len(connected) != len(records):
                raise UserError(self.env._("The requested documents are not linked."))
        return records

    def _tool_procedure(self, args):
        steps = args.get("steps") or self._procedure_bind(args["text"])
        self._procedure_records(args["text"], steps)
        for step in steps:
            self._tool_update(as_action(step))
        return {"updates": len(steps)}


class ProcedureOperation(models.Model):
    _inherit = "skillforge.operation"

    procedure_keys = fields.Char(index="trigram", copy=False)
    procedure_meta = fields.Json(copy=False)
    procedure_retired = fields.Boolean(copy=False)
    procedure_reused = fields.Boolean(copy=False)

    @api.model
    def _procedure_history(self, digest):
        recent = self.sudo().search(
            [
                ("user_id", "=", self.env.uid),
                ("company_id", "=", self.env.company.id),
                ("procedure_keys", "like", "|" + digest + "|"),
                ("tool", "=", "procedure"),
                ("state", "not in", ["waiting", "asked"]),
                "|",
                "|",
                ("procedure_reused", "=", False),
                ("state", "!=", "done"),
                ("procedure_retired", "=", True),
                ("create_date", ">=", fields.Datetime.now() - timedelta(days=TAUGHT_DAYS)),
            ],
            order="id desc",
            limit=80,
        )
        usable = []
        for op in recent:
            if op.procedure_meta.get("told") and op.state in ("refused", "undone"):
                # It was not what was learned that was wrong, but what was understood, or which record.
                continue
            if op.procedure_retired or op.state != "done":
                break
            if op.decided_by and not op.example and (op._can_undo() or not op.row_ids) and not op.procedure_reused:
                usable.append(op.id)
        return recent.browse(usable)

    @api.model
    def _request(self, tool, arguments, confirmed=False, seen=False, from_data=False, **origin):
        if tool.name != "procedure":
            return super()._request(tool, arguments, confirmed, seen, from_data, **origin)
        tools = self.env["skillforge.tools"]
        text = arguments["text"]
        reuse = not arguments.get("steps")
        parts = tools._procedure_parts(text) if reuse else intent.split(text)
        keys = [intent.key(part) for part in parts]
        if not keys or len(set(keys)) != len(keys):
            raise UserError(self.env._("Use distinct clauses with explicit identifiers and values."))
        if origin.get("chat_id"):
            chat = self.env["skillforge.chat"].sudo().browse(origin["chat_id"])
            last = next((e["text"] for e in reversed(chat.entries) if e["kind"] == "me"), None)
            # Said in other words, it goes in the learned ones: only _flow_retell writes them.
            told = self.env.context.get("skillforge_flow_said", text)
            if chat.user_id != self.env.user or chat.company_id != self.env.company or told != last:
                raise UserError(self.env._("Use the exact request from this conversation."))
        steps = tools._procedure_bind(text) if reuse else arguments["steps"]
        if not steps:
            raise UserError(self.env._("No verified procedure fits this request. Ask the assistant."))
        tools._procedure_records(text, steps)
        schemas = [tools._procedure_schema(step) for step in steps]
        origin.update(
            from_data=from_data,
            procedure_reused=reuse,
            procedure_keys="|" + "|".join(keys) + "|"
            if self.env["skillforge.usage"]._is_saving()
            else False,
            procedure_meta={
                "keys": keys, "schemas": schemas, "reuse": reuse,
                "told": reuse and self.env.context.get("skillforge_flow_said", text) != text,
            },
        )
        return super()._request(tool, {"text": text, "steps": steps}, **origin)

    def _make(self):
        if self.tool == "procedure":
            op = self.sudo()
            tools = (
                op.with_user(op.user_id)
                .with_context(allowed_company_ids=op.company_id.ids)
                .env["skillforge.tools"]
            )
            try:
                steps = op.arguments["steps"]
                if [tools._procedure_schema(s) for s in steps] != op.procedure_meta["schemas"] or (
                    op.procedure_meta["reuse"] and tools._procedure_bind(op.arguments["text"]) != steps
                ):
                    return {"ok": False, "error": self._changed_text()}
            except UserError:
                return {"ok": False, "error": self._changed_text()}
        return super()._make()

    @api.model
    def _run(self, tool, arguments, acting):
        outcome, rows = super()._run(tool, arguments, acting)
        if tool.name == "procedure" and outcome["ok"] and arguments.get("steps"):
            expected = {(s["model"], s["id"]): s["values"] for s in arguments["steps"]}
            if len(rows) != len(expected) or any(
                row["kind"] != "changed" or row["after"] != expected.get((row["model"], row["id"]))
                for row in rows
            ):
                return {"ok": False, "error": self._changed_text()}, rows
        return outcome, rows

    @api.autovacuum
    def _gc_rows(self):
        # Without its rows nobody can tell any more that it had no way back, and that teaches nothing.
        self.sudo().search([
            ("procedure_keys", "!=", False), ("row_ids.can_undo", "=", False), ("create_date", "<", fields.Datetime.now() - timedelta(days=KEPT_DAYS)),
        ]).procedure_keys = False
        return super()._gc_rows()

    def _negative_feedback(self):
        if self.tool == "procedure" and not self.procedure_meta.get("told"):
            self.sudo().procedure_retired = True
        return super()._negative_feedback()


class Program(models.Model):
    _inherit = "skillforge.program"

    def _try_chat(self, chat, text):
        if (
            not chat.trying
            and self.env.company == chat.company_id
            and self.env.user == chat.user_id
            and self.env["skillforge.tools"]._procedure_parts(text)
            and self.env["skillforge.ai"]._can_chat()
        ):
            try:
                with self.env.cr.savepoint():
                    tools = self.env["skillforge.tools"]
                    _, op = tools._call(
                        "procedure",
                        {"text": text},
                        source=self.env._("Learned procedure"),
                        chat_id=chat.id,
                        request_turn=chat.turn,
                    )
                    if op:
                        chat.entries = [*chat.entries, {"kind": "operation", "id": op.id}]
                        chat.messages = [
                            *chat.messages,
                            {
                                "role": "assistant",
                                "calls": [],
                                "text": f"Procedure {op.id} proposed. Check its status before continuing.",
                            },
                        ]
                        return
            except UserError:
                _logger.info("No applicable reviewed procedure")
        return super()._try_chat(chat, text)
