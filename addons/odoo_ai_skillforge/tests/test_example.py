# Copyright 2026 jairogelpi

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestExample(SkillforgeCase):
    def test_it_comes_and_goes_without_a_trace(self):
        Example = self.env["skillforge.example"].with_user(self.marta)
        models = ("skillforge.operation", "skillforge.suggestion", "skillforge.correction",
                  "skillforge.rule", "skillforge.guide", "skillforge.event", "res.partner")
        count = lambda: [self.env[m].sudo().with_context(active_test=False).search_count([]) for m in models]
        before = count()
        with self.assertRaises(UserError):
            Example.with_user(self.ana).load()
        Example.load()
        Example.load()
        self.assertTrue(Example._is_loaded())
        self.assertEqual(count()[-1], before[-1], "It touches no document")
        screen = self.env["skillforge.suggestion"].with_user(self.marta).screen_data()
        suggestion = self.env["skillforge.suggestion"].with_user(self.marta).browse(
            screen["suggestions"][0]["id"]
        )
        self.assertEqual(screen["suggestions"][0]["count"], 3)
        with self.assertRaises(UserError):
            suggestion.action_rule()
        suggestion.action_forget()
        Example.remove()
        self.assertEqual(count(), before)

    def test_the_door_of_the_apps(self):
        Settings = self.env["res.config.settings"]
        params = self.env["ir.config_parameter"].sudo()
        self.assertTrue(Settings.create({}).skillforge_apps_open)
        Settings.create({"skillforge_apps_open": False}).execute()
        self.assertTrue(params.get_bool("skillforge.apps_closed"))
        Settings.create({"skillforge_apps_open": True}).execute()
        self.assertFalse(params.get_bool("skillforge.apps_closed"))
