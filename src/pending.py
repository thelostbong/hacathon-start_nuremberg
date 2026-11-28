"""Orders the manager has placed that have not arrived. They stop the plan ordering them again.

The file may be edited by hand (Excel), so every row is checked on load and before saving.
"""
import csv
import math
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

from src import config
from src.inventory import Deliveries, load_inventory

PENDING_PATH = config.DATA_DIR / "local" / "pending_orders.csv"  # must stay out of git
FIELDS = ("ingredient", "quantity", "arrival_date")


def _parse_row(label: str, cells: dict[str, str], known: set[str]) -> dict:
    """Return the typed row, or raise ValueError naming the row and the problem."""
    name = cells.get("ingredient", "")
    label = f"{label} ({name})"
    if name not in known:
        raise ValueError(f"{label}: ingredient is not in inventory.csv")
    text = cells.get("quantity", "")
    try:
        quantity = float(text)
    except ValueError:
        quantity = math.nan
    if not (math.isfinite(quantity) and quantity > 0):
        raise ValueError(f"{label}: quantity must be a number above 0, got {text!r}")
    text = cells.get("arrival_date", "")
    try:
        arrival = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{label}: arrival_date must be a date written YYYY-MM-DD, got {text!r}") from None
    return {"ingredient": name, "quantity": quantity, "arrival_date": arrival}


def _read_cells(path: Path) -> list[list[str]]:
    """All rows with trimmed cells. utf-8-sig drops the byte order mark Excel writes."""
    try:
        with path.open(newline="", encoding="utf-8-sig") as file:
            return [[cell.strip() for cell in row] for row in csv.reader(file)]
    except UnicodeDecodeError:
        raise ValueError(f"{path.name}: not a UTF-8 file; in Excel save it as 'CSV UTF-8'") from None


def load_pending(path: Path | None = None) -> list[dict]:
    """Return [{"ingredient": str, "quantity": float, "arrival_date": date}]. Missing file -> []."""
    path = PENDING_PATH if path is None else path
    if not path.exists():
        return []
    table = _read_cells(path)
    header = table[0] if table else []
    # Excel may add empty columns on the right.
    if sorted(header[:len(FIELDS)]) != sorted(FIELDS) or any(header[len(FIELDS):]):
        raise ValueError(f"{path.name}: the first row must be {','.join(FIELDS)} (separated by commas)")
    known = set(load_inventory())
    rows = []
    for number, values in enumerate(table[1:], start=2):  # the row number Excel shows
        if not any(values):
            continue
        label = f"{path.name}, row {number}"
        if any(values[len(FIELDS):]):
            raise ValueError(f"{label}: has more cells than the header")
        rows.append(_parse_row(label, dict(zip(header[:len(FIELDS)], values)), known))
    return rows


def save_pending(rows: list[dict], path: Path | None = None) -> None:
    """Check every row, then replace the file in one step, so it is never half-written."""
    path = PENDING_PATH if path is None else path
    known = set(load_inventory())
    checked = [_parse_row(f"{path.name}, row {number}",
                          {field: str(row.get(field, "")) for field in FIELDS}, known)
               for number, row in enumerate(rows, start=2)]
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with open(handle, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, FIELDS)
            writer.writeheader()
            writer.writerows(checked)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)  # already gone after a successful replace


def add_order(lines: list[dict], today: date, path: Path | None = None) -> None:
    """Record order lines from purchase_plan as arriving after their lead time."""
    new = [{"ingredient": line["ingredient"], "quantity": line["quantity"],
            "arrival_date": today + timedelta(days=int(line["lead_time_days"]))} for line in lines]
    # shortcut: no file lock, so two saves at the same moment can lose one; add a lock for multiple users
    save_pending(load_pending(path) + new, path)


def to_deliveries(rows: list[dict], today: date) -> tuple[Deliveries, list[str]]:
    """Return (deliveries for purchase_plan, warnings). Overdue rows are not counted."""
    deliveries: Deliveries = {}
    warnings: list[str] = []
    for row in rows:
        day = (row["arrival_date"] - today).days
        if day < 0:
            warnings.append(f"{row['ingredient']}: recorded order of {row['quantity']:g} was due "
                            f"{row['arrival_date']} and is not counted. If it arrived, update inventory.csv "
                            f"and remove the row; if it is late, change the date.")
            continue
        deliveries.setdefault(row["ingredient"], []).append((row["quantity"], day))
    return deliveries, warnings
