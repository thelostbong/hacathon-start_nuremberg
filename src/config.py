"""Phase 0 decisions that code depends on. The reasons are in docs/decisions.md."""
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
GENERATED_DIR = DATA_DIR / "generated"
MASTER_DIR = DATA_DIR / "master"

CITY = "Nuremberg"
STATE = "BY"  # Bavaria, as used by the holidays library
LATITUDE = 49.4521
LONGITUDE = 11.0767

SEATS_INDOOR = 70
SEATS_TERRACE = 30
MAX_GUESTS_PER_DAY = 300  # lunch and dinner, open every day

HISTORY_START = date(2023, 11, 1)
HISTORY_END = date(2026, 11, 27)
SCHOOL_HOLIDAY_UNTIL = date(2027, 12, 31)  # covers future dates the app will plan
RANDOM_SEED = 42
