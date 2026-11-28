"""The checks of one project phase, the same locally and in CI.

    python tools/phase_ci.py phase0|phase1|phase2|phase3|app

The workflow is .github/workflows/phase-ci.yml. Every file under tests/ belongs to exactly one
stage in STAGE_TESTS; phase0 fails otherwise, so a new test cannot be silently left out.
"""
import csv
import os
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
import urllib.request
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import TextIO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

STAGE_TESTS = {
    "phase0": ("test_phase_ci.py", "test_template.py"),
    "phase1": ("test_data.py", "test_table_checks.py"),
    "phase2": ("test_baseline.py", "test_evaluate.py", "test_features.py", "test_model.py",
               "test_weather.py"),
    "phase3": ("test_demand.py", "test_inventory.py", "test_prep.py", "test_staffing.py",
               "test_pending.py", "test_shifts.py", "test_email_draft.py", "test_planner.py",
               "test_scenarios.py"),
    "app": ("test_app.py",),
}

REQUIRED_FILES = (
    "README.md", "CLAUDE.md", "LICENSE", "restaurant_ai_project_plan.md", "requirements.txt",
    "data/README.md", "docs/decisions.md", "docs/tasks.md",
)
REQUIRED_FOLDERS = (
    "app", "data/raw", "data/generated", "data/master", "docs", "models", "notebooks", "src", "tests",
)

SERVER_TIMEOUT_SECONDS = 60


def check_test_mapping(tests_dir: Path = ROOT / "tests", stages: dict = STAGE_TESTS) -> None:
    listed = Counter(name for files in stages.values() for name in files)
    # Same pattern as unittest discover, including subfolders.
    present = {path.relative_to(tests_dir).as_posix() for path in tests_dir.rglob("test*.py")}
    problems = [f"tests/{name} is in no stage" for name in sorted(present - set(listed))]
    problems += [f"tests/{name} is listed but does not exist" for name in sorted(set(listed) - present)]
    problems += [f"tests/{name} is listed {count} times" for name, count in sorted(listed.items()) if count > 1]
    if problems:
        raise AssertionError("; ".join(problems))


def run_test_modules(modules: list[str], stream: TextIO | None = None) -> None:
    """Run the modules. No tests in any one of them, a skip or a failure is a failed check."""
    loader = unittest.TestLoader()
    suites = {name: loader.loadTestsFromName(name) for name in modules}
    problems = [f"{name} has no tests" for name, suite in suites.items() if not suite.countTestCases()]
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.TestSuite(suites.values()))
    if not result.testsRun:
        problems.append("zero tests ran")
    problems += [f"skipped: {test.id()} ({reason})" for test, reason in result.skipped]
    problems += [f"expected failure: {test.id()}" for test, _ in result.expectedFailures]
    if not result.wasSuccessful():
        problems.append("tests failed, see the output above")
    if problems:
        raise AssertionError("; ".join(problems))


def check_required_paths(root: Path = ROOT) -> None:
    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    missing += [f"{name}/" for name in REQUIRED_FOLDERS if not (root / name).is_dir()]
    if missing:
        raise AssertionError(f"missing: {', '.join(missing)}")


def run_node(script: str) -> None:
    # Without BASE_REF: the REVIEW.md check belongs to basic-ci.yml.
    env = {key: value for key, value in os.environ.items() if key != "BASE_REF"}
    sys.stdout.flush()
    subprocess.run(["node", script], cwd=ROOT, env=env, check=True, timeout=120)


def check_master_tables() -> None:
    from src.data_loader import MASTER_TABLES, load_master

    for name in MASTER_TABLES:
        if load_master(name).empty:
            raise AssertionError(f"data/master/{name}.csv has no rows")


def check_committed_models() -> None:
    from src import config, model

    # Weather and days_ahead are passed in, so nothing is fetched and today's date does not matter.
    weather = {"temp_c": 12.0, "rain_mm": 0.0}
    day = config.HISTORY_END + timedelta(1)
    quiet, busy = (model.predict(day, booked, days_ahead=0, weather=weather) for booked in (40, 150))
    for result in (quiet, busy):
        if not 0 < result["low"] <= result["guests"] <= result["high"] <= config.MAX_GUESTS_PER_DAY:
            raise AssertionError(f"implausible prediction: {result}")
    if busy["guests"] <= quiet["guests"]:
        raise AssertionError(f"150 booked guests must forecast more than 40: {busy} vs {quiet}")


def check_evaluation_report() -> None:
    report = ROOT / "docs" / "evaluation.md"
    if not (report.is_file() and report.read_text(encoding="utf-8").strip()):
        raise AssertionError("docs/evaluation.md is missing or empty. Run: python -m src.evaluate")


def check_rules_file(path: Path = ROOT / "data" / "master" / "rules.csv") -> None:
    """Only the header, or rows that src.master accepts (each one with confirmed_by)."""
    from src.master import load_rules

    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))
    if not rows or not {"rule", "value", "confirmed_by"} <= set(rows[0]):
        raise AssertionError(f"{path} needs the header rule,value,unit,confirmed_by")
    if any(cell.strip() for row in rows[1:] for cell in row):
        load_rules(path)


def check_demo_staffing() -> None:
    from src.shifts import DEMO_PATH, load_assumptions

    if not DEMO_PATH.is_file():
        raise AssertionError(f"{DEMO_PATH} is missing")
    load_assumptions()


def check_app_server() -> None:
    """Start the dashboard on localhost, ask for its health, and always stop it."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/_stcore/health"
    # An explicit address also stops Streamlit looking up the machine's external IP.
    command = [sys.executable, "-m", "streamlit", "run", "app/streamlit_app.py",
               "--server.headless=true", "--server.address=127.0.0.1", f"--server.port={port}",
               "--browser.gatherUsageStats=false"]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    # A file, not a pipe: a full pipe would block the server.
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + SERVER_TIMEOUT_SECONDS
            last = "no answer"
            while server.poll() is None and time.monotonic() < deadline:
                try:
                    with opener.open(url, timeout=5) as response:
                        if response.status == 200:
                            return
                        last = f"HTTP {response.status}"
                except OSError as error:
                    last = str(error)
                time.sleep(0.5)
            log.seek(0)
            state = "kept running" if server.poll() is None else f"exited with {server.returncode}"
            raise AssertionError(f"{url} did not return 200 ({last}); the server {state}.\n"
                                 f"{log.read().decode(errors='replace')}")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)


STAGE_CHECKS = {
    "phase0": (
        ("every test file is in exactly one stage", check_test_mapping),
        ("required docs and folders exist", check_required_paths),
        ("repository hygiene (tools/basic-ci.mjs)", lambda: run_node("tools/basic-ci.mjs")),
        ("business-rule checks (checks/all.mjs)", lambda: run_node("checks/all.mjs")),
    ),
    "phase1": (("business tables load", check_master_tables),),
    "phase2": (
        ("committed models give a plausible forecast offline", check_committed_models),
        ("evaluation report exists", check_evaluation_report),
    ),
    "phase3": (
        ("rules.csv is empty or fully confirmed", check_rules_file),
        ("demo staffing assumptions load", check_demo_staffing),
    ),
    "app": (("dashboard server starts and is healthy", check_app_server),),
}


def run_stage(stage: str) -> bool:
    """Run every check of the stage, also after one failed, so one run shows all problems."""
    modules = [f"tests.{Path(name).with_suffix('').as_posix().replace('/', '.')}" for name in STAGE_TESTS[stage]]
    checks = (*STAGE_CHECKS[stage], ("tests", lambda: run_test_modules(modules)))
    failed = []
    for name, check in checks:
        print(f"\n== {stage}: {name}", flush=True)
        try:
            check()
        except Exception:  # a check that crashes has failed
            traceback.print_exc(file=sys.stdout)
            failed.append(name)
            print(f"FAIL  {name}", flush=True)
        else:
            print(f"ok    {name}", flush=True)
    print(f"\nRESULT: {stage} " + (f"FAILED: {', '.join(failed)}" if failed else "passed"))
    return not failed


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STAGE_TESTS:
        sys.exit(f"usage: python tools/phase_ci.py {'|'.join(STAGE_TESTS)}")
    sys.exit(0 if run_stage(sys.argv[1]) else 1)
