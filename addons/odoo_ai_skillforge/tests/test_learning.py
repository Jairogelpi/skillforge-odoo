# Copyright 2026 jairogelpi

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestLearning(SkillforgeCase):
    def correct(self, times):
        """The AI writes a phone and a person leaves another one."""
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        for number in range(times):
            partner = self.env["res.partner"].create({"name": f"Client {number}"})
            outcome, __ = self.update(self.ana, partner, phone=f"60000000{number}")
            self.assertTrue(outcome["ok"], outcome)
            partner.with_user(self.luis).phone = f"+34 60000000{number}"

    def test_only_what_people_correct_counts(self):
        self.correct(1)
        Correction = self.env["skillforge.correction"]
        found = Correction.search([("field_name", "=", "phone"), ("record_name", "=", "Client 0")])
        self.assertEqual((found.was, found.now), ("600000000", "+34 600000000"))
        partner = self.env["res.partner"].browse(found.res_id)
        partner.with_user(self.luis).phone = "somewhere else"
        partner.with_user(self.luis).email = "x@example.com"
        self.assertEqual(Correction.search_count([("res_id", "=", partner.id)]), 1)
        self.assertFalse(self.env["skillforge.suggestion"].search([("field_name", "=", "phone")]))

    def test_repeated_corrections_make_a_suggestion_and_nothing_else(self):
        rules = self.env["skillforge.rule"].search_count([])
        self.correct(3)
        suggestion = self.env["skillforge.suggestion"].search([("field_name", "=", "phone")])
        self.assertEqual(len(suggestion.correction_ids), 3)
        self.assertEqual(self.env["skillforge.rule"].search_count([]), rules)
        with self.assertRaises(UserError):
            suggestion.with_user(self.ana).action_rule()
        suggestion.with_user(self.marta).action_rule()
        self.assertFalse(suggestion.active)
        partner = self.env["res.partner"].create({"name": "One more"})
        __, operation = self.update(self.ana, partner, phone="1")
        self.assertEqual(operation.sudo().state, "asked")

    def test_a_suggestion_becomes_part_of_a_guide(self):
        self.correct(3)
        suggestion = self.env["skillforge.suggestion"].search([("field_name", "=", "phone")])
        guide = self.env["skillforge.guide"].create({"name": "Contacts", "text": "Be polite."})
        Ai = self.env.registry["skillforge.ai"]
        with patch.object(Ai, "_complete", return_value="Write phones with +34."):
            text = suggestion.with_user(self.marta).action_write()
        suggestion.with_user(self.marta).action_guide(text, guide.id)
        self.assertEqual(guide.text, "Be polite.\n\nWrite phones with +34.")
        self.assertEqual(guide.version, 2)

    def test_versions_of_a_guide(self):
        guide = self.env["skillforge.guide"].with_user(self.marta).create(
            {"name": "Quotes", "text": "One"}
        )
        guide.text = "Two"
        guide.sequence = 3
        self.assertEqual(guide.version_ids.mapped("number"), [2, 1])
        guide.version_ids[-1].action_use()
        self.assertEqual((guide.text, guide.version), ("One", 3))
        with self.assertRaises(UserError):
            guide.version_ids[0].write({"text": "Other"})
