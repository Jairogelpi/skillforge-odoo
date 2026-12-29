# Copyright 2026 jairogelpi

import logging
import re

from markupsafe import Markup, escape

from odoo import api, models
from odoo.exceptions import UserError

from ..tools import llm_client
from .skillforge_rule import MANAGER

_logger = logging.getLogger(__name__)

PARAM_PROVIDER = "skillforge.ai_provider"
PARAM_URL = "skillforge.ai_url"
PARAM_MODEL = "skillforge.ai_model"
PARAM_KEY = "skillforge.ai_key"
PARAM_TIMEOUT = "skillforge.ai_timeout"
PARAM_MANAGERS = "skillforge.ai_managers"
DEFAULT_TIMEOUT = 120
MAX_TEXT = 24000


class SkillforgeAi(models.AbstractModel):
    """The model that the company has chosen, with its own key."""

    _name = "skillforge.ai"
    _description = "SkillForge: AI"

    @api.model
    def _available(self):
        params = self.env["ir.config_parameter"].sudo()
        return bool(params.get_str(PARAM_URL) and params.get_str(PARAM_MODEL))

    @api.model
    def _can_chat(self):
        """Whether this person can talk to the model of the company here."""
        only_managers = self.env["ir.config_parameter"].sudo().get_bool(PARAM_MANAGERS)
        allowed = not only_managers or self.env.user.has_group(MANAGER)
        return self._available() and self.env.user._is_internal() and allowed

    @api.model
    def _is_native(self):
        """Whether Odoo has an AI of its own. The add-on for Enterprise says yes."""
        return False

    @api.model
    def _provider(self):
        params = self.env["ir.config_parameter"].sudo()
        return llm_client.Provider(
            params.get_str(PARAM_URL),
            params.get_str(PARAM_MODEL),
            params.get_str(PARAM_KEY),
            params.get_int(PARAM_TIMEOUT, DEFAULT_TIMEOUT),
        )

    @api.model
    def _converse(self, instructions, messages, tools):
        if not self._can_chat():
            raise UserError(self.env._("Set up an AI in the settings of SkillForge."))
        try:
            return llm_client.converse(self._provider(), instructions, messages, tools)
        except llm_client.LlmError as err:
            _logger.warning("The AI of SkillForge did not answer: %s", err)
            raise

    @api.model
    def _complete(self, instructions, text):
        messages = [{"role": "user", "text": text[:MAX_TEXT]}]
        try:
            reply = self._converse(instructions, messages, [])
        except llm_client.LlmError as err:
            raise UserError(self.env["skillforge.chat"]._problem_text(err.problem)) from err
        if not reply["text"]:
            raise UserError(self.env["skillforge.chat"]._problem_text("answer"))
        return reply["text"]

    @api.model
    def _to_html(self, text):
        """The answer of an AI is text: whatever it writes, it cannot be HTML."""
        parts = []
        opened = None
        lines = [line for line in map(str.strip, text.splitlines()) if line]
        for i, line in enumerate(lines):
            under = lines[i + 1] if i + 1 < len(lines) else ""
            if opened == "table" and re.fullmatch(r"[|:\s-]+", line):
                continue
            if line.startswith("|") and (
                opened == "table" or re.fullmatch(r"\|[|:\s-]*-[|:\s-]*", under)
            ):
                cell = "td" if opened == "table" else "th"
                if opened != "table":
                    if opened:
                        parts.append(Markup("</%s>") % opened)
                    parts.append(Markup("<table>"))
                    opened = "table"
                cells = [self._bold(text.strip()) for text in line.strip("|").split("|")]
                parts.append(
                    Markup("<tr>%s</tr>")
                    % Markup("").join(Markup("<%s>%s</%s>") % (cell, text, cell) for text in cells)
                )
                continue
            item = re.match(r"(?:[-*]|(\d+)[.)])\s+(.*)", line)
            wanted = ("ol" if item.group(1) else "ul") if item else None
            if opened and opened != wanted:
                parts.append(Markup("</%s>") % opened)
                opened = None
            if item:
                if not opened:
                    parts.append(Markup("<%s>") % wanted)
                    opened = wanted
                parts.append(Markup("<li>%s</li>") % self._bold(item.group(2)))
            elif line.startswith("#"):
                parts.append(Markup("<h3>%s</h3>") % line.lstrip("# "))
            else:
                parts.append(Markup("<p>%s</p>") % self._bold(line))
        if opened:
            parts.append(Markup("</%s>") % opened)
        return Markup("").join(parts)

    @api.model
    def _bold(self, text):
        """The text is escaped first, so that nothing else in it can be HTML."""
        safe = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", str(escape(text)))
        return Markup(safe.replace("**", ""))
