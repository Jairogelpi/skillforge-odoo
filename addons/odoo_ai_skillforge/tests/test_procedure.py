import json
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from ..tools import intent, orders, retell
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

    def test_read(self):
        skills = [("producto", "referencia interna", False), ("contacto", "puesto", False), ("contacto", "telefono movil", False), ("producto", "peso", True),
                  ("contacto", "nif", False), ("empleado", "extension", False), ("empleado", "departamento", False),
                  ("compra", "referencia del proveedor", False), ("pedido de compra", "referencia de proveedor", False)]
        for text, plain in (
            ("Necesito que el artículo #7 tenga «A-1» como referencia interna; hazlo ya", "producto #7 referencia interna a «A-1»"),
            ("3. Asigna 12 al peso del producto #7", "producto #7 peso a 12"),
            ("Ponle al contacto #7 el móvil 612345678", "contacto #7 telefono movil a «612345678»"),
            ("En el #7, referencia interna «A-1». Repito: «A-1» en el #7", "producto #7 referencia interna a «A-1»"),
            ("Pon el NIF B12345678 en el contacto #7", "contacto #7 nif a «B12345678»"),
            ("Pon «204» en el campo «extensión» del empleado #7", "empleado #7 extension a «204»"),
            ("Pon «PROV-3» como referencia de proveedor en el pedido de compra #7", "pedido de compra #7 referencia de proveedor a «PROV-3»"),
            ("Asigna 12 al peso del producto #7, ya que lo pide el departamento", "producto #7 peso a 12"),
            ("Hola:\n\npon «Jefa» en el puesto del contacto identificado como #7.\n\nGracias", "contacto #7 puesto a «Jefa»"),
            ("Habría que poner ya «Jefa» en el puesto del contacto #7", "contacto #7 puesto a «Jefa»"),
            ("Se insta a la inscripción de «Jefa» como puesto en el contacto #7", "contacto #7 puesto a «Jefa»"),
            ("Actualiza ahora mismo #7: peso 12", "producto #7 peso a 12"),
        ):
            self.assertEqual(orders.plain(text, skills), "actualiza el " + plain, text)
        for text in (
            "Pon ya Cargo 12 en el puesto del contacto #7",
            "En el simulador, pon «Jefa» en el puesto del contacto #7",
            "Pon «Jefa» en el puesto del contacto #7 y del #8",
            "Pon «Jefa» o «Jefe» en el puesto del contacto #7",
            "Cuando haya tiempo, pon «Jefa» en el puesto del contacto #7",
            "Convendría poner «Jefa» en el puesto del contacto #7",
            "Asunto del correo: cambio del puesto del contacto #7 a «Jefa»",
            "Pon «Jefa» en el puesto de la factura #7 del contacto",
            "Pide la modificación de «Jefa» como puesto en el contacto #7",
            "Asigna el 12 de enero al peso del producto #7",
            "Asigna 12 días al peso del producto #7",
        ):
            self.assertFalse(orders.plain(text, skills), text)
        skills = [("pedido de compra", "referencia de proveedor", False)]
        for noun in ("la compra", "la orden de compra", "el documento de compra", "el pedido"):
            self.assertEqual(orders.plain(f"Pon «P-3» como referencia de proveedor en {noun} #7", skills), "actualiza el pedido de compra #7 referencia de proveedor a «P-3»")
        self.assertFalse(orders.plain("Pon «P-3» como referencia de proveedor en la factura de compra #7", skills))

    def test_compound_document(self):
        for text in (
            "Cambia el pedido de compra #7 referencia a «A»",
            "Quisiera que se modifique la referencia del pedido de compra #7 a «A»",
        ):
            self.assertEqual(intent.parse(text)[0], "assign|pedido de compra|referencia|{text1}")

    def test_which_document_it_is_about(self):
        skills = [("oportunidad", "probabilidad", True), ("contacto", "ciudad", False), ("producto", "referencia", False), ("lote", "referencia", False)]
        for text, kinds in (
            ("Pon 20 de probabilidad en la oprtunidad #7", ["oportunidad"]),
            ("Mete la ciudad «Vigo» en #7", ["contacto"]),
            # Two of them have it: it is asked.
            ("Mete la referencia «P-1» en #7", []),
            # It says which one, and that one has not been learned.
            ("Pon la ciudad «Vigo» en el contrato #7", []),
            ("Pon la ciudad «Vigo» en la sede #7", []),
        ):
            self.assertEqual([skill[0] for skill in orders.about(text, skills)], kinds, text)
        for text, later in (
            ("Asunto: cambio de ciudad\n\nPor favor, ponga «Vigo» en el contacto #7.\nQuedo pendiente de su confirmación.", False),
            ("Asunto: cambio de ciudad del contacto #7", True),
            ("Asunto: ciudad\n\nEstá pendiente de aprobación poner «Vigo» en el contacto #7", True),
            ("Pon «Vigo» en el contacto #7, pero primero comprueba quién lo tiene", True),
            ("Comprueba antes si es «Vigo» y cambia el contacto #7", True),
            ("Pon «Vigo» en el contacto #7 antes de las dos", False),
        ):
            self.assertEqual(bool(orders.later(text)), later, text)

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

    def test_doubtful_order(self):
        """What the local reader does not accept alone needs two short answers that agree, and the values never come from the AI."""
        self.teach_city(self.marta)
        text = f"Anda, que la ciudad «Soria» quede puesta de una vez en el contacto #{self.shop.id}, que ya van tres avisos"
        self.assertTrue(self.chat().say(None, text)["working"])
        yes = says('{"against": "", "same": true}')
        order, seen = says('{"kind": "order"}'), self.read_as("ciudad", "Soria")
        # A third look on its own. If it sees something else, the person says.
        for more in ({"act": "other"}, {"kind": "other"}, {"condition": True}):
            card = self.talk(text, yes, order, self.read_as("ciudad", "Soria", **more))
            self.assertFalse(card["waiting"] or card["working"], more)
        # Nor is it sure without a verb: it may only tell how it is.
        plain = f"Contacto #{self.shop.id}, ciudad: «Soria»"
        card = self.talk(plain, yes, order)
        self.assertFalse(card["waiting"] or card["working"])
        self.assertTrue(self.talk("Sí", chat_id=card["id"])["waiting"])
        card = self.talk(text, yes, order, seen)
        op = self.env["skillforge.operation"].browse(card["waiting"])
        self.assertTrue(op.procedure_reused, card)
        self.assertEqual(op.arguments["steps"], [{"model": "res.partner", "id": self.shop.id, "values": {"city": "Soria"}}])
        self.chat().decide(card["id"], card["waiting"], True)
        self.assertEqual(self.shop.city, "Soria")
        for answer in ('{"against": "a doubt", "same": false}', "yes", '{"same": "true"}'):
            self.assertFalse(self.talk(text, says(answer), says("?"), says("Dime más"))["waiting"], answer)
        for answer in ('{"kind": "wish"}', '{"kind": ["order"]}', "order"):
            self.assertFalse(self.talk(text, yes, says(answer), says("?"), says("Dime más"))["waiting"], answer)
        # Another person has not learned it, so nobody is asked.
        self.talk(text, says("Dime más"), user=self.ana)
        self.assertEqual(len(self.seen), 1)

    def read_as(self, field, value, **more):
        return says(json.dumps({"act": "request", "changes": [{"field": field, "new": value, "old": None}], "kind": "set", "condition": False, **more}))

    def test_bare_value(self):
        """People seldom quote the value. The AI says which one it is, and it has to be in the message as it is."""
        self.teach_city(self.marta)
        text = f"La ciudad del contacto #{self.shop.id} está mal, es San Juan del Río, corregidla por favor"
        yes, kind = says('{"against": "", "same": true}'), says('{"kind": "order"}')
        good = self.read_as("ciudad", "San Juan del Río")
        card = self.talk(text, good, yes, kind)
        op = self.env["skillforge.operation"].browse(card["waiting"])
        self.assertTrue(op.procedure_reused, card)
        self.assertEqual(op.arguments["steps"][0]["values"], {"city": "San Juan del Río"})
        for field, value in (("ciudad", "San Juan del Rio"), ("ciudad", "San Jua"), ("calle", "San Juan del Río"), ("ciudad", None), ("ciudad", ["San Juan"])):
            card = self.talk(text, self.read_as(field, value), says("Dime más"))
            self.assertFalse(card["waiting"], value)
        card = self.talk(f"{text} 15", self.read_as("ciudad", "San Juan del Río, corregidla por favor"), says("Dime más"))
        self.assertFalse(card["waiting"], card)
        for more in ({"act": "inform"}, {"kind": "other"}, {"condition": True}, {"changes": []}, {"changes": "x"}):
            card = self.talk(text, self.read_as("ciudad", "San Juan del Río", **more), says("Dime más"))
            self.assertFalse(card["waiting"], more)

    def test_doubt_is_asked(self):
        """If only one of the two readings takes it for an order, the person says. Nothing is proposed before."""
        self.teach_city(self.marta)
        text = f"¿Sería posible que la ciudad del contacto #{self.shop.id} pase a ser San Juan del Río?"
        good, no = self.read_as("ciudad", "San Juan del Río"), says('{"against": "asks", "same": false}')
        card = self.talk(text, good, no, good)
        self.assertFalse(card["waiting"] or card["working"])
        self.assertIn("San Juan del Río", card["entries"][-1]["html"])
        self.assertNotIn("change", card["entries"][-1])
        # No AI for the yes.
        sure = self.talk("Sí, por favor", chat_id=card["id"])
        op = self.env["skillforge.operation"].browse(sure["waiting"])
        self.assertEqual(op.arguments["steps"][0]["values"], {"city": "San Juan del Río"})
        self.assertFalse(self.seen)
        # A yes only counts right after the question, and with nothing else in it.
        self.assertFalse(self.talk("Sí", says("Hecho"), chat_id=sure["id"])["waiting"])
        card = self.talk(text, good, no, good)
        self.assertFalse(self.talk("Sí, pero mañana", says("{}"), says("Vale"), chat_id=card["id"])["waiting"])
        # Two readings out of three are enough to ask. If none repeats the first, it is not even a question.
        other = self.read_as("ciudad", "San Juan")
        card = self.talk(text, good, no, other, good)
        self.assertIn("San Juan del Río", card["entries"][-1]["html"])
        card = self.talk(text, good, no, other, other, says("Dime más"))
        self.assertIn("Dime más", card["entries"][-1]["html"])
        # One part of a longer request is not the request: nobody would notice that the rest is missing.
        plain = f"Actualiza el contacto #{self.shop.id} ciudad a «San Juan del Río»"
        with patch.object(retell, "one", return_value=(plain, False)):
            self.assertIn("San Juan del Río", self.talk(text)["entries"][-1]["html"])
            card = self.talk(f"{text} Y crea una oportunidad «Proyecto Faro»", says("Dime más"))
        self.assertIn("Dime más", card["entries"][-1]["html"])

    def test_record_by_name(self):
        """One match is proposed, also in the automatic mode. Several are asked, and none goes to the assistant."""
        self.teach_city(self.marta)
        partners = self.env["res.partner"]
        shop = partners.create({"name": "Suministros Eléctricos del Poniente SL"})
        text = "a los de electricos del poniente ponles la ciudad Lugo"
        who = says(json.dumps({"record": "electricos del poniente", "kind": "contacto"}))
        read, yes, order = self.read_as("ciudad", "Lugo"), says('{"against": "", "same": true}'), says('{"kind": "order"}')
        self.marta.skillforge_mode = "auto"
        card = self.talk(text, who, read, yes, order)
        self.assertTrue(card["waiting"], card)
        self.assertFalse(shop.city)
        op = self.env["skillforge.operation"].browse(card["waiting"])
        self.assertEqual(op.arguments["steps"][0]["id"], shop.id)
        other = partners.create({"name": "Electricos del Poniente Norte"})
        card = self.talk(text, who, read, yes, order)
        self.assertFalse(card["waiting"] or card["working"])
        self.assertIn(shop.name, card["entries"][-1]["html"])
        self.assertIn(other.name, card["entries"][-1]["html"])
        # No AI for the answer, and one that fits both is none.
        again = self.talk("el norte", chat_id=card["id"])
        self.assertFalse(self.seen)
        self.assertTrue(again["waiting"] or other.city == "Lugo")
        self.assertFalse(shop.city)
        card = self.talk(text, who, read, yes, order)
        card = self.talk("electricos", says("¿Cuál?"), chat_id=card["id"])
        self.assertFalse(card["waiting"])
        self.assertFalse(shop.city)
        # Taken for another kind of document, it is looked for in the rest, unless the message says which one it is.
        sectors = self.env["res.partner.industry"]
        for i in range(6):
            sector = sectors.create({"name": f"Sector {i}"})
            self.teach_step(self.env.ref("base.user_admin"), sector, f"Actualiza el sector #{sector.id} título a «Título {i}»", {"full_name": f"Título {i}"})
        mine = self.env["skillforge.tools"].with_user(self.env.ref("base.user_admin"))
        self.teach_city(self.env.ref("base.user_admin"))
        answers = {"Taller": '{"record": "Taller Norte", "kind": "sector"}'}

        def reply(instructions, content):
            return answers["Taller"] if "Documents:" in content else next(rest)["text"]

        rest = iter((read, yes, order, read))
        found, _ = mine._procedure_named("pon la ciudad Lugo a Taller Norte", reply)
        self.assertEqual([label for label, _ in found], ["Taller Norte"])
        self.assertIn("contacto", found[0][1])
        self.assertFalse(mine._procedure_named("pon la ciudad Lugo al sector de Taller Norte", reply)[0])
        # Who it is given to is not the record.
        who = says(json.dumps({"record": "Electricos del Poniente Norte", "kind": "contacto"}))
        given = self.read_as("ciudad", "Electricos del Poniente Norte")
        self.assertFalse(self.talk("ponle a la tienda la ciudad Electricos del Poniente Norte", who, given, yes, order, says("¿Cuál?"))["waiting"])
        # Not there, in another company, or a name that the AI made up.
        who = says(json.dumps({"record": "electricos del levante", "kind": "contacto"}))
        self.assertFalse(self.talk("ponles a electricos del levante la ciudad Lugo", who, says("No está"))["waiting"])
        self.assertFalse(self.talk("ponles la ciudad Lugo", who, says("¿A quién?"))["waiting"])
        (shop + other).company_id = self.env["res.company"].create({"name": "Otra"})
        self.assertFalse(self.env["skillforge.tools"]._procedure_find("electricos del poniente", "res.partner"))

    def test_add_is_not_replace(self):
        """Asked to add something, it never takes the place of what a field already says."""
        self.teach_city(self.marta)
        text = f"Añade «Vigo» a la ciudad del contacto #{self.shop.id}, hazlo ya"
        yes, order, seen = says('{"against": "", "same": true}'), says('{"kind": "order"}'), self.read_as("ciudad", "Vigo")
        self.assertTrue(self.talk(text, yes, order, seen)["waiting"])
        self.shop.city = "Lugo"
        card = self.talk(text, yes, order, seen, says("Ya pone Lugo"))
        self.assertFalse(card["waiting"])
        self.assertIn("Lugo", card["entries"][-1]["html"])
        for said, long, adds in (
            ("Apunta en las notas del pedido que descarguen por el muelle 2", True, True), ("Pon una nota: muelle 2", True, True),
            ("Cambia la nota por «muelle 2»", True, False), ("Apunta el teléfono nuevo, 618904321", False, False), ("Agrega «B» a la referencia", False, True),
        ):
            self.assertEqual(orders.adds(said, long), adds, said)

    def test_refusal_of_what_was_understood(self):
        """To refuse the wrong record does not make it forget the field. To refuse what was learned as it is, does."""
        text = self.teach_city(self.marta)
        said = f"Anda, que la ciudad «Soria» quede puesta de una vez en el contacto #{self.shop.id}, que ya van tres avisos"
        replies = says('{"against": "", "same": true}'), says('{"kind": "order"}'), self.read_as("ciudad", "Soria")
        operations = self.env["skillforge.operation"]
        for _ in range(2):
            card = self.talk(said, *replies)
            self.assertTrue(card["waiting"], card)
            operations.browse(card["waiting"]).with_user(self.marta).action_refuse()
        card = self.talk(said, *replies)
        op = operations.browse(card["waiting"]).with_user(self.marta)
        op.action_accept()
        op.action_undo()
        card = self.chat().say(None, text)
        self.assertTrue(card["waiting"], card)
        operations.browse(card["waiting"]).with_user(self.marta).action_refuse()
        self.assertTrue(self.chat().say(None, text)["working"])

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
