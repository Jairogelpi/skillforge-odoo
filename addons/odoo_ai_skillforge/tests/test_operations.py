# Copyright 2026 jairogelpi

from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..tools.acting import RuleStop
from .common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestOperations(SkillforgeCase):
    def test_nothing_happens_until_the_person_says_yes(self):
        outcome, operation = self.update(self.ana, color=3)
        self.assertEqual(outcome["result"]["status"], "waiting")
        self.assertEqual(self.shop.color, 1)
        effect = operation.sudo().effects[0]
        self.assertEqual((effect["kind"], effect["name"]), ("change", "Taller Norte"))
        self.assertEqual((effect["fields"][0]["from"], effect["fields"][0]["to"]), ("1", "3"))
        operation.with_user(self.ana).action_accept()
        self.assertEqual(self.shop.color, 3)
        self.assertEqual(operation.sudo().state, "done")

    def test_nobody_says_yes_to_nothing(self):
        contact = self.env["res.partner"].create({"name": "Taller Norte", "comment": "Ask for Luis"})
        before = self.env["skillforge.operation"].search_count([])
        for name, arguments in (
            ("update", {"values": {"name": "Taller Norte", "active": True}}),
            ("archive", {}),
        ):
            if name == "archive":
                contact.active = False
            outcome, operation = self.env["skillforge.operation"].with_user(self.ana)._request(
                self.env["skillforge.tools"]._by_name()[name],
                {"model": "res.partner", "ids": contact.ids, **arguments},
            )
            self.assertTrue(outcome["result"]["already"])
            self.assertFalse(operation)
        self.assertEqual(self.env["skillforge.operation"].search_count([]), before)

    def test_no(self):
        __, operation = self.update(self.ana, color=3)
        operation.with_user(self.ana).action_refuse("Not today")
        self.assertEqual(self.shop.color, 1)
        self.assertEqual(operation.sudo().state, "refused")
        operation.with_user(self.ana).action_accept()
        self.assertEqual(self.shop.color, 1, "what was refused is not made later")

    def test_everything_can_be_stopped(self):
        __, operation = self.update(self.ana, color=3)
        self.env["ir.config_parameter"].sudo().set_bool("skillforge.stopped", True)
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        self.assertFalse(self.update(self.ana, color=4)[0]["ok"])
        with self.assertRaises(UserError):
            operation.with_user(self.ana).action_accept()
        self.assertEqual((self.shop.color, operation.sudo().state), (1, "waiting"))
        self.shop.with_user(self.ana).color = 5
        self.env["ir.config_parameter"].sudo().set_bool("skillforge.stopped", False)
        operation.with_user(self.ana).action_accept()
        self.assertEqual(operation.sudo().state, "waiting", "it was shown with another colour")

    def test_automatic(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        outcome, operation = self.update(self.ana, color=3)
        self.assertEqual(self.shop.color, 3)
        self.assertEqual(operation.sudo().state, "done")
        self.assertEqual(outcome["result"]["changed"], self.shop.ids)

    def test_a_rule_wins_over_the_automatic_mode(self):
        self.rule()
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        outcome, operation = self.update(self.ana, color=7)
        self.assertEqual(operation.sudo().state, "asked")
        self.assertEqual(outcome["result"]["waits_for"], ["Marta Gil"])
        self.assertEqual(operation.sudo().activity_ids.user_id, self.marta)
        self.assertEqual(self.shop.color, 1)
        operation.with_user(self.ana).action_accept()
        operation.with_user(self.luis).action_accept()
        self.assertEqual(self.shop.color, 1, "only whoever the rule says")
        operation.with_user(self.marta).action_accept()
        self.assertEqual(self.shop.color, 7)
        self.assertEqual(self.shop.write_uid, self.ana, "with the permissions of who asked")
        self.assertFalse(operation.sudo().activity_ids)

    def test_first_the_person_and_then_whoever_decides(self):
        self.rule()
        __, operation = self.update(self.ana, color=7)
        self.assertEqual(operation.sudo().state, "waiting")
        self.assertEqual(operation.with_user(self.ana).rules_text, "Special colours")
        operation.with_user(self.ana).action_accept()
        self.assertEqual(operation.sudo().state, "asked")
        operation.with_user(self.marta).action_refuse()
        self.assertEqual(operation.sudo().state, "refused")
        self.assertEqual(self.shop.color, 1)

    def test_a_rule_that_does_not_allow_it(self):
        self.rule(outcome="block", reason="They are reserved.")
        outcome, operation = self.update(self.marta, color=7)
        self.assertFalse(outcome["ok"])
        self.assertIn("They are reserved.", outcome["error"])
        self.assertEqual(operation.sudo().state, "blocked")
        operation.with_user(self.marta).action_accept()
        self.assertEqual(self.shop.color, 1)

    def test_pointed_out(self):
        self.rule(outcome="note")
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        __, operation = self.update(self.ana, color=7)
        self.assertEqual(self.shop.color, 7)
        self.assertEqual(operation.sudo().rules[0]["name"], "Special colours")

    def test_what_is_approved_is_what_was_shown(self):
        __, operation = self.update(self.ana, color=3)
        self.shop.color = 2
        cards = operation.with_user(self.ana).action_accept()
        self.assertEqual(self.shop.color, 2, "it had changed, so it is shown again")
        self.assertEqual(cards[0]["state"], "waiting")
        self.assertEqual(cards[0]["effects"][0]["fields"][0]["from"], "2")
        operation.with_user(self.ana).action_accept()
        self.assertEqual(self.shop.color, 3)

    def test_a_rule_that_is_new_counts_at_the_end(self):
        __, operation = self.update(self.ana, color=7)
        self.rule()
        operation.with_user(self.ana).action_accept()
        self.assertEqual(self.shop.color, 1)
        self.assertEqual(operation.sudo().rules[0]["name"], "Special colours")

    def test_delete_is_done_and_always_asked(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        other = self.env["res.partner"].create({"name": "To delete"})
        __, operation = self.as_ai(self.ana, "delete", {"model": "res.partner", "ids": other.ids})
        self.assertEqual(operation.sudo().state, "waiting")
        self.assertTrue(other.exists())
        self.assertEqual(operation.sudo().effects[0]["kind"], "remove")
        operation.with_user(self.ana).action_accept()
        self.assertFalse(other.exists())
        with self.assertRaises(UserError):
            operation.with_user(self.ana).action_undo()

    def test_a_rule_speaks_before_what_makes_it_impossible(self):
        # Odoo refuses to delete it anyway: what the person has to know is the rule.
        used = self.env["res.company"].create({"name": "Second shop"}).partner_id
        self.rule(name="Never delete", domain="[]", trigger="delete", outcome="block")
        told, operation = self.as_ai(self.ana, "delete", {"model": "res.partner", "ids": used.ids})
        self.assertFalse(told["ok"])
        self.assertIn("Never delete", told["error"])
        self.assertEqual(operation.sudo().state, "blocked")
        self.assertEqual(operation.sudo().effects[0]["name"], "Second shop")
        self.assertTrue(used.exists())

    def test_what_others_use_is_not_deleted_and_says_why(self):
        used = self.env["res.company"].create({"name": "Second shop"}).partner_id
        told, operation = self.as_ai(self.ana, "delete", {"model": "res.partner", "ids": used.ids})
        self.assertEqual(
            told["error"], "Other documents use it, so it cannot be deleted. It can be archived."
        )
        self.assertFalse(operation)

    def test_looking_does_not_use_up_a_number(self):
        sequence = self.env["ir.sequence"].create({"name": "Test", "prefix": "T", "padding": 3})
        create = type(self.env["res.partner"]).create

        def numbered(records, vals_list):
            made = create(records, vals_list)
            for record in made:
                record.ref = sequence.next_by_id()
            return made

        with patch.object(type(self.env["res.partner"]), "create", numbered):
            asked = {"model": "res.partner", "values": {"name": "Taller Sur"}}
            __, operation = self.as_ai(self.ana, "create", asked)
            told = {f["label"]: f["to"] for f in operation.sudo().effects[0]["fields"]}
            self.assertEqual(told["Reference"], "T001")
            operation.with_user(self.ana).action_accept()
        made = self.env["res.partner"].search([("name", "=", "Taller Sur")])
        self.assertEqual(made.ref, "T001")

    def test_a_document_goes_before_what_hangs_from_it(self):
        lines = [{"name": "Reception"}, {"name": "Office"}]
        values = {"name": "Taller Sur", "child_ids": lines}
        __, operation = self.as_ai(self.ana, "create", {"model": "res.partner", "values": values})
        effects = operation.sudo().effects
        names = [effect["name"] for effect in effects]
        self.assertEqual(names[0], "Taller Sur")
        self.assertEqual(operation.sudo().name, "Create: Taller Sur")
        self.assertEqual([n.split(", ")[-1] for n in names[1:]], ["Reception", "Office"])
        labels = {field["label"] for effect in effects[1:] for field in effect["fields"]}
        self.assertNotIn("Related Company", labels)

    def test_the_history_has_the_name_that_it_got(self):
        self.shop.name = "Before"
        __, operation = self.as_ai(
            self.ana, "create", {"model": "res.partner", "values": {"name": "Taller Sur"}}
        )
        operation.sudo().name = "Create: another number"
        operation.with_user(self.ana).action_accept()
        self.assertEqual(operation.sudo().name, "Create: Taller Sur")

    def test_undo(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        tag = self.env["res.partner.category"].create({"name": "Good"})
        __, change = self.update(self.ana, color=3, category_id=["Good"], email="n@example.com")
        self.assertEqual(self.shop.category_id, tag)
        change.with_user(self.ana).action_undo()
        self.assertEqual((self.shop.color, self.shop.email), (1, False))
        self.assertFalse(self.shop.category_id)
        self.assertEqual(change.sudo().state, "undone")
        outcome, created = self.as_ai(
            self.ana, "create", {"model": "res.partner", "values": {"name": "New one"}}
        )
        partner = self.env["res.partner"].browse(outcome["result"]["id"])
        self.assertTrue(partner.exists())
        created.with_user(self.ana).action_undo()
        self.assertFalse(partner.exists())

    def test_undo_does_not_lose_the_work_of_others(self):
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        __, change = self.update(self.ana, color=3)
        self.shop.with_user(self.luis).color = 4
        with self.assertRaises(UserError):
            change.with_user(self.ana).action_undo()
        self.assertEqual(self.shop.color, 4)

    def test_each_one_sees_their_own(self):
        __, operation = self.update(self.ana, color=3)
        Operation = self.env["skillforge.operation"]
        self.assertFalse(Operation.with_user(self.luis).search([("id", "=", operation.id)]))
        self.assertTrue(Operation.with_user(self.marta).search([("id", "=", operation.id)]))
        self.assertFalse(operation.with_user(self.luis)._cards())
        operation.with_user(self.luis).action_accept()
        self.assertEqual(self.shop.color, 1)
        self.env["skillforge.operation"].with_user(self.ana).set_mode("auto")
        __, done = self.update(self.ana, color=4)
        with self.assertRaises(AccessError):
            done.with_user(self.luis).action_undo()

    def test_nobody_writes_an_operation_by_hand(self):
        """An employee could make one up so that the administrator ran it."""
        Operation = self.env["skillforge.operation"]
        values = {"name": "x", "user_id": self.marta.id, "company_id": self.company.id, "state": "done"}
        with self.assertRaises(AccessError):
            Operation.with_user(self.ana).create(values)
        __, operation = self.update(self.ana, color=3)
        for user in (self.ana, self.marta):
            with self.assertRaises(AccessError):
                operation.with_user(user).write({"user_id": self.marta.id})

    def test_without_permission_the_ai_cannot_either(self):
        poor = self.ana.copy({"login": "sf_poor", "name": "Poor", "group_ids": [(6, 0, self.env.ref("base.group_user").ids)]})
        outcome, operation = self.update(poor, color=3)
        self.assertFalse(outcome["ok"])
        self.assertFalse(operation)

    def test_a_person_asks_and_then_does_it_once(self):
        rule = self.rule(who="all")
        with self.assertRaises(RuleStop) as stop:
            self.shop.with_user(self.ana).write({"color": 7})
        Operation = self.env["skillforge.operation"].with_user(self.ana)
        asked = Operation._write_down(rule.id, stop.exception.hit, "asked")
        self.assertFalse(Operation._write_down(rule.id, stop.exception.hit, "asked"), "once is enough")
        asked.with_user(self.marta).action_accept()
        self.assertEqual(asked.sudo().state, "allowed")
        with self.assertRaises(RuleStop):
            self.shop.with_user(self.ana).write({"color": 8})
        self.shop.with_user(self.ana).write({"color": 7})
        self.assertEqual(asked.sudo().state, "done")

    def test_the_history_shows_if_somebody_touches_it(self):
        __, operation = self.update(self.ana, color=3)
        operation.with_user(self.ana).action_accept()
        Event = self.env["skillforge.event"]
        Event._seal_all()
        count, wrong = Event._check()
        self.assertFalse(wrong)
        self.assertGreaterEqual(count, 2)
        event = operation.sudo().event_ids[:1]
        with self.assertRaises(UserError):
            event.write({"kind": "refused"})
        with self.assertRaises(UserError):
            event.unlink()
        self.env.cr.execute("UPDATE skillforge_event SET user_id = %s WHERE id = %s", [self.luis.id, event.id])
        self.assertEqual(Event._check()[1], event)
        self.env.cr.execute("UPDATE skillforge_event SET user_id = %s WHERE id = %s", [self.ana.id, event.id])
        self.assertFalse(Event._check()[1])
        self.env.cr.execute("DELETE FROM skillforge_event WHERE id = (SELECT max(id) FROM skillforge_event)")
        self.assertTrue(Event._check()[1])

    def test_example(self):
        Example = self.env["skillforge.example"].with_user(self.marta)
        with self.assertRaises(UserError):
            Example.with_user(self.ana).load()
        Example.load()
        home = self.env["skillforge.operation"].with_user(self.marta).home_data()
        self.assertTrue(home["example"])
        self.assertEqual(len([c for c in home["waiting"] if c["example"]]), 2)
        waiting = self.env["skillforge.operation"].browse(home["waiting"][0]["id"])
        waiting.with_user(self.marta).action_accept()
        Example.remove()
        self.assertFalse(Example._is_loaded())
