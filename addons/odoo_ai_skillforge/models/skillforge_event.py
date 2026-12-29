# Copyright 2026 jairogelpi

import hashlib
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

PARAM_LAST = "skillforge.last_seal"


class SkillforgeEvent(models.Model):
    """One step of an operation. Nobody changes it: each seal depends on the ones before."""

    _name = "skillforge.event"
    _description = "SkillForge: Step of the history"
    _order = "id desc"

    operation_id = fields.Many2one("skillforge.operation", index=True, ondelete="restrict")
    kind = fields.Selection(
        [
            ("asked", "Asked for"),
            ("sent", "Sent to whoever decides"),
            ("changed", "Shown again, because something had changed"),
            ("allowed", "Said yes"),
            ("refused", "Said no"),
            ("blocked", "Stopped by a rule"),
            ("done", "Done"),
            ("failed", "It did not work"),
            ("undone", "Undone"),
        ],
        required=True,
    )
    user_id = fields.Many2one("res.users", ondelete="restrict")
    company_id = fields.Many2one("res.company", ondelete="restrict")
    content = fields.Json()
    seal = fields.Char(readonly=True, index="btree_not_null")

    def write(self, vals):
        if set(vals) - {"seal"} or any(self.mapped("seal")):
            raise UserError(self.env._("The history cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        if any(self.mapped("seal")):
            raise UserError(self.env._("The history cannot be deleted."))

    def _seal_with(self, earlier):
        self.ensure_one()
        text = json.dumps(
            [
                earlier,
                self.id,
                self.operation_id.id,
                self.kind,
                self.user_id.id,
                self.company_id.id,
                fields.Datetime.to_string(self.create_date),
                self.content,
            ],
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(text.encode()).hexdigest()

    @api.model
    def _seal_all(self):
        """One at a time and in order. Only the scheduled task and the check do it."""
        params = self.env["ir.config_parameter"].sudo()
        last = params.get_str(PARAM_LAST) or ""
        fresh = self.sudo().search([("seal", "=", False)], order="id")
        for event in fresh:
            last = event.seal = event._seal_with(last)
        if fresh:
            params.set_str(PARAM_LAST, last)

    @api.model
    def _check(self):
        """Return how many steps are right and the first one that somebody has touched."""
        self.env.flush_all()
        self.invalidate_model()
        last, count = "", 0
        for event in self.sudo().search([("seal", "!=", False)], order="id"):
            if event.seal != event._seal_with(last):
                return count, event
            last, count = event.seal, count + 1
        missing = last != (self.env["ir.config_parameter"].sudo().get_str(PARAM_LAST) or "")
        return count, missing or None

    @api.model
    def action_check(self):
        self.env["skillforge.rule"]._check_manager()
        self._seal_all()
        count, wrong = self._check()
        if not wrong:
            text = self.env._("All right: nobody has touched the %s steps of the history.", count)
        elif wrong is True:
            text = self.env._("The last steps of the history are missing.")
        else:
            text = self.env._(
                "Somebody touched the history from outside SkillForge. The first wrong step is "
                "the one of %(date)s, about «%(what)s».",
                date=fields.Datetime.to_string(wrong.create_date),
                what=(wrong.content or {}).get("what", ""),
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"message": text, "type": "danger" if wrong else "success", "sticky": bool(wrong)},
        }
