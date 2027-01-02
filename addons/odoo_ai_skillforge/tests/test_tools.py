# Copyright 2026 jairogelpi

from importlib.util import find_spec
from unittest import skipUnless
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestTools(SkillforgeCase):
    @mute_logger("odoo.sql_db")
    def test_slow_query_recovers_and_restores_timeout(self):
        cr = self.env.cr
        cr.execute("SHOW statement_timeout")
        previous = cr.fetchone()
        with patch("odoo.addons.odoo_ai_skillforge.models.skillforge_tools.SEARCH_TIMEOUT_MS", 30), patch.object(
            type(self.env["skillforge.tools"]), "_tool_search", side_effect=lambda args: cr.execute("SELECT pg_sleep(0.3)")
        ):
            outcome, __ = self.as_ai(self.ana, "search", {"model": "res.partner"})
        self.assertFalse(outcome["ok"])
        self.assertIn("record IDs", outcome["error"])
        cr.execute("SHOW statement_timeout")
        self.assertEqual(cr.fetchone(), previous)
        cr.execute("SET LOCAL statement_timeout = '4s'")
        self.use("search", model="res.partner", limit=1)
        cr.execute("SHOW statement_timeout")
        self.assertEqual(cr.fetchone()[0], "4s")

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

    def test_a_wrong_field_tells_the_right_one(self):
        for name in ("colour", "city_name"):
            outcome, __ = self.as_ai(self.ana, "search", {"model": "res.partner", "fields": [name]})
            self.assertFalse(outcome["ok"])
            self.assertIn({"colour": "color", "city_name": "city"}[name], outcome["error"])
        outcome, __ = self.as_ai(self.ana, "search", {"model": "res.partner", "fields": ["zzqq"]})
        self.assertTrue(outcome["error"].endswith("zzqq."), outcome)

    def test_calculate(self):
        best = "best = min((a * 7 + b * 9, a, b) for a in range(50) for b in range(50) if a + 2 * b >= 40)\nprint(best)"
        self.assertEqual(self.use("calculate", code=best)["printed"].strip(), "(180, 0, 20)")
        for code in ("import os\nos.listdir('/')", "open('/etc/passwd').read()", "1 / 0", "while True: pass", "this is not a program"):
            outcome, operation = self.as_ai(self.ana, "calculate", {"code": code})
            self.assertFalse(outcome["ok"], code)
            self.assertFalse(operation)

    @skipUnless(find_spec("ortools"), "Optional solver")
    def test_cheapest_plan(self):
        ways = [
            {"item": "leg", "name": "A", "price": 2, "least": 10, "most": 30}, {"item": "leg", "name": "B", "price": 3.5, "supplier": "Wood"},
            {"item": "table", "name": "Make", "price": 5, "uses": {"leg": 4}, "takes": {"bench": 45}, "starts": "2030-01-05", "day": "2030-01-08"},
            {"item": "stool", "name": "Make stool", "price": 2, "uses": {"leg": 3}, "takes": {"bench": 15}},
            {"item": "table", "name": "Bought", "price": 16, "supplier": "Wood"}]
        args = {"needs": [{"item": "table", "quantity": 6, "day": "2030-01-09"}, {"item": "stool", "quantity": 4}], "ways": ways, "stock": {"leg": 3}, "limits": {"bench": 300}}
        # The bench is enough for 5 tables with the stools, and both use the same legs: 29 of A.
        found = self.use("cheapest_plan", **args)
        self.assertEqual((found["cost"], found["best"]), (5 * 5 + 4 * 2 + 29 * 2 + 16, True), found)
        self.assertNotIn("A", [step["name"] for step in self.use("cheapest_plan", **args, first="fewest suppliers")["steps"]])
        for wrong in ({"limits": {}}, {"ways": ways[:1]}, {"ways": [{"item": "table"}]}, {"ways": [{**ways[0], "price": "a"}]}, {"stock": {"leg": "x"}}, {"ways": [{**ways[2], "uses": 4}]}):
            outcome, operation = self.as_ai(self.ana, "cheapest_plan", {**args, **wrong})
            self.assertFalse(outcome["ok"], wrong)
            self.assertFalse(operation)

    def test_custom_fields_not_on_form(self):
        self.env["ir.model.fields"].create([
            {"model_id": self.env["ir.model"]._get("res.partner").id,
             "name": name, "field_description": name, "ttype": "integer"}
            for name in ("x_sf_batch", "x_sf_secret", "x_sf_units")
        ])
        result = self.use("describe_document", model="res.partner")
        names = {row["field"] for row in result["fields"]}
        self.assertTrue({"x_sf_batch", "x_sf_units"} <= names)
        self.assertNotIn("x_sf_secret", names)
        self.assertEqual(self.use("describe_document", model="res.partner", custom_offset=999)["fields"], [])
        jobs = self.env["skillforge.program"].with_user(self.ana)
        self.assertTrue(jobs._schema_digest("res.partner", "#{id}", {"x_sf_batch": 0}))

    def test_installed_business_models(self):
        admin = self.env.ref("base.user_admin")
        for model in ("sale.order", "purchase.order", "stock.picking", "account.move",
                      "mrp.production", "crm.lead"):
            if model not in self.env:
                continue
            with self.subTest(model=model):
                description = self.use("describe_document", admin, model=model)
                self.assertEqual(description["model"], model)
                self.assertTrue(description["fields"])
                result = self.use("search", admin, model=model, limit=1)
                self.assertLessEqual(len(result["records"]), 1)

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

    def test_nothing_is_told_of_what_cannot_be_seen(self):
        other = self.env["res.company"].create({"name": "Other"})
        hidden = self.env["res.partner"].create({"name": "Hidden Ltd", "company_id": other.id})
        outcome, __ = self.update(self.ana, parent_id=hidden.id)
        self.assertFalse(outcome["ok"])
        self.assertNotIn("Hidden", outcome["error"])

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
