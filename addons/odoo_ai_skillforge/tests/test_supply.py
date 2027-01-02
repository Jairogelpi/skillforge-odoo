# Copyright 2026 jairogelpi

from datetime import datetime, timedelta

from odoo.tests import TransactionCase, tagged

from ..tools import supply

DAY = datetime(2031, 3, 1, 8)


@tagged("post_install", "-at_install")
class TestSupply(TransactionCase):
    """Dates and quantities between documents. Needs sales, purchases and production, which SkillForge does not ask for."""

    def setUp(self):
        super().setUp()
        if any(model not in self.env for model in supply.MODELS) or "is_storable" not in self.env["product.product"]:
            self.skipTest("Without sales, purchases and production")
        self.part, self.table = self.env["product.product"].create([{"name": n, "is_storable": True} for n in ("Leg", "Table")])
        self.bom = self.env["mrp.bom"].create({"product_tmpl_id": self.table.product_tmpl_id.id, "product_qty": 1, "produce_delay": 2, "bom_line_ids": [(0, 0, {"product_id": self.part.id, "product_qty": 4})]})
        self.who = self.env["res.partner"].create({"name": "Somebody"})

    def sell(self, qty, day):
        order = self.env["sale.order"].create({"partner_id": self.who.id, "commitment_date": DAY + timedelta(days=day), "order_line": [(0, 0, {"product_id": self.table.id, "product_uom_qty": qty})]})
        order.action_confirm()
        return order

    def make(self, qty, day, due, origin):
        order = self.env["mrp.production"].create({"product_id": self.table.id, "product_qty": qty, "bom_id": self.bom.id, "origin": origin, "date_start": DAY + timedelta(days=day)})
        order.action_confirm()
        order.date_deadline = DAY + timedelta(days=due)
        return order

    def buy(self, qty, day, origin):
        order = self.env["purchase.order"].create({"partner_id": self.who.id, "origin": origin, "order_line": [(0, 0, {"product_id": self.part.id, "product_qty": qty, "price_unit": 1})]})
        order.button_confirm()
        order.order_line.date_planned = DAY + timedelta(days=day)
        return order

    def told(self, *orders):
        return supply.misfits(self.env, {(o._name, o.id) for o in orders})

    def test_a_good_plan_says_nothing(self):
        sale = self.sell(5, 10)
        made = self.make(5, 4, 7, sale.name)
        self.assertEqual(self.told(sale, made, self.buy(20, 3, made.name)), [])
        # Neither do documents that are of other people.
        self.sell(50, 1)
        self.assertFalse([f for f in self.told(made) if "50" in f])

    def test_what_arrives_late_or_is_missing(self):
        sale = self.sell(5, 10)
        made = self.make(5, 4, 7, sale.name)
        self.assertIn("Nothing else is on its way", " ".join(self.told(made)))
        late = self.buy(20, 5, made.name)
        facts = " ".join(self.told(late))
        self.assertIn(f"{made.name} needs 20 of Leg", facts)
        self.assertIn(f"{late.name} has Leg ready on 2031-03-06 00:00, after it is needed", facts)

    def test_production_without_time(self):
        sale = self.sell(5, 6)
        made = self.make(5, 4, 5, sale.name)
        self.buy(20, 3, made.name)
        self.assertIn("takes 2 days", " ".join(self.told(made)))
        # And it ends after it was promised.
        sale.commitment_date = DAY + timedelta(days=5)
        self.assertIn(f"{made.name} has Table ready", " ".join(self.told(made)))

    def test_more_than_its_source_needs(self):
        first, second = self.sell(5, 10), self.sell(3, 10)
        made = self.make(8, 4, 7, first.name)
        self.buy(32, 3, made.name)
        self.assertIn(f"{made.name} brings 8 of Table for {first.name}, which only need 5", " ".join(self.told(made)))
        made.origin = f"{first.name}, {second.name}"
        self.assertEqual(self.told(made), [])
        # Two that are for the same.
        again = self.make(2, 4, 7, second.name)
        self.buy(8, 3, again.name)
        self.assertIn("adds up to 10, and they only need 8", " ".join(self.told(again)))

    def test_what_the_stock_already_covers(self):
        self.env["stock.quant"]._update_available_quantity(self.table, self.env["stock.warehouse"].search([], limit=1).lot_stock_id, 9)
        sale = self.sell(5, 10)
        made = self.make(5, 4, 7, sale.name)
        self.buy(20, 3, made.name)
        self.assertIn(f"{made.name} brings 5 of Table, but there are 9 in stock", " ".join(self.told(made)))
        # With another sale it does need it.
        self.sell(6, 12)
        self.assertEqual(self.told(made), [])

    def test_more_say_that_they_bring_it_than_it_needs(self):
        self.bom.bom_line_ids.product_qty = 1
        big, small = self.sell(5, 10), self.sell(1, 10)
        made, one = self.make(5, 4, 7, big.name), self.make(1, 4, 7, small.name)
        first, second = self.buy(3, 3, f"{made.name}, {one.name}"), self.buy(3, 3, f"{made.name}, {one.name}")
        self.assertIn(f"{one.name} only needs 1 of Leg, and 2 documents say", " ".join(self.told(first, second)))
        second.origin = made.name
        self.assertEqual(self.told(first, second), [])
