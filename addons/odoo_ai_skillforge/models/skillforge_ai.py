# Copyright 2026 jairogelpi

import hashlib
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
PARAM_QUICK = "skillforge.ai_quick_model"
# The models that do not let anybody choose how much they think.
PARAM_FIXED_EFFORT = "skillforge.ai_fixed_effort"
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
    def _provider(self, level="main", chat=None):
        """The model that is going to answer. The quick one, or the main one thinking less, goes
        first; the main one goes on when it is needed."""
        params = self.env["ir.config_parameter"].sudo()
        saving = self.env["skillforge.usage"]._is_saving()
        model, effort = params.get_str(PARAM_MODEL), ""
        if saving and level == "quick":
            quick = params.get_str(PARAM_QUICK)
            if quick:
                model = quick
            elif model not in params.get_str(PARAM_FIXED_EFFORT).split(","):
                effort = "low"
        return llm_client.Provider(
            params.get_str(PARAM_URL),
            model,
            params.get_str(PARAM_KEY),
            params.get_int(PARAM_TIMEOUT, DEFAULT_TIMEOUT),
            effort=effort,
            session=self._session_of(chat) if chat else "",
            reuse=saving,
        )

    @api.model
    def _session_of(self, chat):
        """It tells the provider that it is the same conversation, and nothing else."""
        secret = self.env["ir.config_parameter"].sudo().get_str("database.uuid")
        return hashlib.sha256(f"{secret}-{chat.id}".encode()).hexdigest()[:32]

    @api.model
    def _converse(self, instructions, messages, tools, level="main", chat=None):
        if not self._can_chat():
            raise UserError(self.env._("Set up an AI in the settings of SkillForge."))
        Usage = self.env["skillforge.usage"]
        if Usage._is_over():
            raise llm_client.LlmError("the limit of the month", "limit")
        provider = self._provider(level, chat)
        try:
            reply = llm_client.converse(provider, instructions, messages, tools)
        except llm_client.LlmError as err:
            _logger.warning("The AI of SkillForge did not answer: %s", err)
            raise
        if provider.effort and reply.get("effort") == "":
            self._remember_fixed_effort(provider.model)
        if reply.get("usage"):
            origin = {"chat_id": chat.id, "turn": chat.turn} if chat else {}
            Usage._note_answer(provider, reply["usage"], level=level, **origin)
        return reply

    @api.model
    def _remember_fixed_effort(self, model):
        params = self.env["ir.config_parameter"].sudo()
        known = [name for name in params.get_str(PARAM_FIXED_EFFORT).split(",") if name]
        params.set_str(PARAM_FIXED_EFFORT, ",".join([*known, model][-20:]))

    @api.model
    def _complete(self, instructions, text):
        messages = [{"role": "user", "text": text[:MAX_TEXT]}]
        try:
            reply = self._converse(instructions, messages, [], level="quick")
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
