"""The dashboard end to end, offline, with a temporary file for waiting orders."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
        for patcher in (mock.patch("src.pending.PENDING_PATH", self.pending),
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


if __name__ == "__main__":
    unittest.main()
