# Copyright 2026 jairogelpi

import ast
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.modules.module import get_module_icon
from odoo.tools.safe_eval import datetime, safe_eval

from ..tools.starters import STARTERS

MANAGER = "odoo_ai_skillforge.group_manager"
PAST_DAYS = 90
MAX_LOOKED = 1000
# The app that people know when they see a record of these modules.
APPS = {"base": "contacts", "product": "sale_management", "sale": "sale_management"}
# The ones that make Odoo work. No rule is needed: an AI never reaches them with its tools.
NEVER = ("ir.", "bus.", "base.", "skillforge.")


class SkillforgeRule(models.Model):
    """What needs an OK, or cannot be done, in words that Odoo can check on its own."""

    _name = "skillforge.rule"
    _description = "SkillForge: Rule"
    _inherit = ["mail.thread"]
    _order = "sequence, id"

    name = fields.Char("Rule", required=True, tracking=True, translate=True)
    active = fields.Boolean("On", default=True, tracking=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, help="Empty for all the companies."
    )
    model_id = fields.Many2one(
        "ir.model",
        "About",
        required=True,
        ondelete="cascade",
        domain="[('transient', '=', False), ('abstract', '=', False)]",
    )
    model = fields.Char(related="model_id.model", store=True, index=True)
    trigger = fields.Selection(
        [
            ("save", "Creates or changes it"),
            ("create", "Creates it"),
            ("change", "Changes it"),
            ("delete", "Deletes it"),
        ],
        "When somebody",
        required=True,
        default="save",
    )
    field_ids = fields.Many2many(
        "ir.model.fields",
        string="Only if this changes",
        domain="[('model_id', '=', model_id), ('store', '=', True)]",
        help="Empty to look at any change.",
    )
    domain = fields.Char("And it is like this", default="[]", tracking=True)
    who = fields.Selection(
        [("ai", "The AI"), ("all", "The AI and the employees")],
        "Applies to",
        required=True,
        default="ai",
        tracking=True,
    )
    outcome = fields.Selection(
        [
            ("ask", "Wait for an OK"),
            ("block", "Do not allow it"),
            ("note", "Allow it and point it out"),
        ],
        "Then",
        required=True,
        default="ask",
        tracking=True,
    )
    approver_ids = fields.Many2many(
        "res.users",
        string="Who gives the OK",
        domain="[('share', '=', False)]",
        help="Empty for all the managers of SkillForge.",
    )
    reason = fields.Text(
        "Why", translate=True, help="The AI and the person read it when the rule stops them."
    )
    starter = fields.Char(readonly=True, copy=False)
    icon = fields.Char(compute="_compute_icon")
    sentence = fields.Char(compute="_compute_sentence")
    past_text = fields.Char(compute="_compute_past")
    past_count = fields.Integer(compute="_compute_past")
    operation_count = fields.Integer(compute="_compute_operation_count")

    # What the guard needs

    @api.model
    @api.ormcache()
    def _watched(self):
        """The rules of each model that has any."""
        watched = {}
        for rule in self.sudo().search([]):
            watched[rule.model] = (*watched.get(rule.model, ()), rule.id)
        return watched

    @api.model
    def _watched_ids(self):
        return [rule_id for rule_ids in self._watched().values() for rule_id in rule_ids]

    def _read_domain(self):
        self.ensure_one()
        found = safe_eval(
            self.domain or "[]",
            {
                "uid": self.env.uid,
                "datetime": datetime,
                "relativedelta": relativedelta,
                "context_today": lambda: fields.Date.context_today(self),
                "allowed_company_ids": self.env.companies.ids,
            },
        )
        return Domain(found)

    def _watched_names(self):
        """The fields that make this rule be met."""
        names = set(self.field_ids.mapped("name"))
        if not names:
            names = {c.field_expr.split(".")[0] for c in self._read_domain().iter_conditions()}
        return names

    def _meets(self, records):
        self.ensure_one()
        records = records.filtered("id").sudo()
        if self.company_id:
            own = "company_id" in records._fields
            records = records.filtered(
                lambda r: ((own and r["company_id"]) or self.env.company) == self.company_id
            )
        return records.filtered_domain(self._read_domain())

    # Who decides

    def _deciders(self):
        self.ensure_one()
        chosen = self.sudo().approver_ids.filtered("active")
        if chosen:
            return chosen
        managers = self.env.ref(MANAGER).sudo().all_user_ids.filtered(
            lambda u: u.active and not u.share and u.id != self.env.ref("base.user_root").id
        )
        company = self.sudo().company_id
        return managers.filtered(lambda u: not company or company in u.company_ids)

    def _may_decide(self, user):
        return user in self._deciders()

    def _deciders_text(self):
        names = self._deciders().mapped("name")
        if len(names) > 3:
            return self.env._("%(names)s and %(more)s more", names=", ".join(names[:3]), more=len(names) - 3)
        return ", ".join(names) or self.env._("a manager")

    # Keep it right

    @api.constrains("domain", "model_id", "field_ids")
    def _check_domain(self):
        for rule in self:
            if rule.model.startswith(NEVER):
                raise ValidationError(self.env._("This is part of how Odoo works. Choose something else."))
            try:
                names = rule._watched_names()
                rule.env[rule.model].sudo().browse().filtered_domain(rule._read_domain())
            except Exception as err:
                raise ValidationError(
                    self.env._("The condition is not right. Choose it again with the buttons.")
                ) from err
            unknown = names - set(rule.env[rule.model]._fields)
            if unknown:
                raise ValidationError(
                    self.env._("%(what)s has no %(field)s.", what=rule.model_id.name, field=", ".join(sorted(unknown)))
                )

    @api.onchange("model_id")
    def _onchange_model_id(self):
        self.update({"domain": "[]", "field_ids": False})

    @api.model_create_multi
    def create(self, vals_list):
        rules = super().create(vals_list)
        self.env.transaction.invalidate_ormcache()
        return rules

    def write(self, vals):
        result = super().write(vals)
        self.env.transaction.invalidate_ormcache()
        return result

    def unlink(self):
        result = super().unlink()
        self.env.transaction.invalidate_ormcache()
        return result

    # Tell it

    @api.depends("model_id")
    def _compute_icon(self):
        for rule in self:
            rule.icon = self._icon_of(rule.model_id.model)

    @api.model
    def _icon_of(self, model):
        """The picture of the app to which a model belongs."""
        module = self.env[model]._original_module if model and model in self.env else "base"
        # A document that the company has made has no module.
        return get_module_icon(APPS.get(module, module) or "base")

    @api.depends("model_id", "trigger", "domain", "who", "outcome", "approver_ids", "field_ids")
    @api.depends_context("lang")
    def _compute_sentence(self):
        """What happens when the rule is met."""
        for rule in self:
            if rule.outcome == "ask":
                rule.sentence = self.env._("Waits for the OK of %s", rule._deciders_text())
            elif rule.outcome == "block":
                rule.sentence = self.env._("It is not allowed")
            else:
                rule.sentence = self.env._("It is done, and pointed out")

    def _compute_operation_count(self):
        counted = self.env["skillforge.operation"]._read_group(
            [("rule_ids", "in", self.ids)], ["rule_ids"], ["__count"]
        )
        counts = {rule.id: count for rule, count in counted}
        for rule in self:
            rule.operation_count = counts.get(rule._origin.id, 0)

    # What it would have done

    @api.depends("model_id", "domain", "company_id", "trigger", "field_ids")
    def _compute_past(self):
        for rule in self:
            found = rule._past() if rule.model_id else None
            rule.past_count = found["count"] if found else 0
            rule.past_text = found["text"] if found else ""

    def _past(self):
        """How many of the last records are like this. They are the real ones of the company."""
        self.ensure_one()
        if self.model not in self.env or not self.env[self.model].has_access("read"):
            return None
        Model = self.env[self.model]
        if self.trigger == "delete" or self.field_ids:
            return {"count": 0, "ids": [], "text": self.env._("There is no way to know how often it happened before.")}
        since = Domain("create_date", ">=", fields.Datetime.now() - timedelta(days=PAST_DAYS)) if Model._log_access else Domain.TRUE
        if self.company_id and "company_id" in Model._fields:
            since &= Domain("company_id", "in", [False, self.company_id.id])
        try:
            domain = self._read_domain()
            total = Model.search_count(since)
            try:
                with self.env.cr.savepoint():
                    ids = Model.search(since & domain, limit=MAX_LOOKED).ids
            except (ValueError, NotImplementedError):
                # What is worked out on the spot cannot be searched: look at them one by one.
                looked = Model.search(since, limit=MAX_LOOKED)
                total, ids = len(looked), looked.filtered_domain(domain).ids
        except Exception:
            return {"count": 0, "ids": [], "text": self.env._("Finish the condition to see an example.")}
        text = self.env._(
            "%(count)s of the %(total)s created in the last %(days)s days are like this.",
            count=len(ids), total=total, days=PAST_DAYS,
        )
        if not total:
            text = self.env._("Nothing of this was created in the last %s days.", PAST_DAYS)
        return {"count": len(ids), "ids": ids, "text": text}

    def action_see_past(self):
        self.ensure_one()
        past = self._past()
        return {
            "type": "ir.actions.act_window",
            "name": self.name or self.model_id.name,
            "res_model": self.model,
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", past["ids"] if past else [])],
        }

    def action_see_operations(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("odoo_ai_skillforge.operation_action")
        return {**action, "domain": [("rule_ids", "in", self.ids)], "context": {}}

    # Rules to start with

    @api.model
    def _check_manager(self):
        if not self.env.user.has_group(MANAGER):
            raise UserError(self.env._("Only a manager of SkillForge decides the rules."))

    @api.model
    def starters_data(self):
        """The ready-made rules that fit the apps that are installed."""
        self._check_manager()
        used = set(
            self.with_context(active_test=False).search([("starter", "!=", False)]).mapped("starter")
        )
        areas = {}
        for starter in STARTERS:
            if not self._fits(starter):
                continue
            areas.setdefault(self.env._(starter["area"]), []).append(
                {
                    "key": starter["key"],
                    "name": self._starter_name(starter, starter.get("amount")),
                    "pattern": str(self.env._(starter["name"])),
                    "blocks": starter.get("outcome") == "block",
                    "why": self.env._(starter["why"]),
                    "icon": self._icon_of(starter["model"]),
                    "amount": starter.get("amount"),
                    "unit": self._unit(starter),
                    "used": starter["key"] in used,
                }
            )
        return [{"name": area, "starters": found} for area, found in areas.items()]

    @api.model
    def _fits(self, starter):
        model = self.env.get(starter["model"])
        return model is not None and all(name in model._fields for name in starter["needs"])

    @api.model
    def _unit(self, starter):
        return "%" if starter.get("unit") == "%" else self.env.company.currency_id.symbol if starter.get("amount") else ""

    @api.model
    def _starter_name(self, starter, amount):
        if amount is None:
            return self.env._(starter["name"])
        lang = self.env["res.lang"]._lang_get(self.env.context.get("lang") or self.env.user.lang or "en_US")
        shown = lang.format("%.2f" if amount % 1 else "%.0f", amount, grouping=True)
        return str(self.env._(starter["name"])) % {"amount": f"{shown} {self._unit(starter)}"}

    @api.model
    def add_starters(self, chosen):
        """Turn on some ready-made rules: {key: amount or nothing}."""
        self._check_manager()
        made = self
        for starter in STARTERS:
            if starter["key"] not in chosen or not self._fits(starter):
                continue
            amount = chosen[starter["key"]]
            if "amount" in starter:
                amount = float(amount or starter["amount"])
            ir_model = self.env["ir.model"]._get(starter["model"])
            names = starter.get("fields", ())
            rule = self.create(
                {
                    "name": self._starter_name(starter, amount),
                    "model_id": ir_model.id,
                    "trigger": starter.get("trigger", "save"),
                    "domain": str(starter["domain"](amount)),
                    "field_ids": [
                        fields.Command.set(
                            [self.env["ir.model.fields"].sudo()._get(starter["model"], n).id for n in names]
                        )
                    ],
                    "outcome": starter.get("outcome", "ask"),
                    "reason": self.env._(starter["why"]),
                    "starter": starter["key"],
                }
            )
            langs = {code: self.with_context(lang=code) for code, _name in self.env["res.lang"].get_installed()}
            rule.update_field_translations(
                "name", {code: spoken._starter_name(starter, amount) for code, spoken in langs.items()}
            )
            rule.update_field_translations(
                "reason", {code: str(spoken.env._(starter["why"])) for code, spoken in langs.items()}
            )
            made += rule
        return made.ids

    @api.model
    def _parse_domain(self, text):
        """A condition that an AI has written."""
        try:
            found = ast.literal_eval(text or "[]")
            return str(list(Domain(found))) if found else "[]"
        except (ValueError, SyntaxError, TypeError) as err:
            raise UserError(self.env._("The condition is not right: %s", err)) from err
