# Copyright 2026 jairogelpi

from odoo import api, models
from odoo.http import request
from odoo.tools import SQL


class SkillforgeOperation(models.Model):
    _inherit = "skillforge.operation"

    @api.model
    def _native_source(self):
        """What comes in through the connector of Odoo is an app of the person."""
        if request and request.httprequest.path.rstrip("/") == "/mcp":
            return self._connected_app() or self.env._("Connected app")
        return super()._native_source()

    @api.model
    def _connected_app(self):
        """The name of the app that is asking. Odoo has already checked its key: here it is only
        used to find the name that Odoo gave it."""
        __, __, key = request.httprequest.headers.get("Authorization", "").partition(" ")
        found = self.env.execute_query(
            SQL(
                "SELECT name FROM res_users_apikeys"
                " WHERE index = %s AND user_id = %s AND scope = 'mcp' LIMIT 1",
                key.strip()[:8],
                self.env.uid,
            )
        )
        return found[0][0] if found else None
