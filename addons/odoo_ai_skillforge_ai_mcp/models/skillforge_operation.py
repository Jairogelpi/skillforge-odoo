# Copyright 2026 jairogelpi

from odoo import api, models
from odoo.http import request


class SkillforgeOperation(models.Model):
    _inherit = "skillforge.operation"

    @api.model
    def _native_source(self):
        """What comes in through the connector of Odoo is an app of the person."""
        if request and request.httprequest.path.rstrip("/") == "/mcp":
            return self.env._("Connected app")
        return super()._native_source()
