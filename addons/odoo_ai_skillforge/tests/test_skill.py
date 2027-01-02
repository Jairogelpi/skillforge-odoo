from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..tools import llm_client
from .test_flow import FLOW, FlowCase


@tagged("post_install", "-at_install")
class TestSkill(FlowCase):
    """What was learned can be seen, turned off and put back as it was."""

    def skill(self, user=None):
        self.env["skillforge.skill"]._count(self.company)
        return self.env["skillforge.skill"].with_user(user or self.marta).search([("user_id", "=", self.marta.id), ("kind", "=", "flow")])

    def reuse(self, city, accept=True):
        self.city(city)
        result, op = self.ask(self.text(city, 2))
        if op and accept:
            op.with_user(self.marta).action_accept()
        return op.sudo()

    def test_it_is_told(self):
        # In the history, what was asked for and not the name of the tool.
        self.assertEqual(self.teach("Lugo", 1).name, self.text("Lugo", 1))
        self.assertFalse(self.skill())
        self.teach("Vigo", 2)
        self.teach("Soria", 3)
        skill = self.skill()
        self.assertEqual((skill.state, skill.user_id, skill.runs, skill.failures), ("on", self.marta, 0, 0))
        self.assertIn("Updates: Contact (Color Index)", skill.about)
        self.assertIn(self.marta.name, skill.conditions)
        self.reuse("Avila")
        self.reuse("Jaca", accept=False).with_user(self.marta).action_refuse()
        skill = self.skill()
        self.assertEqual((skill.state, skill.runs, skill.failures), ("learning", 1, 1))
        self.assertTrue(skill.last_run and skill.last_failure)

    def test_off_and_on(self):
        self.learn()
        skill = self.skill()
        waits = self.reuse("Avila", accept=False)
        skill.action_off()
        with self.assertRaises(UserError):
            waits.with_user(self.marta).action_accept()
        self.assertEqual(waits.state, "waiting")
        self.assertEqual(self.env["res.partner"].search([("city", "=", "Avila")]).mapped("color"), [0, 0])
        self.assertFalse(self.reuse("Jaca"))
        self.assertEqual(self.skill().state, "off", "counting again does not turn it on")
        self.assertNotIn(skill.name, self.env["skillforge.operation"].with_user(self.marta)._flow_wordings())
        skill.action_on()
        self.assertEqual(self.reuse("Teruel").state, "done")

    def test_a_change_of_one_field_is_turned_off_too(self):
        said = self.teach_city(self.marta)
        self.env["skillforge.skill"]._count(self.company)
        skill = self.env["skillforge.skill"].with_user(self.marta).search([("kind", "=", "procedure")])
        self.assertEqual((len(skill), skill.state), (1, "on"))
        self.assertIn("City", skill.about)
        Tools = self.env["skillforge.tools"].with_user(self.marta)
        self.assertTrue(Tools._procedure_bind(said))
        skill.action_off()
        self.assertFalse(Tools._procedure_bind(said))

    def older(self, days):
        self.env.flush_all()
        self.env.cr.execute("UPDATE skillforge_operation SET create_date = create_date - %s * interval '1 day'", [days])
        self.env.cr.execute("UPDATE skillforge_operation_row SET create_date = create_date - %s * interval '1 day'", [days])
        self.env.invalidate_all()
        self.env["skillforge.operation"]._gc_rows()

    def test_what_is_used_a_lot_is_not_forgotten(self):
        self.learn()
        used = self.reuse("Avila")
        kept = ("flow_key", "flow_meta", "flow_reused", "state", "user_id", "company_id", "tool", "arguments", "decided_by")
        used.create([{**used.copy_data()[0], **{f: used[f].id if used._fields[f].relational else used[f] for f in kept}} for _ in range(90)])
        self.assertEqual(self.reuse("Jaca").state, "done")

    def test_it_lasts_longer_than_the_way_back(self):
        said = self.teach_city(self.marta)
        self.learn()
        self.older(40)
        self.assertFalse(self.env["skillforge.operation.row"].search_count([]))
        self.assertTrue(self.env["skillforge.tools"].with_user(self.marta)._procedure_bind(said))
        self.assertEqual(self.reuse("Jaca").state, "done")
        self.older(400)
        self.assertFalse(self.env["skillforge.tools"].with_user(self.marta)._procedure_bind(said))
        self.assertFalse(self.reuse("Teruel"))

    def test_go_back_to_a_version(self):
        old = self.learn()[-1]
        other = {"steps": [*FLOW["steps"][:2], {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"color": "$2", "ref": "$1"}}]}]}
        for city, color in (("Jaca", 4), ("Haro", 5), ("Toro", 6)):
            new = self.teach(city, color, content=other)
        skill = self.skill()
        self.assertEqual(len(skill.version_ids), 2)
        self.assertEqual(self.reuse("Avila").arguments["flow"], new.sudo().arguments["flow"])
        before = skill.version_ids.filtered(lambda op: op.sudo().arguments["flow"] == FLOW)
        before.with_user(self.marta).action_use_version()
        self.assertEqual(self.reuse("Teruel").arguments["flow"], old.sudo().arguments["flow"])
        # A no, and it has to earn it again.
        self.reuse("Ronda", accept=False).with_user(self.marta).action_refuse()
        self.assertFalse(skill.sudo().version_id)
        self.assertFalse(self.reuse("Baza"))
        # Even then a person can put it back.
        before.with_user(self.marta).action_use_version()
        self.assertEqual(self.reuse("Cuenca").state, "done")
        skill.action_newest()
        self.assertEqual(skill.state, "learning")

    def test_only_what_was_learned_is_put_back(self):
        op = self.teach("Lugo", 1)
        with self.assertRaises(UserError):
            op.with_user(self.marta).action_use_version()
        self.teach("Vigo", 2)
        self.teach("Soria", 3)
        one = self.reuse("Avila")
        self.skill()
        with self.assertRaises(UserError):
            one.with_user(self.marta).action_use_version()

    def test_who_decides(self):
        self.learn()
        skill = self.skill()
        self.assertFalse(self.skill(self.ana))
        with self.assertRaises(AccessError):
            skill.with_user(self.ana).action_off()
        with self.assertRaises(AccessError):
            skill.write({"saved": 1000})
        skill.minutes = 12
        self.reuse("Avila")
        self.assertEqual(self.skill().minutes_saved, 12)

    def test_the_money(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_str("skillforge.ai_url", "https://llm.example.com/v1")
        params.set_str("skillforge.ai_model", "small")
        used = {"fresh": 10, "reused": 0, "stored": 0, "output": 1, "cost": 0.01}

        def says(city, color):
            return [{"text": "", "stop": "done", "usage": used, "calls": [{"id": f"c{color}", "name": "flow", "input": {"text": self.text(city, color), "flow": FLOW}}]},
                    {"text": "Done", "calls": [], "stop": "done", "usage": used}]

        for city, color in (("Lugo", 1), ("Vigo", 2), ("Soria", 3)):
            self.city(city)
            card = self.talk(self.text(city, color), *says(city, color)[:1])
            card = self.chat().decide(card["id"], card["waiting"], True)
            self.talk(None, says(city, color)[1], chat_id=card["id"])
        self.city("Avila")
        with patch.object(llm_client, "converse", side_effect=AssertionError("It asked the AI")):
            card = self.chat().say(None, self.text("Avila", 2))
            self.chat().decide(card["id"], card["waiting"], True)
        skill = self.skill()
        self.assertEqual(skill.runs, 1)
        self.assertAlmostEqual(skill.usual_cost, 0.02)
        self.assertAlmostEqual(skill.learn_cost, 0.06)
        self.assertAlmostEqual(skill.saved, 0.02)
        self.assertEqual(skill.pays_after, 3)
        # It is still known when the conversations have been deleted.
        self.env["skillforge.chat"].sudo().search([]).unlink()
        self.assertAlmostEqual(self.skill().saved, 0.02)
        skill.minutes = 30
        now = self.env["skillforge.usage"].with_user(self.marta).screen_data()["now"]
        self.assertEqual((now["changes"], now["learned"], now["minutes"]), (4, 1, 30))
        self.assertAlmostEqual(now["saved_learned"], 0.02)
