# Copyright 2026 jairogelpi

import json
from datetime import timedelta
from unittest.mock import patch

import requests

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..tools import llm_client
from .test_chat import ChatCase, says

USED = {"fresh": 1000, "reused": 0, "stored": 0, "output": 100, "cost": None}


def spends(reply, **used):
    return {**reply, "usage": {**USED, **used}}


@tagged("post_install", "-at_install")
class TestSaving(ChatCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.price = cls.env["skillforge.price"].create(
            {"name": "small", "fresh": 4, "reused": 0.4, "stored": 5, "output": 20}
        )
        cls.search = {
            "model": "res.partner",
            "domain": '[["name","=","Taller Norte"]]',
            "fields": ["color", "phone"],
        }

    def talk(self, text, *replies, **kwargs):
        """As always, but keeping which model was asked and how."""
        self.asked = []
        Ai = type(self.env["skillforge.ai"])
        choose = Ai._provider

        def provider(ai, *args, **kw):
            found = choose(ai, *args, **kw)
            self.asked.append((found.model, found.effort, found.reuse))
            return found

        with patch.object(Ai, "_provider", provider):
            return super().talk(text, *replies, **kwargs)

    def usage(self, kind="answer"):
        return self.env["skillforge.usage"].search([("kind", "=", kind)], order="id")

    # The meter

    def test_each_answer_is_written_down(self):
        self.talk("Hello", spends(says("Hello"), reused=9000, stored=500))
        used = self.usage()
        self.assertEqual((used.fresh, used.reused, used.stored, used.output), (1000, 9000, 500, 100))
        self.assertAlmostEqual(used.cost, (1000 * 4 + 9000 * 0.4 + 500 * 5 + 100 * 20) / 1e6)
        self.assertAlmostEqual(used.saved, (9000 * 3.6 - 500 * 1) / 1e6)
        self.assertEqual((used.priced, used.model, used.level), (True, "small", "quick"))

    def test_what_the_provider_says_wins(self):
        self.talk("Hello", spends(says("Hello"), cost=0.5))
        self.assertAlmostEqual(self.usage().cost, 0.5)

    def test_without_a_price_no_money_is_told(self):
        self.price.unlink()
        self.talk("Hello", spends(says("Hello"), reused=9000))
        self.assertEqual((self.usage().priced, self.usage().cost, self.usage().saved), (False, 0, 0))
        now = self.env["skillforge.usage"].with_user(self.marta).screen_data()["now"]
        self.assertEqual((now["answers"], now["unpriced"], now["reused"]), (1, 1, 9000))

    def test_only_managers_see_the_figures(self):
        with self.assertRaises(AccessError):
            self.env["skillforge.usage"].with_user(self.ana).screen_data()
        with self.assertRaises(AccessError):
            self.env["skillforge.usage"].with_user(self.ana).search([])

    def test_the_limit_of_the_month(self):
        self.env["ir.config_parameter"].sudo().set_float("skillforge.ai_limit", 1)
        self.talk("Hello", spends(says("Hello"), cost=1.2))
        card = self.talk("And now?")
        self.assertIn("limit of the month", card["entries"][-1]["text"])
        self.assertFalse(card["entries"][-1]["retry"])
        self.usage().flush_recordset()
        self.env.cr.execute("UPDATE skillforge_usage SET create_date = create_date - interval '40 days'")
        self.env.invalidate_all()
        self.assertEqual(self.talk("And now?", says("Yes"))["entries"][-1]["kind"], "say")

    # Which model

    def test_the_quick_one_goes_first_and_the_main_one_follows(self):
        self.env["ir.config_parameter"].sudo().set_str("skillforge.ai_quick_model", "tiny")
        wrong = ("search", {"model": "nothing"})
        thought = {**says("", wrong, wrong), "raw": {"content": "", "tool_calls": []}}
        card = self.talk("Find it", thought, says("Here"))
        self.assertEqual([asked[0] for asked in self.asked], ["tiny", "small"])
        self.assertNotIn("raw", self.seen[1][0][1])
        self.talk("And now?", says("Yes"), chat_id=card["id"])
        self.assertEqual(self.asked[0][0], "small")

    def test_repeated_lookup_and_missing_quick_model_escalate(self):
        self.env["ir.config_parameter"].sudo().set_str("skillforge.ai_quick_model", "tiny")
        look = says("", ("find_documents", {}))
        self.talk("Find it", look, look, says("Here"))
        self.assertEqual([x[0] for x in self.asked], ["tiny", "tiny", "small"])
        self.talk("Hello", llm_client.LlmError("Unknown", "model"), says("Here"))
        self.assertEqual([x[0] for x in self.asked], ["tiny", "small"])

    def test_an_answer_that_is_not_there_goes_up_at_once(self):
        self.talk("Hello", {**says(""), "stop": "length"}, says("Hello"))
        self.assertEqual([asked[:2] for asked in self.asked], [("small", "low"), ("small", "")])

    def test_the_person_can_ask_for_the_main_one(self):
        card = self.talk("Hello", says("Hello"))
        self.assertTrue(card["can_look_again"])
        card = self.chat().look_again(card["id"])
        self.assertTrue(card["working"])
        card = self.talk(None, says("Better"), chat_id=card["id"])
        self.assertEqual(self.asked[0][:2], ("small", ""))
        self.assertFalse(card["can_look_again"])

    def test_a_model_that_cannot_think_less(self):
        self.talk("Hello", {**spends(says("Hello")), "effort": ""})
        self.talk("Hello again", says("Hello"))
        self.assertEqual(self.asked[0][:2], ("small", ""))

    # Less data

    def test_old_data_goes_out_when_nobody_remembers_it(self):
        self.shop.comment = "x" * 1900
        look = ("read", {"model": "res.partner", "id": self.shop.id})
        big = ("search", {"model": "res.partner", "fields": ["comment"], "limit": 40})
        card = self.talk("Who is it?", says("", look, big), says("A shop"))
        self.talk("And its colour?", says("One"), chat_id=card["id"])
        self.talk("Sure?", says("Yes"), chat_id=card["id"])
        self.assertNotIn("Old data", json.dumps(self.seen[0][0]))
        chat = self.env["skillforge.chat"].browse(card["id"])
        chat.spoken_at = fields.Datetime.now() - timedelta(hours=1)
        self.talk("Really?", says("Yes"), chat_id=card["id"])
        self.assertIn("Old data", json.dumps(self.seen[0][0]))

    def test_the_data_goes_compact(self):
        self.talk("Who?", says("", ("search", {"model": "res.partner", "limit": 5})), says("Them"))
        self.assertIn('"columns":["id","name"', self.seen[1][0][-1]["answers"][0]["content"])
        data = self.usage("data")
        self.assertGreater(data.full, data.sent)

    def test_a_name_with_its_number_is_understood(self):
        spain = self.env.ref("base.es")
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        self.assertTrue(self.update(self.ana, country_id=f"Spain #{spain.id}")[0]["ok"])
        self.assertEqual(self.shop.country_id, spain)

    def test_everything_can_be_turned_off(self):
        self.env["ir.config_parameter"].sudo().set_bool("skillforge.no_saving", True)
        self.env["ir.config_parameter"].sudo().set_str("skillforge.ai_quick_model", "tiny")
        card = self.talk("Who?", says("", ("search", {"model": "res.partner", "limit": 5})), says("Them"))
        self.assertEqual(self.asked[0], ("small", "", False))
        self.assertNotIn("columns", self.seen[1][0][-1]["answers"][0]["content"])
        self.assertFalse(card["can_look_again"])

    # Without AI

    def ask_and_keep(self, user=None, text="Where is Taller Norte?"):
        card = self.talk(
            text, spends(says("", ("search", self.search)), cost=0.02), spends(says("Here"), cost=0.01),
            user=user,
        )
        self.assertEqual(card["keep"], text)
        card = self.chat(user).keep(card["id"], text)
        self.assertFalse(card["keep"])
        return self.env["skillforge.question"].search([], limit=1)

    def test_the_same_question_is_answered_without_ai(self):
        question = self.ask_and_keep()
        self.assertAlmostEqual(question.cost, 0.03)
        self.shop.phone = "600 111 222"
        card = self.talk("where is taller norte")
        self.assertEqual((self.kinds(card), card["working"]), (["me", "kept"], False))
        table = card["entries"][-1]["tables"][0]
        self.assertEqual([c["label"] for c in table["columns"]], ["Name", "Color Index", "Phone"])
        self.assertEqual(table["rows"][0]["cells"], ["Taller Norte", "1", "600 111 222"])
        self.assertAlmostEqual(self.usage("kept").saved, 0.03)
        self.assertEqual(question.uses, 1)
        # And the AI knows what it was, if they go on.
        card = self.talk("Who works there?", says("Nobody"), chat_id=card["id"])
        self.assertIn("600 111 222", json.dumps(self.seen[0][0]))
        card = self.chat().say(None, "Where is Taller Norte?", ask_ai=True)
        self.assertTrue(card["working"])

    def test_it_is_read_with_the_permissions_of_whoever_asks(self):
        question = self.ask_and_keep()
        Question = self.env["skillforge.question"]
        with self.assertRaises(AccessError):
            Question.with_user(self.luis).ask(question.id)
        Question.with_user(self.marta).share(question.id, True)
        self.assertEqual(len(Question.with_user(self.luis).ask(question.id)["tables"][0]["rows"]), 1)
        with self.assertRaises(AccessError):
            Question.with_user(self.luis).share(question.id, False)
        with self.assertRaises(AccessError):
            Question.with_user(self.luis).forget(question.id)
        self.env["ir.access"].create(
            {
                "name": "Nobody sees it",
                "model_id": self.env["ir.model"]._get("res.partner").id,
                "operation": "r",
                "domain": f"[('id', '!=', {self.shop.id})]",
            }
        )
        self.assertFalse(Question.with_user(self.luis).ask(question.id)["tables"][0]["rows"])

    def test_what_cannot_be_kept(self):
        fixed = {"model": "res.partner", "domain": '[["create_date",">","2026-12-01"]]'}
        card = self.talk("Who is new?", says("", ("search", fixed)), says("They are"))
        self.assertFalse(card["keep"])
        with self.assertRaisesRegex(UserError, "fixed days"):
            self.chat().keep(card["id"], "Who is new?")
        moving = {"model": "res.partner", "domain": '[["create_date",">","today -30d"]]'}
        card = self.talk("Who is new?", says("", ("search", moving)), says("They are"))
        self.assertTrue(card["keep"])
        self.assertFalse(self.talk("Hello", says("Hello"))["keep"])

    def test_a_question_about_me_is_not_shared(self):
        mine = {"model": "res.partner", "domain": f'[["user_id","=",{self.marta.id}]]'}
        card = self.talk("My customers", says("", ("search", mine)), says("They are"))
        self.chat().keep(card["id"], "My customers")
        question = self.env["skillforge.question"].search([], limit=1)
        with self.assertRaisesRegex(UserError, "about one person"):
            self.env["skillforge.question"].with_user(self.marta).share(question.id, True)

    def test_sums_are_told_in_order(self):
        found = self.as_ai(
            self.marta, "summarize",
            {"model": "res.partner", "group_by": ["color"], "order": "__count desc", "limit": 1},
        )[0]
        self.assertEqual(len(found["result"]["groups"]), 1)
        table = self.env["skillforge.question"].with_user(self.marta)._one_table(
            {"name": "summarize", "input": {"model": "res.partner", "group_by": ["country_id", "create_date:month"]}}
        )
        self.assertEqual([c["label"] for c in table["columns"]], ["Country", "Created on", "How many"])
        self.assertTrue(all(isinstance(cell, str) for row in table["rows"] for cell in row["cells"]))

    def test_an_ai_that_is_connected_keeps_one(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        outcome, operation = self.as_ai(
            self.ana, "keep_question", {"question": "How many are red?", "sum": ["color"], **self.search}
        )
        self.assertTrue(outcome["ok"], outcome)
        self.assertEqual(operation.state, "done")
        told = self.env["skillforge.question"].with_user(self.ana).ask(outcome["result"]["id"])
        self.assertEqual(told["tables"][0]["rows"][0]["cells"][0], "1")
        self.env["skillforge.operation"].with_user(self.ana).browse(operation.id).action_undo()
        self.assertFalse(self.env["skillforge.question"].search([]))

    # What travels

    def test_the_last_part_of_the_conversation_is_reused(self):
        end = {"content": [{"type": "text", "text": "Hi"}], "stop_reason": "end_turn", "usage": {
            "input_tokens": 5, "cache_read_input_tokens": 90, "cache_creation_input_tokens": 7, "output_tokens": 3,
        }}
        reply, sent = self.send("https://api.anthropic.com", [(200, end)], self.talked, [self.tool])
        body = sent[0][2]["json"]
        self.assertEqual(body["cache_control"], {"type": "ephemeral"})
        self.assertEqual(body["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(reply["usage"], {"fresh": 5, "reused": 90, "stored": 7, "output": 3, "cost": None})
        body = {"choices": [{"message": {"content": "Hi"}, "finish_reason": "stop"}], "usage": {
            "prompt_tokens": 100, "completion_tokens": 3, "cost": 0.01,
            "prompt_tokens_details": {"cached_tokens": 80, "cache_write_tokens": 5},
        }}
        reply, sent = self.send("https://openrouter.ai/api/v1", [(200, body)], self.talked)
        self.assertNotIn("cache_control", sent[0][2]["json"])
        self.assertEqual(reply["usage"], {"fresh": 15, "reused": 80, "stored": 5, "output": 3, "cost": 0.01})

    def test_effort_is_said_as_each_one_wants(self):
        end = {"content": [{"type": "text", "text": "Hi"}], "stop_reason": "end_turn"}
        done = {"choices": [{"message": {"content": "Hi"}, "finish_reason": "stop"}]}
        for url, answer, key, value in (
            ("https://api.anthropic.com", end, "output_config", {"effort": "low"}),
            ("https://openrouter.ai/api/v1", done, "reasoning", {"effort": "low"}),
            ("https://api.openai.com/v1", done, "reasoning_effort", "low"),
        ):
            provider = llm_client.Provider(url, "m", "k", 5, effort="low")
            sent = []

            def request(method, address, _sent=sent, _answer=answer, **kwargs):
                _sent.append(kwargs["json"])
                response = requests.Response()
                response.status_code = 400 if len(_sent) == 1 else 200
                response._content = json.dumps(_answer if len(_sent) > 1 else {"error": "effort"}).encode()
                return response

            with patch.object(requests, "request", side_effect=request):
                reply = llm_client.converse(provider, "Rules", self.talked)
            self.assertEqual(sent[0][key], value)
            self.assertNotIn(key, sent[1])
            self.assertEqual((reply["effort"], reply["text"]), ("", "Hi"))

    def test_the_prices_come_from_a_public_list(self):
        listed = {"data": [
            {"id": "anthropic/claude-x-1.5", "pricing": {"prompt": "0.000004", "completion": "0.00002", "input_cache_read": "0.0000004"}},
            {"id": "router/auto", "pricing": {"prompt": "-1", "completion": "-1"}},
        ]}
        self.price.name = "router/auto"
        with patch.object(llm_client, "_send", return_value=listed) as send:
            self.env["skillforge.price"]._look_up(["claude-x-1-5-20261001", "router/auto", "mine"])
        self.assertFalse(send.call_args.args[0].api_key)
        found = self.env["skillforge.price"]._of("claude-x-1-5-20261001")
        self.assertEqual((found.fresh, found.reused, found.stored, found.output), (4, 0.4, 4, 20))
        self.assertTrue(found.source)
        self.assertFalse(self.env["skillforge.price"]._of("mine"))
        found.fresh = 3
        self.assertFalse(found.source)

    def test_the_settings_look_for_the_price_and_tell_when_it_is_missing(self):
        known = {"vendor/large": {"fresh": 3, "reused": 0.3, "stored": 3.75, "output": 15}}
        values = {
            "skillforge_ai_provider": "openrouter",
            "skillforge_ai_url": llm_client.PROVIDERS["openrouter"][1],
            "skillforge_ai_model": "vendor/large",
            "skillforge_ai_limit": 5,
        }
        with patch.object(llm_client, "list_prices", return_value=known) as asked:
            settings = self.env["res.config.settings"].create(values)
            self.assertIn("vendor/large", settings.skillforge_ai_price)
            settings.execute()
            self.assertEqual(asked.call_count, 1)
            again = self.env["res.config.settings"].create({})
            self.assertFalse(again.skillforge_ai_price)
            self.assertEqual(again.skillforge_ai_limit, 5)
            again.execute()
            self.assertEqual(asked.call_count, 1)
        with self.assertRaises(AccessError):
            self.env["skillforge.price"].with_user(self.ana).look_up()

    def test_the_home_tells_the_month_to_managers_only(self):
        self.talk("Hello", spends(says("Hello")))
        Operation = self.env["skillforge.operation"]
        self.assertEqual(Operation.with_user(self.marta).home_data()["month"]["answers"], 1)
        self.assertIsNone(Operation.with_user(self.ana).home_data()["month"])
