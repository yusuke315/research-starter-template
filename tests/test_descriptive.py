import unittest
from pathlib import Path

from scripts.describe_example import evaluate


FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/catalog_years.csv"


class CatalogCensusTests(unittest.TestCase):
    def test_includes_blank_years_in_denominator_and_accepts_boundary(self):
        table, record = evaluate(FIXTURE.read_bytes())
        self.assertEqual(table, "catalog_records,missing_years,missing_percent\n8,2,25.0\n")
        self.assertEqual(record, {
            "catalog_records": 8, "missing_years": 2, "missing_percent": 25.0,
            "within_limit": True,
        })

    def test_above_limit(self):
        _, record = evaluate(FIXTURE.read_bytes().replace(b"C08,2024", b"C08,"))
        self.assertEqual(record["missing_percent"], 37.5)
        self.assertFalse(record["within_limit"])

    def test_incomplete_or_invalid_records_fail(self):
        data = FIXTURE.read_bytes()
        for replacement in (b"", b"C07,2024\n", b"C08, \n", b"C08,0024\n", b"C08,2024,\n"):
            with self.subTest(replacement=replacement):
                with self.assertRaises(ValueError):
                    evaluate(data.replace(b"C08,2024\n", replacement))
