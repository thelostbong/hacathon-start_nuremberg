"""Supplier email draft. All lines below are made-up test data."""
import unittest
from datetime import date

from src.email_draft import draft_email

TODAY = date(2026, 12, 30)
LINES = [
    {"ingredient": "mozzarella", "quantity": 5000.0, "unit": "g", "needed_from": 2},
    {"ingredient": "basil", "quantity": 1234567.125, "unit": "g", "needed_from": 0},
    {"ingredient": "cola bottle", "quantity": 48, "unit": "pcs", "needed_from": 6},
]


class EmailDraftTest(unittest.TestCase):
    def draft(self, **kwargs) -> str:
        return draft_email("Demo Dairy", LINES, **{"today": TODAY, **kwargs})

    def test_header_lines(self):
        first, to, subject = self.draft(to="orders@dairy.example").splitlines()[:3]
        self.assertEqual(first, "DRAFT - not sent")
        self.assertEqual(to, "To: orders@dairy.example")
        self.assertRegex(subject, r"^Subject: .+Demo Dairy")

    def test_each_line_has_quantity_unit_and_needed_from_date(self):
        text = self.draft().splitlines()
        self.assertIn("- mozzarella: 5000 g, needed from 2027-01-01", text)
        self.assertIn("- basil: 1234567.125 g, needed from 2026-12-30", text)
        self.assertIn("- cola bottle: 48 pcs, needed from 2027-01-05", text)

    def test_float_noise_is_not_shown(self):
        line = {**LINES[0], "quantity": 0.1 + 0.2}
        self.assertIn("- mozzarella: 0.3 g,", draft_email("Demo Dairy", [line], today=TODAY))

    def test_asks_to_confirm_delivery_date(self):
        self.assertIn("confirm the delivery date", self.draft())

    def test_never_claims_to_have_been_sent(self):
        text = self.draft().lower()
        self.assertEqual(text.count("sent"), 1)  # only in "DRAFT - not sent"

    def test_today_defaults_to_the_current_date(self):
        line = {**LINES[0], "needed_from": 0}
        before = date.today()
        text = draft_email("Demo Dairy", [line])
        self.assertTrue(any(f"needed from {day}" in text for day in (before, date.today())))

    def test_empty_lines_are_refused(self):
        with self.assertRaises(ValueError):
            draft_email("Demo Dairy", [], today=TODAY)

    def test_line_break_cannot_add_header_lines(self):
        for supplier, to in (("Demo\nBcc: x@y.example", ""), ("Demo Dairy", "a@b.example\r\nBcc: x@y.example")):
            with self.subTest(supplier=supplier, to=to):
                with self.assertRaises(ValueError):
                    draft_email(supplier, LINES, to, TODAY)


if __name__ == "__main__":
    unittest.main()
