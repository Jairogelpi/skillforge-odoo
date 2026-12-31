from odoo.tests import TransactionCase, tagged

from ..tools import intent
from .test_chat import ChatCase, says


@tagged("post_install", "-at_install")
class TestIntent(TransactionCase):
    def recognized(self, text):
        text = text.format("contacto #12", "«Vigo»")
        return intent.parse(text)[0] == "assign|contacto|ciudad|{text1}"

    def test_orders(self):
        for text in (
            "Actualiza el {} ciudad a {}",
            "La ciudad del {}, cámbiala a {}",
            "Quiero que la ciudad del {} pase a ser {}",
            "Buenos días, ¿podrían actualizar el {} con la ciudad {}? Muchas gracias de antemano.",
            "Se solicita proceder a la actualización del {}, modificando la ciudad al valor {}.",
            "Con objeto de modificar la ciudad del {} a {}, procede a realizar el cambio.",
        ):
            self.assertTrue(self.recognized(text), text)

    def test_compound_document(self):
        for text in (
            "Cambia el pedido de compra #7 referencia a «A»",
            "Quisiera que se modifique la referencia del pedido de compra #7 a «A»",
        ):
            self.assertEqual(intent.parse(text)[0], "assign|pedido de compra|referencia|{text1}")

    def test_not_orders(self):
        for text in (
            "Cambia la ciudad del {} de {}",
            "Sustituye en el {} la ciudad {}",
            "Deja de cambiar la ciudad del {} a {}",
            "Gracias por cambiar la ciudad del {} a {}",
            "Puede que se cambie la ciudad del {} a {}",
            "Pueden cambiar la ciudad del {} a {}",
            "La ciudad del {} cambia a {}",
            "Lo que cambia la ciudad del {} a {}",
            "Cambian la ciudad del {} a {}",
            "Al cambiar la ciudad del {} a {}",
            "Para actualizar la ciudad del {} a {}",
            "Solicita cambiar la ciudad del {} a {}",
            "La ciudad del {} se establece en {}",
            "El {} requiere que la ciudad se cambie a {}",
            "¿Se actualizó la ciudad del {} a {}?",
            "¿Se puede cambiar la ciudad del {} a {}?",
            "¿Necesita que cambie la ciudad del {} a {}?",
            "No cambies la ciudad del {} a {}",
            "Cambia la ciudad del {} a {} mañana",
            "Cambia la ciudad del cliente del {} a {}",
        ):
            self.assertFalse(self.recognized(text), text)


@tagged("post_install", "-at_install")
class TestProcedure(ChatCase):
    def test_evidence(self):
        text = self.teach_city(self.marta)
        self.assertTrue(self.chat(self.ana).say(None, text)["working"])
        self.assertTrue(self.chat().say(None, text, ask_ai=True)["working"])
        self.assertTrue(self.chat().say(None, text + " solo si no existe")["working"])
        card = self.chat().say(None, text)
        self.assertTrue(card["waiting"], card)
        self.assertFalse(self.shop.city)
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(self.shop.city, "Sevilla")
        op = self.env["skillforge.operation"].browse(card["waiting"])
        self.assertTrue(op.procedure_reused)
        op.with_user(self.marta).action_undo()
        self.assertFalse(self.shop.city)
        self.assertTrue(self.chat().say(None, text)["working"])

    def test_open_vocabulary(self):
        for i in range(6):
            partner = self.env["res.partner"].create({"name": f"Job {i}"})
            self.teach_step(
                self.marta, partner, f"Actualiza el contacto #{partner.id} puesto a «Cargo {i}»", {"function": f"Cargo {i}"}
            )
        ref = f"contacto #{self.shop.id}"
        for text in (
            f"No cambies el puesto del {ref} a «Jefa»",
            f"Cambia el puesto del {ref} a «Jefa» mañana",
            f"Cambia el puesto del {ref} de «Jefa»",
            f"¿Se cambió el puesto del {ref} a «Jefa»?",
            f"Quisiera cambiar el puesto anterior del {ref} a «Jefa»",
        ):
            self.assertTrue(self.chat().say(None, text)["working"], text)
        for text in (
            f"Mete «Jefa» en el puesto del {ref} mañana, no hoy",
            f"¿Me autorizas a consignar «Jefa» en el puesto del {ref}?",
            f"Ayer metí «Jefa» en el puesto del {ref}",
            f"Consigna «Jefa» en el puesto del cliente del {ref}",
        ):
            self.assertTrue(self.chat().say(None, text)["working"], text)
        for text in (
            f"Oye, mete «Jefa» en el puesto del {ref}, anda",
            f"Proceda a consignar «Jefa» en el campo puesto del {ref} a la mayor brevedad.",
        ):
            card = self.chat().say(None, text)
            self.assertTrue(card["waiting"], text)
            op = self.env["skillforge.operation"].browse(card["waiting"])
            self.assertEqual(
                op.arguments["steps"], [{"model": "res.partner", "id": self.shop.id, "values": {"function": "Jefa"}}]
            )
            self.assertFalse(self.shop.function)
        card = self.chat().say(
            None, f"Buenos días, se solicita la modificación del {ref}, actualizando su puesto a «Jefa». Gracias."
        )
        self.assertTrue(card["waiting"], card)
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(self.shop.function, "Jefa")

    def test_chat_teaches(self):
        text = f"Actualiza el contacto #{self.shop.id} ciudad a «Lugo»"
        step = {"model": "res.partner", "id": self.shop.id, "values": {"city": "Lugo"}}
        card = self.talk(text, says("", ("procedure", {"text": text, "steps": [step]})))
        self.assertTrue(card["waiting"], card)
        self.assertFalse(self.shop.city)
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(self.shop.city, "Lugo")

    def test_compose(self):
        if "sale.order" not in self.env:
            self.skipTest("Requires Sales")
        user = self.env.ref("base.user_admin")
        self.teach_city(user)
        orders = self.env["sale.order"]
        for i in range(6):
            order = orders.create({"partner_id": self.shop.id})
            self.teach_step(
                user,
                order,
                f"Actualiza el pedido #{order.id} referencia a «Cliente {i}»",
                {"client_order_ref": f"Cliente {i}"},
            )

        def request(order):
            return self.chat(user).say(
                None,
                f"Cambia la ciudad del contacto #{self.shop.id} a «Sevilla» y además modifica el pedido #{order.id} referencia a «Urgente»",
            )

        self.assertTrue(request(orders.create({"partner_id": user.partner_id.id}))["working"])
        order = orders.create({"partner_id": self.shop.id})
        card = request(order)
        self.assertTrue(card["waiting"], card)
        order.client_order_ref = "Changed"
        self.chat(user).decide(card["id"], card["waiting"], True)
        self.assertFalse(self.shop.city)
        self.assertEqual(order.client_order_ref, "Changed")
        order = orders.create({"partner_id": self.shop.id})
        card = request(order)
        self.assertTrue(card["waiting"], card)
        self.chat(user).decide(card["id"], card["waiting"], True)
        self.assertEqual(self.shop.city, "Sevilla")
        self.assertEqual(order.client_order_ref, "Urgente")

    def test_numeric(self):
        for a, b in [(2, 3), (7, 8), (4, 5), (3, 7), (4, 4), (5, 5)]:
            partner = self.env["res.partner"].create({"name": f"P{a}-{b}"})
            self.teach_step(
                self.marta, partner, f"Contacto #{partner.id} color suma de {a} y {b}", {"color": a + b}
            )
        for a, b in [(3, 6), (90, 6)]:
            text = f"Contacto #{self.shop.id} color suma de {a} y {b}"
            card = self.chat().say(None, text)
            if a == 90:
                self.assertTrue(card["working"])
            else:
                self.assertTrue(card["waiting"], card)
                self.chat().decide(card["id"], card["waiting"], True)
                self.assertEqual(self.shop.color, 9)

    def test_disable_before_acceptance(self):
        text = self.teach_city(self.ana)
        card = self.chat(self.ana).say(None, text)
        self.assertTrue(card["waiting"], card)
        self.env["ir.config_parameter"].sudo().set_bool("skillforge.no_saving", True)
        self.chat(self.ana).decide(card["id"], card["waiting"], True)
        self.assertFalse(self.shop.city)
        self.assertTrue(self.chat(self.ana).say(None, text)["working"])

    def test_explicit_restrictions(self):
        text = f"Actualiza el contacto #{self.shop.id} ciudad a «Lugo»"
        for target, values, flags in [
            (self.ana.partner_id.id, {"city": "Lugo"}, {}),
            (self.shop.id, {"company_id": self.company.id}, {}),
            (self.shop.id, {"city": "Lugo"}, {"only_look": True}),
        ]:
            step = {"model": "res.partner", "id": target, "values": values}
            result, op = self.as_ai(self.ana, "procedure", {"text": text, "steps": [step]}, **flags)
            self.assertFalse(result["ok"])
            self.assertFalse(op)
        self.assertFalse(self.shop.city)

    def test_learn_joint_only(self):
        if "sale.order" not in self.env:
            self.skipTest("Requires Sales")
        user = self.env.ref("base.user_admin")
        for i in range(7):
            partner = self.env["res.partner"].create({"name": f"Joint {i}"})
            order = self.env["sale.order"].create({"partner_id": partner.id})
            first = f"Actualiza el contacto #{partner.id} ciudad a «Vigo {i}»"
            text = first + f"; cambia el pedido #{order.id} referencia a «Cliente {i}»"
            if i == 6:
                break
            steps = [
                {"model": "res.partner", "id": partner.id, "values": {"city": f"Vigo {i}"}},
                {"model": "sale.order", "id": order.id, "values": {"client_order_ref": f"Cliente {i}"}},
            ]
            result, op = self.as_ai(user, "procedure", {"text": text, "steps": steps})
            self.assertTrue(op, result)
            op.with_user(user).action_accept()
            self.assertEqual(op.sudo().state, "done")
        self.assertTrue(self.chat(user).say(None, first)["working"])
        card = self.chat(user).say(None, text)
        self.assertTrue(card["waiting"], card)
        self.chat(user).decide(card["id"], card["waiting"], True)
        self.assertEqual(partner.city, "Vigo 6")
        self.assertEqual(order.client_order_ref, "Cliente 6")

    def test_company_and_refusal(self):
        text = self.teach_city(self.ana)
        other = self.env["res.company"].create({"name": "Separate"})
        self.ana.company_ids = [(4, other.id)]
        self.assertTrue(
            self.chat(self.ana).with_context(allowed_company_ids=other.ids).say(None, text)["working"]
        )
        card = self.chat(self.ana).say(None, text)
        self.assertTrue(card["waiting"])
        self.chat(self.ana).decide(card["id"], card["waiting"], False)
        self.assertTrue(self.chat(self.ana).say(None, text)["working"])
        self.assertFalse(self.shop.city)
