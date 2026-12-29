# Copyright 2026 jairogelpi

import json
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools import llm_client, schema
from .skillforge_rule import MANAGER
from .skillforge_tools import INSTRUCTIONS

KEPT_DAYS = 30
MAX_STEPS = 16
MAX_ANSWER = 40000
MAX_TEXT = 20000

HERE = f"""{INSTRUCTIONS}
You talk to the person inside Odoo. Call the tools directly and never ask in writing whether to go \
on: the app shows each change to the person with buttons before it happens or, if they chose the \
automatic mode, right after.
Do what was asked with as few calls as possible, and put together in one turn the changes that \
go together. Ask only for what is missing or when it can be several things.
Write in the language of the last message of the person, in few and plain words, without technical \
names, numbers of records or the names of the tools. In Spanish, say «tú» and never «usted». \
Write names, documents and amounts in **bold**. Use a table only for three rows or more."""


class SkillforgeChat(models.Model):
    """A conversation in which an AI works in the name of a person.

    The screen asks for each step, so that the person sees what happens and can stop it.
    """

    _name = "skillforge.chat"
    _description = "SkillForge: Conversation with the AI"
    _order = "write_date desc, id desc"

    name = fields.Char(required=True)
    user_id = fields.Many2one("res.users", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    # What the model needs to go on.
    messages = fields.Json()
    # What the person sees: [{kind: me | say | look | did | change | failed, ...}]
    entries = fields.Json()
    trying = fields.Char(help="The guide that is being tried: nothing is changed.")
    steps = fields.Integer(help="How many times the AI has answered since the person spoke.")
    operation_ids = fields.One2many("skillforge.operation", "chat_id")

    # What the screen calls

    @api.model
    def screen_data(self, chat_id=None):
        chats = self.search([("company_id", "=", self.env.company.id)], limit=30)
        chat = self.browse(chat_id)._mine() if chat_id else self.browse()
        return {
            "available": self.env["skillforge.ai"]._can_chat(),
            "native": self.env["skillforge.ai"]._is_native(),
            "admin": self.env.user.has_group("base.group_system"),
            "manager": self.env.user.has_group(MANAGER),
            "mode": self.env["skillforge.operation"]._mode(),
            "chats": [{"id": other.id, "name": other.name} for other in chats],
            "chat": chat._card() if chat else None,
            "examples": self._examples(),
        }

    @api.model
    def _examples(self):
        """Things to ask, about the apps that this person uses."""
        known = [
            ("sale.order", self.env._("Which quotations have no answer yet?")),
            ("account.move", self.env._("Which customers owe us the most?")),
            ("purchase.order", self.env._("What have we ordered that has not arrived?")),
            ("crm.lead", self.env._("Which opportunities has nobody touched this month?")),
            ("res.partner", self.env._("Remind me tomorrow to call a customer")),
            ("product.template", self.env._("Which products have no cost?")),
        ]
        return [
            text
            for model, text in known
            if model in self.env and self.env[model].has_access("read")
        ][:4]

    @api.model
    def say(self, chat_id, text, trying=None):
        """The person writes. What was still waiting is left undone: they went on."""
        text = (text or "").strip()
        if not text:
            raise UserError(self.env._("Write something first."))
        if len(text) > MAX_TEXT:
            raise UserError(self.env._("The text is too long. Send it in parts."))
        if chat_id:
            chat = self.browse(chat_id)._mine()
            chat.operation_ids.filtered(lambda c: c.state == "waiting").sudo(False).action_refuse()
            chat._settle()
        else:
            chat = self.sudo().create(
                {
                    "name": text[:80],
                    "user_id": self.env.uid,
                    "company_id": self.env.company.id,
                    "messages": [],
                    "entries": [],
                    "trying": trying or False,
                }
            )
        messages = list(chat.messages or [])
        # It goes with the first message and not with the rules, which have to stay the same.
        about = "" if messages else chat._about()
        messages.append({"role": "user", "text": about + text})
        chat.write(
            {
                "messages": messages,
                "entries": [*(chat.entries or []), {"kind": "me", "text": text}],
                "steps": 0,
            }
        )
        return chat._card()

    @api.model
    def step(self, chat_id):
        """Let the AI go on: it answers, looks at something or wants to change something."""
        chat = self.browse(chat_id)._mine()
        if not chat.try_lock_for_update():
            raise UserError(self.env._("The AI is still working on this conversation."))
        chat._settle()
        if chat._is_working():
            chat._advance(self.env["skillforge.tools"].with_company(chat.company_id))
        return chat._card()

    @api.model
    def decide(self, chat_id, operation_ids, accept):
        """The person says yes or no to what the AI wants to change."""
        chat = self.browse(chat_id)._mine()
        changes = chat.operation_ids.filtered(lambda c: c.id in operation_ids).sudo(False)
        if accept:
            changes.action_accept()
        else:
            changes.action_refuse()
        chat._settle()
        return chat._card()

    @api.model
    def forget(self, chat_id):
        """What the AI did stays, and can still be undone."""
        chat = self.browse(chat_id)._mine()
        chat.operation_ids.filtered(lambda c: c.state == "waiting").sudo(False).action_refuse()
        chat.unlink()
        return True

    # How it works

    def _mine(self):
        mine = self.sudo().exists()
        if not mine or mine.user_id != self.env.user:
            raise AccessError(self.env._("This conversation belongs to another person."))
        return mine

    def _about(self):
        user = self.env.user
        lang = self.env["res.lang"]._lang_get(user.lang or "en_US").name
        return (
            f"<about>Today is {fields.Date.context_today(self)}. The person is {user.name}, "
            f"in the company {self.env.company.name}, which works in "
            f"{self.env.company.currency_id.name}. Odoo is in {lang}.{self._about_guide()}"
            "</about>\n\n"
        )

    def _about_guide(self):
        if not self.trying:
            return ""
        return f" This is a test of the guide «{self.trying}»: read it and follow it. Nothing is changed."

    def _pending_calls(self):
        """The calls that nobody has answered yet."""
        messages = self.messages or []
        last = max(
            (i for i, message in enumerate(messages) if message["role"] == "assistant"), default=None
        )
        if last is None:
            return []
        answered = {
            answer["id"]
            for message in messages[last + 1 :]
            if message["role"] == "tool"
            for answer in message["answers"]
        }
        return [call for call in messages[last]["calls"] if call["id"] not in answered]

    def _is_working(self):
        """Whether it is the turn of the AI."""
        messages = self.messages or []
        return (
            bool(messages) and messages[-1]["role"] != "assistant" and not self._pending_calls()
        )

    def _answer(self, answers):
        if not answers:
            return
        messages = list(self.messages or [])
        if messages[-1]["role"] == "tool":
            messages[-1] = {"role": "tool", "answers": [*messages[-1]["answers"], *answers]}
        else:
            messages.append({"role": "tool", "answers": answers})
        self.messages = messages

    def _settle(self):
        """Tell the AI what the person decided, once nothing waits, here or in another screen."""
        pending = self._pending_calls()
        self.invalidate_recordset(["operation_ids"])
        by_call = {change.call_id: change for change in self.operation_ids if change.call_id}
        if any(by_call[call["id"]].state == "waiting" for call in pending if call["id"] in by_call):
            return
        answers, tools = [], self.env["skillforge.tools"]
        for call in pending:
            change = by_call.get(call["id"])
            state = change.state if change else "refused"
            failed = state in ("failed", "blocked")
            if state == "done":
                content = {"status": "done", **(change.result or {})}
            elif failed:
                content = {"error": change.problem}
            elif state == "undone":
                content = {"result": "It was done and the person undid it."}
            elif state == "asked":
                content = tools._waiting_answer(change)["result"]
            else:
                content = {
                    "result": "The person said no. Nothing was changed. Do not try it again "
                    "unless they ask."
                }
            answers.append(self._to_answer(call["id"], content, failed))
        self._answer(answers)

    @api.model
    def _to_answer(self, call_id, content, failed=False):
        text = json.dumps(content, ensure_ascii=False, default=str)
        if len(text) > MAX_ANSWER:
            text = f"{text[:MAX_ANSWER]}… (cut: ask for less)"
        return {"id": call_id, "content": text, **({"failed": True} if failed else {})}

    @api.model
    def _problem_text(self, problem):
        texts = {
            "key": self.env._("The key of the AI does not work. An administrator can change it in the settings."),
            "model": self.env._("The provider does not know this model, or it cannot use tools. Choose another one in the settings."),
            "credit": self.env._("The account of the AI has run out of credit."),
            "busy": self.env._("The AI is busy. Try again in a moment."),
            "unreachable": self.env._("The AI could not be reached. Try again in a moment."),
            "refused": self.env._("The AI did not want to answer this."),
            "length": self.env._("The answer was too long. Ask for less at once."),
            "steps": self.env._("It took too many steps. Say how to go on."),
        }
        return texts.get(problem) or self.env._("The AI did not answer well. Try again.")

    def _fail(self, problem):
        self.entries = [
            *(self.entries or []),
            {
                "kind": "failed",
                "text": self._problem_text(problem),
                "retry": problem not in ("steps", "refused"),
            },
        ]

    def _advance(self, tools):
        """One answer of the AI, with everything it asks for in it."""
        if self.steps >= MAX_STEPS:
            self._fail("steps")
            # It goes on only if the person says how.
            self.messages = [*(self.messages or []), {"role": "assistant", "text": "", "calls": []}]
            return
        self.steps += 1
        specs = [
            {"name": tool.name, "description": tool.description, "input": tool.input}
            for tool in tools._allowed()
        ]
        instructions = HERE + self.env["skillforge.guide"]._tell_ai()
        try:
            reply = self.env["skillforge.ai"]._converse(instructions, self.messages, specs)
            if not reply["text"] and not reply["calls"] and reply["stop"] == "done":
                # Some models say nothing now and then: ask once more before giving up.
                reply = self.env["skillforge.ai"]._converse(instructions, self.messages, specs)
        except llm_client.LlmError as err:
            self._fail(err.problem)
            return
        if reply["stop"] == "refused" or not (reply["text"] or reply["calls"]):
            self._fail(reply["stop"])
            return
        # What was cut cannot be given back as it was.
        raw = {"raw": reply["raw"]} if reply.get("raw") and reply["stop"] == "done" else {}
        self.messages = [
            *(self.messages or []),
            {"role": "assistant", "text": reply["text"], "calls": reply["calls"], **raw},
        ]
        entries, answers = list(self.entries or []), []
        if reply["text"]:
            entries.append({"kind": "say", "text": reply["text"]})
        for call in reply["calls"]:
            tool = tools._find(call["name"])
            if self.trying and tool and not tool.reads:
                entry, outcome = self._try(tools, tool, call["input"])
                entries += entry
                answers.append(self._told(call["id"], outcome))
                continue
            outcome, operation = tools._call(
                call["name"],
                call["input"],
                source=self.env._("Assistant"),
                chat_id=self.id,
                call_id=call["id"],
            )
            if operation:
                entries.append({"kind": "operation", "id": operation.id})
            elif tool and outcome["ok"]:
                kind = "look" if tool.reads else "did"
                entries.append({"kind": kind, "text": self.env._(tool.title)})
            if operation.sudo().state != "waiting":
                answers.append(self._told(call["id"], outcome))
        self.entries = entries
        self._answer(answers)

    def _told(self, call_id, outcome):
        content = outcome["result"] if outcome["ok"] else {"error": outcome["error"]}
        return self._to_answer(call_id, content, not outcome["ok"])

    def _try(self, tools, tool, given):
        """What the AI would do. It is shown and nothing stays."""
        try:
            arguments = schema.check(tool.input, given or {})
        except schema.SchemaError as err:
            return [], {"ok": False, "error": str(err)}
        seen = tools.env["skillforge.operation"]._preview(tool, arguments)
        if not seen["outcome"]["ok"]:
            return [], seen["outcome"]
        entry = {
            "kind": "tried",
            "name": self.env._(tool.title),
            "effects": seen["effects"],
            "rules": seen["hits"],
        }
        result = {"status": "This is a test: it would work, and nothing was changed."}
        return [entry], {"ok": True, "result": result}

    def _card(self):
        self.ensure_one()
        self.invalidate_recordset(["operation_ids"])
        cards = {card["id"]: card for card in self.operation_ids._cards()}
        entries = []
        for entry in self.entries or []:
            if entry["kind"] == "say":
                entry = {"kind": "say", "html": str(self.env["skillforge.ai"]._to_html(entry["text"]))}
            elif entry["kind"] == "operation":
                if entry["id"] not in cards:
                    continue
                entry = {"kind": "operation", "operation": cards[entry["id"]]}
            entries.append(entry)
        return {
            "id": self.id,
            "name": self.name,
            "trying": self.trying or "",
            "entries": entries,
            "working": self._is_working(),
            "waiting": [c.id for c in self.operation_ids.sorted("id") if c.state == "waiting"],
        }

    @api.autovacuum
    def _gc_chats(self):
        self.sudo().search(
            [("write_date", "<", fields.Datetime.now() - timedelta(days=KEPT_DAYS))]
        ).unlink()


class SkillforgeOperation(models.Model):
    _inherit = "skillforge.operation"

    chat_id = fields.Many2one("skillforge.chat", index="btree_not_null", ondelete="set null")
    call_id = fields.Char(help="The number that the model gave to what it asked for.")
