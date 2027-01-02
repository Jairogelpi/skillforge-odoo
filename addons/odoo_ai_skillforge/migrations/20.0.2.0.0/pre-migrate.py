# Copyright 2026 jairogelpi
from odoo import SUPERUSER_ID, api

OLD = ("odoo_ai_skillforge", "odoo_ai_skillforge_enterprise")


def migrate(cr, version):
    """The first version was another product. Its screens ask for fields that are gone, and would stop the update."""
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False, "_force_unlink": True})
    for model in ("ir.ui.menu", "ir.cron", "ir.actions.act_window", "ir.actions.client", "ir.actions.server", "ir.ui.view"):
        known = env["ir.model.data"].search([("module", "in", OLD), ("model", "=", model)], order="id desc")
        env[model].browse(known.mapped("res_id")).exists().unlink()
        known.exists().unlink()
    cr.execute("UPDATE ir_module_module SET state = 'uninstalled' WHERE name = %s", [OLD[1]])
