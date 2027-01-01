# Copyright 2026 jairogelpi

import json

from markupsafe import escape

from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.ai.utils.ai_utils import make_confirmation_request_preview
from odoo.addons.odoo_ai_skillforge.tools import fence
from odoo.addons.odoo_ai_skillforge.tools.acting import acting_of


class IrActionsServer(models.Model):
    _inherit = "ir.actions.server"

    skillforge_tool = fields.Char(readonly=True, copy=False)

    def _ai_tool_run(self, record, arguments, tools_context):
        """Everything that the AI of Odoo does goes through here: its chat, its agents and the
        apps that are connected to it."""
        self.ensure_one()
        said = tools_context if tools_context is not None else {}
        if self.skillforge_tool:
            return self._skillforge_shorten(self._skillforge_use(arguments, said))
        if acting_of(self.env):
            # It is part of something that is already being looked at.
            return super()._ai_tool_run(record, arguments, said)
        Operation = self.env(su=False)["skillforge.operation"]
        return self._skillforge_shorten(
            Operation._look_at_native(self, record, arguments, said, super()._ai_tool_run)
        )

    def _skillforge_shorten(self, result):
        """The same data with fewer letters, also when the tool is one of Odoo."""
        if not isinstance(result, dict):
            return result
        tools = self.env(su=False)["skillforge.tools"]
        source = tools.env["skillforge.operation"]._native_source()
        in_chat = "response" in result
        content = result["response"] if in_chat else result
        if not isinstance(content, dict):
            return result
        shorter = json.loads(tools._hand_over(content, source))
        return {**result, "response": shorter} if in_chat else shorter

    def _skillforge_use(self, arguments, said):
        """A tool of SkillForge. In the chat, the person sees it there and says yes there."""
        tools = self.env(su=False)["skillforge.tools"]
        Operation = tools.env["skillforge.operation"]
        # What was not said arrives empty.
        arguments = {key: value for key, value in (arguments or {}).items() if value is not None}
        tool = tools._find(self.skillforge_tool)
        review = tool and not tool.reads and fence.sensitive(tool.name, arguments)
        yes = {}
        # Procedures always wait in the persistent review queue, even with auto-confirm.
        if tool and tool.name not in ("procedure", "flow") and Operation._in_chat(said) and not tool.reads and not tool.unlogged:
            confirmed, seen = Operation._heard(said)
            if not confirmed:
                try:
                    shown, __ = Operation._show_in_chat(tool, arguments, always=review)
                except UserError:
                    shown = None
                if shown:
                    said["user_input_request"] = make_confirmation_request_preview(tools.env, shown)
                    return None
            yes = {"confirmed": confirmed and (seen or not review), "seen": seen}
        if tool and tool.unlogged and Operation._in_chat(said):
            confirmed, seen = Operation._heard(said)
            number = arguments.get("operation")
            if not confirmed and type(number) is int:
                change = Operation.search([("id", "=", number)], limit=1)
                if change and change._can_undo():
                    body = escape(tools.env._("Undo")) + " · " + escape(change.name)
                    said["user_input_request"] = make_confirmation_request_preview(tools.env, body)
                    return None
            review = not seen
        if review:
            yes["from_data"] = {"observations": {}}
        outcome, operation = tools._call(
            self.skillforge_tool, arguments, source=Operation._native_source(), **yes
        )
        if operation.sudo().state in ("waiting", "asked"):
            outcome = None
        return Operation._tell_native(
            outcome, operation, said, lambda done: json.loads(json.dumps(done, default=str))
        )
