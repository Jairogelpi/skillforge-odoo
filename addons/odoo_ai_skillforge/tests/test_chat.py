# Copyright 2026 jairogelpi

import json
from unittest.mock import patch

import requests

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..tools import llm_client, supply
from .common import SkillforgeCase


def says(text="", *calls):
    return {
        "text": text,
        "calls": [
            {"id": f"{name}-{index}", "name": name, "input": args}
            for index, (name, args) in enumerate(calls)
        ],
        "stop": "done",
    }


class ChatCase(SkillforgeCase):
    """Talking to an AI that says what the test wants."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("skillforge.ai_url", "https://llm.example.com/v1")
        params.set_str("skillforge.ai_model", "small")

    def chat(self, user=None):
        return self.env["skillforge.chat"].with_user(user or self.marta)

    def talk(self, text, *replies, chat_id=None, user=None):
        """Say something and let the AI work until it waits or ends."""
        self.seen = []
        answers = iter(replies)

        def converse(provider, system, messages, tools):
            self.seen.append((json.loads(json.dumps(messages)), [t["name"] for t in tools]))
            reply = next(answers)
            if isinstance(reply, Exception):
                raise reply
            return reply

        chats = self.chat(user)
        with patch.object(llm_client, "converse", side_effect=converse):
            card = chats.say(chat_id, text) if text else chats.step(chat_id)
            while card["working"] and card["entries"][-1]["kind"] != "failed":
                card = chats.step(card["id"])
        return card

    def kinds(self, card):
        return [entry["kind"] for entry in card["entries"]]

    def paint(self, color):
        values = {"model": "res.partner", "ids": [self.shop.id], "values": {"color": color}}
        return ("update", values)

    def send(self, url, answers, messages, tools=()):
        sent = []

        def request(method, address, **kwargs):
            sent.append((method, address, kwargs))
            status, body = answers[len(sent) - 1]
            response = requests.Response()
            response.status_code = status
            response._content = json.dumps(body).encode()
            return response

        provider = llm_client.Provider(url, "m", "the-key", 5)
        with patch.object(requests, "request", side_effect=request):
            try:
                return llm_client.converse(provider, "Rules", messages, tools), sent
            except llm_client.LlmError as err:
                return err, sent

    talked = [
        {"role": "user", "text": "Hello"},
        {
            "role": "assistant",
            "text": "",
            "calls": [{"id": "1", "name": "find", "input": {"words": "x"}}],
        },
        {"role": "tool", "answers": [{"id": "1", "content": "{}", "failed": True}]},
        {"role": "user", "text": "And now?"},
    ]
    tool = {"name": "find", "description": "Find", "input": {"type": "object", "properties": {}}}


@tagged("post_install", "-at_install")
class TestChat(ChatCase):
    def test_it_looks_and_answers(self):
        card = self.talk(
            "Who is Taller Norte?",
            says("", ("search", {"model": "res.partner", "text": "Taller Norte"})),
            says("A **contact** <script>alert(1)</script>"),
        )
        self.assertEqual(self.kinds(card), ["me", "look", "say"])
        self.assertIn("<strong>contact</strong>", card["entries"][-1]["html"])
        self.assertNotIn("<script>", card["entries"][-1]["html"])
        self.assertFalse(card["working"])
        first, tools = self.seen[0]
        self.assertIn("Marta Gil", first[0]["text"])
        self.assertIn("propose_rule", tools)
        self.assertIn("Taller Norte", self.seen[1][0][-1]["answers"][0]["content"])

    def test_a_change_waits_for_the_person(self):
        card = self.talk("Paint it", says("", self.paint(3)))
        self.assertEqual(self.kinds(card), ["me", "operation"])
        self.assertEqual(len(card["waiting"]), 1)
        self.assertFalse(card["working"])
        self.assertEqual(self.shop.color, 1)
        card = self.chat().decide(card["id"], card["waiting"], True)
        self.assertTrue(card["working"])
        self.assertEqual(self.shop.color, 3)
        self.assertTrue(card["entries"][-1]["operation"]["can_undo"])
        card = self.talk(None, says("Done."), chat_id=card["id"])
        self.assertEqual(self.kinds(card), ["me", "operation", "say"])
        self.assertIn('"status":"done"', self.seen[0][0][-1]["answers"][0]["content"])

    def test_the_ai_knows_that_it_waits_for_another_person(self):
        self.rule()
        card = self.talk("Paint it", says("", self.paint(7)), user=self.ana)
        card = self.chat(self.ana).decide(card["id"], card["waiting"], True)
        self.assertEqual(card["entries"][-1]["operation"]["state"], "asked")
        self.talk(None, says("Marta has to say yes."), chat_id=card["id"], user=self.ana)
        self.assertIn("Marta Gil", self.seen[0][0][-1]["answers"][0]["content"])

    def test_the_ai_knows_that_the_person_said_no(self):
        look = ("find_documents", {})
        card = self.talk("Paint it", says("", look, self.paint(3)))
        # Deciding in the home counts as well.
        self.env["skillforge.operation"].with_user(self.marta).browse(card["waiting"]).action_refuse()
        card = self.talk(None, says("All right."), chat_id=card["id"])
        answers = self.seen[0][0][-1]["answers"]
        self.assertEqual([answer["id"] for answer in answers], ["find_documents-0", "update-1"])
        self.assertIn("said no", answers[1]["content"])

    def test_going_on_leaves_undone_what_waited(self):
        card = self.talk("Paint it", says("", self.paint(3)))
        card = self.talk("Better not. Who is it?", says("A shop."), chat_id=card["id"])
        self.assertEqual(card["entries"][1]["operation"]["state"], "refused")
        self.assertEqual([m["role"] for m in self.seen[0][0]], ["user", "assistant", "tool", "user"])

    def test_automatic_goes_on_by_itself(self):
        self.env["skillforge.operation"].with_user(self.marta).set_mode("auto")
        card = self.talk("Paint it", says("", self.paint(3)), says("Done."))
        self.assertEqual(self.kinds(card), ["me", "operation", "say"])
        self.assertEqual(self.shop.color, 3)

    def test_trying_a_guide_changes_nothing(self):
        self.env["skillforge.operation"].with_user(self.marta).set_mode("auto")
        self.env["skillforge.guide"].create({"name": "Colours", "when": "Always", "text": "Use 3."})
        self.rule(domain="[('color', '=', 3)]")
        replies = iter([says("", self.paint(3)), says("Done.")])
        with patch.object(llm_client, "converse", side_effect=lambda *a: next(replies)):
            card = self.chat().say(None, "Paint it", trying="Colours")
            while card["working"]:
                card = self.chat().step(card["id"])
        self.assertEqual(self.kinds(card), ["me", "tried", "say"])
        self.assertEqual(card["entries"][1]["rules"][0]["name"], "Special colours")
        self.assertEqual(self.shop.color, 1)
        self.assertFalse(self.env["skillforge.operation"].search([("user_id", "=", self.marta.id)]))

    def test_what_the_ai_does_wrong_is_between_it_and_the_tool(self):
        wrong = ("update", {"model": "res.partner", "ids": [self.shop.id], "values": {"x": 1}})
        card = self.talk("Paint it", says("", wrong, ("invented", {})), says("What colour?"))
        self.assertEqual(self.kinds(card), ["me", "say"])
        self.assertTrue(all(answer["failed"] for answer in self.seen[1][0][-1]["answers"]))

    def test_a_long_task_goes_on_while_it_gets_on(self):
        def look(i, name="search"):
            reply = says("", (name, {"model": "res.partner", "limit": i}))
            # Providers give each call its own number.
            reply["calls"][0]["id"] = f"{name}-{len(numbers)}"
            numbers.append(i)
            return reply

        numbers = []
        card = self.talk("Revisa los contactos", *(look(i) for i in range(1, 31)), says("Listo"))
        self.assertEqual(self.kinds(card)[-1], "say")
        # The same again is not getting on, and neither is what fails.
        for replies in ([look(1) for _ in range(40)], [look(i, "nothing") for i in range(1, 41)]):
            card = self.talk("Revisa los contactos", *replies)
            self.assertEqual(self.kinds(card)[-1], "failed")
            self.assertEqual(len(self.seen), 16)
        # And there is always an end.
        card = self.talk("Revisa los contactos", *(look(i) for i in range(1, 81)))
        self.assertEqual((self.kinds(card)[-1], len(self.seen)), ("failed", 60))

    def test_something_long_is_checked_before_it_ends(self):
        self.marta.skillforge_mode = "auto"
        card = self.talk("Ponle los colores", says("", self.paint(3)), says("Listo"))
        self.assertEqual(len(self.seen), 2)
        card = self.talk(
            "Ponle los colores", says("", *(self.paint(n) for n in (4, 5, 6))), says("Hecho"), says("", ("search", {"model": "res.partner"})), says("Ahora sí"),
        )
        self.assertEqual(len(self.seen), 4)
        self.assertIn("condition by condition", self.seen[2][0][-1]["text"])
        # The person sees one end, and it is not checked twice.
        self.assertEqual(self.kinds(card).count("say"), 1)
        self.assertIn("Ahora sí", card["entries"][-1]["html"])
        # Also when it has already taken many steps.
        card = self.talk("Ponle los colores", says("", *(self.paint(n) for n in (7, 8, 9))), *(says("", ("search", {"model": "res.partner", "limit": n})) for n in range(1, 20)), says("Hecho"), says("Ahora sí"))
        self.assertEqual((self.kinds(card)[-1], len(self.seen)), ("say", 22))

    def test_it_checks_again_while_odoo_says_that_something_does_not_fit(self):
        self.marta.skillforge_mode = "auto"
        paint = says("", *(self.paint(n) for n in (1, 2, 3)))
        with patch.object(supply, "misfits", side_effect=[["Late by 2"], ["Late by 1"], ["Late by 1"]]) as facts:
            card = self.talk("Ponle los colores", paint, says("Hecho"), says("Casi"), says("Ya"))
        # It tells what is new, and stops when nothing changes.
        self.assertEqual((len(self.seen), facts.call_count), (4, 3))
        self.assertIn("Late by 2", self.seen[2][0][-1]["text"])
        self.assertIn("Late by 1", self.seen[3][0][-1]["text"])
        self.assertEqual(self.kinds(card).count("say"), 1)
        self.assertTrue(facts.call_args.args[1])

    def test_problems_are_told_and_can_be_tried_again(self):
        card = self.talk("Hello", llm_client.LlmError("HTTP 429", "busy"))
        self.assertEqual(self.kinds(card), ["me", "failed"])
        self.assertTrue(card["entries"][-1]["retry"])
        card = self.talk(None, says("Hello"), chat_id=card["id"])
        self.assertEqual(self.kinds(card), ["me", "failed", "say"])
        look = says("", ("find_documents", {}))
        card = self.talk("Look for ever", *[look] * 16, chat_id=card["id"])
        self.assertIn("too many steps", card["entries"][-1]["text"])
        card = self.talk("Stop then", says("All right."), chat_id=card["id"])
        self.assertEqual(card["entries"][-1]["kind"], "say")

    def test_a_conversation_belongs_to_one_person(self):
        card = self.talk("Hello", says("Hello"))
        self.assertTrue(self.chat().screen_data(card["id"])["chat"])
        other = self.chat(self.luis)
        self.assertFalse(other.screen_data()["chats"])
        for call in (
            lambda: other.screen_data(card["id"]),
            lambda: other.say(card["id"], "Hello"),
            lambda: other.step(card["id"]),
            lambda: other.decide(card["id"], [], True),
            lambda: other.forget(card["id"]),
            lambda: self.chat().browse(card["id"]).write({"messages": []}),
        ):
            with self.assertRaises(AccessError):
                call()
        self.chat().forget(card["id"])
        self.assertFalse(self.chat().screen_data()["chats"])

    def test_only_managers_if_the_company_says_so(self):
        self.env["ir.config_parameter"].sudo().set_bool("skillforge.ai_managers", True)
        with self.assertRaises(UserError):
            self.talk("Hello", says("Hello"), user=self.ana)
        self.assertEqual(self.kinds(self.talk("Hello", says("Hello"))), ["me", "say"])

    # The two ways of talking to a model

    def test_the_api_of_openai(self):
        call = {
            "id": "2",
            "type": "function",
            "function": {"name": "find", "arguments": '{"words": "glue"}'},
        }
        message = {"content": "<think>hm</think>Looking", "tool_calls": [call], "extra": 1}
        body = {"choices": [{"message": message, "finish_reason": "tool_calls"}]}
        reply, sent = self.send("https://x.example/v1", [(200, body)], self.talked, [self.tool])
        method, address, kwargs = sent[0]
        self.assertEqual((method, address), ("POST", "https://x.example/v1/chat/completions"))
        self.assertEqual(kwargs["headers"], {"Authorization": "Bearer the-key"})
        self.assertFalse(kwargs["allow_redirects"])
        roles = [m["role"] for m in kwargs["json"]["messages"]]
        self.assertEqual(roles, ["system", "user", "assistant", "tool", "user"])
        self.assertNotIn("temperature", kwargs["json"])
        self.assertEqual(reply["text"], "Looking")
        self.assertEqual(reply["calls"], [{"id": "2", "name": "find", "input": {"words": "glue"}}])
        self.assertEqual(reply["raw"], message)

    def test_the_api_of_claude(self):
        blocks = [
            {"type": "thinking", "thinking": "", "signature": "s"},
            {"type": "text", "text": "Looking"},
            {"type": "tool_use", "id": "2", "name": "find", "input": {}},
        ]
        body = {"content": blocks, "stop_reason": "tool_use"}
        reply, sent = self.send("https://api.anthropic.com", [(200, body)], self.talked, [self.tool])
        __, address, kwargs = sent[0]
        self.assertEqual(address, "https://api.anthropic.com/v1/messages")
        self.assertEqual(kwargs["headers"]["x-api-key"], "the-key")
        messages = kwargs["json"]["messages"]
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "user"])
        self.assertEqual([b["type"] for b in messages[2]["content"]], ["tool_result", "text"])
        self.assertEqual(reply["raw"], blocks)
        self.assertEqual(reply["calls"][0]["name"], "find")
        # What it thought does not fit any more: go on with what was said.
        talked = [self.talked[0], {"role": "assistant", "text": "Hi", "calls": [], "raw": blocks}]
        talked.append({"role": "user", "text": "Go on"})
        end = {"content": [{"type": "text", "text": "Yes"}], "stop_reason": "end_turn"}
        reply, sent = self.send("https://api.anthropic.com", [(400, {}), (200, end)], talked)
        self.assertEqual(sent[1][2]["json"]["messages"][1]["content"], [{"type": "text", "text": "Hi"}])
        self.assertEqual(reply["text"], "Yes")

    def test_problems_never_tell_the_key(self):
        for status, body, problem in (
            (401, {}, "key"),
            (402, {}, "credit"),
            (400, {"error": "your credit balance is too low"}, "credit"),
            (404, {}, "model"),
            (429, {}, "busy"),
            (500, {}, "answer"),
            (200, {"choices": []}, "answer"),
        ):
            err, __ = self.send("https://x.example/v1", [(status, body)], self.talked)
            self.assertEqual(err.problem, problem)
            self.assertNotIn("the-key", str(err))

    def test_the_settings_know_the_providers(self):
        settings = self.env["res.config.settings"].new({"skillforge_ai_provider": "claude"})
        settings.skillforge_ai_key = "old"
        settings._onchange_skillforge_ai_provider()
        self.assertEqual(settings.skillforge_ai_url, "https://api.anthropic.com")
        self.assertFalse(settings.skillforge_ai_key)
        settings = self.env["res.config.settings"].create({})
        with patch.object(llm_client, "converse", side_effect=llm_client.LlmError("x", "key")):
            with self.assertRaisesRegex(UserError, "key of the AI"):
                settings.action_skillforge_try_ai()
        with patch.object(llm_client, "converse", return_value=says("Hello")):
            self.assertEqual(settings.action_skillforge_try_ai()["params"]["type"], "success")
