"""Phase 2: LightGBM guest forecast. `python -m src.evaluate` trains, scores and saves the models."""
from datetime import date, timedelta
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from src import config
from src.data_loader import load_booking_curve, load_history
from src.features import FEATURE_COLUMNS, build_features
from src.weather import get_weather

MODELS_DIR = config.ROOT / "models"
TARGET = "total_guests"
QUANTILES = {"low": 0.1, "high": 0.9}
OBJECTIVES = {
    "guests": {"objective": "regression_l1"},
    **{name: {"objective": "quantile", "alpha": alpha} for name, alpha in QUANTILES.items()},
}
# Fixed, not tuned on test months. Few leaves and rounds keep each saved file well under 1 MB.
PARAMS = {
    "learning_rate": 0.05,
    "num_leaves": 7,
    "min_data_in_leaf": 20,
    "seed": config.RANDOM_SEED,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 1,
    "verbosity": -1,
}
MAX_ROUNDS = 500
EARLY_STOPPING_ROUNDS = 50
MAX_DAYS_AHEAD = 7
# Above this share of past bookings there are fewer examples than min_data_in_leaf, so the
# trees cannot tell larger values apart and the forecast stops rising.
BOOKED_WARNING_QUANTILE = 0.99
# The newest day the lag features read is 8 days before the target.
FRESH_HISTORY_DAYS = 8
WEEK_DAYS = 7


def train_models(train: pd.DataFrame, valid: pd.DataFrame) -> dict[str, lgb.Booster]:
    """Train the point forecast and both range bounds, with early stopping on valid."""
    return {name: _train_one(objective, train, valid) for name, objective in OBJECTIVES.items()}


def train_final(frame: pd.DataFrame, rounds: dict[str, int]) -> dict[str, lgb.Booster]:
    """Train on every row, for the numbers of rounds that early stopping chose earlier."""
    data = lgb.Dataset(frame[FEATURE_COLUMNS], label=frame[TARGET], free_raw_data=False)
    return {
        name: lgb.train({**PARAMS, **objective}, data, num_boost_round=rounds[name])
        for name, objective in OBJECTIVES.items()
    }


def _train_one(objective: dict, train: pd.DataFrame, valid: pd.DataFrame) -> lgb.Booster:
    train_set = lgb.Dataset(train[FEATURE_COLUMNS], label=train[TARGET])
    valid_set = lgb.Dataset(valid[FEATURE_COLUMNS], label=valid[TARGET], reference=train_set)
    return lgb.train(
        {**PARAMS, **objective},
        train_set,
        num_boost_round=MAX_ROUNDS,
        valid_sets=[valid_set],
        callbacks=[lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)],
    )


def predict_frame(models: dict[str, lgb.Booster], frame: pd.DataFrame) -> pd.DataFrame:
    """Return whole guests, low and high per row, with the range always around guests."""
    features = frame[FEATURE_COLUMNS]
    raw = {
        name: np.clip(np.rint(models[name].predict(features)), 0, config.MAX_GUESTS_PER_DAY).astype(int)
        for name in OBJECTIVES
    }
    # The three models are independent, so their outputs can cross.
    return pd.DataFrame(
        {
            "guests": raw["guests"],
            "low": np.minimum(raw["low"], raw["guests"]),
            "high": np.maximum(raw["high"], raw["guests"]),
        },
        index=frame.index,
    )


def save_models(models: dict[str, lgb.Booster], directory: Path = MODELS_DIR) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in OBJECTIVES:
        _model_path(directory, name).write_text(
            models[name].model_to_string(), encoding="utf-8", newline="\n"
        )


def load_models(directory: Path = MODELS_DIR) -> dict[str, lgb.Booster]:
    paths = {name: _model_path(directory, name) for name in OBJECTIVES}
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing model files: {', '.join(missing)}. Run: python -m src.evaluate")
    # read_text turns CRLF (from a git checkout) back into LF; LightGBM's tree sizes need LF.
    return {name: lgb.Booster(model_str=path.read_text(encoding="utf-8")) for name, path in paths.items()}


def _model_path(directory: Path, name: str) -> Path:
    return directory / f"{name}.txt"


def predict(
    day: date,
    reserved_guests: int,
    local_event: bool = False,
    days_ahead: int | None = None,
    weather: dict | None = None,
) -> dict[str, int]:
    """Return {"guests", "low", "high"}. reserved_guests is the number booked so far."""
    _check_reserved(reserved_guests)
    days_ahead = _check_days_ahead(day, days_ahead)
    return _forecast([_day_input(day, reserved_guests, local_event, days_ahead, weather)])[0]


def forecast_week(start: date, reserved_by_day: dict[date, int]) -> dict[date, dict[str, int]]:
    """Return predict()-shaped results for the 7 days from start, counted as seen on start."""
    if start > date.today():
        raise ValueError(f"The week cannot start after today, got {start}.")
    days = [start + timedelta(offset) for offset in range(WEEK_DAYS)]
    missing = [day.isoformat() for day in days if day not in reserved_by_day]
    if missing:
        raise ValueError(f"No reserved guests for: {', '.join(missing)}")
    for day in days:
        _check_reserved(reserved_by_day[day])
    inputs = [_day_input(day, reserved_by_day[day], False, offset) for offset, day in enumerate(days)]
    return dict(zip(days, _forecast(inputs)))


def forecast_warnings(day: date, reserved_guests: int, days_ahead: int | None = None) -> list[str]:
    """Reasons not to trust the forecast for these inputs. An empty list means none are known."""
    days_ahead = _check_days_ahead(day, days_ahead)
    warnings = []
    usual = load_booking_curve().groupby("days_ahead")["guests_so_far"].quantile(BOOKED_WARNING_QUANTILE)
    limit = int(np.interp(days_ahead, usual.index, usual.to_numpy()))
    if reserved_guests > limit:
        warnings.append(
            f"{reserved_guests} guests booked is more than in 99% of past days at this point "
            f"(about {limit}). The model has too few such examples, so do not rely on this forecast."
        )
    last = load_history()["date"].max().date()
    if (day - last).days > FRESH_HISTORY_DAYS:
        warnings.append(
            f"The guest history ends on {last}. Recent guest numbers are missing, "
            "so the forecast is less reliable."
        )
    return warnings


def _check_days_ahead(day: date, days_ahead: int | None) -> int:
    if days_ahead is None:
        days_ahead = max((day - date.today()).days, 0)
    if not 0 <= days_ahead <= MAX_DAYS_AHEAD:
        raise ValueError(
            f"The forecast covers today and the next {MAX_DAYS_AHEAD} days, got {days_ahead} days ahead."
        )
    return days_ahead


def _check_reserved(reserved_guests: int) -> None:
    if reserved_guests < 0:
        raise ValueError(f"reserved_guests must not be negative, got {reserved_guests}")
    if reserved_guests > config.MAX_GUESTS_PER_DAY:
        raise ValueError(
            f"reserved_guests cannot exceed {config.MAX_GUESTS_PER_DAY}, the most guests "
            f"the restaurant can serve in a day, got {reserved_guests}"
        )


def _day_input(
    day: date, booked: int, local_event: bool, days_ahead: int, weather: dict | None = None
) -> dict:
    weather = get_weather(day) if weather is None else weather
    return {
        "date": day,
        "is_event": local_event,
        "temp_c": weather["temp_c"],
        "rain_mm": weather["rain_mm"],
        "days_ahead": days_ahead,
        "booked_guests_so_far": booked,
    }


def _forecast(inputs: list[dict]) -> list[dict[str, int]]:
    models = load_models()
    history = load_history()
    actuals = {stamp.date(): int(total) for stamp, total in zip(history["date"], history[TARGET])}
    result = predict_frame(models, build_features(inputs, actuals))
    return [{name: int(value) for name, value in row.items()} for row in result.to_dict("records")]
