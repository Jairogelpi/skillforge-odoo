# Copyright 2026 jairogelpi

from odoo import models


class AiMcpRequestDispatcher(models.AbstractModel):
    _inherit = "ai.mcp.request.dispatcher"

    def _mcp_dispatch(self, mcp_request):
        """An app does not say the language of the person, who reads later what it wanted to do."""
        if mcp_request.get("method") == "tools/call" and self.env.user.lang:
            self = self.with_context(lang=self.env.user.lang)
        return super(AiMcpRequestDispatcher, self)._mcp_dispatch(mcp_request)
