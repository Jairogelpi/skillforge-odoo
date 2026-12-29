# Copyright 2026 jairogelpi

from odoo.tests import tagged

from .common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestTools(SkillforgeCase):
    def use(self, name, user=None, /, **arguments):
        outcome, __ = self.as_ai(user or self.ana, name, arguments)
        self.assertTrue(outcome["ok"], outcome)
        return outcome["result"]

    def test_look(self):
        found = self.use("search", model="res.partner", domain='[["name","=","Taller Norte"]]', fields=["color"])
        self.assertEqual(found["records"], [{"id": self.shop.id, "name": "Taller Norte", "color": 1}])
        read = self.use("read", model="res.partner", id=self.shop.id)
        self.assertEqual(read["record"]["name"], "Taller Norte")
        summed = self.use("summarize", model="res.partner", domain='[["color","=",1]]', group_by=["color"])
        self.assertGreaterEqual(summed["groups"][0]["count"], 1)
        self.assertTrue(self.use("describe_document", model="res.partner")["fields"])
        self.use("find_documents", about="contact")

    def test_what_is_closed(self):
        for model in ("ir.config_parameter", "res.users", "ir.model.access", "skillforge.rule", "mail.message", "nothing"):
            outcome, __ = self.as_ai(self.marta, "search", {"model": model})
            self.assertFalse(outcome["ok"], model)
        outcome, __ = self.as_ai(self.ana, "search", {"model": "res.partner", "fields": ["signup_token"]})
        self.assertFalse(outcome["ok"])

    def test_writes_with_names(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        self.use("update", model="res.partner", ids=[self.shop.id], values={"country_id": "Spain"})
        self.assertEqual(self.shop.country_id.code, "ES")
        outcome, __ = self.update(self.ana, country_id="Nowhere land")
        self.assertIn("Nowhere land", outcome["error"])
        outcome, __ = self.update(self.ana, not_a_field=1)
        self.assertIn("not_a_field", outcome["error"])
        self.use("create", model="res.partner", values={
            "name": "With people", "child_ids": [{"name": "Eva"}],
        })
        self.assertTrue(self.env["res.partner"].search([("name", "=", "Eva")]).parent_id)
        self.use("write_note", model="res.partner", id=self.shop.id, text="<b>Hi</b>")
        self.assertIn("&lt;b&gt;", self.shop.message_ids[0].body)
        self.use("schedule_activity", model="res.partner", id=self.shop.id, summary="Call", date="2030-01-02")
        self.assertEqual(self.shop.activity_ids.summary, "Call")

    def test_rules_and_guides_by_talking(self):
        names = {tool.name for tool in self.env["skillforge.tools"].with_user(self.ana)._allowed()}
        self.assertNotIn("propose_rule", names)
        self.env["skillforge.operation"].with_user(self.marta).set_mode("auto")
        arguments = {"name": "Red ones", "model": "res.partner", "domain": '[["color","=",9]]', "outcome": "block"}
        self.assertFalse(self.as_ai(self.ana, "propose_rule", arguments)[0]["ok"])
        self.use("propose_rule", self.marta, **arguments)
        self.assertIn("Red ones", [r["rule"] for r in self.use("list_rules")["rules"]])
        self.assertFalse(self.update(self.ana, color=9)[0]["ok"])
        self.use("save_guide", self.marta, name="Contacts", when="Always", text="Be polite")
        self.assertEqual(self.use("read_guide", name="contacts")["text"], "Be polite")
        last = self.use("list_operations", self.marta)["operations"][0]
        self.use("undo_operation", self.marta, operation=last["operation"])
        self.assertFalse(self.env["skillforge.guide"].search([("name", "=", "Contacts")]))
