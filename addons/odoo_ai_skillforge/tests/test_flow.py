import json

from odoo.tests import tagged

from ..tools import compose, flow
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


class FlowCase(ChatCase):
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


@tagged("post_install", "-at_install")
class TestFlow(FlowCase):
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
            {"copy": "res.users", "id": self.marta.id, "values": {"login": "x"}},
            {"copy": "res.partner", "id": self.marta.partner_id.id, "values": {"company_id": 1}},
            {"set": {"eval": ["1"]}, "as": "a"},
            {"python": "1"},
        ):
            result, op = self.ask(self.text("Lugo"), {"steps": [step, write]})
            self.assertFalse(op, step)
            self.assertFalse(result["ok"], step)

    def test_a_copy_keeps_what_nobody_says(self):
        content = {"steps": [
            {"find": "res.partner", "where": [["name", "=", "$1"]], "one": True, "as": "old"},
            {"copy": "res.partner", "id": "$old.id", "values": {"name": "$2"}, "as": "new"},
            {"update": "res.partner", "id": "$new.id", "values": {"color": 4}},
        ]}
        for i, city in enumerate(("Lugo", "Vigo", "Soria", "Avila")):
            old = self.env["res.partner"].create({"name": f"Viejo {city}", "city": city, "user_id": self.marta.id})
            result, op = self.ask(f"Copia «Viejo {city}» como «Nuevo {city}»", content if i < 3 else None)
            self.assertEqual(op.sudo().state, "waiting", result)
            self.assertEqual(op.sudo().flow_plan, [["copy", "res.partner", "new 0", {"name": f"Nuevo {city}", "copy_of_id": old.id}], ["update", "res.partner", "new 0", {"color": 4}]])
            op.with_user(self.marta).action_accept()
            new = self.env["res.partner"].search([("name", "=", f"Nuevo {city}")])
            self.assertEqual((new.city, new.user_id, new.color), (city, self.marta, 4))
        # It can go to another company, as the others.
        kept = self.env["skillforge.process"]._share(op.sudo().search([("flow_key", "=", op.sudo().flow_key), ("flow_reused", "=", False)], order="id", limit=1))
        self.assertEqual(kept["steps"][1]["copy"], "res.partner")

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

    def test_one_step_is_learned_too(self):
        """The assistant does it with another tool, and the value is not in the request."""
        people = self.city("Lugo", 5)

        def done(text, *values):
            calls = [("update", {"model": "res.partner", "ids": [person.id], "values": vals}) for person, vals in values]
            card = self.talk(text, says("", *calls))
            while card["waiting"]:
                card = self.chat().decide(card["id"], card["waiting"], True)
            self.talk(None, says("Hecho"), chat_id=card["id"])

        for person in people[:3]:
            # Two changes for one request: none of them is the whole request.
            done(f"Revisa el contacto #{person.id}", (person, {"color": 2}), (people[4], {"color": person.id % 9}))
        for person in people[:3]:
            done(f"Marca en rojo el contacto #{person.id}", (person, {"color": 1}))
        Operation = self.env["skillforge.operation"].with_user(self.marta)
        self.assertEqual([text for text, _ in Operation._flow_known()], [f"Marca en rojo el contacto #{people[2].id}"])
        card = self.talk(f"Marca en rojo el contacto #{people[3].id}")
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(people[3].color, 1)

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

    def test_earlier_flows_are_told(self):
        Operation = self.env["skillforge.operation"].with_user(self.marta)
        text = self.text("Avila", 5)
        self.assertFalse(Operation._flow_earlier(text))
        self.teach("Lugo", 1)
        self.assertIn('"need"', Operation._flow_earlier(text))
        other = {"steps": [{"create": "res.partner", "values": {"name": "$1", "color": "$2"}}]}
        self.ask(text, other)[1].with_user(self.marta).action_refuse("Sobra el contacto")
        told = Operation._flow_earlier(text)
        self.assertIn('"need"', told)
        self.assertIn("Sobra el contacto", told)
        self.assertFalse(self.env["skillforge.operation"].with_user(self.ana)._flow_earlier(text))

    def test_unknown_operation(self):
        self.city("Lugo")
        content = {"steps": [{"create": "res.partner", "values": {
            "name": "$1", "color": {"round": [{"div": ["$2", 2]}]}}}]}
        self.assertIn("div", self.ask(self.text("Lugo"), content)[0]["error"])

    def test_other_words(self):
        """The same request said in another way goes to the learned flow, with its own values."""
        self.learn()
        self.city("Avila")
        said = "Con el color 7, pinta a la gente de «Avila»"
        which, same = says('{"known": 1, "values": ["V2", "V1"]}'), says('{"differences": [], "same": true}')
        card = self.talk(said, which, same)
        op = self.env["skillforge.operation"].browse(card["waiting"]).sudo()
        self.assertTrue(op.flow_reused, card)
        self.assertEqual(flow.read(op.arguments["text"]), flow.read(self.text("Avila", 7)))
        op.with_user(self.marta).action_accept()
        self.assertEqual(op.state, "done", op.problem)
        self.assertEqual(set(self.env["res.partner"].search([("city", "=", "Avila")]).mapped("color")), {7})
        # What is not the same, or is not written as it should, goes on with the assistant.
        for answers in (
            [says('{"known": 0}')], [says("?")], [says('{"known": 1, "values": ["V1", "V2"]}')], [says('{"known": 1, "values": ["V2", "V2"]}')],
            [which, says('{"differences": ["only some"], "same": false}')],
        ):
            card = self.talk(said, *answers, says("Dime más"))
            self.assertFalse(card["waiting"], answers)
        # Without the same kinds of values nobody is asked.
        self.talk("Pinta a la gente de «Avila»", says("Dime más"))
        self.assertEqual(len(self.seen), 1)

    def test_a_goal_with_several_learned_requests(self):
        """Nobody has taught the whole: it is put together, seen once, done at once and learned in turn."""
        create = {"steps": [{"create": "res.partner", "values": {"name": "$1", "city": "$2"}}]}
        mark = {"steps": [
            {"find": "res.partner", "where": [["id", "=", "$1"]], "one": True, "as": "c"},
            {"update": "res.partner", "id": "$c.id", "values": {"comment": "$2"}}]}
        for n in range(3):
            partner = self.env["res.partner"].create({"name": f"Viejo {n}"})
            for text, content in ((f"Da de alta a «Nuevo {n}» en «Lugo {n}»", create), (f"Anota en el contacto #{partner.id} que es «fiable {n}»", mark)):
                op = self.ask(text, content)[1]
                op.with_user(self.marta).action_accept()
                self.assertEqual(op.sudo().state, "done", op.sudo().problem)
        goal = "Necesito tener a «{}» de «Vigo», con la nota «moroso»"
        known = compose.near(goal.format("Pepe"), self.env["skillforge.operation"].with_user(self.marta)._flow_known())
        self.assertEqual(len(known), 2)
        first = 1 + next(i for i, (_, content) in enumerate(known) if content == create)
        plan = says(json.dumps({"steps": [{"known": first, "values": ["V1", "V2"]}, {"known": 3 - first, "values": ["R1", "V3"]}]}))
        same = says('{"differences": [], "same": true}')
        for turn in range(3):
            card = self.talk(goal.format(f"Pepe {turn}").replace("Vigo", f"Vigo {turn}").replace("moroso", f"moroso {turn}"), plan, same)
            self.assertEqual(len(card["waiting"]), 1, card)
            op = self.env["skillforge.operation"].browse(card["waiting"]).sudo()
            self.assertFalse(op.flow_reused)
            self.assertFalse(self.env["res.partner"].search([("name", "=", f"Pepe {turn}")]))
            op.with_user(self.marta).action_accept()
            made = self.env["res.partner"].search([("name", "=", f"Pepe {turn}")])
            self.assertEqual((made.city, str(made.comment)), (f"Vigo {turn}", f"<p>moroso {turn}</p>"), op.problem)
        # The fourth time it is one more learned request: no AI.
        card = self.talk(goal.format("Pepe 9").replace("Vigo", "Vigo 9").replace("moroso", "moroso 9"))
        self.assertTrue(self.env["skillforge.operation"].browse(card["waiting"]).sudo().flow_reused, card)
        # A plan that does not hold goes on with the assistant.
        other = "Quiero a «Eva» de «Lugo» y su nota «buena»"
        card = self.talk(other, says('{"known": 0}'), says('{"steps": [{"known": 1, "values": ["V1"]}]}'), says("Dime más"))
        self.assertFalse(card["waiting"], card)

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
