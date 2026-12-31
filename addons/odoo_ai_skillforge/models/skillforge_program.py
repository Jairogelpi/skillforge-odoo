# Copyright 2026 jairogelpi

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL

from ..tools import program, schema
from ..tools.acting import Acting, working
from .skillforge_operation import KEPT_DAYS

_logger = logging.getLogger(__name__)
MIN_CASES = 3
STREAK = 3


def effect(rows):
    return [[r["kind"], r["model"], r["id"], r["before"], r["after"]] for r in rows]


class Program(models.Model):
    _name = "skillforge.program"
    _description = "Learned update"
    _rec_name = "pattern"

    user_id = fields.Many2one("res.users", required=True, ondelete="cascade")
    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    pattern = fields.Char(required=True, trim=False)
    model = fields.Char(required=True)
    field_name = fields.Char(required=True)
    constant = fields.Json(required=True)
    value_text = fields.Char("Set to", compute="_compute_value_text")

    example_text = fields.Char("Request", compute="_compute_value_text")
    document = fields.Char("Document", compute="_compute_value_text")

    case_ids = fields.Many2many("skillforge.operation", string="Verified cases")
    practice_ids = fields.Many2many(
        "skillforge.operation", "skillforge_practice_rel", string="Matching approvals"
    )
    streak = fields.Integer()
    misses = fields.Integer()
    runs = fields.Integer()
    state = fields.Selection([
        ("practice", "Practicing"), ("ready", "Ready for review"),
        ("on", "Enabled"), ("off", "Disabled"),
    ], default="practice", required=True)

    _unique = models.Constraint("UNIQUE(user_id, company_id, pattern)", "Already learned.")

    @api.depends("constant", "pattern", "model")
    @api.depends_context("lang")
    def _compute_value_text(self):
        for job in self:
            recipe = job.constant or {}
            model = self.env.get(job.model)
            job.document = self.env["ir.model"]._get(job.model).name if model is not None else job.model
            phrase = job.pattern.replace("#{id}", "#…")
            if "#{id}" not in job.pattern:
                phrase = phrase.replace("{text1}", "«…»")
            changes = []
            for name, pos in recipe.get("slots", {}).items():
                field = model._fields.get(name) if model is not None else None
                label = field._description_string(self.env) if field else name
                fixed = recipe["fixed"].get(name)
                value = str(fixed) if fixed is not None else f"[{label}]"
                phrase = phrase.replace("{n%s}" % (pos + 1), value)
                phrase = phrase.replace("{text%s}" % (pos + 1), "«" + value + "»")
                changes.append(f"{label} = {value}" if fixed is not None else label)
            job.example_text = phrase
            job.value_text = ", ".join(changes) or str(recipe.get("value", ""))

    def _mine(self, pattern):
        return self.sudo().search([
            ("user_id", "=", self.env.uid), ("company_id", "=", self.env.company.id),
            ("pattern", "=", pattern),
        ], limit=1)

    def action_forget(self):
        self.ensure_one()
        self._switch("off")
        if self.env["skillforge.operation"].sudo().search_count([
            ("program_id", "=", self.id), ("state", "in", ["waiting", "asked"]),
        ], limit=1):
            raise UserError(self.env._("Resolve pending changes before forgetting this program."))
        self.sudo().unlink()
        return {"type": "ir.actions.act_window_close"}

    def action_enable(self):
        self._switch("on")

    def action_disable(self):
        self._switch("off")

    def _switch(self, state):
        self.ensure_one()
        self.check_access("read")
        if self.user_id != self.env.user or self.company_id != self.env.company:
            raise AccessError(self.env._("This program belongs to another person or company."))
        job = self.sudo()
        job.lock_for_update()
        if state == "on" and job.state not in ("ready", "off"):
            raise UserError(self.env._("The program is still practicing."))
        if state == "on":
            if job.constant.get("version") != 2 or not job._current_schema():
                raise UserError(self.env._("This version must be learned again."))
            if job.streak < STREAK:
                state = "practice"
            elif not job._verified():
                raise UserError(self.env._("The evidence changed. Run the tests again."))
        job.state = state

    def _schema_digest(self, model_name, pattern, slots):
        """Fingerprint only dependencies visible to the caller, including name lookup."""
        model = self.env.get(model_name)
        if model is None or not slots:
            return
        names = sorted(set(slots) | ({"name"} if "#{id}" not in pattern else set()))
        if any(name not in model._fields for name in names):
            return
        metadata = model.with_context(lang=None).fields_get(
            names, attributes=["type", "required", "readonly", "selection", "size", "digits"],
        )
        for name in names:
            field = model._fields[name]
            if name not in metadata or not field.store:
                return
            if name in slots and (
                field.type not in ("integer", "float", "char", "selection")
                or field.compute or field.related or field.translate
                or name in ("state", "company_id", "id")
            ):
                return
            metadata[name]["company_dependent"] = bool(field.company_dependent)
        payload = json.dumps([model_name, model._table, metadata], sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    def _current_schema(self):
        digest = self.constant.get("schema")
        return bool(digest and digest == self.with_env(self._owner_env())._schema_digest(
            self.model, self.pattern, self.constant["slots"],
        ))

    def _invalidate_schema(self):
        self._miss()
        # Do not train the replacement on traces from the previous schema.
        last = self.env["skillforge.operation"].sudo().search([
            ("user_id", "=", self.user_id.id), ("company_id", "=", self.company_id.id),
        ], order="id desc", limit=1)
        self.constant = dict(self.constant, relearn_after=last.id or 0)
        self.case_ids = [fields.Command.clear()]

    def _verified(self):
        if not self._current_schema():
            return False
        if len(self.case_ids) < MIN_CASES or len(self.practice_ids) < STREAK:
            return False
        for op in self.case_ids | self.practice_ids:
            if (op.user_id != self.user_id or op.company_id != self.company_id
                    or not op._eligible() or not op._request_text()
                    or not op._examine(lambda: self._predict(op._request_text()))):
                return False
        return True

    def action_retest(self):
        self.ensure_one()
        self.check_access("read")
        if self.user_id != self.env.user or self.company_id != self.env.company:
            raise AccessError(self.env._("This program belongs to another person or company."))
        job = self.sudo()
        job.lock_for_update()
        if job.state not in ("ready", "on"):
            raise UserError(self.env._("The program is still practicing."))
        if not job._current_schema():
            job._invalidate_schema()
            return
        if job._verified():
            return {"type": "ir.actions.client", "tag": "display_notification", "params": {
                "message": self.env._("All historical and practice cases passed."), "type": "success",
            }}
        else:
            job._miss()
            job.case_ids = [fields.Command.clear()]

    def _owner_env(self):
        return self.with_user(self.user_id).with_context(
            allowed_company_ids=[self.company_id.id], lang=self.user_id.lang or "en_US"
        ).env

    def _resolve(self, name):
        model = self._owner_env()["skillforge.tools"]._model(self.model)
        if "name" not in model._fields or not model._fields["name"].store:
            return
        found = model.search([("name", "=", name)], limit=2)
        return found.id if len(found) == 1 else None

    def _arguments(self, text):
        return program.run(self.pattern, self.model, self.constant, text, self._resolve)

    def _predict(self, text):
        return self._preview_arguments(self._arguments(text))

    def _preview_arguments(self, args):
        if not args:
            return
        env = self._owner_env()
        tool = env["skillforge.tools"]._find("update")
        args = schema.check(tool.input, args)
        seen = env["skillforge.operation"]._preview(tool, args)
        if not seen["outcome"]["ok"] or any(h["outcome"] == "block" for h in seen["hits"]):
            return
        rows = seen["rows"]
        if program.matches(rows, args):
            return {"args": args, "effects": effect(rows)}

    def _try_chat(self, chat, text):
        parsed = program.parse(text)
        if (not parsed or chat.company_id != self.env.company
                or not self.env["skillforge.ai"]._can_chat()):
            return
        job = self._mine(parsed[0])
        if not job or job.state == "off" or not job.case_ids or job.constant.get("version") != 2:
            return
        try:
            with self.env.cr.savepoint():
                job.lock_for_update()
                if job.state == "off":
                    return
                if not job._current_schema():
                    job._invalidate_schema()
                    return
                if job.state != "on":
                    chat.practice = {"job": job.id, "pending": True}
                    return
                args = job._arguments(text)
                if not args:
                    return
                _, op = job._owner_env()["skillforge.tools"]._call(
                    "update", args, source=self.env._("Learned update"),
                    chat_id=chat.id, request_turn=chat.turn, program_id=job.id,
                )
                if op:
                    if op.sudo().state == "blocked":
                        job._miss()
                    chat.entries = [*chat.entries, {"kind": "operation", "id": op.id}]
                    chat.messages = [*chat.messages, {
                        "role": "assistant", "calls": [],
                        "text": f"Learned update ({op.id}). Check its status before continuing.",
                    }]
                    return
                job._miss()
        except Exception:
            _logger.warning("Learned update unavailable, falling back to AI", exc_info=True)

    def _miss(self):
        self.write({
            "streak": 0, "misses": self.misses + 1, "state": "practice",
            "practice_ids": [fields.Command.clear()],
        })

    def _learn(self, op, rows):
        chat = op.chat_id
        if not chat or chat.trying or not op.decided_by or op.example or not op.request_turn:
            return
        if not self.env["skillforge.usage"]._is_saving():
            return
        if chat.practice and op.request_turn == chat.turn:
            job = self.sudo().browse(chat.practice["job"]).exists()
            predicted = chat.practice.get("prediction")
            chat.practice = False
            if job:
                job.lock_for_update()
                if job.state in ("practice", "ready"):
                    actual = {"args": op.arguments, "effects": effect(rows)}
                    if op.tool != "update" or not op._request_text() or predicted != actual:
                        job._miss()
                    elif op.res_id not in (job.case_ids | job.practice_ids).mapped("res_id"):
                        latest = (job.practice_ids | op).sorted("id")[-STREAK:]
                        job.practice_ids = [fields.Command.set(latest.ids)]
                        job.streak += 1
                        if job.streak >= STREAK:
                            job.state = "ready"
            return
        text = op._request_text()
        if op.tool != "update" or len(rows) != 1 or not text:
            return
        parsed = program.parse(text)
        if not parsed:
            return
        family = hashlib.sha256(parsed[0].encode()).hexdigest()
        op.family = family
        spec = program.infer(text, op.arguments)
        if not spec:
            return
        pattern, model, slots = spec
        digest = self._schema_digest(model, pattern, slots)
        if not digest:
            return
        job = self._mine(pattern)
        if job and (job.case_ids or job.state != "practice"):
            return
        recent = self.env["skillforge.operation"].sudo().search([
            ("user_id", "=", self.env.uid), ("company_id", "=", self.env.company.id),
            ("id", ">", job.constant.get("relearn_after", 0) if job else 0),
            ("family", "=", family), ("state", "=", "done"), ("decided_by", "!=", False),
            ("tool", "=", "update"),
            ("create_date", ">=", fields.Datetime.now() - timedelta(days=KEPT_DAYS)),
            ("chat_id", "!=", False), ("example", "=", False), ("program_id", "=", False),
        ], limit=80)
        if len(recent) < MIN_CASES:
            return
        cases = {}
        for case in recent:
            text = case._request_text()
            parsed = program.parse(text) if text else None
            if not parsed or case.chat_id.trying:
                continue
            template, _, inputs = parsed
            if template != pattern:
                continue
            if not case._eligible():
                continue
            if program.infer(text, case.arguments) != spec:
                return
            cases.setdefault(case.res_id, (case, text, inputs))
        if len(cases) < MIN_CASES:
            return
        recipe = program.compile_slots(slots, [sample for _, _, sample in cases.values()])
        if not recipe:
            return
        recipe["schema"] = digest
        vals = {
            "pattern": pattern, "user_id": self.env.uid, "company_id": self.env.company.id,
            "model": model, "field_name": ", ".join(slots), "constant": recipe,
        }
        if job:
            if "relearn_after" in job.constant:
                recipe["relearn_after"] = job.constant["relearn_after"]
            job.write(vals)
        else:
            job = self.sudo().create(vals)
        evidence = []
        for case, text, _inputs in cases.values():
            if not case._examine(lambda: job._predict(text)):
                job.unlink()
                return
            evidence.append(case.id)
        job.case_ids = [fields.Command.set(evidence)]


class Operation(models.Model):
    _inherit = "skillforge.operation"

    program_id = fields.Many2one("skillforge.program", ondelete="set null")
    family = fields.Char(index="btree_not_null")
    learned = fields.Boolean()
    request_turn = fields.Integer()
    record_version = fields.Char()

    def _request_text(self):
        chat = self.chat_id
        if not chat or not self.request_turn or self.company_id != chat.company_id or self.user_id != chat.user_id:
            return
        if len(chat.operation_ids.filtered(lambda o: o.request_turn == self.request_turn)) != 1:
            return
        turns = [e["text"] for e in chat.entries or [] if e["kind"] == "me"]
        if self.request_turn <= len(turns):
            return turns[self.request_turn - 1]

    def _version_of_target(self):
        row = self.row_ids
        if len(row) == 1 and row.kind == "changed":
            model = self.env[row.res_model]
            if model._auto:
                self.env.cr.execute(SQL("SELECT xmin::text FROM %s WHERE id = %s",
                                        SQL.identifier(model._table), row.res_id))
                found = self.env.cr.fetchone()
                return found and found[0]

    def _eligible(self):
        return (self._can_undo() and self.create_date >= fields.Datetime.now() - timedelta(days=KEPT_DAYS)
                and self.record_version and self.record_version == self._version_of_target())

    def _examine(self, predict):
        """Compare a candidate with an approved transaction and roll back both steps."""
        self.ensure_one()
        if not self._eligible() or not self.decided_by or self.example:
            return False
        env = self.with_user(self.user_id).with_company(self.company_id).env
        row = self.row_ids
        expected = [[row.kind, row.res_model, row.res_id, row.before, row.after]]
        with self._rehearsal():
            with working(env, Acting(quiet=True, trial=True)):
                self._put_back(env)
                env.flush_all()
                self._check_put_back()
            return predict() == {"args": self.arguments, "effects": expected}

    def _negative_feedback(self):
        if self.request_turn and not self.program_id and self.state in ("done", "undone"):
            linked = self.env["skillforge.program"].sudo().search([
                ("company_id", "=", self.company_id.id), ("user_id", "=", self.user_id.id),
                "|", ("case_ids", "in", self.ids), ("practice_ids", "in", self.ids),
            ])
            for previous in linked:
                previous.lock_for_update()
                disabled = previous.state == "off"
                previous._miss()
                previous.case_ids = [fields.Command.clear()]
                if disabled:
                    previous.state = "off"
        job = self.program_id
        if (not job and self.chat_id.practice and self.request_turn == self.chat_id.turn
                and self.state in ("refused", "failed")):
            job = job.browse(self.chat_id.practice["job"]).exists()
            self.chat_id.practice = False
        if job:
            job.lock_for_update()
            if job.state != "off" and job.case_ids:
                job._miss()

    def _after_approval(self):
        if not self.chat_id or self.program_id:
            return
        try:
            with self.env.cr.savepoint():
                me = self.with_user(self.user_id).with_company(self.company_id)
                rows = [{"kind": r.kind, "model": r.res_model, "id": r.res_id,
                         "before": r.before, "after": r.after} for r in self.row_ids]
                me.env["skillforge.program"]._learn(self, rows)
        except Exception:
            _logger.warning("Skipped learning from operation %s", self.id, exc_info=True)

    def _finish(self, tool, rows, result):
        super()._finish(tool, rows, result)
        if self.program_id:
            self.program_id.lock_for_update()
            self.program_id.runs += 1
            self.learned = True
        elif self.chat_id and tool.name == "update":
            self.record_version = self._version_of_target()


class Chat(models.Model):
    _inherit = "skillforge.chat"

    practice = fields.Json()

    def _ask(self, instructions, specs):
        """Overlap the isolated interpreter with network latency. Never share an ORM cursor."""
        if not self.practice or not self.practice.get("pending"):
            return super()._ask(instructions, specs)
        job = self.env["skillforge.program"].sudo().browse(self.practice["job"]).exists()
        self.practice = False
        if not job or job.state not in ("practice", "ready"):
            return super()._ask(instructions, specs)
        text = next(e["text"] for e in reversed(self.entries) if e["kind"] == "me")
        try:
            with self.env.cr.savepoint():
                _, target, _ = program.parse(text)
                number = job._resolve(target) if isinstance(target, str) else target
                arguments = (job.pattern, job.model, job.constant, text, lambda _: number)
        except Exception:
            _logger.warning("Skipped practice setup", exc_info=True)
            return super()._ask(instructions, specs)
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="skillforge") as worker:
            pending = worker.submit(program.run, *arguments)
            reply = super()._ask(instructions, specs)
            try:
                with self.env.cr.savepoint():
                    prediction = job._preview_arguments(pending.result())
                    if prediction:
                        self.practice = {"job": job.id, "prediction": prediction}
            except Exception:
                _logger.warning("Skipped practice prediction", exc_info=True)
            return reply
