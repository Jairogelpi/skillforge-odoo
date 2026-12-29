# Copyright 2026 jairogelpi

from odoo import models


class AiAgent(models.Model):
    _inherit = "ai.agent"

    def _get_instructions(self, extra_instructions=None, restrict_to_resources_override=None):
        """What the company has decided is in front of every AI of Odoo that works for a colleague."""
        if self.env.user._is_internal():
            ours = self.env["skillforge.tools"]._about_the_company()
            extra_instructions = "\n\n".join(filter(None, [extra_instructions, ours]))
        return super()._get_instructions(extra_instructions, restrict_to_resources_override)
