"""The dashboard end to end, offline, with a temporary file for waiting orders."""
import datetime
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.inventory import load_inventory

HAS_STREAMLIT = importlib.util.find_spec("streamlit") is not None
APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
SECTIONS = ["7-day overview", "Staff plan", "Prep list", "Inventory status",
            "Orders and email draft", "Orders waiting for delivery"]


@unittest.skipUnless(HAS_STREAMLIT, "needs streamlit; the app stage of Phase CI installs it")
class AppTest_(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pending = Path(folder.name) / "pending_orders.csv"
        # Empty stock: every week then has shortages and orders, whatever today's date is.
        empty = {name: {**row, "stock": 0.0} for name, row in load_inventory().items()}
        for patcher in (mock.patch("src.pending.PENDING_PATH", self.pending),
                        mock.patch("src.inventory.load_inventory", return_value=empty),
                        mock.patch("src.weather._get_json", side_effect=OSError("offline test"))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_app(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(APP, default_timeout=120).run()
        self.assert_clean(app)
        return app

    def assert_clean(self, app):
        self.assertEqual([e.value for e in app.exception], [])
        self.assertEqual([e.value for e in app.error if "Shortage before delivery" not in e.value], [])

    def planned(self):
        app = self.run_app()
        next(b for b in app.button if b.label == "Plan the week").click().run()
        self.assert_clean(app)
        return app

    def test_before_planning_only_the_form_and_waiting_orders_show(self):
        app = self.run_app()
        self.assertEqual([s.value for s in app.subheader], ["Orders waiting for delivery"])

    def test_planning_fills_every_section(self):
        app = self.planned()
        self.assertEqual([s.value for s in app.subheader], SECTIONS)
        text = " ".join([m.value for m in app.markdown] + [i.value for i in app.info]
                        + [c.value for c in app.caption])
        for expected in ("dough balls", "service", "DEMO values", "synthetic", "Nothing is ever sent"):
            self.assertIn(expected, text)
        self.assertTrue(any("Shortage before delivery" in e.value for e in app.error))
        self.assertTrue(app.warning, "ordering warnings are shown")

    def test_record_needs_approval_and_stops_a_duplicate_order(self):
        app = self.planned()
        self.assertFalse([b for b in app.button if "record it" in b.label], "no record before approval")
        before = [e.label for e in app.expander]
        approve = app.checkbox[0]
        supplier = approve.key.split("-")[1]
        approve.check().run()
        next(b for b in app.button if "record it" in b.label).click().run()
        self.assert_clean(app)
        self.assertTrue(self.pending.is_file())
        after = [e.label for e in app.expander]
        self.assertEqual(len(after), len(before) - 1, (before, after))
        self.assertFalse(any(label.startswith(supplier) for label in after))

    def click(self, app, label):
        next(b for b in app.button if label in b.label).click().run()

    def test_a_date_change_while_the_form_is_open_is_not_planned_silently(self):
        app = self.run_app()
        # What is left after midnight: the table on screen was made for yesterday. The clock is
        # not faked, because libraries imported meanwhile would keep the fake date class.
        app.session_state["form_date"] = datetime.date.today() - datetime.timedelta(1)
        self.click(app, "Plan the week")
        self.assertEqual([s.value for s in app.subheader], ["Orders waiting for delivery"])
        self.assertTrue(any("date changed" in e.value for e in app.error))
        self.click(app, "Plan the week")  # now the new dates have been shown
        self.assertEqual([s.value for s in app.subheader], SECTIONS)

    def test_the_overview_labels_the_demo_staffing(self):
        app = self.planned()
        overview = next(f.value for f in app.dataframe if "Expected guests" in f.value.columns)
        self.assertIn("Staff lunch / dinner (demo)", overview.columns)
        before_day_picker = [c.value for c in app.caption]
        self.assertTrue(any("no business has confirmed" in c for c in before_day_picker))

    def test_recording_says_which_arrival_date_it_assumes(self):
        app = self.planned()
        app.checkbox[0].check().run()
        self.assertTrue(any("assumes arrival" in c.value for c in app.caption))

    def test_save_keeps_waiting_orders_and_never_claims_a_discarded_edit_was_saved(self):
        row = "ingredient,quantity,arrival_date\nbasil,100.0,2099-01-01\n"
        self.pending.write_text(row, encoding="utf-8")
        app = self.run_app()
        self.click(app, "Save waiting orders")
        self.assert_clean(app)
        self.assertIn("basil,100.0,2099-01-01", self.pending.read_text(encoding="utf-8"))
        changed = row + "garlic,250.0,2099-01-02\n"
        self.pending.write_text(changed, encoding="utf-8")  # another tab or Excel
        self.click(app, "Save waiting orders")
        self.assertTrue(any("nothing was saved" in e.value for e in app.error))
        self.assertEqual(self.pending.read_text(encoding="utf-8"), changed)


if __name__ == "__main__":
    unittest.main()
