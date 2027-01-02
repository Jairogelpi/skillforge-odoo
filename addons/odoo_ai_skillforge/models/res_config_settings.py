# Copyright 2026 jairogelpi

import logging
from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..tools import llm_client
from ..tools.schema import shape
from .skillforge_ai import (
    DEFAULT_TIMEOUT,
    PARAM_KEY,
    PARAM_MANAGERS,
    PARAM_MODEL,
    PARAM_PROVIDER,
    PARAM_QUICK,
    PARAM_TIMEOUT,
    PARAM_URL,
)
from .skillforge_connection import PARAM_CLOSED
from .skillforge_operation import PARAM_STOPPED
from .skillforge_usage import PARAM_LIMIT

_logger = logging.getLogger(__name__)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    skillforge_apps_open = fields.Boolean("People can connect their own AI")
    skillforge_stopped = fields.Boolean("Stop everything that the AI changes", config_parameter=PARAM_STOPPED)
    skillforge_ai_provider = fields.Selection(
        [
            *((key, name) for key, (name, __) in llm_client.PROVIDERS.items()),
            ("other", "Another one, or your own"),
        ],
        string="Provider",
        config_parameter=PARAM_PROVIDER,
    )
    skillforge_ai_url = fields.Char(string="Address of the AI", config_parameter=PARAM_URL)
    skillforge_ai_model = fields.Char(string="Model of the AI", config_parameter=PARAM_MODEL)
    skillforge_ai_key = fields.Char(string="Key", config_parameter=PARAM_KEY)
    skillforge_ai_timeout = fields.Integer(
        string="Wait for the AI", config_parameter=PARAM_TIMEOUT, default=DEFAULT_TIMEOUT
    )
    skillforge_ai_managers = fields.Boolean(
        "Only the managers of SkillForge use it", config_parameter=PARAM_MANAGERS
    )
    skillforge_ai_quick_model = fields.Char(string="Quick model", config_parameter=PARAM_QUICK)
    skillforge_ai_limit = fields.Float(
        string="At most each month", digits=(12, 2), config_parameter=PARAM_LIMIT
    )
    skillforge_ai_price = fields.Char(string="Prices", compute="_compute_skillforge_ai_price")
    skillforge_example = fields.Boolean(compute="_compute_skillforge_example")

    def _compute_skillforge_example(self):
        self.skillforge_example = self.env["skillforge.example"]._is_loaded()

    @api.depends("skillforge_ai_model", "skillforge_ai_quick_model")
    def _compute_skillforge_ai_price(self):
        Price = self.env["skillforge.price"]
        for settings in self:
            names = {settings.skillforge_ai_model, settings.skillforge_ai_quick_model} - {False}
            missing = [name for name in sorted(names) if not Price._of(name)]
            settings.skillforge_ai_price = (
                self.env._("The price of %s is not known. Without it, the limit cannot count.", ", ".join(missing)) if missing else ""
            )

    @api.model
    def get_values(self):
        closed = self.env["ir.config_parameter"].sudo().get_bool(PARAM_CLOSED)
        return {**super().get_values(), "skillforge_apps_open": not closed}

    def set_values(self):
        super().set_values()
        self.env["ir.config_parameter"].sudo().set_bool(PARAM_CLOSED, not self.skillforge_apps_open)
        if self.skillforge_ai_provider == "openrouter" and self.skillforge_ai_price:
            # It is the list of the same provider. If it is not there now, there is a button.
            try:
                self.env["skillforge.price"].look_up()
            except UserError as err:
                _logger.info("The prices were not looked up: %s", err)

    @api.onchange("skillforge_ai_provider")
    def _onchange_skillforge_ai_provider(self):
        known = {url for __, url in llm_client.PROVIDERS.values()}
        if self.skillforge_ai_provider in llm_client.PROVIDERS:
            url = llm_client.PROVIDERS[self.skillforge_ai_provider][1]
        elif self.skillforge_ai_provider:
            url = False if self.skillforge_ai_url in known else self.skillforge_ai_url
        else:
            url = False
        if url != self.skillforge_ai_url:
            # The key of one provider never goes to another.
            self.update(
                {
                    "skillforge_ai_url": url,
                    "skillforge_ai_key": False,
                    "skillforge_ai_model": False,
                    "skillforge_ai_quick_model": False,
                }
            )

    def action_skillforge_try_ai(self):
        """Ask the model something short, with what is written in the screen."""
        self.ensure_one()
        if not self.skillforge_ai_url or not self.skillforge_ai_model:
            raise UserError(self.env._("Write the address and the model first."))
        tool = {"name": "say_hello", "description": "Say hello", "input": shape()}
        for model in filter(None, (self.skillforge_ai_model, self.skillforge_ai_quick_model)):
            provider = llm_client.Provider(
                self.skillforge_ai_url, model, self.skillforge_ai_key or "", 60
            )
            try:
                llm_client.converse(
                    provider, "Use the tool.", [{"role": "user", "text": "Say hello"}], [tool]
                )
            except llm_client.LlmError as err:
                problem = self.env["skillforge.chat"]._problem_text(err.problem)
                raise UserError(f"{model}: {problem}") from err
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": "success", "message": self.env._("The AI answers.")},
        }

    def action_skillforge_example(self):
        """Put the example in, or take it away."""
        Example = self.env["skillforge.example"]
        Example.remove() if Example._is_loaded() else Example.load()
        return self.env["ir.actions.client"]._for_xml_id("odoo_ai_skillforge.home_action")

    @api.constrains("skillforge_ai_url")
    def _check_skillforge_ai_url(self):
        for settings in self.filtered("skillforge_ai_url"):
            url = urlsplit(settings.skillforge_ai_url)
            if url.scheme not in ("http", "https") or not url.hostname:
                raise ValidationError(self.env._("The address of the AI has to start with http."))

    @api.constrains("skillforge_ai_limit")
    def _check_skillforge_ai_limit(self):
        if any(settings.skillforge_ai_limit < 0 for settings in self):
            raise ValidationError(self.env._("The limit cannot be below zero."))

    @api.constrains("skillforge_ai_timeout")
    def _check_skillforge_ai_timeout(self):
        if any(settings.skillforge_ai_timeout < 1 for settings in self):
            raise ValidationError(self.env._("The seconds have to be more than zero."))
