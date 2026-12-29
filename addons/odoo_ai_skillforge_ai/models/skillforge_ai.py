# Copyright 2026 jairogelpi

import logging

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SkillforgeAi(models.AbstractModel):
    _inherit = "skillforge.ai"

    @api.model
    def _is_native(self):
        """The AI of Odoo, unless the company wrote the key of another one."""
        return not super()._available()

    @api.model
    def _available(self):
        return True

    @api.model
    def _can_chat(self):
        # To talk to the AI of Odoo there is already a place: its own chat.
        return not self._is_native() and super()._can_chat()

    @api.model
    def _complete(self, instructions, text):
        if not self._is_native():
            return super()._complete(instructions, text)
        # The text goes without tools: nothing written in it can make the AI act.
        message = [{"type": "text", "text": text[:24000]}]
        try:
            parts = self.env["ai.session"].sudo()._get_direct_response(instructions, message, timeout=120)
        except UserError:
            raise
        except Exception as err:
            _logger.warning("The AI of Odoo did not answer: %s", type(err).__name__)
            raise UserError(self.env["skillforge.chat"]._problem_text("answer")) from err
        said = [p["text"] for p in parts or [] if p.get("type") == "text" and p.get("text")]
        answer = "\n".join(said).strip()
        if not answer:
            raise UserError(self.env["skillforge.chat"]._problem_text("answer"))
        return answer
