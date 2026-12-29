# Copyright 2026 jairogelpi

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from ..tools.acting import RuleStop
from .common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestGuard(SkillforgeCase):
    def test_a_rule_looks_at_the_record_whoever_writes(self):
        self.rule()
        with self.working(), self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).write({"color": 7})
        with self.working(), self.assertRaises(RuleStop):
            self.env["res.partner"].with_user(self.ana).create({"name": "Other", "color": 9})
        self.shop.with_user(self.ana).write({"color": 7})
        self.assertEqual(self.shop.color, 7, "people are not stopped by a rule for the AI")

    def test_every_record_counts_and_not_only_the_first(self):
        self.rule()
        others = self.env["res.partner"].create([{"name": "A"}, {"name": "B", "ref": "x"}])
        with self.working(), self.assertRaises(RuleStop):
            (self.shop + others).with_user(self.ana).write({"color": 8})

    def test_what_already_was_like_that_is_not_stopped(self):
        self.shop.color = 9
        self.rule()
        with self.working():
            self.shop.with_user(self.ana).write({"comment": "Call first"})
        with self.working(), self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).write({"color": 8})

    def test_only_if_a_field_changes(self):
        self.rule(domain="[]", fields=["email"])
        with self.working():
            self.shop.with_user(self.ana).write({"color": 8})
        with self.working(), self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).write({"email": "a@example.com"})

    def test_delete(self):
        self.rule(domain="[]", trigger="delete", outcome="block")
        with self.working():
            self.shop.with_user(self.ana).write({"color": 8})
        with self.working(), self.assertRaises(RuleStop):
            self.shop.unlink()
        self.assertTrue(self.shop.exists())

    def test_a_computed_value_is_looked_at(self):
        """Nobody writes the full name: it changes because of another field."""
        self.rule(domain="[('complete_name', 'ilike', 'gold')]")
        with self.working(), self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).write({"name": "Gold"})
            self.env.flush_all()

    def test_for_everybody(self):
        self.rule(who="all")
        with self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).write({"color": 7})
        self.shop.with_user(self.marta).write({"color": 7})
        self.assertEqual(self.shop.color, 7, "whoever says yes does not ask themself")
        self.shop.color = 0
        self.assertEqual(self.shop.color, 0, "what Odoo does alone is not looked at")

    def test_block_stops_even_who_decides(self):
        self.rule(who="all", outcome="block")
        with self.assertRaises(RuleStop):
            self.shop.with_user(self.marta).write({"color": 7})

    def test_a_robot_follows_the_rules_of_the_ai(self):
        self.rule()
        self.luis.skillforge_robot = True
        with self.assertRaises(RuleStop):
            self.shop.with_user(self.luis).write({"color": 7})

    def test_a_rule_that_is_off_or_of_another_company_does_nothing(self):
        rule = self.rule()
        rule.active = False
        with self.working():
            self.shop.with_user(self.ana).write({"color": 7})
        other = self.env["res.company"].create({"name": "Other company"})
        rule.write({"active": True, "company_id": other.id})
        self.shop.color = 1
        with self.working():
            self.shop.with_user(self.ana).write({"color": 8})
        self.shop.write({"company_id": self.company.id, "color": 1})
        rule.company_id = self.company
        with self.working(), self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).write({"color": 8})

    def test_a_context_from_outside_opens_nothing(self):
        self.rule(who="all")
        opened = {"skillforge_acting": True, "granted": True}
        with self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).with_context(**opened).write({"color": 7})

    def test_wrong_rules_are_not_saved(self):
        with self.assertRaises(ValidationError):
            self.rule(domain="[('not_a_field', '=', 1)]")
        with self.assertRaises(ValidationError):
            self.rule(domain="nonsense(")
        with self.assertRaises(ValidationError):
            self.rule(model="ir.cron", domain="[]")

    def test_only_managers_touch_the_rules(self):
        rule = self.rule()
        with self.assertRaises(UserError):
            rule.with_user(self.ana).write({"active": False})
        with self.assertRaises(UserError):
            self.env["skillforge.rule"].with_user(self.ana).starters_data()

    def test_the_past_are_the_real_records(self):
        self.env["res.partner"].create([{"name": f"P{i}", "color": 8} for i in range(3)])
        before = self.env["res.partner"].search_count([("color", ">", 5)])
        rule = self.rule()
        self.assertEqual(rule.past_count, before)
        found = self.env["res.partner"].search(rule.action_see_past()["domain"])
        self.assertTrue(all(p.color > 5 for p in found))

    def test_a_ready_made_rule_speaks_every_language(self):
        self.env["res.lang"]._activate_lang("es_ES")
        self.env["ir.module.module"]._load_module_terms(["odoo_ai_skillforge"], ["es_ES"])
        ids = self.env["skillforge.rule"].with_user(self.marta).add_starters({"delete_contact": None})
        rule = self.env["skillforge.rule"].browse(ids)
        self.assertEqual(rule.with_context(lang="en_US").name, "Delete contacts")
        self.assertEqual(rule.with_context(lang="es_ES").name, "Borrar contactos")
        self.assertIn("Archivar", rule.with_context(lang="es_ES").reason)

    def test_starters_fit_the_apps_that_are_installed(self):
        areas = self.env["skillforge.rule"].with_user(self.marta).starters_data()
        keys = {starter["key"] for area in areas for starter in area["starters"]}
        self.assertIn("delete_contact", keys)
        self.assertEqual("discount" in keys, "sale.order.line" in self.env)
        self.env["skillforge.rule"].with_user(self.marta).add_starters(dict.fromkeys(keys))
        rules = self.env["skillforge.rule"].search([("starter", "in", list(keys))])
        self.assertEqual(len(rules), len(keys))
        for rule in rules:
            rule._past()
