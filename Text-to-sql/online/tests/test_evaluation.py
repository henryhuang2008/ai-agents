from decimal import Decimal
import unittest

from evaluation.heldout import comparable, normalize


class EvaluationTests(unittest.TestCase):
    def test_numeric_and_date_normalization(self):
        self.assertEqual(Decimal("12.34"), normalize("12.3400", "money"))
        self.assertEqual(Decimal("0.1234"), normalize("0.12341", "rate"))
        self.assertEqual("2018-05-01", normalize("2018-05-01T00:00:00", "date"))
        self.assertIsNone(normalize(None, "money"))
        with self.assertRaises(ValueError):
            normalize(True, "integer")

    def test_order_duplicates_and_truncation(self):
        first = {"columns": ["name", "amount"], "rows": [["a", "1"], ["b", "2"], ["a", "1.00"]], "truncated": False}
        second = {**first, "rows": [first["rows"][1], first["rows"][0], first["rows"][2]]}
        third = {**first, "rows": first["rows"][:2]}
        self.assertEqual(comparable(first, ["text", "money"], False), comparable(second, ["text", "money"], False))
        self.assertNotEqual(comparable(first, ["text", "money"], True), comparable(second, ["text", "money"], True))
        self.assertNotEqual(comparable(first, ["text", "money"], False), comparable(third, ["text", "money"], False))
        with self.assertRaises(ValueError):
            comparable({**first, "truncated": True}, ["text", "money"], False)
