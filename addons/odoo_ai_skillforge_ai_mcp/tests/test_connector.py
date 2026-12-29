# Copyright 2026 jairogelpi

import json

from odoo.tests import tagged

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

    def test_what_the_company_wants_is_told(self):
        self.env["skillforge.guide"].create({"name": "Quotes", "when": "Always", "text": "Say hello"})
        self.assertIn("Say hello", self.use(self.ana, "ai_tool_mcp_retrieve_initial_context"))

    def test_the_screen_gives_the_address_of_odoo(self):
        data = self.env["skillforge.connection"].with_user(self.ana).screen_data()
        self.assertEqual(data["native_apps"], ["Claude", "Claude Code", "ChatGPT"])
        self.assertTrue(data["native_address"].endswith("/mcp"))
