# Copyright 2026 jairogelpi

from odoo.tests import BaseCase, tagged

from ..tools import compact


@tagged("post_install", "-at_install")
class TestCompact(BaseCase):
    def test_records_become_a_table(self):
        first = {"id": 1, "name": "S1", "partner_id": {"id": 7, "name": "Norte"}, "note": None}
        last = {"id": 2, "name": "S2", "partner_id": None, "note": None, "amount": 0}
        found = {"total": 4, "records": [first, last, last, last]}
        self.assertEqual(
            compact.slim(found),
            {
                "total": 4,
                "records": {
                    "columns": ["id", "name", "partner_id", "amount"],
                    "rows": [[1, "S1", "Norte #7", None], *[[2, "S2", None, 0]] * 3],
                },
            },
        )

    def test_nothing_that_says_something_is_lost(self):
        given = {"yes": True, "no": False, "zero": 0, "one": [{"id": 3, "x": "a"}], "none": None, "text": "ñ"}
        self.assertEqual(
            compact.slim(given), {"yes": True, "no": False, "zero": 0, "one": [{"id": 3, "x": "a"}], "text": "ñ"}
        )
        links = [{"id": 1, "name": "A"}, {"id": 2, "name": "B # 5"}]
        self.assertEqual(compact.slim(links), ["A #1", "B # 5 #2"])
        self.assertEqual([compact.link_number(text) for text in compact.slim(links)], [1, 2])
        self.assertIsNone(compact.link_number("Order #5 bis"))

    def test_a_table_only_when_it_is_shorter(self):
        rows = [{"a": 1}, {"b": 2}, {"c": 3}]
        self.assertEqual(compact.slim(rows), rows)

    def test_labels_that_say_the_same_as_the_name(self):
        told = compact.slim({"labels": {"partner_id": "Partner", "validity_date": "Expiration", "state": "State"}})
        self.assertEqual(told, {"labels": {"validity_date": "Expiration"}})
