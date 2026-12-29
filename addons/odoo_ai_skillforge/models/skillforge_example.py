# Copyright 2026 jairogelpi

from datetime import timedelta

from odoo import api, fields, models


class SkillforgeExample(models.AbstractModel):
    """What the app looks like after some days of work, in an invented shop.

    It is only told: it touches no document, and it goes away with one click.
    """

    _name = "skillforge.example"
    _description = "SkillForge: Example"

    @api.model
    def _is_loaded(self):
        operations = self.env["skillforge.operation"].sudo()
        return bool(operations.search_count([("example", "=", True)], limit=1))

    @api.model
    def _told(self):
        _ = self.env._
        sale, line = _("Sales Order"), _("Sales Order Line")

        def change(document, name, label, was, to, kind="change"):
            return {
                "kind": kind,
                "model": document,
                "res_model": "res.partner",
                "name": name,
                "fields": [{"label": label, "from": was, "to": to}],
            }

        def rule(name, why, label, value, outcome="ask"):
            facts = [{"what": "", "label": label, "value": value}]
            return [{"rule": 0, "name": name, "why": why, "outcome": outcome, "facts": facts,
                     "deciders": [], "who": self.env.user.name}]

        discounts = rule(
            _("Discounts above 15 %"), _("A big discount eats the profit of the sale."),
            _("Discount"), "25,00",
        )
        return [
            {
                "name": _("Change: EXAMPLE-1042, Oak table"),
                "source": "Claude",
                "state": "waiting",
                "hours": 0,
                "effects": [change(line, _("EXAMPLE-1042, Oak table"), _("Discount"), "0,00", "25,00")],
                "rules": discounts,
            },
            {
                "name": _("Create: Reminder for Taller Norte"),
                "source": _("Assistant"),
                "state": "waiting",
                "hours": 1,
                "effects": [change(_("Activity"), _("Call Taller Norte"), _("Due Date"), "", _("Tomorrow"), "add")],
                "rules": [],
            },
            {
                "name": _("Change: EXAMPLE-1038"),
                "source": "ChatGPT",
                "state": "done",
                "hours": 5,
                "effects": [change(sale, "EXAMPLE-1038", _("Expiration"), _("Friday"), _("In two weeks"))],
                "rules": [],
            },
            {
                "name": _("Delete contacts: Flores Ibáñez"),
                "source": "Claude",
                "state": "blocked",
                "hours": 26,
                "effects": [change(_("Contact"), "Flores Ibáñez", _("Name"), "", "Flores Ibáñez", "remove")],
                "rules": rule(
                    _("Delete contacts"),
                    _("What is deleted cannot be recovered. Archiving can be undone."),
                    _("Name"), "Flores Ibáñez", "block",
                ),
            },
            {
                "name": _("Change: EXAMPLE-1031, Lamp"),
                "source": "Codex",
                "state": "refused",
                "hours": 50,
                "answer": _("This customer already has a special price."),
                "effects": [change(line, _("EXAMPLE-1031, Lamp"), _("Discount"), "5,00", "25,00")],
                "rules": discounts,
            },
        ]

    @api.model
    def load(self):
        self.env["skillforge.rule"]._check_manager()
        if self._is_loaded():
            return
        now = fields.Datetime.now()
        Operation = self.env["skillforge.operation"].sudo()
        for told in reversed(self._told()):
            when = now - timedelta(hours=told.pop("hours"))
            operation = Operation.create(
                {
                    **told,
                    "example": True,
                    "user_id": self.env.uid,
                    "company_id": self.env.company.id,
                    "decided_by": self.env.uid if told["state"] == "refused" else False,
                }
            )
            operation.flush_recordset()
            self.env.cr.execute(
                "UPDATE skillforge_operation SET create_date = %s WHERE id = %s",
                [when, operation.id],
            )
            operation.invalidate_recordset(["create_date"])

    @api.model
    def remove(self):
        self.env["skillforge.rule"]._check_manager()
        self.env["skillforge.operation"].sudo().search([("example", "=", True)]).unlink()
