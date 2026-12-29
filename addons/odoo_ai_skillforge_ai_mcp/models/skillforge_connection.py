# Copyright 2026 jairogelpi

from odoo import api, models

# The document with which each app says who it is.
KNOWN = {
    "Claude": "https://claude.ai/oauth/mcp-oauth-client-metadata",
    "Claude Code": "https://claude.ai/oauth/claude-code-client-metadata",
    "ChatGPT": "https://chatgpt.com/oauth/client.json",
}


class SkillforgeConnection(models.Model):
    _inherit = "skillforge.connection"

    @api.model
    def screen_data(self):
        """Odoo Enterprise has a door of its own, and the apps that it lets in go through it. The
        others, like Codex, go through ours."""
        params = self.env["ir.config_parameter"].sudo()
        allowed = params.get_str("cimd_allowed_urls").split()
        return {
            **super().screen_data(),
            "native_address": f"{params.get_str('web.base.url')}/mcp",
            "native_apps": [name for name, url in KNOWN.items() if url in allowed],
        }
