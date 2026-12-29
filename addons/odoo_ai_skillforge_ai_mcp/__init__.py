# Copyright 2026 jairogelpi

from . import models


def post_init_hook(env):
    """The tools were there before the connector: offer them once. Afterwards, whoever administers
    Odoo decides which ones stay."""
    env["skillforge.tools"]._sync_native()
    actions = env["ir.actions.server"].search([("skillforge_tool", "!=", False)])
    actions.filtered("use_in_ai").use_in_mcp = True
