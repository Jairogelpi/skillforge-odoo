# Copyright 2026 jairogelpi

import copy
import json

from odoo import SUPERUSER_ID, api, models

from odoo.addons.ai.utils.ai_utils import make_confirmation_request_preview
from odoo.addons.odoo_ai_skillforge.models.skillforge_operation import RehearsalError
from odoo.addons.odoo_ai_skillforge.tools import fence, values
from odoo.addons.odoo_ai_skillforge.tools.acting import Acting, working

from .skillforge_tools import NATIVE

ACTIVE = ("active_model", "active_id", "active_ids")
WITHOUT_LINES = (
    "This would create the document without its lines, and they cannot be added until somebody "
    "says yes to it. Create it whole, with its lines, with skillforge_create."
)


class SkillforgeOperation(models.Model):
    _inherit = "skillforge.operation"

    @api.model
    def _native_source(self):
        return self.env._("AI of Odoo")

    # A tool of Odoo

    @api.model
    def _seen_values(self, tool, seen):
        """In the history, what the AI of Odoo does is called like what the others do."""
        if tool == NATIVE:
            kinds = {row["kind"] for row in seen["rows"]}
            same = kinds.pop() if len(kinds) == 1 else "changed"
            name = {"created": "create", "deleted": "delete"}.get(same, "update")
            tool = self.env["skillforge.tools"]._by_name()[name]
        return super()._seen_values(tool, seen)

    @api.model
    def _look_at_native(self, action, record, arguments, said, run):
        """A tool of Odoo, used by its AI.

        It runs once with the rules looking. If nothing stops it, it stays and it is written down.
        If a rule or the person has to say something first, nothing of it stays.
        """
        before = copy.deepcopy(said)
        source = self._native_source()
        confirmed, seen = self._heard(said)
        # Only what is going to be shown is a trial: what can stay uses up its number.
        acting = Acting(
            source=source, rehearsal=True, trial=not self._goes_on([], confirmed, seen)
        )
        asked = self._native_arguments(action, record, arguments, before)
        with self._trial():
            with working(self.env, acting):
                result = run(record, arguments, said)
                self.env.flush_all()
            request = said.get("user_input_request")
            if request and request.get("type") != "confirmation":
                return result
            rows = values.seal_rows(self.env, acting.rows)
            hits = self._tell_hits(acting.hits)
            # Native tools may have arbitrary argument shapes. Inspect the observed
            # effects instead. A connected app cannot attest to a human preview.
            review = not seen and self.env.user._is_internal() and self.env.uid != SUPERUSER_ID and (
                len(rows) > 1 or any(
                    row["kind"] != "changed" or fence.sensitive(
                        "update", {"ids": [row["id"]], "values": row["after"]}
                    ) for row in rows
                )
            )
            if not request:
                if not rows and not hits:
                    return result
                if not review and self._goes_on(hits, confirmed, seen):
                    shown = {
                        "rows": rows,
                        "effects": values.tell_rows(self.env, rows[:50]),
                        "signature": self._signature(rows),
                        "hits": hits,
                    }
                    operation = self._start(
                        "done",
                        tool=NATIVE.name,
                        source=source,
                        arguments=asked,
                        **self._seen_values(NATIVE, shown),
                    )
                    operation.sudo()._finish(NATIVE, rows, {})
                    return result
            raise RehearsalError
        said.clear()
        said.update(copy.deepcopy(before))
        if self._in_chat(said) and not confirmed:
            shown, stopped = self._show_in_chat(NATIVE, asked, always=bool(request) or review)
            if shown:
                said["user_input_request"] = make_confirmation_request_preview(self.env, shown)
                return None
            if request and not stopped:
                # It cannot be shown better than Odoo does it: ask as Odoo asks.
                said["user_input_request"] = request
                return None
        elif not self._in_chat(said) and self._lacks_lines(rows):
            return {"error": WITHOUT_LINES, "nothing_has_changed": True}
        outcome, operation = self._request(
            NATIVE, asked, confirmed=confirmed and not review, seen=seen, source=source,
            from_data={"observations": {}} if review else False,
        )
        return self._tell_native(outcome, operation, said, lambda done: done.get("native"))

    @api.model
    def _lacks_lines(self, rows):
        """Whether a document that has lines is created with none."""
        created = {row["model"] for row in rows if row["kind"] == "created"}
        return any(
            field.type == "one2many" and field.comodel_name.endswith(f"{model}.line")
            for model in created
            if not any(name.startswith(f"{model}.") for name in created)
            for field in self.env[model]._fields.values()
        )

    @api.model
    def _goes_on(self, hits, confirmed, seen):
        if any(hit["outcome"] == "block" for hit in hits):
            return False
        asks = [hit for hit in hits if hit["outcome"] == "ask"]
        if asks and not (seen and all(self.env.uid in hit["deciders"] for hit in asks)):
            return False
        # Whoever visits the website, or Odoo at night, has nobody to ask: only the rules count.
        alone = self.env.uid == SUPERUSER_ID or not self.env.user._is_internal()
        return alone or confirmed or self._mode() == "auto"

    @api.model
    def _native_arguments(self, action, record, arguments, said):
        """What it takes to use the tool again, later and by itself."""
        plain = {
            key: value
            for key, value in said.items()
            if value is None or isinstance(value, (bool, int, float, str))
        }
        return json.loads(
            json.dumps(
                {
                    "action": action.id,
                    "model": record._name if record is not None else action.sudo().model_id.model,
                    "ids": record.ids if record is not None else [],
                    "context": {key: self.env.context[key] for key in ACTIVE if key in self.env.context},
                    "arguments": arguments or {},
                    "said": {**plain, "state": {}, "result": None, "user_input_request": None},
                },
                default=str,
            )
        )

    # The chat of Odoo

    @api.model
    def _in_chat(self, said):
        return "auto_confirm" in said

    @api.model
    def _heard(self, said):
        """Whether the person said yes in the chat, and whether they had this in front of them.

        A connected app always says that they did. It cannot say it for them.
        """
        confirmed = bool(self._in_chat(said) and said.get("tool_request_confirmed"))
        # Who chose "always" in this chat has not seen this one: the rules still ask.
        return confirmed, confirmed and not said["auto_confirm"]

    @api.model
    def _show_in_chat(self, tool, arguments, always=False):
        """What the person has to look at before it happens, or nothing if they do not have to; and
        whether a rule does not allow it."""
        seen = self._preview(tool, arguments, self._native_source())
        hits = seen["hits"]
        if any(hit["outcome"] == "block" for hit in hits):
            return None, True
        if not seen["outcome"]["ok"]:
            return None, False
        mine = [h for h in hits if h["outcome"] == "ask" and self.env.uid in h["deciders"]]
        if self._mode() == "auto" and not (tool.asks or mine or always):
            return None, False
        body = self.env["ir.qweb"]._render(
            "odoo_ai_skillforge_ai.preview",
            {
                "title": self.env._("This is going to change") if tool == NATIVE else self.env._(tool.title),
                "effects": seen["effects"],
                "details": self.env["skillforge.tools"]._describe(tool, arguments),
                "rules": [hit for hit in hits if hit["outcome"] == "ask"],
                "uid": self.env.uid,
            },
        )
        return body, False

    @api.model
    def _tell_native(self, outcome, operation, said, answer):
        """What the AI of Odoo hears. An error is told and not raised: what was written down stays."""
        in_chat = self._in_chat(said)
        if operation and in_chat:
            title = self.env._("See it in SkillForge")
            said["preview_links"] = [operation._get_html_link(title=title)]
        if outcome is None:
            result = self.env["skillforge.tools"]._waiting_answer(operation)["result"]
            result["the_person_decides_here"] = f"{operation.get_base_url()}/odoo/{operation._name}/{operation.id}"
            summary = {"icon": "schedule", "text": self.env._("Waiting for an OK")}
        elif not outcome["ok"]:
            result = {"error": outcome["error"], "nothing_has_changed": True}
            summary = {"icon": "warning", "text": self.env._("It was not done")}
        else:
            return answer(outcome["result"])
        return {"response": result, "summary": summary} if in_chat else result
