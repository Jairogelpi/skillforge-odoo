from odoo.tests import tagged

from ..tools import flow
from .test_chat import ChatCase, says

# Colour the contacts of a city; with many of them, also leave a contact that sums it up.
FLOW = {"steps": [
    {"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["name", "color"], "as": "rows"},
    {"need": {">": [{"count": "$rows"}, 0]}, "else": "Nobody there"},
    {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"color": "$2"}}]},
    {"if": {">": [{"count": "$rows"}, 2]}, "then": [
        {"create": "res.partner", "values": {
            "name": {"join": ["Resumen ", "$1", " ", {"count": "$rows"}]},
            "child_ids": {"each": "$rows", "give": {"name": {"join": ["Copia de ", "$it.name"]}}}}}]},
]}


@tagged("post_install", "-at_install")
class TestFlow(ChatCase):
    def city(self, name, many=2):
        return self.env["res.partner"].create([{"name": f"{name} {i}", "city": name} for i in range(many)])

    def text(self, city, color=3):
        return f"Pinta los contactos de «{city}» con el color {color}"

    def ask(self, text, content=None):
        args = {"text": text, **({"flow": content} if content else {})}
        return self.as_ai(self.marta, "flow", args, confirmed=True, seen=True)

    def teach(self, city, color=3, many=2, content=FLOW):
        self.city(city, many)
        result, op = self.ask(self.text(city, color), content)
        self.assertEqual(op.sudo().state, "waiting", result)
        op.with_user(self.marta).action_accept()
        self.assertEqual(op.sudo().state, "done", op.sudo().problem)
        return op

    def learn(self):
        return [self.teach("Lugo", 1), self.teach("Vigo", 2), self.teach("Soria", 3)]

    def test_values(self):
        self.assertEqual(
            flow.read("Sube un 12,5 % el #7 de «ACME» desde 03/02/2027."),
            ("sube un {x} % el {id} de {text} desde {date}", [12.5, 7, "ACME", "2027-02-03"]),
        )
        for text in ("Sube 1.500", "El 31/02/2027", "Pon «a", "Pon {n}"):
            self.assertIsNone(flow.read(text), text)

    def test_not_allowed(self):
        self.city("Lugo")
        write = {"create": "res.partner", "values": {"name": "$1", "color": "$2"}}
        for step in (
            {"create": "res.users", "values": {"name": "x", "login": "x"}},
            {"create": "ir.cron", "values": {"name": "x"}},
            {"find": "res.users", "fields": ["login"], "as": "a"},
            {"find": "res.partner", "where": [["user_ids.password", "=", "x"]], "as": "a"},
            {"find": "res.partner", "fields": ["signup_type"], "as": "a"},
            {"update": "res.partner", "id": 1, "values": {"company_id": 1}},
            {"set": {"eval": ["1"]}, "as": "a"},
            {"python": "1"},
        ):
            result, op = self.ask(self.text("Lugo"), {"steps": [step, write]})
            self.assertFalse(op, step)
            self.assertFalse(result["ok"], step)

    def test_learns_after_three(self):
        self.city("Avila")
        for city in ("Lugo", "Vigo"):
            self.teach(city, 1 + len(city))
            self.assertFalse(self.ask(self.text("Avila"))[1])
        self.teach("Soria", 9)
        partners = self.env["res.partner"].search([("city", "=", "Avila")])
        result, op = self.ask(self.text("Avila", 7))
        self.assertTrue(op.sudo().flow_reused, result)
        self.assertEqual(op.sudo().state, "waiting")
        self.assertEqual(partners.mapped("color"), [0, 0])
        op.with_user(self.marta).action_accept()
        self.assertEqual(partners.mapped("color"), [7, 7])
        self.assertFalse(self.as_ai(self.ana, "flow", {"text": self.text("Avila", 7)})[1])

    def test_new_branch_goes_to_ai(self):
        self.learn()
        self.city("Avila", 3)
        self.assertFalse(self.ask(self.text("Avila"))[1])
        op = self.teach("Teruel", 5, many=4)
        self.assertEqual([step[0] for step in op.sudo().flow_plan], ["update"] * 4 + ["create"])
        self.assertTrue(self.ask(self.text("Avila"))[1])

    def test_wrong_flow_is_not_learned(self):
        # It says the city that was in the first request in another way: the others do not agree.
        wrong = {"steps": [
            {"find": "res.partner", "where": [["city", "ilike", "$1"]], "as": "rows"},
            {"for": {"each": "$rows", "when": {"!=": ["$1", "Vigo"]}, "give": "$it"}, "as": "row", "do": [
                {"update": "res.partner", "id": "$row.id", "values": {"color": "$2"}}]}]}
        self.teach("Lugo", 1, content=wrong)
        self.teach("Vigo", 2)
        self.teach("Soria", 3)
        self.city("Avila")
        self.assertFalse(self.ask(self.text("Avila"))[1])

    def test_constant_value(self):
        for city in ("Lugo", "Vigo", "Soria"):
            self.teach(city, 4)
        self.city("Avila")
        self.assertFalse(self.ask(self.text("Avila", 5))[1])
        self.assertTrue(self.ask(self.text("Avila", 4))[1])

    def test_stored_keys_in_another_order(self):
        # PostgreSQL keeps the keys of an object by length: "of" comes back before "sum".
        content = {"steps": [
            {"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["color"], "as": "rows"},
            {"create": "res.partner", "values": {
                "name": "Total", "color": {"+": ["$2", {"sum": "$rows", "of": "$it.color"}]}}},
        ]}
        op = self.teach("Lugo", 4, content=content)
        self.assertEqual(op.sudo().flow_plan[0][3]["color"], 4)

    def test_archive_and_delete(self):
        rows = self.city("Lugo", 3)
        rows[0].color = 9
        content = {"steps": [
            {"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["color"], "as": "rows"},
            {"for": "$rows", "as": "row", "do": [{"if": {"==": ["$row.color", "$2"]},
                "then": [{"delete": "res.partner", "id": "$row.id"}], "else": [{"archive": "res.partner", "id": "$row.id"}]}]},
        ]}
        op = self.ask(self.text("Lugo", 9), content)[1]
        self.assertTrue(all(rows.mapped("active")))
        op.with_user(self.marta).action_accept()
        self.assertEqual(op.sudo().state, "done", op.sudo().problem)
        self.assertEqual(rows.exists(), rows[1:])
        self.assertFalse(any(rows[1:].mapped("active")))

    def test_sort_take_and_repeat(self):
        rows = self.city("Lugo", 4)
        for row, color in zip(rows, (3, 9, 1, 7)):
            row.color = color
        content = {"steps": [
            {"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["color"], "as": "rows"},
            {"for": {"take": [{"sort": "$rows", "by": "$it.color", "desc": True}, "$2"]}, "as": "row", "do": [
                {"update": "res.partner", "id": "$row.id", "values": {"ref": "TOP"}},
                {"note": "res.partner", "id": "$row.id", "text": "Revisado"}]},
            {"for": {"range": "$2"}, "as": "n", "do": [
                {"create": "res.partner", "values": {"name": {"join": ["Copia ", "$n"]}}}]},
        ]}
        op = self.ask(self.text("Lugo", 2), content)[1]
        op.with_user(self.marta).action_accept()
        self.assertEqual(op.sudo().state, "done", op.sudo().problem)
        self.assertEqual(rows.mapped("ref"), [False, "TOP", False, "TOP"])
        self.assertEqual(self.env["res.partner"].search_count([("name", "in", ["Copia 1", "Copia 2", "Copia 3"])]), 2)

    def test_default_written_or_not(self):
        plain = {"steps": [{"create": "res.partner", "values": {"name": "$1", "color": "$2"}}]}
        wordy = {"steps": [{"create": "res.partner", "values": {
            "name": "$1", "color": "$2", "email": None}}]}
        self.teach("Lugo", 1, content=plain)
        op = self.teach("Vigo", 2, content=wordy)
        self.assertEqual(len(op.sudo().flow_meta["agreed"]), 1)

    def test_wrong_proposal_keeps_the_others(self):
        self.teach("Lugo", 1)
        self.teach("Vigo", 2)
        self.city("Burgos")
        other = {"steps": [{"create": "res.partner", "values": {"name": "$1", "color": "$2"}}]}
        self.ask(self.text("Burgos", 5), other)[1].with_user(self.marta).action_refuse("No")
        self.teach("Soria", 3)
        self.city("Avila")
        self.assertTrue(self.ask(self.text("Avila"))[1])

    def test_refusal_forgets(self):
        self.learn()
        self.city("Avila")
        op = self.ask(self.text("Avila"))[1]
        op.with_user(self.marta).action_refuse("No")
        self.assertFalse(self.ask(self.text("Avila"))[1])

    def test_data_changed(self):
        self.learn()
        self.city("Avila")
        op = self.ask(self.text("Avila"))[1]
        extra = self.env["res.partner"].create({"name": "Otro", "city": "Avila"})
        op.with_user(self.marta).action_accept()
        self.assertNotEqual(op.sudo().state, "done")
        self.assertEqual(extra.color, 0)

    def test_chat(self):
        self.learn()
        self.city("Avila")
        card = self.chat().say(None, self.text("Avila", 6))
        self.assertTrue(card["waiting"], card)
        self.assertFalse(card["working"])

    def test_chat_writes_it(self):
        self.city("Lugo")
        text = self.text("Lugo", 4)
        card = self.talk(text, says("", ("flow", {"text": text})), says("", ("flow", {"text": text, "flow": FLOW})))
        self.assertTrue(card["waiting"], card)
        op = self.env["skillforge.operation"].browse(card["waiting"])
        self.assertFalse(op.flow_reused)
        self.assertEqual(len(op.effects), 2)
