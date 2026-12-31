# Copyright 2026 jairogelpi
"""Optional lab only. Use vendors from a locally mounted ERP-Bench scenario."""

import json
import logging
import os
from pathlib import Path
from time import perf_counter
from unittest import skipUnless

from odoo.tests import tagged

from ..tools import program
from .test_chat import ChatCase, says

SCENARIO = os.getenv("SKILLFORGE_LAB_SCENARIO")


@tagged("post_install", "-at_install")
@skipUnless(SCENARIO, "Lab scenario not mounted")
class TestVendorLab(ChatCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.addClassCleanup(program.close_pool)

    def test_paired_updates(self):
        data = json.loads(Path(SCENARIO).read_text(encoding="utf-8"))
        vendors = data["vendors"]
        self.assertGreater(len(vendors), 6)
        params = self.env["ir.config_parameter"].sudo()
        jobs = self.env["skillforge.program"].with_user(self.marta)
        for enabled in (False, True):
            params.set_bool("skillforge.no_saving", not enabled)
            calls = 0
            elapsed = 0
            for i, vendor in enumerate(vendors):
                partner = self.env["res.partner"].create({
                    "name": vendor["name"], "ref": vendor["ref"], "color": 0,
                })
                text = f"Set vendor #{partner.id} color to 3"
                args = {"model": partner._name, "ids": partner.ids, "values": {"color": 3}}
                start = perf_counter()
                card = self.talk(text, says("", ("update", args)))
                calls += len(self.seen)
                self.assertEqual(len(card["waiting"]), 1)
                card = self.chat().decide(card["id"], card["waiting"], True)
                if card["working"]:
                    self.talk("", says("Done"), chat_id=card["id"])
                    calls += len(self.seen)
                self.assertEqual(partner.color, 3)
                if enabled and i == 5:
                    jobs.search([]).action_enable()
                elapsed += perf_counter() - start
            logging.getLogger(__name__).info(
                "Vendor lab scenario=%s enabled=%s correct=%d mock_calls=%d seconds=%.3f",
                data["scenario_number"], enabled, len(vendors), calls, elapsed,
            )
            self.assertEqual(calls, 12 if enabled else 2 * len(vendors))


@tagged("post_install", "-at_install")
@skipUnless(os.getenv("SKILLFORGE_BENCH"), "ERP-Bench data not mounted")
class TestPurchaseLab(ChatCase):
    """Odoo 20 adaptation of one explicit step of each reference purchase plan."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.addClassCleanup(program.close_pool)
        cls.marta.group_ids += cls.env.ref("purchase.group_purchase_user")

    def test_quantity_and_subtotal(self):
        data = json.loads(Path(os.environ["SKILLFORGE_BENCH"]).read_text(encoding="utf-8"))
        self.assertEqual(len({s["scenario_number"] for s, _ in data}), 300)
        selected = []
        checked = 0
        for scenario, plan in data:
            vendors = {v["ref"]: v for v in scenario["vendors"]}
            products = {p["code"]: p for p in scenario["products"]}
            for order in plan["purchase_orders"]:
                self.assertIn(order["vendor_ref"], vendors)
                offers = products[order["product_code"]]["vendor_info"]
                self.assertTrue(any(
                    v["partner_ref"] == order["vendor_ref"]
                    and v["price"] == order["unit_cost"]
                    and v["min_qty"] <= order["quantity"] <= v["max_qty"]
                    for v in offers
                ))
                self.assertAlmostEqual(order["unit_cost"] * order["quantity"], order["total_cost"], places=2)
                checked += 1
            if plan["purchase_orders"]:
                order = plan["purchase_orders"][0]
                selected.append((vendors[order["vendor_ref"]], products[order["product_code"]], order))
        self.assertEqual((checked, len(selected)), (2448, 268))
        limit = int(os.getenv("SKILLFORGE_BENCH_LIMIT", len(selected)))
        selected = selected[:limit]
        vendors = self.env["res.partner"].create([
            {"name": vendor["name"], "ref": vendor["ref"]} for vendor, _, _ in selected
        ])
        products = self.env["product.product"].create([
            {"name": product["name"], "default_code": product["code"]} for _, product, _ in selected
        ])
        for enabled in (False, True):
            self.env["ir.config_parameter"].sudo().set_bool("skillforge.no_saving", not enabled)
            calls = 0
            elapsed = 0
            for i, (_, _, po) in enumerate(selected):
                order = self.env["purchase.order"].create({"partner_id": vendors[i].id})
                line = self.env["purchase.order.line"].create({
                    "order_id": order.id, "product_id": products[i].id,
                    "product_qty": 0, "price_unit": po["unit_cost"],
                })
                text = f'Set purchase line #{line.id} quantity to {po["quantity"]}'
                args = {"model": line._name, "ids": line.ids, "values": {"product_qty": po["quantity"]}}
                start = perf_counter()
                card = self.talk(text, says("", ("update", args)))
                calls += len(self.seen)
                self.assertEqual(len(card["waiting"]), 1)
                card = self.chat().decide(card["id"], card["waiting"], True)
                if card["working"]:
                    self.talk("", says("Done"), chat_id=card["id"])
                    calls += len(self.seen)
                self.assertEqual(order.state, "draft")
                self.assertEqual(line.product_qty, po["quantity"])
                self.assertAlmostEqual(order.amount_untaxed, po["total_cost"], places=2)
                if enabled and i == 5:
                    self.env["skillforge.program"].with_user(self.marta).search([]).action_enable()
                elapsed += perf_counter() - start
            logging.getLogger(__name__).info(
                "Purchase lab enabled=%s checked=%d correct=%d mock_calls=%d seconds=%.3f",
                enabled, checked, len(selected), calls, elapsed,
            )
            self.assertEqual(calls, 12 if enabled else 2 * len(selected))
