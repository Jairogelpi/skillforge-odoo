# Copyright 2026 jairogelpi

from odoo.tests import tagged

from .common import SkillforgeCase


@tagged("post_install", "-at_install")
class TestStarters(SkillforgeCase):
    """The ready-made rules against real documents. Each one needs its app."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.boss = cls.env.ref("base.user_admin")
        cls.boss.skillforge_mode = "auto"
        cls.boss.lang = "en_US"
        cls.vendor = cls.env["res.partner"].create({"name": "Maderas Sur"})

    def on(self, key, amount=None, model=None):
        if model and model not in self.env:
            self.skipTest(f"{model} is not installed")
        ids = self.env["skillforge.rule"].with_user(self.boss).add_starters({key: amount})
        self.assertEqual(len(ids), 1, key)
        # Somebody else decides, so that the administrator has to ask as well.
        rule = self.env["skillforge.rule"].browse(ids)
        rule.approver_ids = self.marta
        return rule

    def ask(self, name, **arguments):
        outcome, operation = self.as_ai(self.boss, name, arguments)
        return outcome, operation.sudo()

    def assertAsked(self, answer, rule):
        outcome, operation = answer
        self.assertTrue(outcome["ok"], outcome)
        self.assertEqual(operation.state, "asked", operation.effects)
        self.assertIn(rule, operation.rule_ids)

    def assertDone(self, answer):
        outcome, operation = answer
        self.assertTrue(outcome["ok"], outcome)
        self.assertEqual(operation.state, "done", operation.rules)

    def order(self, price=100, cost=50):
        if "sale.order" not in self.env:
            self.skipTest("Without sales")
        product = self.env["product.product"].create(
            {"name": "Oak table", "list_price": price, "standard_price": cost, "taxes_id": False}
        )
        return self.env["sale.order"].create(
            {
                "partner_id": self.shop.id,
                "order_line": [(0, 0, {"product_id": product.id, "product_uom_qty": 1})],
            }
        )

    def test_discount(self):
        rule = self.on("discount", 15, "sale.order.line")
        line = self.order().order_line
        self.assertDone(self.ask("update", model=line._name, ids=line.ids, values={"discount": 10}))
        self.assertAsked(
            self.ask("update", model=line._name, ids=line.ids, values={"discount": 40}), rule
        )
        self.assertEqual(line.discount, 10)
        # The same through the order, and in a new one.
        product = line.product_id
        lines = [{"product_id": product.id, "product_uom_qty": 1, "discount": 40}]
        self.assertAsked(
            self.ask(
                "create",
                model="sale.order",
                values={"partner_id": self.shop.id, "order_line": lines},
            ),
            rule,
        )

    def test_a_button_that_opens_a_window(self):
        order = self.order(price=100)
        order.order_line.product_id.invoice_policy = "order"
        # Sent, it is confirmed with another button of the same name.
        order.state = "sent"
        self.assertDone(self.ask("press_button", model="sale.order", ids=order.ids, button="action_confirm"))
        button = next(n for n, b in self.env["skillforge.tools"]._buttons(order).items() if n.isdigit())
        press = {"model": "sale.order", "ids": order.ids, "button": button}
        told = self.ask("press_button", **press)
        outcome = told[0] if isinstance(told, tuple) else told
        self.assertFalse(outcome["ok"])
        self.assertIn("advance_payment_method", outcome["error"])
        self.assertIn("create_invoices", outcome["error"])
        self.assertFalse(order.invoice_ids)
        # A wrong button leaves nothing behind.
        self.ask("press_button", **press, window={"values": {}, "button": "unlink"})
        self.assertFalse(order.invoice_ids)
        fill = {"advance_payment_method": "percentage", "amount": 40}
        self.assertDone(self.ask("press_button", **press, window={"values": fill, "button": "create_invoices"}))
        self.assertEqual(order.invoice_ids.amount_untaxed, order.amount_untaxed * 0.4)

    def test_windows_that_stay_closed(self):
        if "sale.advance.payment.inv" not in self.env:
            self.skipTest("Without sales")
        tools = self.env["skillforge.tools"]
        for model in ("mail.compose.message", "res.config.settings", "res.partner", "nothing"):
            self.assertIsNone(tools._window_model({"target": "new", "res_model": model}))
        action = self.env["ir.actions.act_window"].create({
            "name": "x", "res_model": "sale.advance.payment.inv", "target": "new",
            "group_ids": [(6, 0, self.env.ref("base.group_system").ids)],
        })
        self.assertEqual(tools.with_user(self.ana)._window_action(action.id), {})

    def test_big_order_and_loss(self):
        rule = self.on("big_order", 5000, "sale.order")
        order = self.order(price=9000, cost=1)
        self.assertAsked(
            self.ask("press_button", model="sale.order", ids=order.ids, button="action_confirm"), rule
        )
        self.assertEqual(order.state, "draft")
        if "margin" not in self.env["sale.order.line"]._fields:
            return
        rule = self.on("loss")
        line = self.order(price=100, cost=50).order_line
        self.assertAsked(
            self.ask("update", model=line._name, ids=line.ids, values={"price_unit": 20}), rule
        )

    def test_invoices(self):
        if "account.move" not in self.env or not self.env["account.journal"].search_count(
            [("type", "=", "purchase"), ("company_id", "=", self.company.id)]
        ):
            self.skipTest("There are no accounts")
        bill = {
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "ref": "F-2026/77",
            "invoice_date": "2026-03-02",
            "invoice_line_ids": [(0, 0, {"name": "Wood", "quantity": 1, "price_unit": 80})],
        }
        first = self.env["account.move"].create(bill)
        first.action_post()
        twice = self.on("twice")
        again = {**bill, "invoice_line_ids": [{"name": "Wood", "quantity": 1, "price_unit": 80}]}
        self.assertAsked(self.ask("create", model="account.move", values=again), twice)
        again.update(ref="F-2026/78", invoice_date="2026-03-05")
        self.assertDone(self.ask("create", model="account.move", values=again))
        post = self.on("post_invoice")
        draft = self.env["account.move"].search([("ref", "=", "F-2026/78")])
        self.assertAsked(
            self.ask("press_button", model="account.move", ids=draft.ids, button="action_post"), post
        )
        self.assertEqual(draft.state, "draft")

    def test_payment(self):
        rule = self.on("payment", 1000, "account.payment")
        values = {"partner_id": self.vendor.id, "amount": 2000, "payment_type": "outbound"}
        self.assertAsked(self.ask("create", model="account.payment", values=values), rule)
        values["payment_type"] = "inbound"
        self.assertDone(self.ask("create", model="account.payment", values=values))

    def test_bank(self):
        rule = self.on("bank")
        values = {"partner_id": self.vendor.id, "account_number": "ES7921000813610123456789"}
        self.assertAsked(self.ask("create", model="res.partner.bank", values=values), rule)

    def test_purchase(self):
        rule = self.on("big_purchase", 1000, "purchase.order")
        product = self.env["product.product"].create({"name": "Wood", "standard_price": 1})
        line = {"product_id": product.id, "product_qty": 10, "price_unit": 500}
        order = self.env["purchase.order"].create(
            {"partner_id": self.vendor.id, "order_line": [(0, 0, line)]}
        )
        self.assertAsked(
            self.ask("press_button", model="purchase.order", ids=order.ids, button="button_confirm"),
            rule,
        )

    def test_price_and_stock(self):
        rule = self.on("price", None, "product.template")
        product = self.env["product.product"].create({"name": "Lamp", "list_price": 10})
        for record in (product.product_tmpl_id, product):
            self.assertAsked(
                self.ask("update", model=record._name, ids=record.ids, values={"list_price": 9}), rule
            )
        self.assertDone(
            self.ask("update", model=product._name, ids=product.ids, values={"name": "Big lamp"})
        )
        if "stock.quant" not in self.env:
            return
        rule = self.on("stock_count")
        product.is_storable = True
        place = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
        values = {
            "product_id": product.id,
            "location_id": place.lot_stock_id.id,
            "inventory_quantity": 50,
        }
        self.assertAsked(self.ask("create", model="stock.quant", values=values), rule)

    def test_delete_and_employees(self):
        self.on("delete_contact")
        outcome, __ = self.ask("delete", model="res.partner", ids=self.vendor.ids)
        self.assertFalse(outcome["ok"])
        self.assertTrue(self.vendor.exists())
        if "hr.employee" not in self.env:
            return
        rule = self.on("employee")
        employee = self.env["hr.employee"].create({"name": "Eva"})
        self.assertAsked(
            self.ask("update", model="hr.employee", ids=employee.ids, values={"name": "Eve"}), rule
        )

    def test_what_is_worked_out_is_signed_by_who_asked(self):
        """The one who says yes to an order total has not written it."""
        self.on("discount", 15, "sale.order.line")
        order = self.order(100)
        self.ana.group_ids += self.env.ref("sales_team.group_sale_manager")
        self.env.flush_all()
        self.env.cr.precommit.clear()
        self.update(self.ana, order.order_line, discount=20)
        operation = self.env["skillforge.operation"].search([], limit=1, order="id desc")
        env = self.env(context=dict(self.env.context, tracking_disable=False))
        operation = operation.with_env(env)
        operation.with_user(self.ana).action_accept()
        operation.with_user(self.marta).action_accept()
        self.assertEqual(operation.state, "done")
        self.env.cr.precommit.run()
        note = env["mail.message"].search(
            [("model", "=", "sale.order"), ("res_id", "=", order.id)], limit=1, order="id desc"
        )
        self.assertEqual(note.author_id, self.ana.partner_id)
