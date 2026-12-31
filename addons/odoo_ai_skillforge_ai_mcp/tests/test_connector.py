# Copyright 2026 jairogelpi

import json

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.odoo_ai_skillforge.tests.common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestConnector(SkillforgeCase):
    """The connector of Odoo, asked as an app asks."""

    def ask(self, user, method, **params):
        dispatcher = self.env(user=user, su=False)["ai.mcp.request.dispatcher"]
        return dispatcher._mcp_dispatch({"id": 1, "method": method, "params": params})

    def use(self, user, name, **arguments):
        answer = self.ask(user, "tools/call", name=name, arguments=arguments)
        self.env.flush_all()
        self.env.invalidate_all()
        return json.loads(answer["content"][0]["text"])

    def test_the_tools(self):
        tools = {tool["name"]: tool for tool in self.ask(self.ana, "tools/list")["tools"]}
        self.assertTrue(tools["skillforge_read"]["annotations"]["readOnlyHint"])
        self.assertTrue(tools["skillforge_press_button"]["annotations"]["destructiveHint"])
        self.assertIn("ai_tool_update_records", tools)

    def test_learned_procedure(self):
        text = self.teach_city(self.ana)
        answer = self.use(self.ana, "skillforge_procedure", text=text)
        self.assertEqual(answer["status"], "waiting")
        self.assertFalse(self.shop.city)

    def test_a_change_waits_and_a_rule_stops(self):
        archive = {"model": "res.partner", "ids": self.shop.ids}
        answer = self.use(self.ana, "skillforge_archive", **archive)
        self.assertEqual(answer["status"], "waiting")
        self.assertTrue(self.shop.active)
        self.rule(outcome="block", reason="Ask the shop")
        change = {"field": "color", "value": 9, "x2m_commands": None}
        answer = self.use(
            self.ana,
            "ai_tool_update_records",
            explanation="Paint",
            preview_menus=[],
            updates=[
                {
                    "model_name": "res.partner",
                    "domain": f"[('id', '=', {self.shop.id})]",
                    "changes": [change],
                }
            ],
        )
        self.assertIn("Ask the shop", answer["error"])
        self.assertEqual(self.shop.color, 1)

    def test_the_data_of_odoo_goes_compact_too(self):
        self.env["res.partner"].create([{"name": f"Shop {number}"} for number in range(5)])
        given = {"model_name": "res.partner", "domain": "[('name', '=like', 'Shop _')]"}
        told = self.use(self.ana, "ai_tool_search", fields=["name", "email", "phone"], **given)["response"]
        self.assertEqual(told["records"]["columns"][:2], ["id", "name"])
        self.assertEqual(len(told["records"]["rows"]), 5)
        noted = self.env["skillforge.usage"].search([("kind", "=", "data")], limit=1)
        self.assertGreater(noted.full, noted.sent)
        self.env["ir.config_parameter"].sudo().set_bool("skillforge.no_saving", True)
        told = self.use(self.ana, "ai_tool_search", fields=["name", "email", "phone"], **given)["response"]
        self.assertEqual(told["records"][0]["name"][:4], "Shop")

    def test_what_the_company_wants_is_told(self):
        self.env["skillforge.guide"].create({"name": "Quotes", "when": "Always", "text": "Say hello"})
        self.assertIn("Say hello", self.use(self.ana, "ai_tool_mcp_retrieve_initial_context"))

    def test_the_screen_gives_the_address_of_odoo(self):
        data = self.env["skillforge.connection"].with_user(self.ana).screen_data()
        self.assertEqual(data["native_apps"], ["Claude", "Claude Code", "ChatGPT"])
        self.assertTrue(data["native_address"].endswith("/mcp"))


@tagged("post_install", "-at_install")
class TestDoor(SkillforgeCase, HttpCase):
    """The same connector, from outside."""

    def test_it_says_which_app_and_speaks_the_language_of_the_person(self):
        self.env["res.lang"]._activate_lang("es_ES")
        self.env["ir.module.module"].search(
            [("name", "=", "odoo_ai_skillforge")]
        )._update_translations(["es_ES"])
        self.ana.lang = "es_ES"
        limit = fields.Datetime.add(fields.Datetime.now(), days=1)
        key = self.env["res.users.apikeys"].with_user(self.ana)._generate("mcp", "Claude Code", limit)
        self.env.flush_all()
        call = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "skillforge_archive",
                "arguments": {"model": "res.partner", "ids": self.shop.ids},
            },
        }
        answer = self.url_open(
            "/mcp",
            data=json.dumps(call),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        self.assertEqual(answer.status_code, 200)
        operation = self.env["skillforge.operation"].search([("user_id", "=", self.ana.id)], limit=1)
        self.assertEqual(operation.source, "Claude Code")
        self.assertIn("Archivar", operation.name)
