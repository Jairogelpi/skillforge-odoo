# Copyright 2026 jairogelpi

import copy
import json

from odoo import Command, api, models
from odoo.exceptions import UserError
from odoo.tools import LazyTranslate

from odoo.addons.odoo_ai_skillforge.tools import compact
from odoo.addons.odoo_ai_skillforge.tools.ai_tool import Tool

_lt = LazyTranslate(__name__)

PREFIX = "skillforge_"
# The AI of Odoo already knows how to do this, and SkillForge looks at it as well.
KNOWN = {"find_documents", "describe_document", "search", "summarize", "update"}
NATIVE = Tool("odoo_ai", _lt("AI of Odoo"), "A tool of the AI of Odoo.", hidden=True)
MAX_GUIDES = 6000
HERE = """# Skill: SkillForge

Press the buttons of a document (confirm, post, validate, cancel), archive, delete, leave notes \
and reminders, read the guides and the rules of the company, and undo what an AI did.
Open the record first with skillforge_read: it says which buttons there are now. Never change the \
state of a document by writing on it when there is a button for it.
A document with lines (a quotation, an order, an invoice) is created whole with skillforge_create, \
so that the person sees it and says yes once."""
# What the AI of Odoo has to know to choose between its tool and ours.
MORE = {
    "create": "Create one document together with its lines: a quotation, an order, an invoice. "
    "create_records cannot add lines and would leave the document empty, so use this one "
    "whenever there are lines."
}
COMPANY = """The company has decided, in SkillForge, how an AI works here.
Something is done only when a tool has said so. When the answer of a tool says "waiting", nothing \
has changed yet: say who has to say yes, and do not try it another way.
When a rule stops you, say which one and why, and do not look for a way around it.
A guide says how this company works. Before you prepare anything, see which guides are about it and \
do everything they say. When a guide asks for something the person did not mention, such as one more \
line, look for it in Odoo and add it.
""" + compact.HOW_TO_READ
# What the AI of Odoo understands of a schema. The rest is checked in SkillForge anyway.
KEPT = ("type", "description", "enum", "minimum", "maxLength", "properties", "required", "items")


def native_schema(schema):
    """The same schema, in the words that the AI of Odoo accepts."""
    kept = {key: value for key, value in schema.items() if key in KEPT}
    if schema.get("additionalProperties"):
        # It drops the keys that it does not know beforehand, so they travel as text.
        return {"type": "string", "description": f"{schema['description']}. Write it as JSON."}
    if "items" in kept:
        kept["items"] = native_schema(kept["items"])
    if kept.get("type") == "object":
        kept["properties"] = {
            name: native_schema(value) for name, value in kept.get("properties", {}).items()
        }
        kept.setdefault("required", [])
    return kept


class SkillforgeTools(models.AbstractModel):
    _inherit = "skillforge.tools"

    @api.model
    def _by_name(self):
        return {**super()._by_name(), NATIVE.name: NATIVE}

    @api.model
    def _perform(self, tool, arguments):
        if tool.name == NATIVE.name:
            return self._use_native(arguments)
        return super()._perform(tool, arguments)

    @api.model
    def _use_native(self, args):
        """Use a tool of Odoo again, exactly as its AI asked for it."""
        action = self.env["ir.actions.server"].sudo().browse(args["action"]).exists()
        if not action:
            raise UserError(self.env._("There is no such tool."))
        said = {**copy.deepcopy(args["said"]), "tool_request_confirmed": True}
        action = action.with_context(**args["context"])
        record = self.env[args["model"]].with_context(**args["context"]).browse(args["ids"])
        result = action._ai_tool_run(record, copy.deepcopy(args["arguments"]), said)
        if said.get("user_input_request"):
            raise UserError(self.env._("The AI of Odoo has a question first. Ask it again."))
        return {"native": json.loads(json.dumps(result, default=str))}

    @api.model
    def _about_the_company(self):
        """The rules of the game and the guides, for an AI that is not ours."""
        guides = self.env["skillforge.guide"]._for_ai()
        parts = [COMPANY]
        size = 0
        for guide in guides:
            size += len(guide.text or "")
            text = guide.text if size <= MAX_GUIDES else "Read it with skillforge_read_guide."
            parts.append(f"## Guide of the company: {guide.name}\nWhen: {guide.when or '-'}\n{text}")
        return "\n\n".join(parts)

    @api.model
    def _sync_native(self):
        """Give the AI of Odoo the tools that it does not have: one action for each."""
        actions = self.env["ir.actions.server"].sudo().with_context(lang="en_US")
        langs = [code for code, __ in self.env["res.lang"].get_installed() if code != "en_US"]
        in_mcp = "use_in_mcp" in actions._fields
        tools = [tool for tool in self._tools() if tool.name not in KNOWN]
        data = []
        for tool in tools:
            xml_id = f"odoo_ai_skillforge_ai.ai_tool_{tool.name}"
            title = self.with_context(lang="en_US").env._(tool.title)
            values = {
                "name": f"SkillForge: {title}",
                "model_id": self.env.ref("odoo_ai_skillforge.model_skillforge_tools").id,
                # Each tool checks what the person may do. Odoo only checks that it is a colleague.
                "group_ids": [Command.set(self.env.ref("base.group_user").ids)],
                "state": "code",
                "code": "# SkillForge runs it: see skillforge_tool.",
                "skillforge_tool": tool.name,
                "ai_tool_name": PREFIX + tool.name,
                "ai_tool_thinking_text": title,
                "ai_tool_description": MORE.get(tool.name, tool.description),
                "ai_tool_schema": json.dumps(native_schema(tool.input)),
            }
            if in_mcp:
                values["is_readonly"] = bool(tool.reads)
            if not self.env.ref(xml_id, raise_if_not_found=False):
                # Afterwards, whoever administers Odoo decides.
                values["use_in_ai"] = True
                if in_mcp:
                    values["use_in_mcp"] = True
            data.append({"xml_id": xml_id, "values": values, "noupdate": False})
        records = actions._load_records(data)
        for lang in langs:
            said = self.with_context(lang=lang).env._
            for tool, record in zip(tools, records.with_context(lang=lang), strict=True):
                record.ai_tool_thinking_text = said(tool.title)
        self.env.ref("odoo_ai_skillforge_ai.ai_skill_skillforge").write(
            {"instructions": HERE, "tool_ids": [Command.set(records.filtered("use_in_ai").ids)]}
        )
