"""Business rules for Phase 3 from data/master/rules.csv.

Nothing here invents values. An empty file or a missing or unconfirmed rule raises
MissingDataError, so the team has to supply figures the business confirmed.
Menu, recipes, stock and suppliers are loaded by src.data_loader.
"""
import csv
from pathlib import Path

from src.config import MASTER_DIR


class MissingDataError(RuntimeError):
    pass


def load_rules(path: Path = MASTER_DIR / "rules.csv") -> dict[str, float]:
    """rules.csv: rule,value,unit,confirmed_by. A rule without confirmed_by is refused."""
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise MissingDataError(f"{path} has no rules yet. Fill it with figures the business confirmed.")
    rules = {}
    for row in rows:
        if not row["confirmed_by"].strip():
            raise MissingDataError(f"rule '{row['rule']}' has no confirmed_by")
        rules[row["rule"]] = float(row["value"])
    return rules


def require(rules: dict[str, float], *names: str) -> None:
    missing = [n for n in names if n not in rules]
    if missing:
        raise MissingDataError(f"missing rules: {', '.join(missing)}")
