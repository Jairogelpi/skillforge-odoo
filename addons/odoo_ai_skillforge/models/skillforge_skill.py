# Copyright 2026 jairogelpi

"""What was learned, to see it, to turn it off and to go back to an earlier version.

The evidence is in the operations. Here is only what a person decides, and the figures, that are counted again from them.
"""

import json
import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools import SQL

from .skillforge_flow import _touches

WAITING = ("waiting", "asked", "allowed")
WRONG = ("refused", "undone", "failed")
MIN_TAUGHT = {"flow": 3, "procedure": 6}
# For each kind: the field that tells what was asked, and the one that tells that it was done without writing it again.
NAMES = {"flow": ("flow_key", "flow_reused"), "procedure": ("procedure_keys", "procedure_reused")}


class SkillforgeSkill(models.Model):
    _name = "skillforge.skill"
    _description = "SkillForge: Something learned"
    _order = "last_run desc nulls last, id desc"

    name = fields.Char("What is asked", readonly=True)
    kind = fields.Selection([("flow", "A whole process"), ("procedure", "A change")], required=True, readonly=True)
    key = fields.Char(required=True, readonly=True)
    user_id = fields.Many2one("res.users", "Who taught it", required=True, readonly=True, ondelete="cascade")
    company_id = fields.Many2one("res.company", required=True, readonly=True, ondelete="cascade")
    state = fields.Selection(
        [("learning", "Learning"), ("on", "In use"), ("off", "Turned off")], default="learning", required=True, readonly=True)
    version_id = fields.Many2one("skillforge.operation", "Version put back", readonly=True, ondelete="set null")
    version_ids = fields.Many2many("skillforge.operation", string="Versions", compute="_compute_version_ids")
    about = fields.Text("What it does", compute="_compute_about")
    conditions = fields.Text("What it needs", compute="_compute_about")
    runs = fields.Integer("Times done", readonly=True)
    failures = fields.Integer("Times wrong", readonly=True, help="Somebody said no, undid it, or it did not work.")
    last_run = fields.Datetime("Last time", readonly=True)
    last_failure = fields.Datetime("Last time wrong", readonly=True)
    usual_cost = fields.Float("With AI, each time", digits=(16, 8), readonly=True, help="Dollars that the AI charged for each request while it was taught.")
    learn_cost = fields.Float("Cost of learning it", digits=(16, 8), readonly=True, help="Dollars that the AI charged for the requests that taught it.")
    saved = fields.Float("Not paid", digits=(16, 8), readonly=True, help="Dollars that the same requests would have cost with the AI, less what they did cost.")
    pays_after = fields.Integer("Paid for after", readonly=True, help="How many uses cover what it cost to learn it. Zero if it is not known.")
    minutes = fields.Float("Minutes by hand", help="What a person needs to do it once. Your company says it: nobody else can know it.")
    minutes_saved = fields.Float("Minutes of work avoided", compute="_compute_minutes_saved", store=True)

    _key_uniq = models.Constraint("UNIQUE(company_id, user_id, key)", "This is already known.")

    def write(self, vals):
        if not self.env.su and set(vals) - {"minutes"}:
            raise AccessError(self.env._("Only the minutes are written by hand. The rest is counted."))
        return super().write(vals)

    @api.depends("minutes", "runs")
    def _compute_minutes_saved(self):
        for skill in self:
            skill.minutes_saved = skill.minutes * skill.runs

    # What it is

    def _operations(self, *domain):
        self.ensure_one()
        return self.env["skillforge.operation"].sudo().search(
            [("company_id", "=", self.company_id.id), ("user_id", "=", self.user_id.id),
             (NAMES[self.kind][0], "=", self.key), ("example", "=", False), *domain], order="id desc", limit=200)

    def _approved(self):
        """Every request that a person approved, also before the last time that it went wrong."""
        return self._operations(("state", "=", "done"), ("decided_by", "!=", False), (NAMES[self.kind][1], "=", False))

    @api.depends_context("uid")
    def _compute_version_ids(self):
        Operation = self.env["skillforge.operation"]
        for skill in self:
            found, seen = Operation, set()
            for op in (approved := skill._approved()) if skill.kind == "flow" else ():
                content = json.dumps(op._flow_content(), sort_keys=True)
                if content not in seen and op._flow_content() and op._flow_proof(op, approved):
                    found |= op
                    seen.add(content)
            skill.version_ids = found.sudo(False)

    def _history(self):
        """What proves it now."""
        self.ensure_one()
        Operation = self.env["skillforge.operation"].with_user(self.user_id).with_context(allowed_company_ids=self.company_id.ids)
        if self.kind == "flow":
            return self._approved() if self.version_id else Operation._flow_history(self.key)
        keys = self.key.strip("|").split("|")
        return Operation._procedure_history(keys[0]).filtered(lambda op: op.procedure_meta["keys"] == keys)

    def _learned_now(self):
        """The operation of the version that is used now, if it has earned it."""
        history = self._history()
        if self.kind == "flow":
            return self.version_id or next((op for op in history if op._flow_content() and op._flow_proof(op, history)), history.browse())
        return history[:1] if len({op.arguments["steps"][0]["id"] for op in history}) >= MIN_TAUGHT["procedure"] else history.browse()

    @api.depends_context("uid", "lang")
    def _compute_about(self):
        told = {
            "find": self.env._("Looks at"), "create": self.env._("Creates"), "copy": self.env._("Copies"), "update": self.env._("Updates"),
            "press": self.env._("Presses a button of"), "archive": self.env._("Archives"), "delete": self.env._("Deletes"),
            "remind": self.env._("Leaves a reminder in"), "note": self.env._("Writes a note in"),
        }
        for shown in self:
            skill = shown.sudo()
            op = skill._learned_now() or skill._approved()[:1]
            steps = [("update", s["model"], list(s["values"])) for s in op.arguments["steps"]] if op and skill.kind == "procedure" else _touches(op and op._flow_content() or {})
            lines = []
            for what, name, names in steps:
                model = self.env.get(name)
                if model is None:
                    continue
                labels = [model._fields[n]._description_string(self.env) for n in names if n in model._fields]
                lines.append(f"{told[what]}: {self.env['ir.model']._get(name).name}{f' ({', '.join(labels)})' if labels else ''}")
            shown.about = "\n".join(dict.fromkeys(lines))
            needs = [self.env._("The same request with other values, or the same said in other words, asked by %s.", skill.user_id.name),
                     self.env._("The permissions of who asks, and a yes each time.")]
            if op and skill.kind == "flow" and (proof := op._flow_proof(op, skill._history())):
                needs += [self.env._("«%s» was the same every time: with another value the AI does it.", seen[0])
                          for seen in zip(*proof[0]) if len({str(value) for value in seen}) == 1]
            shown.conditions = "\n".join(needs)

    # What a person decides

    def _to_change(self):
        """Who taught it and the managers can read it, and only they decide."""
        self.ensure_one()
        self.check_access("read")
        self.sudo().lock_for_update()
        return self.sudo()

    def action_off(self):
        self._to_change().state = "off"

    def action_on(self):
        skill = self._to_change()
        skill.state = "on" if skill._learned_now() else "learning"

    def action_newest(self):
        skill = self._to_change()
        skill.version_id = False
        if skill.state != "off":
            skill.action_on()

    def action_operations(self):
        self.ensure_one()
        self.check_access("read")
        return {
            "type": "ir.actions.act_window", "name": self.name, "res_model": "skillforge.operation", "views": [[False, "list"], [False, "form"]],
            "domain": [("company_id", "=", self.company_id.id), ("user_id", "=", self.user_id.id), (NAMES[self.kind][0], "=", self.key)],
        }

    # For who uses it

    @api.model
    def _of(self, key):
        """What this person has decided about something learned."""
        return self.sudo().search([("company_id", "=", self.env.company.id), ("user_id", "=", self.env.uid), ("key", "=", key)], limit=1)

    @api.model
    def _off_keys(self):
        mine = self.sudo().search([("company_id", "=", self.env.company.id), ("user_id", "=", self.env.uid), ("state", "=", "off")])
        return set(mine.mapped("key"))

    # The figures

    @api.model
    def _count_all(self):
        """Every day: the conversations are deleted after some weeks, and what they cost goes with them."""
        for company in self.env["res.company"].sudo().search([]):
            self._count(company)

    @api.model
    def _count(self, company):
        """Count again what is known of each thing learned in a company. A person's decisions stay."""
        self.env.flush_all()
        self.env.cr.execute(SQL("""
            UPDATE skillforge_operation o SET ai_cost = paid.cost
              FROM (SELECT chat_id, turn, sum(cost) AS cost FROM skillforge_usage
                     WHERE kind = 'answer' AND company_id = %(company)s AND chat_id IS NOT NULL GROUP BY chat_id, turn) paid
             WHERE o.chat_id = paid.chat_id AND o.request_turn = paid.turn AND o.ai_cost IS DISTINCT FROM paid.cost""", company=company.id))
        Operation = self.env["skillforge.operation"].sudo()
        Operation.invalidate_model(["ai_cost"])
        skills = {(skill.user_id, skill.key): skill for skill in self.sudo().search([("company_id", "=", company.id)])}
        for kind, (named, reused) in NAMES.items():
            mine = Domain([("company_id", "=", company.id), (named, "!=", False), ("example", "=", False), ("state", "not in", WAITING)])
            found = {}
            for user, key, again, state, count, last, cost in Operation._read_group(
                mine, ["user_id", named, reused, "state"], ["__count", "decided_date:max", "ai_cost:sum"]):
                one = found.setdefault((user, key), {"runs": 0, "failures": 0, "last_run": False, "last_failure": False, "taught": 0, "learn_cost": 0, "used_cost": 0})
                one["used_cost" if again else "learn_cost"] += cost or 0
                if state == "done":
                    one["runs" if again else "taught"] += count
                    if again:
                        one["last_run"] = last
                elif again and state in WRONG:
                    one["failures"] += count
                    one["last_failure"] = max(filter(None, (one["last_failure"], last)), default=False)
            paid = {(user, key): cost / count for user, key, count, cost in Operation._read_group(
                mine & Domain([(reused, "=", False), ("state", "=", "done"), ("ai_cost", ">", 0)]), ["user_id", named], ["__count", "ai_cost:sum"])}
            # With an app of outside nobody knows what it charged: only what was asked in the assistant counts in money.
            asked = {(user, key): count for user, key, count in Operation._read_group(
                mine & Domain([(reused, "=", True), ("state", "=", "done"), ("request_turn", ">", 0)]), ["user_id", named], ["__count"])}
            for (user, key), one in found.items():
                taught, used_cost = one.pop("taught"), one.pop("used_cost")
                if taught < MIN_TAUGHT[kind] and not one["runs"] and not one["failures"]:
                    continue
                usual, times = paid.get((user, key), 0), asked.get((user, key), 0)
                less = usual - used_cost / times if times else usual
                one |= {"usual_cost": usual, "saved": usual * times - used_cost if usual else 0,
                        "pays_after": math.ceil(one["learn_cost"] / less) if usual and less > 0 else 0}
                skill = skills.get((user, key))
                if not skill:
                    skill = self.sudo().create({"kind": kind, "key": key, "user_id": user.id, "company_id": company.id})
                last = skill._operations()[:1]
                one["name"] = (last.flow_meta or {}).get("text") if kind == "flow" else last.arguments["text"]
                if skill.state != "off":
                    one["state"] = "on" if skill._learned_now() or skill._received() else "learning"
                skill.write(one)

    def _received(self):
        """A process of another company, that nobody had to teach here."""
        return self.kind == "flow" and self.env["skillforge.process"].with_company(self.company_id)._for_key(self.key)

    @api.model
    def action_open(self):
        # shortcut: counts the whole company each time that the screen opens, leave it to the daily job with thousands of skills
        self._count(self.env.company)
        return self.env["ir.actions.act_window"]._for_xml_id("odoo_ai_skillforge.skill_action")


class SkillOperation(models.Model):
    _inherit = "skillforge.operation"

    ai_cost = fields.Float("Dollars of AI", digits=(16, 8), readonly=True, copy=False, help="What the AI charged for the request that it comes from.")

    def action_use_version(self):
        """Put back an earlier version of something learned. Only one that had earned it."""
        self.ensure_one()
        skill = self.env["skillforge.skill"].search([("company_id", "=", self.company_id.id), ("user_id", "=", self.user_id.id), ("key", "=", self.flow_key)], limit=1)
        if not skill or self not in skill.version_ids:
            raise UserError(self.env._("This version was never learned."))
        skill._to_change().write({"version_id": self.id, "state": "on"})

    def action_accept(self):
        for operation in self.sudo().filtered(lambda o: o.flow_reused or o.procedure_reused):
            skill = self.env["skillforge.skill"].with_user(operation.user_id).with_company(operation.company_id)
            key = operation.flow_key or operation.procedure_keys
            if skill._of(key).state == "off":
                raise UserError(self.env._("«%s» was turned off after this was shown. Turn it on in Skills, or say no.", operation.name))
        return super().action_accept()

    def _negative_feedback(self):
        if self.flow_reused:
            # It was put back by hand and it has gone wrong: now it has to earn it again.
            self.env["skillforge.skill"].sudo().search([
                ("company_id", "=", self.company_id.id), ("user_id", "=", self.user_id.id), ("key", "=", self.flow_key)]).version_id = False
        return super()._negative_feedback()


class SkillUsage(models.Model):
    _inherit = "skillforge.usage"

    @api.model
    def _sum_up(self, start, end=None):
        return super()._sum_up(start, end) | self._sum_learned(start, end)

    @api.model
    def _sum_learned(self, start, end=None):
        """The changes of some days, and what was not paid because Odoo already knew how to do them."""
        days = Domain([("company_id", "=", self.env.company.id), ("kind", "=", "ai"), ("example", "=", False), ("decided_date", ">=", start)])
        if end:
            days &= Domain("decided_date", "<", end)
        Operation = self.env["skillforge.operation"].sudo()
        known = Domain.OR([[(name, "=", True)] for name in ("learned", "flow_reused", "procedure_reused")])
        done = days & Domain("state", "=", "done")
        told = {"changes": Operation.search_count(done), "learned": Operation.search_count(done & known), "saved_learned": 0, "minutes": 0}
        skills = {(skill.user_id, skill.key): skill for skill in self.env["skillforge.skill"].sudo().search([("company_id", "=", self.env.company.id)])}
        for named, reused in NAMES.values():
            mine = days & Domain(reused, "=", True)
            for user, key, state, asked, count, cost in Operation._read_group(mine, ["user_id", named, "state", "request_turn"], ["__count", "ai_cost:sum"]):
                skill = skills.get((user, key))
                if skill:
                    right = count if state == "done" else 0
                    told["minutes"] += right * skill.minutes
                    if skill.usual_cost and asked:
                        told["saved_learned"] += right * skill.usual_cost - (cost or 0)
        return told
