"""Load the project tables as pandas DataFrames."""
import pandas as pd

from src.config import GENERATED_DIR, MASTER_DIR
from src.table_checks import check_table

MASTER_TABLES = ("menu", "recipes", "inventory", "suppliers")


def load_history() -> pd.DataFrame:
    """One synthetic row per day. An empty local_event means no event."""
    history = pd.read_csv(GENERATED_DIR / "daily_history.csv", parse_dates=["date"])
    return history.fillna({"local_event": ""})


def load_booking_curve() -> pd.DataFrame:
    return pd.read_csv(GENERATED_DIR / "booking_curve.csv", parse_dates=["date"])


def load_master(name: str) -> pd.DataFrame:
    if name not in MASTER_TABLES:
        raise ValueError(f"Unknown table {name!r}. Choose one of {MASTER_TABLES}.")
    return check_table(name, pd.read_csv(MASTER_DIR / f"{name}.csv"))
