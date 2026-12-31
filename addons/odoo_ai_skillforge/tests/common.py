# Copyright 2026 jairogelpi

from odoo.tests import TransactionCase, new_test_user

from ..tools.acting import Acting, working


class SkillforgeCase(TransactionCase):
    """Rules on contacts, so that the tests run with no other app installed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True, lang="en_US"))
        cls.company = cls.env.company
        cls.env["skillforge.rule"].search([]).active = False
        base = "base.group_user,base.group_partner_manager"
        cls.ana = new_test_user(cls.env, "sf_ana", base, name="Ana Ruiz")
        cls.luis = new_test_user(cls.env, "sf_luis", base, name="Luis Mora")
        cls.marta = new_test_user(
            cls.env, "sf_marta", f"{base},odoo_ai_skillforge.group_manager", name="Marta Gil"
        )
        cls.shop = cls.env["res.partner"].create({"name": "Taller Norte", "color": 1})

    @classmethod
    def rule(cls, **values):
        model = values.pop("model", "res.partner")
        names = values.pop("fields", ())
        Fields = cls.env["ir.model.fields"]
        return cls.env["skillforge.rule"].create(
            {
                "name": "Special colours",
                "model_id": cls.env["ir.model"]._get(model).id,
                "domain": "[('color', '>', 5)]",
                "approver_ids": [(6, 0, cls.marta.ids)],
                "field_ids": [(6, 0, [Fields._get(model, name).id for name in names])],
                **values,
            }
        )

    def as_ai(self, user, name, arguments, **origin):
        """What an AI asks for in the name of somebody."""
        return self.env["skillforge.tools"].with_user(user)._call(name, arguments, **origin)

    def update(self, user, record=None, **values):
        record = record or self.shop
        return self.as_ai(
            user, "update", {"model": record._name, "ids": record.ids, "values": values}
        )

    def working(self, **values):
        return working(self.env, Acting(**values))

    def teach_city(self, user):
        for i in range(6):
            partner = self.env["res.partner"].create({"name": f"Case {i}"})
            self.teach_step(user, partner, f"Actualiza el contacto #{partner.id} ciudad a «Vigo {i}»",
                            {"city": f"Vigo {i}"})
        self.env.invalidate_all()
        return f"¿Puedes cambiar la ciudad del contacto #{self.shop.id} a «Sevilla»?"

    def teach_step(self, user, record, text, values):
        step = {"model": record._name, "id": record.id, "values": values}
        result, op = self.as_ai(user, "procedure", {"text": text, "steps": [step]}, confirmed=True, seen=True)
        self.assertTrue(op, result)
        self.assertEqual(op.sudo().state, "waiting")
        op.with_user(user).action_accept()
        self.assertEqual(op.sudo().state, "done")
        return op
