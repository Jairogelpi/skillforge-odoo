# Copyright 2026 jairogelpi

import re
from datetime import timedelta
from itertools import takewhile

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools import compact, fence, flow, llm_client, retell, schema, supply
from .skillforge_ai import PARAM_QUICK
from .skillforge_rule import MANAGER
from .skillforge_tools import INSTRUCTIONS

KEPT_DAYS = 30
YES = re.compile(r"(?:s[ií]|yes|ok|okay|vale|claro|correcto|exacto|adelante|hazlo|de acuerdo)(?:[ ,]+(?:s[ií]|vale|hazlo|adelante|por favor|porfa|gracias|please))*[.! ]*", re.I)
# All the 257 tasks of ERP-Bench that failed twice ran out of the first 16. It goes on only while it gets something new.
FIRST_STEPS = 16
MAX_STEPS = 60
PATIENCE = 4
MAX_ANSWER = 40000
MAX_KEPT_TEXT = 4000
MAX_TEXT = 20000
# When the quick model gives way to the main one.
MAX_WRONG = 2
MAX_QUICK_STEPS = 8
# After this, the provider has forgotten the conversation and charges all of it again.
FORGOTTEN_AFTER = timedelta(minutes=5)
FRESH_TURNS = 2
MIN_OLD = 2000
AGAIN = "That answer was not good enough. Look at it again from the start, more carefully."
# In long tasks almost everything was right and one condition was forgotten.
MIN_TO_REVIEW = 3
REVIEW = """Before you finish, go through what the person asked, condition by condition, with the limits and \
notes that you found on the way. Read again in Odoo what is there now, and check each one: amounts and \
quantities, dates and what has to come before what, references between documents, states, and what had to be \
cancelled or left alone. Correct what is not right. Then give the final answer, without telling about this check."""
# One to check everything and two more only while the figures of Odoo still do not fit.
MAX_REVIEWS = 3
MISFITS = "\n\nOdoo says that this does not fit. Correct it, unless there is a good reason, such as the least that a supplier sells:\n- "
OLD = "(Old data, left out. Ask for it again if you need it.)"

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
    observations = fields.Json()
    exposed = fields.Boolean(help="The assistant has received data from tools.")
    consulted = fields.Many2one("skillforge.guide", ondelete="set null")
    trying = fields.Char(help="The guide that is being tried: nothing is changed.")
    steps = fields.Integer(help="How many times the AI has answered since the person spoke.")
    turn = fields.Integer(help="How many times the person has spoken.")
    level = fields.Selection(
        [("quick", "Quick"), ("main", "Main")], default="quick",
        help="It starts quick. When it gets stuck, the main model goes on until the end.",
    )
    spoken_at = fields.Datetime(help="When the provider last heard this conversation.")
    usage_ids = fields.One2many("skillforge.usage", "chat_id")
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
            "questions": self.env["skillforge.question"].screen_data()["questions"][:6],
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
    def say(self, chat_id, text, trying=None, ask_ai=False):
        """The person writes. What was still waiting is left undone: they went on.

        If Odoo already knows how to answer it, no AI is asked."""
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
        chat.turn += 1
        chat.consulted = False
        chat.practice = False
        kept = self.env["skillforge.question"]
        if not (ask_ai or chat.trying) and self.env["skillforge.usage"]._is_saving():
            kept = kept._match(text)
        messages = chat._lighten()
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
        if kept:
            chat._answer_without_ai(kept)
        elif not (ask_ai or chat.trying) and self.env["skillforge.usage"]._is_saving():
            self.env["skillforge.program"]._try_chat(chat, text)
        return chat._card()

    @api.model
    def look_again(self, chat_id):
        """The answer was not good. The main model looks at it from the start."""
        chat = self.browse(chat_id)._mine()
        if chat._is_working() or chat._pending_calls():
            raise UserError(self.env._("The AI is still working on this conversation."))
        chat._go_up()
        chat.write(
            {
                "messages": [*(chat.messages or []), {"role": "user", "text": AGAIN}],
                "entries": [
                    *(chat.entries or []),
                    {"kind": "me", "text": self.env._("Look at it again, more carefully.")},
                ],
                "steps": 0,
                "turn": chat.turn + 1,
            }
        )
        return chat._card()

    @api.model
    def keep(self, chat_id, name):
        """From now on, Odoo answers this question without AI."""
        chat = self.browse(chat_id)._mine()
        calls = chat._looked_at()
        cost = sum(chat.usage_ids.filtered(lambda u: u.turn == chat.turn).mapped("cost"))
        self.env["skillforge.question"]._keep(name, calls, cost)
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

    # Spend less

    def _answer_without_ai(self, question):
        """The AI is told too, in case the person goes on talking about it."""
        try:
            with self.env.cr.savepoint():
                told = question._answer(chat_id=self.id, turn=self.turn, source=self.env._("Assistant"))
        except (UserError, AccessError, ValueError):
            # Something of the document is no longer there, or this person cannot see it.
            return
        self.exposed = True
        self.observations = fence.observe(self.observations, told["tables"], "kept")
        self.entries = [*(self.entries or []), {"kind": "kept", **told}]
        data = compact.write(told["tables"])[:MAX_KEPT_TEXT]
        text = f"(Odoo answered this from its data, without you: {data})"
        self.messages = [*(self.messages or []), {"role": "assistant", "text": text, "calls": []}]

    def _looked_at(self):
        """Where the last answer comes from: the last time that the AI looked for something."""
        messages = self.messages or []
        start = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=0)
        turn = messages[start:]
        wrong = {
            answer["id"]
            for message in turn
            if message["role"] == "tool"
            for answer in message["answers"]
            if answer.get("failed")
        }
        for message in reversed(turn):
            calls = [
                {"name": call["name"], "input": call["input"]}
                for call in message.get("calls") or []
                if call["name"] in ("search", "summarize") and call["id"] not in wrong
            ]
            if calls:
                return calls
        return []

    def _keepable(self):
        """The question that can be kept, or nothing."""
        entries = self.entries or []
        if self.trying or not entries or entries[-1]["kind"] != "say" or self._is_working():
            return ""
        last = max(i for i, entry in enumerate(entries) if entry["kind"] == "me")
        text = entries[last]["text"]
        calls = self._looked_at()
        questions = self.env["skillforge.question"]
        if any(entry["kind"] not in ("look", "say") for entry in entries[last + 1 :]):
            return ""
        try:
            ready = calls and not questions._why_not(calls) and not questions._match(text)
        except (UserError, AccessError, ValueError):
            return ""
        return text[:200] if ready else ""

    def _go_up(self):
        """From here on, the main model."""
        if self.level == "main":
            return
        self.level = "main"
        if self.env["ir.config_parameter"].sudo().get_str(PARAM_QUICK):
            # What one model thought is of no use to another.
            self.messages = self._without_thoughts(self.messages or [])

    @api.model
    def _without_thoughts(self, messages):
        return [{key: value for key, value in m.items() if key != "raw"} for m in messages]

    def _is_stuck(self):
        """The quick model is not getting there."""
        messages = self.messages or []
        start = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=0)
        wrong = sum(
            bool(answer.get("failed"))
            for message in messages[start:]
            if message["role"] == "tool"
            for answer in message["answers"]
        )
        requests = [
            [(c["name"], c["input"]) for c in m["calls"]]
            for m in messages[start:] if m.get("calls")
        ]
        repeated = len(requests) >= 2 and requests[-1] == requests[-2]
        return repeated or wrong >= MAX_WRONG or self.steps >= MAX_QUICK_STEPS

    def _to_review(self, tools):
        """What to check before something long ends, or nothing if it is already checked."""
        messages = self.messages or []
        asked = [i for i, m in enumerate(messages) if m["role"] == "user"]
        reviews = [messages[i]["text"] for i in takewhile(lambda i: messages[i]["text"].startswith(REVIEW), reversed(asked))]
        if self.trying or len(reviews) >= MAX_REVIEWS:
            return ""
        named = (tools._find(c["name"]) for m in messages[asked[-1] if asked else 0:] for c in m.get("calls") or [])
        if not reviews and sum(bool(tool and not tool.reads) for tool in named) < MIN_TO_REVIEW:
            return ""
        touched = {(row.res_model, row.res_id) for row in self.sudo().operation_ids.filtered(lambda o: o.state == "done").row_ids}
        try:
            facts = supply.misfits(tools.env, touched)
        except AccessError:
            # It is not told what it cannot see.
            facts = []
        review = REVIEW + (MISFITS + "\n- ".join(facts) if facts else "")
        return "" if reviews and (not facts or review == reviews[0]) else review

    def _gets_on(self):
        """Whether one of its last answers got something that it had not asked for before."""
        messages = self.messages or []
        start = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=0)
        failed = {a["id"] for m in messages[start:] if m["role"] == "tool" for a in m["answers"] if a.get("failed")}
        known, new = [], []
        for message in messages[start:]:
            if message["role"] == "assistant":
                fresh = [(c["name"], c["input"]) for c in message["calls"]
                         if c["id"] not in failed and (c["name"], c["input"]) not in known]
                known += fresh
                new.append(bool(fresh))
        # The final review starts to count again, and it has not had its chance yet.
        return len(new) < PATIENCE or any(new[-PATIENCE:])

    def _lighten(self):
        """The messages, without the data of long ago.

        Only when the provider has already forgotten the conversation: until then, sending the same
        again is cheaper than sending less."""
        messages = list(self.messages or [])
        now = fields.Datetime.now()
        if (
            not self.spoken_at
            or now - self.spoken_at < FORGOTTEN_AFTER
            or not self.env["skillforge.usage"]._is_saving()
        ):
            return messages
        turns = [i for i, message in enumerate(messages) if message["role"] == "user"]
        recent = turns[-FRESH_TURNS] if len(turns) >= FRESH_TURNS else 0
        old = [
            answer
            for message in messages[:recent]
            if message["role"] == "tool"
            for answer in message["answers"]
        ]
        if sum(len(answer["content"]) for answer in old) < MIN_OLD:
            return messages
        lighter = [
            {
                **message,
                "answers": [
                    {**answer, "content": OLD} if len(answer["content"]) > len(OLD) else answer
                    for answer in message["answers"]
                ],
            }
            if message["role"] == "tool"
            else message
            for message in messages[:recent]
        ]
        return self._without_thoughts([*lighter, *messages[recent:]])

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
        by_call = {}
        for change in self.operation_ids.sorted("id"):
            if change.call_id:
                by_call[change.call_id] = change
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

    def _to_answer(self, call_id, content, failed=False):
        self.exposed = True
        tool = next((call["name"] for m in reversed(self.messages) for call in m.get("calls", [])
                     if call["id"] == call_id), "result")
        self.observations = fence.observe(self.observations, content, tool)
        source = self.env._("Assistant")
        text = self.env["skillforge.tools"]._hand_over(
            content, source, chat_id=self.id, turn=self.turn, company_id=self.company_id.id
        )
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
            "limit": self.env._("The AI has reached the limit of the month. A manager can raise it in the settings."),
            "steps": self.env._("It took too many steps. Say how to go on."),
        }
        return texts.get(problem) or self.env._("The AI did not answer well. Try again.")

    def _fail(self, problem):
        self.entries = [
            *(self.entries or []),
            {
                "kind": "failed",
                "text": self._problem_text(problem),
                "retry": problem not in ("steps", "refused", "limit"),
            },
        ]

    def _confirmed(self, request):
        """What was asked just before, if the person says yes, or which one, and nothing more."""
        before = self.entries[-2] if len(self.entries) > 1 else {}
        asked, which = before.get("change"), before.get("which")
        if which:
            chosen = retell.pick(request, [label for label, _ in which])
            return None if chosen is None else ("procedure", which[chosen][1])
        if asked and YES.fullmatch(request.strip()):
            return "procedure", asked

    def _advance(self, tools):
        """One answer of the AI, with everything it asks for in it."""
        if self.steps >= MAX_STEPS or self.steps >= FIRST_STEPS and not self._gets_on():
            self._fail("steps")
            # It goes on only if the person says how.
            self.messages = [*(self.messages or []), {"role": "assistant", "text": "", "calls": []}]
            return
        self.steps += 1
        specs = [
            {"name": tool.name, "description": tool.description, "input": tool.input}
            for tool in tools._allowed()
        ]
        request = next(e["text"] for e in reversed(self.entries) if e["kind"] == "me")
        if self.steps == 1 and not self.trying:
            operations = tools.env["skillforge.operation"]
            tool, told = self._confirmed(request) or operations._flow_retell(self, request) or (None, None)
            if tool in ("ask", "which"):
                key = {"change": told}
                if tool == "which":
                    # The person knows it by its name, not by its number.
                    (label, plain), key = told[0], {"which": told} if len(told) > 1 else {"change": told[0][1]}
                    say = re.sub(r"#\d+", f"**{label}**" if len(told) == 1 else "…", plain, count=1)
                else:
                    say = told
                say = say[:1].upper() + say[1:]
                question = self.env._("Do you want me to do this? %s", say)
                if "which" in key:
                    names = "\n".join(f"{i}. {label}" for i, (label, _) in enumerate(told, 1))
                    question = self.env._("There are several with that name. Which one is it for? %(change)s\n\n%(names)s", change=say, names=names)
                self.entries = [*self.entries, {"kind": "say", "text": question, **key}]
                self.messages = [*self.messages, {"role": "assistant", "text": question, "calls": []}]
                return
            # Found by its name or put together here, somebody has to see it, also in the automatic mode.
            review = {"request": request, "observations": self.observations} if tool in ("named", "compose") else False
            if tool == "compose":
                if operations._flow_propose(self, request, request, "flow", review, told):
                    return
                told = None
            if told and operations._flow_propose(self, told, request, "procedure" if review else tool, review):
                return
        guides = tools.env["skillforge.guide"]
        instructions = HERE + guides._tell_ai(request if not self.trying else "")
        if "#" in request:
            instructions += (
                "\nFor explicit scalar edits with #IDs, prefer procedure with the exact request and "
                "one step per record. Separate clauses with semicolons in the original request. "
                "If unavailable, use flow if it is explained below, or else normal tools. Do not retry a blocked or pending change."
            )
        known = flow.read(request)
        if known and known[1] and not self.trying and tools.env["skillforge.usage"]._is_saving():
            instructions += (
                "\nIf the request asks for any other change, make all of it with one call to flow, so that it "
                "can be learned. Look at the names of the fields and documents first if you do not know "
                "them. No flow is learned yet, so send it written. If flow cannot do it, use normal tools. "
                f"{flow.GUIDE}\nIn this request: {flow.tell(known[1])}"
                + tools.env["skillforge.operation"]._flow_earlier(request)
            )
        if self.level == "quick" and (
            self._is_stuck() or not self.env["skillforge.usage"]._is_saving()
        ):
            self._go_up()
        try:
            try:
                reply = self._ask(instructions, specs)
            except llm_client.LlmError as err:
                quick = self.env["ir.config_parameter"].sudo().get_str(PARAM_QUICK)
                if self.level != "quick" or not quick or err.problem != "model":
                    raise
                self._go_up()
                reply = self._ask(instructions, specs)
            if reply["stop"] != "done" or not (reply["text"] or reply["calls"]):
                # Some models say nothing now and then, or leave it halfway: ask once more, and if
                # it was the quick one, the main one.
                if self.level == "quick" or reply["stop"] == "done":
                    self._go_up()
                    reply = self._ask(instructions, specs)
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
        review = "" if reply["calls"] else self._to_review(tools)
        if review:
            self.messages = [*self.messages, {"role": "user", "text": review}]
            return
        if reply["text"]:
            entries.append({"kind": "say", "text": reply["text"]})
        exposed = self.exposed or any(m["role"] == "tool" for m in self.messages)
        evidence = {"request": request, "observations": self.observations}
        for call in reply["calls"]:
            tool = tools._find(call["name"])
            if self.trying and tool and not tool.reads:
                entry, outcome = self._try(tools, tool, call["input"])
                entries += entry
                answers.append(self._told(call["id"], outcome))
                continue
            review = exposed or (tool and not tool.reads and fence.sensitive(tool.name, call["input"]))
            outcome, operation = tools._call(
                call["name"],
                call["input"],
                source=self.env._("Assistant"),
                chat_id=self.id,
                call_id=call["id"],
                request_turn=self.turn if self.env["skillforge.usage"]._is_saving() else 0,
                from_data=evidence if review else False,
                consulted_id=self.consulted.id,
            )
            if call["name"] == "read_guide" and outcome["ok"] and outcome["result"].get("name"):
                name = outcome["result"]["name"]
                self.consulted = guides._for_ai().filtered(lambda g: g.name == name)[:1]
            if operation:
                entries.append({"kind": "operation", "id": operation.id})
            elif tool and outcome["ok"]:
                kind = "look" if tool.reads else "did"
                entries.append({"kind": kind, "text": self.env._(tool.title)})
            if operation.sudo().state != "waiting":
                answers.append(self._told(call["id"], outcome))
        self.entries = entries
        self._answer(answers)

    def _ask(self, instructions, specs):
        reply = self.env["skillforge.ai"]._converse(
            instructions, self.messages, specs, level=self.level or "main", chat=self
        )
        self.spoken_at = fields.Datetime.now()
        return reply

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
            "keep": self._keepable(),
            "can_look_again": self._can_look_again(),
        }

    def _can_look_again(self):
        last = (self.entries or [{}])[-1].get("kind")
        saving = self.env["skillforge.usage"]._is_saving()
        return bool(saving and self.level == "quick" and last == "say" and not self._is_working())

    @api.autovacuum
    def _gc_chats(self):
        self.sudo().search(
            [("write_date", "<", fields.Datetime.now() - timedelta(days=KEPT_DAYS))]
        ).unlink()


class SkillforgeOperation(models.Model):
    _inherit = "skillforge.operation"

    chat_id = fields.Many2one("skillforge.chat", index="btree_not_null", ondelete="set null")
    consulted_id = fields.Many2one("skillforge.guide", ondelete="set null", index="btree_not_null")
    call_id = fields.Char(help="The number that the model gave to what it asked for.")
