"""Phase 0: the CI stage script must be able to fail. Standard library only."""
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import phase_ci


class MappingTest(unittest.TestCase):
    def check(self, files, stages):
        with tempfile.TemporaryDirectory() as folder:
            for name in files:
                path = Path(folder) / name
                path.parent.mkdir(exist_ok=True)
                path.write_text("", encoding="utf-8")
            phase_ci.check_test_mapping(Path(folder), stages)

    def test_every_file_in_one_stage_passes(self):
        self.check(["test_a.py", "test_b.py", "__init__.py"], {"x": ("test_a.py",), "y": ("test_b.py",)})

    def test_bad_mappings_are_refused(self):
        cases = {
            "in no stage": (["test_a.py", "test_b.py"], {"x": ("test_a.py",)}),
            "sub/test_b.py is in no stage": (["test_a.py", "sub/test_b.py"], {"x": ("test_a.py",)}),
            "does not exist": (["test_a.py"], {"x": ("test_a.py", "test_gone.py")}),
            "listed 2 times": (["test_a.py"], {"x": ("test_a.py",), "y": ("test_a.py",)}),
        }
        for message, (files, stages) in cases.items():
            with self.subTest(message), self.assertRaisesRegex(AssertionError, message):
                self.check(files, stages)


def run_fake(**methods):
    """Run a made-up test module that has the given test methods."""
    module = types.ModuleType("fake_stage_tests")
    if methods:
        module.FakeTest = type("FakeTest", (unittest.TestCase,), methods)
    with mock.patch.dict(sys.modules, {module.__name__: module}):
        phase_ci.run_test_modules([module.__name__], stream=io.StringIO())


class RunTestsTest(unittest.TestCase):
    def test_passing_tests_pass(self):
        run_fake(test_ok=lambda self: None)

    def test_no_tests_is_a_failure(self):
        with self.assertRaisesRegex(AssertionError, "has no tests.*zero tests ran"):
            run_fake()
        with self.assertRaisesRegex(AssertionError, "zero tests ran"):
            phase_ci.run_test_modules([], stream=io.StringIO())

    def test_a_skip_is_a_failure(self):
        with self.assertRaisesRegex(AssertionError, "skipped: .*not today"):
            run_fake(test_ok=lambda self: None, test_skip=lambda self: self.skipTest("not today"))

    def test_an_expected_failure_cannot_hide_a_broken_test(self):
        broken = unittest.expectedFailure(lambda self: self.fail("known"))
        with self.assertRaisesRegex(AssertionError, "expected failure"):
            run_fake(test_ok=lambda self: None, test_broken=broken)

    def test_a_failing_test_is_a_failure(self):
        with self.assertRaisesRegex(AssertionError, "tests failed"):
            run_fake(test_bad=lambda self: self.fail("no"))

    def test_a_module_that_cannot_be_imported_is_a_failure(self):
        with self.assertRaisesRegex(AssertionError, "tests failed"):
            phase_ci.run_test_modules(["tests.test_does_not_exist"], stream=io.StringIO())


class RulesFileTest(unittest.TestCase):
    HEADER = "rule,value,unit,confirmed_by\n"

    def check(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rules.csv"
            path.write_text(text, encoding="utf-8")
            phase_ci.check_rules_file(path)

    def test_header_only_and_confirmed_rows_pass(self):
        self.check(self.HEADER)
        self.check(self.HEADER + ",,,\n")
        self.check(self.HEADER + "guests_per_server,20,guests,SYNTHETIC TEST\n")

    def test_unconfirmed_row_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "confirmed_by"):
            self.check(self.HEADER + "guests_per_server,20,guests,\n")

    def test_file_without_the_header_is_refused(self):
        for text in ("", "rule,value,unit\n"):
            with self.subTest(text=text), self.assertRaisesRegex(AssertionError, "header"):
                self.check(text)


class StageTest(unittest.TestCase):
    def test_a_crashing_check_fails_the_stage_and_the_rest_still_runs(self):
        ran = []
        checks = (("crash", lambda: 1 / 0), ("after", lambda: ran.append("after")))
        with mock.patch.dict(phase_ci.STAGE_CHECKS, {"phase1": checks}), \
                mock.patch.object(phase_ci, "run_test_modules"), \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertFalse(phase_ci.run_stage("phase1"))
        self.assertEqual(ran, ["after"])

    def test_the_workflow_runs_every_stage(self):
        text = (phase_ci.ROOT / ".github" / "workflows" / "phase-ci.yml").read_text(encoding="utf-8")
        self.assertEqual(set(phase_ci.STAGE_CHECKS), set(phase_ci.STAGE_TESTS))
        for stage in phase_ci.STAGE_TESTS:
            self.assertIn(f"run: python tools/phase_ci.py {stage}\n", text)
            self.assertIn(f"needs.{stage}.result", text)


if __name__ == "__main__":
    unittest.main()
