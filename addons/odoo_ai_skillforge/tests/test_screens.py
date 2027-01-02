# Copyright 2026 jairogelpi

from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from ..tools import llm_client
from .common import SkillforgeCase
from .test_chat import says
from .test_flow import FLOW


@tagged("post_install", "-at_install")
class TestScreens(SkillforgeCase, HttpCase):
    """What a person does with the mouse, in a real browser."""

    def test_turn_on_a_ready_made_rule(self):
        rules = self.env["skillforge.rule"].with_context(active_test=False)
        rules.search([("starter", "=", "delete_contact")]).unlink()
        self.start_tour("/odoo/skillforge", "skillforge_rules", login="sf_marta")
        rule = rules.search([("starter", "=", "delete_contact")])
        self.assertEqual((len(rule), rule.outcome), (1, "block"))

    def test_ask_say_yes_and_undo(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_str("skillforge.ai_url", "https://llm.example.com/v1")
        params.set_str("skillforge.ai_model", "small")
        paint = {"model": "res.partner", "ids": self.shop.ids, "values": {"color": 3}}
        answers = iter([says("I paint it.", ("update", paint)), says("It is painted.")])
        with patch.object(llm_client, "converse", side_effect=lambda *args: next(answers)):
            self.start_tour("/odoo/skillforge-assistant", "skillforge_assistant", login="sf_marta")
        operation = self.env["skillforge.operation"].search([("user_id", "=", self.marta.id)])
        self.assertEqual(operation.state, "undone")
        self.assertEqual(self.shop.color, 1)

    def test_keep_a_question_and_see_what_is_saved(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_str("skillforge.ai_url", "https://llm.example.com/v1")
        params.set_str("skillforge.ai_model", "small")
        params.set_float("skillforge.ai_limit", 10)
        self.shop.city = "Zamora"
        look = {"model": "res.partner", "domain": '[["name","=","Taller Norte"]]', "fields": ["city"]}
        used = {"fresh": 9000, "reused": 0, "stored": 0, "output": 90, "cost": 0.015}
        answers = iter(
            {**reply, "usage": used} for reply in (says("", ("search", look)), says("In Zamora."))
        )
        with patch.object(llm_client, "converse", side_effect=lambda *args: next(answers)):
            self.start_tour("/odoo/skillforge-assistant", "skillforge_keep_a_question", login="sf_marta")
        self.start_tour("/odoo/skillforge-savings", "skillforge_savings", login="sf_marta")

    def test_look_at_the_history(self):
        self.env["skillforge.operation"].with_user(self.marta).set_mode("auto")
        self.update(self.marta, color=3)
        self.start_tour("/odoo/skillforge-history", "skillforge_history", login="sf_marta")

    def test_program_screen(self):
        job = self.env["skillforge.program"].create({
            "user_id": self.marta.id, "company_id": self.company.id,
            "model": "res.partner", "field_name": "color",
            "pattern": "update #{id} to {n1}",
            "constant": {"version": 2, "slots": {"color": 0}, "fixed": {"color": 3}},
        })
        self.start_tour("/odoo/skillforge-programs", "skillforge_programs", login="sf_marta")
        self.assertEqual(job.state, "off")

    def test_skills_screen(self):
        for color, city in enumerate(("Lugo", "Vigo", "Soria"), 1):
            self.env["res.partner"].create({"name": city, "city": city})
            _, op = self.as_ai(self.marta, "flow", {"text": f"Pinta los contactos de «{city}» con el color {color}", "flow": FLOW}, confirmed=True, seen=True)
            op.with_user(self.marta).action_accept()
        self.env["skillforge.skill"]._count(self.company)
        self.start_tour("/odoo/skillforge-skills", "skillforge_skills", login="sf_marta")

    def test_a_person_is_told_what_a_rule_says(self):
        self.rule(who="all", fields=["phone"], domain="[]")
        self.start_tour(
            f"/odoo/res.partner/{self.shop.id}", "skillforge_person_meets_a_rule", login="sf_ana"
        )
        self.assertFalse(self.shop.phone)
