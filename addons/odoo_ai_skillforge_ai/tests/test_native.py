# Copyright 2026 jairogelpi

import json

from odoo.tests import tagged

from odoo.addons.ai.tests.common import TestAICallbackCommon
from odoo.addons.odoo_ai_skillforge.tests.common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestNative(SkillforgeCase):
    """The AI of Odoo, with the arguments that Odoo sends."""

    def chat(self, confirmed=False, always=False, **values):
        return {
            "session_id": 0,
            "state": {},
            "agent_id": False,
            "final_message": False,
            "user_input_request": None,
            "tool_request_confirmed": confirmed or always,
            "auto_confirm": always,
            **values,
        }

    def app(self):
        return {"tool_request_confirmed": True}

    def native(self, user, name, arguments, said):
        action = self.env["ir.actions.server"].search([("ai_tool_name", "=", name)])
        self.assertEqual(len(action), 1, name)
        action = action.with_user(user).sudo()
        model = action.with_env(action.env(su=False)).env[action.model_id.model]
        result = action._ai_tool_run(model, arguments, said)
        self.env.flush_all()
        self.env.invalidate_all()
        return result

    def change(self, user, said, **values):
        update = {
            "model_name": "res.partner",
            "domain": f"[('id', '=', {self.shop.id})]",
            "changes": [{"field": name, "value": value} for name, value in values.items()],
        }
        for change in update["changes"]:
            change["x2m_commands"] = None
        arguments = {"explanation": "Change it", "preview_menus": [], "updates": [update]}
        return self.native(user, "ai_tool_update_records", arguments, said)

    def last(self, user):
        return self.env["skillforge.operation"].search([("user_id", "=", user.id)], limit=1)

    def test_learned_procedure(self):
        text = self.teach_city(self.ana)
        self.native(self.ana, "skillforge_procedure", {"text": text}, self.chat(always=True))
        self.assertEqual(self.last(self.ana).state, "waiting")
        self.assertTrue(self.last(self.ana).procedure_reused)
        self.assertFalse(self.shop.city)

    def test_the_chat_shows_it_and_the_yes_is_said_there(self):
        said = self.chat()
        self.assertIsNone(self.change(self.ana, said, color=3))
        body = str(said["user_input_request"]["body"])
        self.assertIn("Taller Norte", body)
        self.assertIn("o_sf_native", body)
        self.assertEqual(self.shop.color, 1)
        self.assertFalse(self.last(self.ana))
        result = self.change(self.ana, self.chat(confirmed=True), color=3)
        self.assertEqual(result["response"], "Success")
        self.assertEqual(self.shop.color, 3)
        operation = self.last(self.ana)
        self.assertEqual((operation.state, operation.source), ("done", "AI of Odoo"))
        self.assertEqual(operation.name, "Change: Taller Norte")
        operation.with_user(self.ana).action_undo()
        self.assertEqual(self.shop.color, 1)

    def test_a_rule_that_does_not_allow_it(self):
        self.rule(outcome="block", reason="Ask the shop")
        for said in (self.chat(), self.chat(confirmed=True), self.chat(always=True), self.app()):
            result = self.change(self.ana, said, color=9)
            self.assertIsNone(said.get("user_input_request"))
            self.assertIn("Ask the shop", json.dumps(result))
            self.assertEqual(self.shop.color, 1)
        self.assertEqual(self.last(self.ana).state, "blocked")

    def test_a_rule_that_another_person_decides(self):
        self.rule()
        said = self.chat()
        self.change(self.ana, said, color=9)
        self.assertIn("Marta Gil", str(said["user_input_request"]["body"]))
        said = self.chat(confirmed=True)
        result = self.change(self.ana, said, color=9)
        self.assertEqual(result["response"]["status"], "waiting")
        self.assertEqual(result["response"]["waits_for"], ["Marta Gil"])
        self.assertEqual(self.shop.color, 1)
        self.assertTrue(said["preview_links"])
        operation = self.last(self.ana)
        self.assertEqual(operation.state, "asked")
        operation.with_user(self.marta).action_accept()
        self.assertEqual(operation.state, "done")
        self.env.invalidate_all()
        self.assertEqual(self.shop.color, 9)

    def test_her_own_rule_is_shown_and_always_does_not_skip_it(self):
        self.rule()
        said = self.chat()
        self.change(self.marta, said, color=9)
        self.assertIn("Special colours", str(said["user_input_request"]["body"]))
        self.change(self.marta, self.chat(always=True), color=9)
        self.assertEqual(self.shop.color, 1)
        self.assertEqual(self.last(self.marta).state, "waiting")
        self.change(self.marta, self.chat(confirmed=True), color=9)
        self.assertEqual(self.shop.color, 9)

    def test_an_app_does_not_say_yes_for_the_person(self):
        result = self.change(self.ana, self.app(), color=3)
        self.assertEqual(result["status"], "waiting")
        self.assertEqual(self.shop.color, 1)
        operation = self.last(self.ana)
        operation.with_user(self.ana).action_accept()
        self.env.invalidate_all()
        self.assertEqual((operation.state, self.shop.color), ("done", 3))
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        self.assertEqual(self.change(self.ana, self.app(), color=4)["response"], "Success")
        self.assertEqual(self.shop.color, 4)

    def test_sensitive_effect_requires_a_specific_confirmation(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        self.change(self.ana, self.app(), email="new@example.org")
        self.assertFalse(self.shop.email)
        self.assertEqual(self.last(self.ana).state, "waiting")
        self.change(self.ana, self.chat(always=True), email="new@example.org")
        self.assertFalse(self.shop.email)
        self.change(self.ana, self.chat(confirmed=True), email="new@example.org")
        self.assertEqual(self.shop.email, "new@example.org")

    def test_create(self):
        values = [{"field": "name", "value": "Taller Sur"}, {"field": "color", "value": 9}]
        for value in values:
            value["x2m_link_ids"] = None
        arguments = {
            "explanation": "New",
            "preview_menu_id": None,
            "model_name": "res.partner",
            "values": [{"field_values": values}],
        }
        self.rule()
        said = self.chat(confirmed=True)
        result = self.native(self.ana, "ai_tool_create_records", arguments, said)
        self.assertEqual(result["response"]["status"], "waiting")
        found = [("name", "=", "Taller Sur")]
        self.assertFalse(self.env["res.partner"].search(found))
        self.last(self.ana).with_user(self.marta).action_accept()
        self.assertEqual(len(self.env["res.partner"].search(found)), 1)

    def test_looking_leaves_no_trace(self):
        self.native(self.ana, "ai_tool_get_fields", {"model_name": "res.partner"}, self.chat())
        self.assertFalse(self.last(self.ana))

    def test_an_error_is_the_one_of_odoo(self):
        with self.assertRaisesRegex(ValueError, "No records were found"):
            self.shop.active = False
            self.change(self.ana, self.chat(confirmed=True), color=3)

    def test_a_tool_that_somebody_wrote(self):
        self.env["ir.actions.server"].create(
            {
                "name": "Paint",
                "ai_tool_name": "paint",
                "model_id": self.env["ir.model"]._get("res.partner").id,
                "state": "code",
                "use_in_ai": True,
                "code": f"env['res.partner'].browse({self.shop.id}).write({{'color': 9}})",
            }
        )
        self.rule(outcome="block")
        self.native(self.ana, "paint", {}, self.app())
        self.assertEqual(self.shop.color, 1)

    # Our tools, in the AI of Odoo

    def test_our_tools(self):
        said = self.chat()
        arguments = {"model": "res.partner", "ids": self.shop.ids}
        self.assertIsNone(self.native(self.ana, "skillforge_archive", arguments, said))
        self.assertIn("Taller Norte", str(said["user_input_request"]["body"]))
        self.native(self.ana, "skillforge_archive", arguments, self.chat(confirmed=True))
        self.assertFalse(self.shop.active)
        operation = self.last(self.ana)
        args = {"operation": operation.id}
        said = self.chat()
        self.native(self.ana, "skillforge_undo_operation", args, said)
        self.assertIn("Undo", str(said["user_input_request"]["body"]))
        self.assertFalse(self.shop.active)
        self.native(self.ana, "skillforge_undo_operation", args, self.chat(always=True))
        self.assertFalse(self.shop.active)
        self.native(self.ana, "skillforge_undo_operation", args, self.chat(confirmed=True))
        self.assertTrue(self.shop.active)

    def test_a_document_is_created_with_its_lines(self):
        line = {"name": "Reception", "type": "contact"}
        values = json.dumps({"name": "Taller Sur", "child_ids": [line]})
        arguments = {"model": "res.partner", "values": values}
        self.native(self.ana, "skillforge_create", arguments, self.app())
        operation = self.last(self.ana)
        self.assertEqual(operation.state, "waiting")
        self.assertEqual(len(operation.effects), 2)
        operation.with_user(self.ana).action_accept()
        made = self.env["res.partner"].search([("name", "=", "Taller Sur")])
        self.assertEqual(made.child_ids.name, "Reception")

    def test_a_document_without_its_lines_is_not_asked_for(self):
        if "sale.order" not in self.env:
            self.skipTest("Sales is not installed")
        self.ana.group_ids += self.env.ref("sales_team.group_sale_salesman")
        partner = {"field": "partner_id", "value": self.shop.id, "x2m_link_ids": None}
        arguments = {
            "explanation": "New",
            "preview_menu_id": None,
            "model_name": "sale.order",
            "values": [{"field_values": [partner]}],
        }
        result = self.native(self.ana, "ai_tool_create_records", arguments, self.app())
        self.assertIn("skillforge_create", result["error"])
        self.assertFalse(self.last(self.ana))
        # In the chat of Odoo the lines come right after, so nobody is in the way.
        said = self.chat()
        self.native(self.ana, "ai_tool_create_records", arguments, said)
        self.assertTrue(said["user_input_request"])

    def test_what_the_company_wants_is_told(self):
        self.env["skillforge.guide"].create({"name": "Quotes", "when": "Always", "text": "Say hello"})
        agent = self.env.ref("ai.ai_default_agent")
        self.assertIn("Say hello", agent.with_user(self.ana).sudo()._get_instructions())
        self.assertIn(self.env.ref("odoo_ai_skillforge_ai.ai_skill_skillforge"), agent.skill_ids)

    def test_what_an_administrator_turns_off_stays_off(self):
        action = self.env.ref("odoo_ai_skillforge_ai.ai_tool_delete")
        action.use_in_ai = False
        self.env["skillforge.tools"]._sync_native()
        self.assertFalse(action.use_in_ai)

    def test_every_tool_is_there_once(self):
        tools = self.env["ir.actions.server"].search([("skillforge_tool", "!=", False)])
        self.assertEqual(len(tools), len(set(tools.mapped("skillforge_tool"))))
        self.assertNotIn("search", tools.mapped("skillforge_tool"))


@tagged("post_install", "-at_install")
class TestSession(TestAICallbackCommon):
    """A whole conversation in the chat of Odoo, with a model that is made up."""

    def setUp(self):
        super().setUp()
        self.env["skillforge.rule"].search([]).active = False
        self.shop = self.env["res.partner"].create({"name": "Taller Norte"})
        self.talk = self._create_ai_session(self.agent)
        self.archive = self.env.ref("odoo_ai_skillforge_ai.ai_tool_archive")

    def ask(self):
        call = self.mock_tool_response(self.archive, {"model": "res.partner", "ids": self.shop.ids})
        with (
            self.mock_default_tools(self.archive),
            self.mock_callback_completions([call]),
        ):
            self._post_user_message_on_session(self.talk, "Archive Taller Norte")
        return call[0]["call_id"]

    def test_yes_in_the_chat(self):
        call_id = self.ask()
        self.assertTrue(self.shop.active)
        asked = self.talk.pending_tool_call["user_input_request"]
        self.assertIn("Taller Norte", asked["body"])
        with (
            self.mock_default_tools(self.archive),
            self.mock_callback_completions([self.mock_text_response("Done")]),
        ):
            self._confirm_pending_tool(self.talk)
        self.assertFalse(self.talk.pending_tool_call)
        self.assertTrue(self._get_tool_result(self.talk, call_id)["success"])
        self.assertFalse(self.shop.active)
        operation = self.env["skillforge.operation"].search([], limit=1)
        self.assertEqual((operation.state, operation.res_id), ("done", self.shop.id))

    def test_a_rule_answers_in_the_chat(self):
        self.env["skillforge.rule"].create(
            {
                "name": "Customers stay",
                "model_id": self.env["ir.model"]._get("res.partner").id,
                "outcome": "block",
            }
        )
        call = self.mock_tool_response(self.archive, {"model": "res.partner", "ids": self.shop.ids})
        with (
            self.mock_default_tools(self.archive),
            self.mock_callback_completions([call, self.mock_text_response("It is not allowed")]),
        ):
            self._post_user_message_on_session(self.talk, "Archive Taller Norte")
        self.assertTrue(self.shop.active)
        told = self._get_tool_result(self.talk, call[0]["call_id"])
        self.assertIn("Customers stay", str(told["result"]))
