# Copyright 2026 jairogelpi

import logging

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..tools import llm_client
from .skillforge_rule import MANAGER

_logger = logging.getLogger(__name__)

PARAM_NO_SAVING = "skillforge.no_saving"
PARAM_LIMIT = "skillforge.ai_limit"
WARN_AT = 0.8
KEPT_MONTHS = 13
MILLION = 1_000_000
SUMS = ("fresh", "reused", "stored", "output", "cost", "saved", "full", "sent")


class SkillforgePrice(models.Model):
    """What a model charges. Without it, only tokens can be told."""

    _name = "skillforge.price"
    _description = "SkillForge: Price of a model"
    _order = "name"

    name = fields.Char("Model", required=True, help="As it is written in the settings.")
    fresh = fields.Float("What it reads", digits=(12, 4), help="Dollars for a million tokens.")
    reused = fields.Float("What it had already read", digits=(12, 4))
    stored = fields.Float(
        "What it reads and remembers", digits=(12, 4),
        help="Some providers charge a little more the first time that they keep something.",
    )
    output = fields.Float("What it writes", digits=(12, 4))
    source = fields.Char("Where it comes from", readonly=True)

    _name_uniq = models.Constraint("UNIQUE(name)", "This model already has a price.")

    @api.constrains("fresh", "reused", "stored", "output")
    def _check_prices(self):
        if any(min(p.fresh, p.reused, p.stored, p.output) < 0 for p in self):
            raise ValidationError(self.env._("A price cannot be below zero."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # A provider that says nothing of what is reused charges the same for it.
            vals.setdefault("reused", vals.get("fresh", 0))
            vals.setdefault("stored", vals.get("fresh", 0))
        return super().create(vals_list)

    def write(self, vals):
        if "source" not in vals and set(vals) & {"fresh", "reused", "stored", "output"}:
            vals = {**vals, "source": False}
        return super().write(vals)

    @api.model
    def _of(self, model):
        return self.sudo().search([("name", "=", model)], limit=1) if model else self.browse()

    def _cost(self, used):
        """What some tokens cost, in dollars."""
        self.ensure_one()
        return sum(used[kind] * self[kind] for kind in ("fresh", "reused", "stored", "output")) / MILLION

    def _saved(self, used):
        """What the same tokens would have cost, over that, if nothing had been reused."""
        self.ensure_one()
        reused = used["reused"] * (self.fresh - self.reused)
        return (reused - used["stored"] * (self.stored - self.fresh)) / MILLION

    @api.model
    def _look_up(self, models):
        """Bring the prices that are missing or came from the list. What a person wrote stays."""
        models = [model for model in models if model]
        known = {price.name: price for price in self.sudo().search([("name", "in", models)])}
        wanted = [m for m in models if m not in known or known[m].source]
        if not wanted:
            return self.browse()
        found = llm_client.list_prices(wanted)
        source = self.env._("Public price list of OpenRouter, %s", fields.Date.context_today(self))
        for model, price in found.items():
            vals = {"reused": price["fresh"], "stored": price["fresh"], **price, "source": source}
            if model in known:
                known[model].write(vals)
            else:
                self.sudo().create({"name": model, **vals})
        return self.sudo().search([("name", "in", models)])

    @api.model
    def look_up(self):
        """Look for the price of the models of the settings. Return whether there is one."""
        self.browse().check_access("write")
        params = self.env["ir.config_parameter"].sudo()
        main, quick = params.get_str("skillforge.ai_model"), params.get_str("skillforge.ai_quick_model")
        try:
            self._look_up([main, quick])
        except llm_client.LlmError as err:
            raise UserError(self.env._("The price list could not be reached. Try again in a moment.")) from err
        return bool(self._of(main))

    @api.model
    def _refresh(self):
        """Once a week. The prices change, and a wrong one would tell a wrong saving."""
        ours = self.sudo().search([("source", "!=", False)]).mapped("name")
        try:
            self._look_up(ours)
        except llm_client.LlmError as err:
            _logger.info("The prices could not be looked up: %s", err)


class SkillforgeUsage(models.Model):
    """What was spent and what was not, one line each time.

    It is about the company and never about how much a person uses it.
    """

    _name = "skillforge.usage"
    _description = "SkillForge: Use of the AI"
    _order = "create_date desc, id desc"

    kind = fields.Selection(
        [
            ("answer", "The AI answered"),
            ("data", "Odoo gave data to an AI"),
            ("kept", "Answered without AI"),
        ],
        required=True,
    )
    company_id = fields.Many2one("res.company", required=True, index=True, ondelete="cascade")
    chat_id = fields.Many2one("skillforge.chat", index="btree_not_null", ondelete="set null")
    turn = fields.Integer(help="Which question of the conversation it belongs to.")
    source = fields.Char(help="The provider, or the app that is connected.")
    model = fields.Char()
    level = fields.Selection([("quick", "Quick"), ("main", "Main")])
    fresh = fields.Integer("Read")
    reused = fields.Integer("Already read")
    stored = fields.Integer("Read and remembered")
    output = fields.Integer("Written")
    cost = fields.Float("Dollars", digits=(16, 8))
    priced = fields.Boolean(help="Whether what it cost is known.")
    saved = fields.Float("Dollars not paid", digits=(16, 8))
    full = fields.Integer("Letters of the data")
    sent = fields.Integer("Letters that were sent")

    _month = models.Index("(company_id, create_date)")

    @api.model
    def _is_saving(self):
        """Everything that saves can be turned off, to compare."""
        return not self.env["ir.config_parameter"].sudo().get_bool(PARAM_NO_SAVING)

    @api.model
    def _note(self, kind, **values):
        company = values.pop("company_id", None) or self.env.company.id
        if self.env.cr.readonly:
            # Odoo is only letting it look: looking goes first.
            return self.browse()
        return self.sudo().create({"kind": kind, "company_id": company, **values})

    @api.model
    def _note_answer(self, provider, used, **values):
        price = self.env["skillforge.price"]._of(provider.model)
        cost = used["cost"]
        if cost is None and price:
            cost = price._cost(used)
        return self._note(
            "answer",
            source=provider.host,
            model=provider.model,
            cost=cost or 0,
            priced=cost is not None,
            saved=price._saved(used) if price else 0,
            **{name: used[name] for name in ("fresh", "reused", "stored", "output")},
            **values,
        )

    @api.model
    def _note_data(self, source, full, sent, **values):
        return self._note("data", source=source, full=full, sent=sent, **values)

    # The limit

    @api.model
    def _month_start(self):
        return fields.Datetime.to_datetime(fields.Date.context_today(self).replace(day=1))

    @api.model
    def _month_cost(self):
        found = self.sudo()._read_group(
            [("company_id", "=", self.env.company.id), ("create_date", ">=", self._month_start())],
            [], ["cost:sum"],
        )
        return found[0][0] or 0

    @api.model
    def _limit(self):
        return self.env["ir.config_parameter"].sudo().get_float(PARAM_LIMIT)

    @api.model
    def _is_over(self):
        limit = self._limit()
        return limit > 0 and self._month_cost() >= limit

    # What the screen tells

    @api.model
    def _sum_up(self, start, end=None):
        """The figures of some days. Each one comes from what was written down."""
        domain = [("company_id", "=", self.env.company.id), ("create_date", ">=", start)]
        if end:
            domain.append(("create_date", "<", end))
        rows = self.sudo()._read_group(
            domain, ["kind", "level", "priced"], ["__count", *(f"{name}:sum" for name in SUMS)]
        )
        told = dict.fromkeys(SUMS, 0)
        told |= {"answers": 0, "quick": 0, "leveled": 0, "unpriced": 0, "kept": 0, "saved_kept": 0}
        for kind, level, priced, count, *sums in rows:
            by_name = dict(zip(SUMS, sums, strict=True))
            if kind == "kept":
                told["kept"] += count
                told["saved_kept"] += by_name["saved"] or 0
                continue
            for name, value in by_name.items():
                told[name] += value or 0
            if kind == "answer":
                told["answers"] += count
                told["quick"] += count if level == "quick" else 0
                told["leveled"] += count if level else 0
                told["unpriced"] += 0 if priced else count
        return told

    @api.model
    def screen_data(self):
        if not self.env.user.has_group(MANAGER):
            raise AccessError(self.env._("Only the managers of SkillForge can see this."))
        Skill = self.env["skillforge.skill"]
        Skill._count(self.env.company)
        start = self._month_start()
        months = [start - relativedelta(months=back) for back in range(6)]
        history = [
            {
                "month": fields.Date.to_string(month),
                **self._sum_up(month, month + relativedelta(months=1)),
            }
            for month in months
        ]
        params = self.env["ir.config_parameter"].sudo()
        model = params.get_str("skillforge.ai_model")
        first = self.sudo().search_count([("company_id", "=", self.env.company.id)], limit=1)
        return {
            "skills": Skill.search_count([("company_id", "=", self.env.company.id)]),
            "losing": Skill.search_count([("company_id", "=", self.env.company.id), ("saved", "<", 0)]),
            "now": history[0],
            "history": [month for month in history if month["answers"] or month["kept"] or month["full"] or month["changes"]],
            "limit": self._limit(),
            "warn": self._limit() * WARN_AT,
            "model": model,
            "quick": params.get_str("skillforge.ai_quick_model"),
            "priced": bool(self.env["skillforge.price"]._of(model)),
            "saving": self._is_saving(),
            "empty": not first,
            "admin": self.env.user.has_group("base.group_system"),
            "questions": self.env["skillforge.question"].sudo().search_count(
                [("company_id", "=", self.env.company.id)]
            ),
        }

    @api.autovacuum
    def _gc_usage(self):
        old = fields.Datetime.now() - relativedelta(months=KEPT_MONTHS)
        self.sudo().search([("create_date", "<", old)]).unlink()
