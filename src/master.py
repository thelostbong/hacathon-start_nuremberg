"""Business rules for Phase 3 from data/master/rules.csv.

Nothing here invents values. An empty file or a missing or unconfirmed rule raises
MissingDataError, so the team has to supply figures the business confirmed.
Menu, recipes, stock and suppliers are loaded by src.data_loader.
"""
import csv
import math
from numbers import Real
from pathlib import Path

from src.config import MASTER_DIR


class MissingDataError(RuntimeError):
    pass


def load_rules(path: Path = MASTER_DIR / "rules.csv") -> dict[str, float]:
    """rules.csv: rule,value,unit,confirmed_by. A rule without confirmed_by is refused."""
    rules: dict[str, float] = {}
    for line, row in read_rows(path, ("rule", "value", "confirmed_by")):
        name, value = _parse_row(line, row)
        if name in rules:
            raise MissingDataError(f"rule '{name}' is listed more than once")
        rules[name] = value
    if not rules:
        raise MissingDataError(f"{path} has no rules yet. Fill it with figures the business confirmed.")
    return rules


def has_only_header(path: Path) -> bool:
    """True for a rules.csv the team has not filled in yet. An empty file does not count."""
    rows = read_rows(path, ("rule", "value", "confirmed_by"))
    return not rows and bool(path.read_text(encoding="utf-8-sig").strip())


def read_rows(path: Path, columns: tuple[str, ...]) -> list[tuple[int, dict]]:
    """Rows with their line number. Blank rows such as Excel's ',,,' are skipped."""
    try:
        # utf-8-sig: Excel's "CSV UTF-8" starts the file with a byte order mark.
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            header = reader.fieldnames or []
            rows = [(reader.line_num, row) for row in reader]
    except UnicodeDecodeError as error:
        raise MissingDataError(f"{path} is not UTF-8. In Excel, save it as 'CSV UTF-8'.") from error
    missing = set(columns) - set(header)
    if header and missing:
        raise MissingDataError(f"{path} is missing column(s) {', '.join(sorted(missing))}. "
                               "Separate columns with a comma.")
    return [(line, row) for line, row in rows
            if any((cell or "").strip() for key, cell in row.items() if key is not None)
            or any(cell.strip() for cell in row.get(None, []))]


def _parse_row(line: int, row: dict) -> tuple[str, float]:
    name = (row["rule"] or "").strip()
    if not name:
        raise MissingDataError(f"row {line} has no rule name")
    if None in row:  # even an empty extra cell can mean the columns shifted
        raise MissingDataError(f"rule '{name}' has more cells than the header. Check for an extra comma.")
    if not (row["confirmed_by"] or "").strip():
        raise MissingDataError(f"rule '{name}' has no confirmed_by")
    text = (row["value"] or "").strip()
    try:
        value: float | str = float(text)
    except ValueError:
        value = text
    _check_value(name, value)
    return name, value


def _check_value(name: str, value: object) -> None:
    is_number = isinstance(value, Real) and not isinstance(value, bool)
    if not (is_number and math.isfinite(value) and value > 0):
        raise MissingDataError(f"rule '{name}' must be a finite number greater than 0, got {value!r}")


def require(rules: dict[str, float], *names: str) -> None:
    missing = [n for n in names if n not in rules]
    if missing:
        raise MissingDataError(f"missing rules: {', '.join(missing)}")
    for name in names:
        _check_value(name, rules[name])
