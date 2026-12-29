# Copyright 2026 jairogelpi

from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    skillforge_mode = fields.Selection(
        [("manual", "Ask me first"), ("auto", "Automatic")],
        string="Changes of the AI",
        default="manual",
        groups="base.group_system",
    )
    skillforge_robot = fields.Boolean(
        "An AI or another program works with this user",
        groups="base.group_system",
        help="The rules for the AI apply to everything that it does.",
    )
