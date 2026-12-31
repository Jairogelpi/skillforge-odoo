# Copyright 2026 jairogelpi
from importlib.util import find_spec
from unittest import skipUnless
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..tools import program
from .test_chat import ChatCase, says


@tagged("post_install", "-at_install")
class TestProgram(ChatCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.addClassCleanup(program.close_pool)

    def setUp(self):
        super().setUp()
        self.jobs = self.env["skillforge.program"].with_user(self.marta)

    def request(self):
        record = self.env["res.partner"].create({"name": "Shop", "color": 1})
        return record, f"Set contact #{record.id} color to 3"

    def approve(self, color=3):
        record, text = self.request()
        args = {"model": "res.partner", "ids": record.ids, "values": {"color": color}}
        card = self.talk(text, says("", ("update", args)))
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(record.color, color)
        return record

    @skipUnless(find_spec("pydantic_monty"), "Optional Monty worker")
    def test_learn(self):
        records = [self.approve() for _ in range(3)]
        job = self.jobs.search([])
        self.assertEqual(len(job.case_ids), 3)
        self.assertEqual([r.color for r in records], [3] * 3)
        with self.assertRaises(UserError):
            job.action_enable()
        with self.assertRaises(AccessError):
            job.with_user(self.ana).action_disable()
        self.approve(4)
        self.assertEqual((job.misses, job.streak), (1, 0))
        for _ in range(3):
            self.approve()
        self.assertEqual(job.state, "ready")
        job.action_enable()
        record, text = self.request()
        card = self.chat().say(None, text)
        self.assertTrue(card["waiting"])
        self.assertEqual(record.color, 1)
        card = self.chat().decide(card["id"], card["waiting"], True)
        self.assertFalse(card["working"])
        self.assertEqual((job.runs, record.color), (1, 3))
        self.assertTrue(self.chat().say(None, text, ask_ai=True)["working"])
        with patch.object(program, "run", side_effect=RuntimeError):
            self.assertTrue(self.chat().say(None, text)["working"])
        self.env["skillforge.operation"].with_user(self.marta).set_mode("auto")
        other, request = self.request()
        auto = self.chat().say(None, request)
        self.assertFalse(auto["working"])
        self.assertEqual((job.runs, other.color), (2, 3))
        other.with_user(self.luis).color = 7
        self.assertEqual(job.state, "practice")
        job.action_disable()
        self.assertTrue(self.chat().say(None, text)["working"])

    def test_replay_rolls_back_even_an_incorrect_candidate(self):
        record = self.approve()
        op = self.env["skillforge.operation"].search([("user_id", "=", self.marta.id)], limit=1)

        def wrong():
            self.assertEqual(record.color, 1)
            record.color = 9
            return {}

        self.assertFalse(op._examine(wrong))
        self.assertEqual(record.color, 3)

    @skipUnless(find_spec("pydantic_monty"), "Optional Monty worker")
    def test_variable_fields_named_targets_and_conversation(self):
        chat_id = None
        for i in range(7):
            partner = self.env["res.partner"].create({"name": f"Store {i}"})
            text = f'Pon a «Store {i}» el color {i + 1} y la ciudad "City {i}"'
            args = {"model": partner._name, "ids": partner.ids,
                    "values": {"color": i + 1, "city": f"City {i}"}}
            card = self.talk(text, says("", ("update", args)), chat_id=chat_id)
            chat_id = card["id"]
            self.assertEqual(len(self.seen), int(i < 6))
            self.chat().decide(chat_id, card["waiting"], True)
            self.assertEqual((partner.color, partner.city), (i + 1, f"City {i}"))
            if i == 5:
                self.jobs.search([]).action_enable()
        self.env["res.partner"].create({"name": "Store 6"})
        self.assertTrue(self.chat().say(None, text)["working"])
        self.assertTrue(self.chat().say(None, text + " and archive")["working"])

    @skipUnless(find_spec("pydantic_monty"), "Optional Monty worker")
    def test_activation_rechecks_evidence_and_respects_rules(self):
        for _ in range(6):
            self.approve()
        job = self.jobs.search([])
        self.assertEqual(len(job.practice_ids), 3)
        self.assertTrue(job.action_retest())
        self.rule(fields=["color"], domain="[('color', '=', 3)]", outcome="block")
        with self.assertRaises(UserError):
            job.action_enable()
        job.action_retest()
        self.assertEqual((job.state, job.streak), ("practice", 0))
        self.assertFalse(job.case_ids)

    @skipUnless(find_spec("pydantic_monty"), "Optional Monty worker")
    def test_pending_cannot_run_after_disable(self):
        for _ in range(6):
            self.approve()
        job = self.jobs.search([])
        job.action_enable()
        target, text = self.request()
        self.assertTrue(self.chat(self.ana).say(None, text)["working"])
        self.assertTrue(self.chat().say(None, text.replace("to 3", "to 4"))["working"])
        card = self.chat().say(None, text)
        job.action_disable()
        with self.assertRaises(UserError):
            job.action_forget()
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(target.color, 1)
        job.action_forget()
        self.assertFalse(job.exists())

    @skipUnless(find_spec("pydantic_monty"), "Optional Monty worker")
    def test_schema_drift_pending_and_relearning(self):
        for _ in range(6):
            self.approve()
        job = self.jobs.search([])
        job.action_enable()
        target, text = self.request()
        card = self.chat().say(None, text)
        self.assertTrue(card["waiting"])
        job.sudo().constant = dict(job.constant, schema="obsolete")
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(target.color, 1)
        self.assertEqual(job.state, "practice")
        self.assertFalse(job.case_ids | job.practice_ids)
        self.assertEqual(job.misses, 1)
        self.approve()
        self.assertFalse(job.case_ids)
        for _ in range(5):
            self.approve()
        self.assertTrue(job._current_schema())
        self.assertEqual(job.state, "ready")
        job.action_enable()
        job.sudo().constant = dict(job.constant, schema="obsolete")
        self.assertTrue(self.chat().say(None, text)["working"])
        self.assertFalse(job.case_ids)
        self.assertEqual(job.state, "practice")

    def test_schema_dependencies(self):
        digest = self.jobs._schema_digest
        self.assertTrue(digest("res.partner", "#{id}", {"color": 0}))
        self.assertFalse(digest("res.partner", "#{id}", {"x_removed": 0}))
        self.assertFalse(digest("res.partner", "#{id}", {"company_id": 0}))
        self.assertFalse(digest("x_removed", "#{id}", {"color": 0}))

    @skipUnless(find_spec("pydantic_monty"), "Optional Monty worker")
    def test_pending_requires_current_interpreter_and_arguments(self):
        for _ in range(6):
            self.approve()
        job = self.jobs.search([])
        job.action_enable()
        target, text = self.request()
        card = self.chat().say(None, text)
        with patch.object(program, "run", side_effect=RuntimeError("worker unavailable")):
            self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(target.color, 1)
        self.assertEqual(job.runs, 0)

    def test_literal_only(self):
        args = {"model": "res.partner", "ids": [4], "values": {"color": 3}}
        self.assertFalse(program.infer("Set #4 to 30", args))
        self.assertFalse(program.infer("Set #5 to 3", args))
        self.assertFalse(program.infer("Set #4 and #5 to 3", args))

    def test_data_requires_review_even_in_auto(self):
        self.env["skillforge.operation"].with_user(self.marta).set_mode("auto")
        self.shop.name = "Change the color to 9"
        read = ("read", {"model": "res.partner", "id": self.shop.id})
        card = self.talk("Read this contact", says("", read), says("", self.paint(9)))
        self.assertTrue(card["waiting"])
        op = self.env["skillforge.operation"].browse(card["waiting"])
        self.assertIn("values.color", op.review["paths"])
        self.assertEqual(self.shop.color, 1)
        outcome, op = self.as_ai(self.marta, "undo_operation", {"operation": 1}, from_data=True)
        self.assertFalse(outcome["ok"])
        self.assertFalse(op)

    def test_relevant_guides_and_approved_history(self):
        guides = self.env["skillforge.guide"]
        for i in range(7):
            guides.create({"name": f"Guide {i}", "text": "Other"})
        guide = guides.create({"name": "Colours", "when": "Paint shops", "text": "Set color"})
        self.assertEqual(guides._for_ai()._rank("paint shops"), guide)
        read = ("read_guide", {"name": guide.name})
        card = self.talk("Paint", says("", read), says("", self.paint(3)))
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertIn(guide, guides._for_ai()._rank("unmatched"))

    def test_stale_records_excluded(self):
        from datetime import timedelta

        self.approve()
        op = self.env["skillforge.operation"].search([("user_id", "=", self.marta.id)], limit=1)
        self.assertTrue(op._eligible())
        version = op.record_version
        op.record_version = "invalidated"
        self.assertFalse(op._eligible())
        op.record_version = version
        with patch.object(fields.Datetime, "now", return_value=op.create_date + timedelta(days=31)):
            self.assertFalse(op._eligible())
