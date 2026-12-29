# Copyright 2026 jairogelpi

from odoo import models


class AiTool(models.AbstractModel):
    _inherit = "ai.tool"

    def _ai_tool_mcp_retrieve_initial_context(self):
        """An app reads this first: what the company has decided goes with it."""
        about = self.env["skillforge.tools"]._about_the_company()
        return f"{super()._ai_tool_mcp_retrieve_initial_context()}\n\n<company>\n{about}\n</company>"
