# Copyright 2026 jairogelpi

import base64
import json

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..tools import share
from .test_flow import FlowCase

# Give the contacts of a city a colour, a label and, if there are many, one that sums it up.
FLOW = {"steps": [
    {"find": "res.partner", "where": [["city", "=", "$1"]], "fields": ["name", "color"], "order": "name desc, id", "as": "rows"},
    {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {
        "color": "$2", "category_id": ["Zona norte"], "function": "Encargo interno", "type": "contact"}}]},
    {"if": {">": [{"count": "$rows"}, 3]}, "then": [{"create": "res.partner", "values": {"name": {"join": ["Resumen ", "$1"]}}}]},
]}


@tagged("post_install", "-at_install")
class TestProcess(FlowCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.partner.category"].create([{"name": "Zona norte"}, {"name": "Zona sur"}])
        cls.boss = cls.env.ref("base.user_admin")
        cls.Process = cls.env["skillforge.process"].with_user(cls.boss)
        cls.other = cls.env["res.company"].create({"name": "Otra"})
        (cls.marta | cls.boss).company_ids |= cls.other

    def share(self):
        for city, color in (("Lugo", 1), ("Vigo", 2), ("Soria", 3)):
            self.teach(city, color, content=FLOW)
        self.Process.action_share_learned()
        process = self.Process.search([("state", "=", "ours")])
        self.assertEqual(len(process), 1)
        return process

    def receive(self, content, process=None):
        """In the other company, which has learned nothing."""
        data = {"received": base64.b64encode(json.dumps(content).encode()).decode()}
        if process:
            process.write(data)
            return process
        return self.Process.with_company(self.other).with_context(allowed_company_ids=self.other.ids).create(data)

    def sign(self, content, **vals):
        content = {**content, **vals}
        return {**content, "digest": share.digest(content)}

    def ask_there(self, text):
        self.marta.company_id = self.other
        return self.as_ai(self.marta.with_context(allowed_company_ids=self.other.ids), "flow", {"text": text})

    def test_it_travels_without_the_company(self):
        told = json.dumps(self.share().content, ensure_ascii=False)
        for private in ("Zona norte", "Encargo interno", "Lugo", "Marta"):
            self.assertNotIn(private, told)
        process = self.receive(json.loads(told))
        self.assertEqual(process.state, "setup")
        kinds = {line.about: line for line in process.line_ids}
        self.assertEqual(set(kinds), {"res.partner.category_id", "res.partner.function", ""})
        self.assertIn("res.partner.category_id", process.problem)
        kinds["res.partner.category_id"].value = "Zona sur"
        kinds["res.partner.function"].value = "Ruta"
        process.line_ids.filtered(lambda line: line.kind == "number").value = "4"
        process.action_start()
        self.assertEqual(process.state, "trial", process.problem)
        people = self.city("Avila")
        # The first time somebody decides, also in the mode that does not ask.
        self.marta.skillforge_mode = "auto"
        result, op = self.ask_there(self.text("Avila", 7))
        self.assertEqual(op.sudo().state, "waiting", result)
        self.assertTrue(op.sudo().flow_reused)
        op.with_user(self.marta).action_accept()
        self.assertEqual(op.sudo().state, "done", op.sudo().problem)
        self.assertEqual(people.category_id.name, "Zona sur")
        self.assertEqual(set(people.mapped("function")), {"Ruta"})
        self.assertEqual((process.state, process.runs), ("ready", 1))
        # It is not proof of what this company teaches.
        self.assertFalse(self.env["skillforge.operation"].with_user(self.marta).with_company(self.other)._flow_history(op.sudo().flow_key))
        # A way that nobody reviewed goes to the AI.
        self.city("Teruel", 5)
        self.assertFalse(self.ask_there(self.text("Teruel", 7))[1])
        # A no stops it.
        self.city("Burgos")
        self.marta.skillforge_mode = "manual"
        op = self.ask_there(self.text("Burgos", 7))[1]
        op.with_user(self.marta).action_refuse("No")
        self.assertEqual(process.state, "stopped")
        self.assertFalse(self.ask_there(self.text("Burgos", 8))[1])

    def test_a_number_that_never_changed(self):
        """It goes along, and the process is only used when that number is the same."""
        plain = {"steps": [
            {"find": "res.partner", "where": [["city", "=", "$1"]], "as": "rows"}, {"need": {"count": "$rows"}, "else": {"count": "$rows"}},
            {"for": "$rows", "as": "row", "do": [{"update": "res.partner", "id": "$row.id", "values": {"color": "$2"}}]}]}
        for city in ("Lugo", "Vigo", "Soria"):
            self.teach(city, 3, content=plain)
        self.Process.action_share_learned()
        content = self.Process.search([("state", "=", "ours")]).content
        self.assertEqual(content["fixed"], {"2": 3})
        process = self.receive(content)
        process.action_start()
        self.assertEqual(process.state, "trial", process.problem)
        self.city("Avila")
        self.assertFalse(self.ask_there(self.text("Avila", 4))[1])
        self.assertTrue(self.ask_there(self.text("Avila", 3))[1])
        for wrong in ({"2": 3000}, {"9": 3}, {"2": "3"}, [3]):
            with self.assertRaises(UserError):
                self.receive(self.sign(content, fixed=wrong, uid="a" * 32))

    def test_versions_and_withdrawal(self):
        ours = self.share()
        first = ours.content
        process = self.receive(first)
        for line in process.line_ids:
            line.value = {"record": "Zona sur", "text": "Ruta", "number": "4"}[line.kind]
        process.action_start()
        with self.assertRaises(UserError):
            self.receive(first)
        with self.assertRaises(UserError):
            self.receive(first, process)
        self.receive(self.sign(first, version=2, name="Nuevo"), process)
        self.assertEqual((process.version, process.state, process.problem), (2, "setup", False))
        process.action_previous()
        self.assertEqual((process.version, process.name), (1, first["name"]))
        process.action_start()
        self.assertEqual(process.state, "trial")
        ours.action_revoke()
        self.receive(ours.content, process)
        self.assertEqual(process.state, "stopped")
        with self.assertRaises(UserError):
            process.action_start()

    def test_what_does_not_fit_is_refused(self):
        content = self.share().content
        for wrong in (
            {**content, "name": "Cambiado"},
            self.sign(content, format="x"),
            self.sign(content, needs={}),
            self.sign(content, steps=[{"python": "1"}]),
            self.sign(content, steps=[*content["steps"], {"delete": "res.partner", "id": 1}]),
            self.sign(content, steps=[*content["steps"], {"create": "res.partner", "values": {"name": {"join": ["$1", "x"]}, "city": "Lugo"}}]),
            self.sign(content, settings=[]),
            [], {}, "x",
        ):
            with self.assertRaises(UserError), self.cr.savepoint():
                self.receive(wrong)
        # Another name for the same field, and a document that is not here.
        told = json.dumps(content).replace('"function"', '"x_function"').replace("res.partner.function", "res.partner.x_function")
        process = self.receive(self.sign(json.loads(told), uid="b" * 32))
        line = process.line_ids.filtered(lambda line: line.kind == "field")
        self.assertEqual(line.value, "function")
        told = json.dumps(content).replace('"res.partner"', '"x_visit"')
        process = self.receive(self.sign(json.loads(told), uid="c" * 32))
        process.action_start()
        self.assertEqual(process.state, "setup")
        self.assertIn("x_visit", process.line_ids.mapped("key"))

    def test_an_update_that_breaks_it(self):
        process = self.receive(self.share().content)
        for line in process.line_ids:
            line.value = {"record": "Zona sur", "text": "Ruta", "number": "4"}[line.kind]
        process.action_start()
        self.city("Avila")
        needs = json.loads(json.dumps(process.content))
        needs["needs"]["res.partner"]["fields"]["color"]["type"] = "char"
        process.sudo().content = needs
        self.assertFalse(self.ask_there(self.text("Avila", 7))[1])
        self.assertEqual(process.state, "setup")
        self.assertTrue(process.problem)

    def test_what_the_company_has_added(self):
        """A document and a field of its own: they can be used, and go to another company only if their names say nothing."""
        model = self.env["ir.model"].create({"name": "Visita", "model": "x_sf_visit", "field_id": [
            (0, 0, {"name": name, "field_description": label, "ttype": "char"}) for name, label in (("x_name", "Asunto"), ("x_zone", "Zona de reparto"))]})
        self.env["ir.access"].create({"name": "x", "model_id": model.id, "group_id": self.env.ref("base.group_user").id, "operation": "crud"})
        content = {"steps": [{"create": "x_sf_visit", "values": {"x_name": "$1", "x_zone": "$2"}}]}
        for i in range(3):
            result, op = self.ask(f"Crea la visita «Revisión {i}» en la zona «Norte {i}»", content)
            self.assertEqual(op.sudo().state, "waiting", result)
            op.with_user(self.marta).action_accept()
            self.assertEqual(self.env["x_sf_visit"].search([("x_name", "=", f"Revisión {i}")]).x_zone, f"Norte {i}")
        field = self.env["ir.model.fields"]._get("x_sf_visit", "x_zone")
        field.field_description = "Zona de Talleres Quindós"
        client = self.env["res.partner"].create({"name": "Talleres Quindós"})
        self.assertIn(client.name, self.Process.action_share_learned()["params"]["message"])
        field.field_description = "Zona de reparto"
        self.Process.action_share_learned()
        told = self.Process.search([("state", "=", "ours")]).content
        # There it is called another way. What people read counts more than a technical name that looks the same.
        told = json.loads(json.dumps(told).replace("x_zone", "x_name2").replace("x_sf_visit.x_zone", "x_sf_visit.x_name2"))
        line = self.receive(self.sign(told, uid="d" * 32)).line_ids.filtered(lambda line: line.kind == "field")
        self.assertEqual(line.value, "x_zone")

    def test_names_do_not_go_out(self):
        self.city("Lugo")
        self.env["res.partner"].create({"name": "Talleres Quindós"})
        private = json.loads(json.dumps(FLOW).replace("Resumen ", "Para Talleres Quind\\u00f3s "))
        for city, color in (("Lugo", 1), ("Vigo", 2), ("Soria", 3)):
            self.teach(city, color, content=private)
        told = self.Process.action_share_learned()
        self.assertIn("Talleres Quindós", told["params"]["message"])
        self.assertFalse(self.Process.search([("state", "=", "ours")]))
        with self.assertRaises(AccessError):
            self.env["skillforge.process"].with_user(self.ana).check_access("read")
