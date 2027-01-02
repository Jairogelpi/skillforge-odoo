# Copyright 2026 jairogelpi

import copy
import json
import logging
from contextlib import contextmanager
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tools import mute_logger

from ..tools import fence, program, values
from ..tools.acting import Acting, in_the_name_of, working
from .skillforge_rule import MANAGER

_logger = logging.getLogger(__name__)

# For how long something can be undone, and a correction of a person teaches something.
KEPT_DAYS = 30
# What people approved teaches for longer: a job of each month needs three of them.
TAUGHT_DAYS = 365
MAX_WAITING = 100
MAX_ROWS = 300
PARAM_STOPPED = "skillforge.stopped"


class RehearsalError(Exception):
    """Leaves a rehearsal, so that nothing of it stays."""


class SkillforgeOperation(models.Model):
    """Something that an AI does, or wants to do, in the name of a person.

    It is also written down here when a rule stops a person.
    """

    _name = "skillforge.operation"
    _description = "SkillForge: Operation"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char("What", required=True)
    kind = fields.Selection(
        [("ai", "An AI"), ("person", "A person")], required=True, default="ai"
    )
    source = fields.Char("With", help="Which AI: Claude, ChatGPT, the assistant…")
    user_id = fields.Many2one(
        "res.users", "In the name of", required=True, index=True, ondelete="restrict"
    )
    company_id = fields.Many2one("res.company", required=True, index=True, ondelete="cascade")
    state = fields.Selection(
        [
            ("waiting", "Waiting for you"),
            ("asked", "Waiting for an OK"),
            ("allowed", "Allowed"),
            ("done", "Done"),
            ("blocked", "Stopped by a rule"),
            ("refused", "Refused"),
            ("undone", "Undone"),
            ("failed", "It did not work"),
        ],
        required=True,
        index=True,
    )
    tool = fields.Char()
    arguments = fields.Json()
    review = fields.Json()
    details = fields.Json(help="What was asked, in words.")
    effects = fields.Json(help="What it does to each record, seen in a rehearsal or once made.")
    rules = fields.Json("Rules met", help="The rules that it met, as they were at that moment.")
    signature = fields.Json(help="How everything was when it was shown.")
    result = fields.Json()
    problem = fields.Char()
    rule_ids = fields.Many2many("skillforge.rule", string="Rules it met")
    # An employee cannot open the rules, but has to know which one it was.
    rules_text = fields.Char("Rules", compute="_compute_rules_text")
    approver_ids = fields.Many2many(
        "res.users", "skillforge_operation_approver_rel", string="Who gives the OK"
    )
    decided_by = fields.Many2one("res.users", ondelete="restrict")
    decided_date = fields.Datetime()
    answer = fields.Char(help="What the person who decided says.")
    res_model = fields.Char()
    res_id = fields.Integer()
    key = fields.Char(index=True, help="What a person wanted to do, to know it again.")
    example = fields.Boolean()
    row_ids = fields.One2many("skillforge.operation.row", "operation_id")
    event_ids = fields.One2many("skillforge.event", "operation_id")

    @api.depends("rules", "rule_ids")
    def _compute_rules_text(self):
        for operation in self.sudo():
            names = [hit["name"] for hit in operation.rules or []] or operation.rule_ids.mapped("name")
            operation.rules_text = ", ".join(names)

    # How the person wants the AI to work

    @api.model
    def _mode(self):
        return self.env.user.sudo().skillforge_mode or "manual"

    @api.model
    def set_mode(self, mode):
        """Only the person chooses it, from the screens. No tool does it."""
        if mode not in ("manual", "auto"):
            raise UserError(self.env._("Choose one of the two."))
        self.env.user.sudo().skillforge_mode = mode

    # What an AI asks for

    @api.model
    @contextmanager
    def _trial(self):
        """If it ends in a RehearsalError nothing of it stays: no record, email nor notice."""
        postcommit = self.env.cr.postcommit
        functions = list(postcommit._funcs)
        data = {key: copy.copy(value) for key, value in postcommit.data.items()}
        try:
            with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                yield
        except BaseException as err:
            postcommit.clear()
            postcommit._funcs.extend(functions)
            postcommit.data.update(data)
            if not isinstance(err, RehearsalError):
                raise

    @api.model
    @contextmanager
    def _rehearsal(self):
        """What happens inside is seen and never stays."""
        with self._trial():
            yield
            raise RehearsalError

    @api.model
    def _run(self, tool, arguments, acting):
        """Use a tool, writing down what it touches. Return what it says and what it does."""
        # With something in the cache Odoo can write less, and doing it later would not be what was shown.
        self.env.flush_all()
        self.env.invalidate_all()
        with working(self.env, acting):
            outcome = self.env["skillforge.tools"]._use(tool, arguments)
            if outcome["ok"]:
                self.env.flush_all()
        rows = values.seal_rows(self.env, acting.rows) if outcome["ok"] else []
        return outcome, rows

    @api.model
    def _signature(self, rows):
        """How what it touches was, to know later whether it is still what the person saw."""
        def plain(model, kept):
            skipped = ("date", "datetime")
            return {
                name: value
                for name, value in kept.items()
                if self.env[model]._fields[name].type not in skipped
            }

        signature = [
            [row["kind"], row["model"], row["id"], plain(row["model"], row["before"])]
            for row in rows
            if row["kind"] != "created"
        ]
        created = {}
        for row in rows:
            if row["kind"] == "created":
                created[row["model"]] = created.get(row["model"], 0) + 1
        return json.loads(
            json.dumps(
                {
                    "rows": sorted(signature, key=lambda r: (r[1], r[2], r[0])),
                    "created": created,
                },
                sort_keys=True,
                default=str,
            )
        )

    @api.model
    def _preview(self, tool, arguments, source=""):
        """What an operation would do and which rules it meets."""
        acting = Acting(source=source, rehearsal=True, trial=True)
        with self._rehearsal():
            outcome, rows = self._run(tool, arguments, acting)
            hits = self._tell_hits(acting.hits)
            if not outcome["ok"] and any(hit["outcome"] == "block" for hit in hits):
                # Odoo refused it too. What was going to be deleted is still worth telling.
                gone = {key: row for key, row in acting.rows.items() if row["kind"] == "deleted"}
                rows = values.seal_rows(self.env, gone)
            effects = values.tell_rows(self.env, rows[:MAX_ROWS])
            signature = self._signature(rows)
        return {
            "outcome": outcome,
            "rows": rows,
            "effects": effects,
            "signature": signature,
            "hits": hits,
            "said": self._said(tool, arguments),
        }

    @api.model
    def _tell_hits(self, hits):
        Rule = self.env["skillforge.rule"].sudo()
        told = []
        for hit in hits:
            rule = Rule.browse(hit["rule"])
            told.append(
                {
                    "rule": rule.id,
                    "name": rule.name,
                    "why": rule.reason or "",
                    "outcome": rule.outcome,
                    "facts": hit["facts"],
                    "deciders": rule._deciders().ids,
                    "who": rule._deciders_text(),
                }
            )
        order = ("block", "ask", "note")
        return sorted(told, key=lambda hit: order.index(hit["outcome"]))

    @api.model
    def _request(self, tool, arguments, confirmed=False, seen=False, from_data=False, **origin):
        """What an AI asks for: it is made, it waits for somebody, or a rule stops it.

        `confirmed` says that the person has already said yes, in the AI of Odoo, and `seen` that
        the rules were in front of them when they did.
        """
        self._check_stopped()
        if from_data and tool.unlogged:
            raise UserError(self.env._("Undo from History so you can verify the exact operation."))
        if tool.unlogged:
            return self.env["skillforge.tools"]._use(tool, arguments), self.browse()
        source = origin.get("source") or ""
        details = self.env["skillforge.tools"]._describe(tool, arguments)
        base = {"tool": tool.name, "arguments": arguments, "details": details, **origin}
        if from_data:
            base["review"] = fence.review(
                arguments, from_data.get("request", ""), from_data.get("observations")
            )
        shown = self._preview(tool, arguments, source)
        hits = shown["hits"]
        blocked = [hit for hit in hits if hit["outcome"] == "block"]
        # What a rule forbids is told as that, even when it could not be done anyway.
        if not shown["outcome"]["ok"] and not blocked:
            return shown["outcome"], self.browse()
        if shown["outcome"].get("result", {}).get("already"):
            return shown["outcome"], self.browse()
        if origin.get("program_id") and not blocked:
            rows = shown["rows"]
            if not program.matches(rows, arguments):
                return {"ok": False, "error": self._changed_text()}, self.browse()
        base.update(self._seen_values(tool, shown))
        asks = [hit for hit in hits if hit["outcome"] == "ask"]
        others = [hit for hit in asks if self.env.uid not in hit["deciders"]]
        mine = [hit for hit in asks if self.env.uid in hit["deciders"]]
        if blocked:
            operation = self._start("blocked", **base)
            error = self._stop_text(blocked[0])
            operation.sudo().problem = error
            return {"ok": False, "error": error}, operation
        # A model cannot attest to the origin of its own arguments. After any tool
        # output, require a person to authorize the entire proposed change.
        manual = bool(from_data) or self._mode() == "manual"
        if not (confirmed or seen) and (manual or tool.asks) or (mine and not seen):
            self._check_waiting()
            return None, self._start("waiting", **base)
        if others:
            self._check_waiting()
            operation = self._start("asked", **base)
            operation.sudo()._ask_others()
            return None, operation
        operation = self._start("done", **base)
        outcome = operation._make()
        if not outcome["ok"]:
            operation.sudo().event_ids.unlink()
            operation.sudo().unlink()
            return outcome, self.browse()
        return outcome, operation

    @api.model
    def _stop_text(self, hit):
        why = f" {hit['why']}" if hit["why"] else ""
        return self.env._(
            "A rule of the company does not allow it: %(rule)s.%(why)s", rule=hit["name"], why=why
        )

    @api.model
    def _check_stopped(self):
        if self.env["ir.config_parameter"].sudo().get_bool(PARAM_STOPPED):
            raise UserError(self.env._("An administrator has stopped everything that the AI changes."))

    @api.model
    def _check_waiting(self):
        waiting = self.sudo().search_count(
            [("user_id", "=", self.env.uid), ("state", "in", ("waiting", "asked"))]
        )
        if waiting >= MAX_WAITING:
            raise UserError(
                self.env._("There are too many operations waiting. Decide on them first.")
            )

    @api.model
    def _said(self, tool, arguments):
        return tool.name in ("flow", "procedure") and arguments.get("text")

    @api.model
    def _seen_values(self, tool, seen):
        """What is kept of a rehearsal."""
        first = next((row for row in seen["rows"] if row["kind"] == "changed"), None)
        effect = next(iter(seen["effects"]), None)
        title = self.env._(tool.title)
        return {
            # What the person asked for says more than the name of the tool.
            "name": (seen.get("said") or (f"{title}: {effect['name']}" if effect and effect["name"] else title))[:200],
            "effects": seen["effects"],
            "signature": seen["signature"],
            "rules": seen["hits"],
            "rule_ids": [Command.set([hit["rule"] for hit in seen["hits"]])],
            "res_model": first and first["model"],
            "res_id": first and first["id"],
        }

    @api.model
    def _start(self, state, **vals):
        operation = self.sudo().with_context(mail_create_nolog=True, mail_create_nosubscribe=True).create(
            {
                "user_id": self.env.uid,
                "company_id": self.env.company.id,
                "state": state,
                **vals,
            }
        )
        operation._log({"waiting": "asked", "asked": "asked"}.get(state, state))
        operation._tell_screens()
        return self.browse(operation.id)

    def _make(self):
        """Do it in the name of the person who asked, exactly as it was shown."""
        self.ensure_one()
        operation = self.sudo()
        me = operation.with_user(operation.user_id).with_company(operation.company_id)
        me = me.with_context(lang=operation.user_id.lang or "en_US")
        if operation.program_id:
            job = operation.program_id
            job.lock_for_update()
            text = operation._request_text()
            parsed = program.parse(text) if text else None
            if (job.state != "on" or not parsed or job.pattern != parsed[0]
                    or job.company_id != operation.company_id or job.user_id != operation.user_id):
                return {"ok": False, "error": self._changed_text()}
            try:
                with self.env.cr.savepoint():
                    if not job._current_schema():
                        job._invalidate_schema()
                        return {"ok": False, "error": self._changed_text()}
                    # Rebind names and arguments under current permissions before any write.
                    if job._arguments(text) != operation.arguments:
                        return {"ok": False, "error": self._changed_text()}
            except Exception:
                _logger.warning("Cannot revalidate learned operation %s", operation.id, exc_info=True)
                return {"ok": False, "error": self._changed_text()}
            me = me.with_context(allowed_company_ids=operation.company_id.ids)
        tool = me.env["skillforge.tools"]._find(operation.tool)
        if not tool:
            return {"ok": False, "error": me.env._("You cannot do this any more.")}
        acting = Acting(
            source=operation.source or "",
            granted=frozenset(hit["rule"] for hit in operation.rules or []),
        )
        changed = False
        try:
            with in_the_name_of(me.env), self.env.cr.savepoint():
                outcome, rows = me._run(tool, operation.arguments, acting)
                if outcome["ok"] and me._signature(rows) != operation.signature:
                    changed = True
                if operation.program_id and not program.matches(rows, operation.arguments):
                    changed = True
                changed = changed or bool(outcome.get("stopped"))
                if changed or not outcome["ok"]:
                    raise RehearsalError
        except RehearsalError:
            pass
        if changed:
            return {"ok": False, "changed": True, "error": self._changed_text()}
        if not outcome["ok"]:
            return outcome
        operation._finish(tool, rows, outcome["result"])
        return outcome

    def _finish(self, tool, rows, result):
        """Keep how everything was before and after, to tell it and to undo it."""
        self._keep_rows(rows, tool)
        effects = values.tell_rows(self.env, rows[:MAX_ROWS])
        if any(row["kind"] == "created" for row in rows):
            # Somebody can have taken the number that was shown.
            mine = self.with_context(lang=self.user_id.lang or "en_US")
            seen = {"rows": rows, "effects": effects, "signature": {}, "hits": self.rules or [], "said": self._said(tool, self.arguments)}
            self.name = mine._seen_values(tool, seen)["name"]
        self.write(
            {
                "effects": effects,
                "result": result,
                "decided_date": fields.Datetime.now(),
                "problem": False,
            }
        )
        if not self.res_id and rows:
            created = next((row for row in rows if row["kind"] == "created"), None)
            if created:
                self.write({"res_model": created["model"], "res_id": created["id"]})

    @api.model
    def _changed_text(self):
        return self.env._(
            "Something changed since it was shown. This is how it is now: look at it again."
        )

    def _show_again(self):
        """What was shown is not true any more: show it as it is now, and wait again."""
        self.ensure_one()
        me = self.with_user(self.user_id).with_company(self.company_id)
        me = me.with_context(lang=self.user_id.lang or "en_US")
        tool = me.env["skillforge.tools"]._find(self.tool)
        seen = me._preview(tool, self.arguments, self.source)
        if not seen["outcome"]["ok"]:
            self.write({"state": "failed", "problem": seen["outcome"]["error"]})
            self._log("failed")
            return
        blocked = [hit for hit in seen["hits"] if hit["outcome"] == "block"]
        self.write(
            {
                **me._seen_values(tool, seen),
                "problem": self._stop_text(blocked[0]) if blocked else self._changed_text(),
                "state": "blocked" if blocked else self.state,
            }
        )
        self._log("blocked" if blocked else "changed")

    # Who decides

    def _others_needed(self):
        """The people who can say yes to a rule that the person cannot decide alone."""
        self.ensure_one()
        needed = [
            set(hit["deciders"])
            for hit in self.rules or []
            if hit["outcome"] == "ask" and self.user_id.id not in hit["deciders"]
        ]
        if not needed:
            return self.env["res.users"]
        # One person who can decide on all of them, or whoever can decide on any.
        common = set.intersection(*needed) or self.env.ref(MANAGER).sudo().all_user_ids.ids
        return self.env["res.users"].browse(sorted(common)).exists().filtered("active")

    def _ask_others(self):
        self.ensure_one()
        others = self._others_needed()
        self.write({"state": "asked", "approver_ids": [Command.set(others.ids)]})
        for person in others:
            self.with_context(mail_activity_quick_update=False).activity_schedule(
                "odoo_ai_skillforge.mail_activity_ok",
                summary=self.name[:120],
                user_id=person.id,
            )

    def write(self, vals):
        before = self.approver_ids if "state" in vals else self.env["res.users"]
        done = super().write(vals)
        if "state" in vals:
            self._tell_screens(before)
        return done

    def _tell_screens(self, more=()):
        """The counter of the ones who wait, or who are waited for, moves on its own."""
        for person in self.user_id | self.approver_ids | self.env["res.users"].union(more or []):
            person.sudo()._bus_send("skillforge/changed", {})

    def _to_decide(self):
        """What this person can decide, locked: who comes second finds nothing."""
        me = self.env.user
        found = self.sudo().exists().filtered(
            lambda o: (o.state == "waiting" and o.user_id == me)
            or (o.state == "asked" and me in o.approver_ids and me != o.user_id)
        )
        if not found:
            return found
        found.lock_for_update()
        found.invalidate_recordset(["state"])
        return found.filtered(lambda o: o.state in ("waiting", "asked")).sorted("id")

    def action_accept(self):
        """Yes. The person who asked for it says it first, and then whoever the rule says."""
        found = self._to_decide()
        # What waits keeps waiting: stopping is not saying no to it.
        if "ai" in found.mapped("kind"):
            self._check_stopped()
        for operation in found:
            me = self.env.user
            if operation.example:
                operation.write({"state": "done", "decided_by": me.id})
                continue
            if operation.state == "waiting" and operation._others_needed():
                operation._ask_others()
                operation._log("sent")
                continue
            by_other = operation.state == "asked"
            operation.write({"decided_by": me.id, "decided_date": fields.Datetime.now()})
            if by_other:
                operation._close_activities()
                operation._log("allowed")
            if operation.kind == "person":
                operation.state = "allowed"
                operation._tell_who_asked()
                continue
            outcome = operation._make()
            if outcome["ok"]:
                operation.state = "done"
                operation._after_approval()
                operation._log("done")
            elif outcome.get("changed"):
                operation._show_again()
                if operation.state == "asked":
                    operation._ask_others()
                    continue
            else:
                operation._negative_feedback()
                operation.write({"state": "failed", "problem": outcome["error"], "effects": False})
                operation._log("failed")
            if by_other:
                operation._tell_who_asked()
        return self._cards()

    def action_refuse(self, answer=""):
        for operation in self._to_decide():
            by_other = operation.state == "asked"
            operation.write(
                {
                    "state": "refused",
                    "decided_by": self.env.uid,
                    "decided_date": fields.Datetime.now(),
                    "answer": (answer or "")[:500] or False,
                }
            )
            if operation.example:
                continue
            operation._negative_feedback()
            operation._log("refused")
            if by_other:
                operation._close_activities()
                operation._tell_who_asked()
        return self._cards()

    def action_withdraw(self):
        """Whoever asked for it does not want it any more."""
        mine = self.sudo().exists().filtered(
            lambda o: o.user_id == self.env.user and o.state in ("asked", "waiting", "allowed")
        )
        for operation in mine:
            operation.write({"state": "refused", "decided_by": self.env.uid})
            operation._close_activities()
            operation._log("refused")
        return self._cards()

    def _close_activities(self):
        self.activity_ids.unlink()

    def _tell_who_asked(self):
        """The person knows how it ended without having to look for it."""
        self.ensure_one()
        env = self.with_context(lang=self.user_id.lang or "en_US").env
        who = self.decided_by.name
        texts = {
            "done": env._("%s said yes, and it is done.", who),
            "allowed": env._("%s said yes. Now you can do it.", who),
            "refused": env._("%s said no.", who),
            "failed": env._("%s said yes, but it did not work.", who),
        }
        body = texts.get(self.state)
        if not body:
            return
        if self.answer:
            body = f"{body} «{self.answer}»"
        self.message_notify(
            partner_ids=self.user_id.partner_id.ids,
            subject=self.name,
            body=body,
            author_id=self.decided_by.partner_id.id,
        )

    # What stops a person

    @api.model
    def _key_of(self, rule_id, hit):
        facts = [[fact["label"], fact["value"]] for fact in hit["facts"]]
        return json.dumps([rule_id, hit["model"], hit["ids"], facts], ensure_ascii=False)[:2000]

    @api.model
    def _use_permission(self, rule, hit):
        """Whether somebody said yes to this before. It is good for once."""
        now = self.env.cr.now()
        allowed = self.sudo().search(
            [
                ("kind", "=", "person"),
                ("user_id", "=", self.env.uid),
                ("key", "=", self._key_of(rule.id, hit)),
                "|",
                ("state", "=", "allowed"),
                # The same rule can look twice at what a person does once.
                "&",
                ("state", "=", "done"),
                ("decided_date", "=", now),
            ],
            limit=1,
        )
        if allowed.state == "allowed":
            allowed.write({"state": "done", "decided_date": now})
            allowed._log("done")
        return bool(allowed)

    @api.model
    def _write_down(self, rule_id, hit, state):
        """What a person did or wanted to do, and the rule that it met."""
        rule = self.env["skillforge.rule"].sudo().browse(rule_id)
        key = self._key_of(rule_id, hit)
        same = [("user_id", "=", self.env.uid), ("key", "=", key), ("state", "=", state)]
        if state == "blocked":
            same.append(("create_date", ">", fields.Datetime.now() - timedelta(days=1)))
        if state != "done" and self.sudo().search_count(same, limit=1):
            return self.browse()
        what = hit["facts"][0]["what"] if hit["facts"] else ""
        told = self._tell_hits([hit])
        operation = self._start(
            state,
            kind="person",
            name=f"{rule.name}: {what}"[:200] if what else rule.name,
            source=self.env._("An automatic user") if self.env.user.sudo().skillforge_robot else False,
            rules=told,
            rule_ids=[Command.set([rule_id])],
            key=key,
            res_model=hit["model"] if hit["ids"] else False,
            res_id=hit["ids"][0] if hit["ids"] else False,
        )
        if state == "asked":
            operation.sudo()._ask_others()
        return operation

    @api.model
    def _write_down_apart(self, rule_id, hit, state):
        """What a rule stops is not saved, so this is written when everything else is gone."""
        uid, context, dbname = self.env.uid, dict(self.env.context), self.env.registry
        company_ids = self.env.companies.ids

        def write_down():
            try:
                with dbname.cursor() as cr:
                    env = api.Environment(cr, uid, {**context, "allowed_company_ids": company_ids})
                    env["skillforge.operation"]._write_down(rule_id, hit, state)
            except Exception:
                _logger.exception("SkillForge could not write down what a rule stopped")

        self.env.cr.postrollback.add(write_down)

    # What it touched, and how to take it back

    def _keep_rows(self, rows, tool):
        self.row_ids.unlink()
        fresh = {row["model"] for row in rows} - self._touched()
        self.env["skillforge.operation.row"].sudo().create(
            [
                {
                    "operation_id": self.id,
                    "res_model": row["model"],
                    "res_id": row["id"],
                    "kind": row["kind"],
                    "name": row["name"],
                    "before": row["before"],
                    "after": row["after"],
                    "can_undo": not tool.lasting and row["kind"] != "deleted",
                }
                for row in rows
            ]
        )
        if fresh:
            self.env.transaction.invalidate_ormcache()

    @api.model
    @api.ormcache()
    def _touched(self):
        """The models in which an AI has worked lately."""
        found = self.env["skillforge.operation.row"].sudo()._read_group([], ["res_model"])
        return frozenset(model for (model,) in found)

    @api.model
    def _written_by_ai(self, records, names):
        """What the last AI that touched these records wrote in these fields, if it still is so."""
        rows = self.env["skillforge.operation.row"].sudo().search(
            [
                ("res_model", "=", records._name),
                ("res_id", "in", records.ids),
                ("operation_id.state", "=", "done"),
            ],
            order="id",
        )
        written = {}
        for row in rows:
            for name in names:
                if name in (row.after or {}):
                    written.setdefault(row.res_id, {})[name] = (row.after[name], row.operation_id)
        by_id = {record.id: record for record in records}
        return {
            number: {
                name: (value, operation)
                for name, (value, operation) in found.items()
                if values.keep(by_id[number], [name]).get(name) == value
            }
            for number, found in written.items()
        }

    def _can_undo(self):
        self.ensure_one()
        rows = self.sudo().row_ids
        return self.state == "done" and bool(rows) and all(rows.mapped("can_undo"))

    def action_undo(self):
        """Leave everything as it was before, or nothing at all."""
        for operation in self.sudo().exists().sorted("id", reverse=True):
            if operation.user_id != self.env.user and not self.env.user.has_group(MANAGER):
                raise AccessError(self.env._("This belongs to another person."))
            operation.lock_for_update()
            operation.invalidate_recordset(["state"])
            if operation.example:
                operation.state = "undone"
                continue
            if not operation._can_undo():
                raise UserError(self.env._("This cannot be undone from here."))
            try:
                with self.env.cr.savepoint(), working(self.env, Acting(quiet=True)):
                    operation._put_back(self.env)
                    self.env.flush_all()
                    operation._check_put_back()
            except (AccessError, UserError) as err:
                raise UserError(
                    self.env._("It could not be undone, and nothing has changed. %s", err)
                ) from err
            operation.state = "undone"
            operation._negative_feedback()
            operation._log("undone")
        return self._cards()

    def _put_back(self, env):
        for row in self.row_ids.sorted("id", reverse=True):
            record = env[row.res_model].with_context(active_test=False).browse(row.res_id).exists()
            after = values.keep(record.sudo(), row.after or {}) if record else None
            if after is None or after != row.after:
                raise UserError(
                    self.env._(
                        "Somebody changed something of this afterwards, so undoing it would lose that."
                    )
                )
        for row in self.row_ids.sorted("id", reverse=True):
            record = env[row.res_model].with_context(active_test=False).browse(row.res_id).exists()
            if row.kind == "created":
                record.unlink()
            elif record and (vals := values.put_back(record, row.before)):
                record.write(vals)

    def _check_put_back(self):
        for row in self.row_ids.filtered(lambda r: r.kind == "changed"):
            record = self.env[row.res_model].sudo().with_context(active_test=False).browse(row.res_id)
            if values.keep(record, row.before) != row.before:
                raise UserError(self.env._("Odoo does not let it go back to how it was."))

    # What happened, step by step

    def _log(self, kind):
        """Write down a step. The history of SkillForge is only added to."""
        self.env["skillforge.event"].sudo().create(
            [
                {
                    "operation_id": operation.id,
                    "kind": kind,
                    "user_id": self.env.uid,
                    "company_id": operation.company_id.id,
                    "content": {
                        "what": operation.name,
                        "in_the_name_of": operation.user_id.name,
                        "with": operation.source or "",
                        "tool": operation.tool or "",
                        "arguments": operation.arguments,
                        "effects": operation.effects,
                        "rules": operation.rules,
                        "answer": operation.answer or "",
                        "problem": operation.problem or "",
                    },
                }
                for operation in self
            ]
        )

    # Tell it

    def _cards(self):
        """What the screens need, only of what this person can see."""
        states = dict(self._fields["state"]._description_selection(self.env))
        me = self.env.user
        manager = me.has_group(MANAGER)
        Rule = self.env["skillforge.rule"]
        cards = []
        for operation in self.sudo().exists():
            if not (manager or operation.user_id == me or me in operation.approver_ids):
                continue
            decides = (operation.state == "waiting" and operation.user_id == me) or (
                operation.state == "asked" and me in operation.approver_ids and me != operation.user_id
            )
            others = operation._others_needed() if operation.state == "waiting" else operation.approver_ids
            effect = next(iter(operation.effects or []), {})
            model = operation.res_model or effect.get("res_model")
            cards.append(
                {
                    "id": operation.id,
                    "name": operation.name,
                    "kind": operation.kind,
                    "source": operation.source or "",
                    "user": operation.user_id.name,
                    "user_id": operation.user_id.id,
                    "mine": operation.user_id == me,
                    "state": operation.state,
                    "state_label": states[operation.state],
                    "icon": Rule._icon_of(model) if model in self.env else "",
                    "effects": operation.effects or [],
                    "details": operation.details or [],
                    "review": operation.review or False,
                    "rules": operation.rules or [],
                    "others": ", ".join(others.mapped("name")[:3]),
                    "problem": operation.problem or "",
                    "answer": operation.answer or "",
                    "decided_by": operation.decided_by.name or "",
                    "date": fields.Datetime.to_string(operation.create_date),
                    "can_decide": decides,
                    "can_undo": operation._can_undo() and (manager or operation.user_id == me),
                    "record": operation._open_target(),
                    "example": operation.example,
                    "steps": [
                        {
                            "kind": event.kind,
                            "text": dict(event._fields["kind"]._description_selection(self.env))[event.kind],
                            "who": event.user_id.name,
                            "date": fields.Datetime.to_string(event.create_date),
                        }
                        for event in operation.event_ids.sorted("id")
                    ],
                }
            )
        return cards

    def _open_target(self):
        """The record that it is about, if this person can open it."""
        self.ensure_one()
        if not self.res_model or not self.res_id or self.res_model not in self.env:
            return None
        record = self.sudo(False).env[self.res_model].browse(self.res_id).exists()
        if not record or not record.has_access("read"):
            return None
        return {"model": self.res_model, "id": self.res_id}

    @api.model
    def card(self, operation_id):
        cards = self.browse(operation_id)._cards()
        if not cards:
            raise UserError(self.env._("This operation is not yours, or it does not exist."))
        return cards[0]

    @api.model
    def _waiting_domain(self):
        """What waits for the word of this person."""
        return [
            "|",
            "&",
            ("state", "=", "waiting"),
            ("user_id", "=", self.env.uid),
            "&",
            "&",
            ("state", "=", "asked"),
            ("approver_ids", "in", self.env.uid),
            ("user_id", "!=", self.env.uid),
        ]

    @api.model
    def waiting_count(self):
        return self.search_count(self._waiting_domain())

    @api.model
    def home_data(self):
        """The first screen: what waits for this person and what has happened lately."""
        manager = self.env.user.has_group(MANAGER)
        Rule = self.env["skillforge.rule"]
        Usage = self.env["skillforge.usage"]
        week = fields.Datetime.now() - timedelta(days=7)
        waiting = self.search(self._waiting_domain(), limit=50)
        asked = self.search(
            [("user_id", "=", self.env.uid), ("state", "in", ("asked", "allowed"))], limit=20
        )
        recent = self.search(
            [("state", "not in", ("waiting", "asked", "allowed"))], limit=8
        )
        counted = self._read_group([("create_date", ">=", week)], ["state"], ["__count"])
        return {
            "manager": manager,
            "now": fields.Datetime.to_string(fields.Datetime.now()),
            "sample_icon": Rule._icon_of("sale.order" if "sale.order" in self.env else "res.partner"),
            "mode": self._mode(),
            "waiting": waiting._cards(),
            "asked": asked._cards(),
            "recent": recent._cards(),
            "week": dict(counted),
            "rules": len(Rule.sudo()._watched_ids()),
            "guides": len(self.env["skillforge.guide"]._for_ai()),
            "suggestions": self.env["skillforge.suggestion"].search_count([]) if manager else 0,
            "assistant": self.env["skillforge.ai"]._can_chat(),
            "native": self.env["skillforge.ai"]._is_native(),
            "connected": self.env["skillforge.connection"]._mine_count(),
            "questions": self.env["skillforge.question"].screen_data()["questions"][:5],
            "month": Usage._sum_up(Usage._month_start()) if manager else None,
            "example": manager and bool(self.sudo().search_count([("example", "=", True)], limit=1)),
        }

    def action_check_history(self):
        return self.env["skillforge.event"].action_check()

    @api.autovacuum
    def _gc_rows(self):
        """What is needed to undo is not kept for ever. The history is."""
        old = fields.Datetime.now() - timedelta(days=KEPT_DAYS)
        self.env["skillforge.operation.row"].sudo().search([("create_date", "<", old)]).unlink()
        forgotten = self.sudo().search(
            [("state", "in", ("waiting", "asked", "allowed")), ("create_date", "<", old)]
        )
        for operation in forgotten:
            operation.write({"state": "refused", "answer": self.env._("Nobody decided in time.")})
            operation._close_activities()
            operation._log("refused")
        self.env.transaction.invalidate_ormcache()


class SkillforgeOperationRow(models.Model):
    """One record that an operation touched: how it was, and how it was left."""

    _name = "skillforge.operation.row"
    _description = "SkillForge: Record of an operation"
    _order = "id"

    operation_id = fields.Many2one(
        "skillforge.operation", required=True, index=True, ondelete="cascade"
    )
    res_model = fields.Char(required=True)
    res_id = fields.Integer(required=True)
    name = fields.Char()
    kind = fields.Selection(
        [("created", "Created"), ("changed", "Changed"), ("deleted", "Deleted")], required=True
    )
    before = fields.Json()
    after = fields.Json()
    can_undo = fields.Boolean()

    _record_index = models.Index("(res_model, res_id)")
