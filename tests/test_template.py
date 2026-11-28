"""Smoke test for the template. Standard library only, so CI needs no install."""
import csv
import importlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TemplateTest(unittest.TestCase):
    def test_modules_import(self):
        for name in ("data_generator", "features", "model", "staffing", "prep", "inventory", "email_draft"):
            importlib.import_module(f"src.{name}")

    def test_tables_are_well_formed(self):
        tables = list((ROOT / "data").glob("*/*.csv"))
        self.assertGreaterEqual(len(tables), 6)
        for path in tables:
            with path.open(newline="", encoding="utf-8") as handle:
                header, *rows = list(csv.reader(handle))
            for row in rows:
                self.assertEqual(len(row), len(header), path.name)


if __name__ == "__main__":
    unittest.main()
