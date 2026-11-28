# Phase 2 interfaces

Written before the code, so the parts could be built in parallel. The team has not reviewed it yet. All restaurant data is synthetic.

## Booked guests so far

The user enters how many guests are booked so far. In training this is `guests_so_far` from
`data/generated/booking_curve.csv`, given at 7, 3, 1 and 0 days ahead: the generator gives each
synthetic booking a party size and counts the bookings made by then. At 0 days ahead it equals
`reserved_guests`. It must never be calculated from values that are only known after the day.

## `src/features.py`

```python
FEATURE_COLUMNS: list[str]  # in this order
# weekday (0 = Monday), month, day_of_year, is_public_holiday, is_day_before_holiday,
# is_school_holiday, is_event, temp_c, rain_mm, days_ahead, booked_guests_so_far,
# same_weekday_mean, recent_mean

def build_features(days: list[dict], history: dict[date, int]) -> pd.DataFrame
```

- Each item of `days`: `{"date": date, "is_event": bool, "temp_c": float, "rain_mm": float,
  "days_ahead": int, "booked_guests_so_far": int}`.
- `history` maps a date to its actual `total_guests`.
- Returns exactly `FEATURE_COLUMNS`, one row per input, in input order.
- No leakage up to 7 days ahead: lag features only read dates at least 8 days before the target.
  `same_weekday_mean` is the mean of the days 14, 21, 28 and 35 days before. `recent_mean` is the
  mean of the days 8 to 35 before. Missing days are skipped; NaN if none exist.
- Holiday flags are computed from the date: the `holidays` library (`config.STATE`) and
  `data/raw/school_holidays.csv`. A date after `config.SCHOOL_HOLIDAY_UNTIL` raises `ValueError`.

```python
def training_frame(history: pd.DataFrame, booking_curve: pd.DataFrame) -> pd.DataFrame
```

- Takes the frames from `src.data_loader`.
- One row per day and `days_ahead` (7, 3, 1, 0), sorted by date.
- Columns: `FEATURE_COLUMNS` plus `date` (datetime64), `total_guests`, `reserved_guests`,
  `showed_up`, `walk_ins`. The extra four are targets or baseline inputs, never model features.
- `is_event` is 1 when `local_event` is not empty.

## `src/weather.py`

```python
def get_weather(day: date, today: date | None = None) -> dict
# {"temp_c": float, "rain_mm": float, "source": "history" | "forecast" | "typical"}
```

- `history`: the day is in `data/raw/weather.csv`.
- `forecast`: 0 to 15 days after `today`, from the Open-Meteo forecast API. `temp_c` is
  `temperature_2m_max`. `rain_mm` is `rain_sum + showers_sum`, to match the historical rain.
- `typical`: any other day, or when the request fails (log a warning). Median temperature and mean
  rain of the same month in the history.

## `src/baseline.py`

```python
@dataclass(frozen=True)
class Baseline:
    show_up_rate: float                     # sum showed_up / sum reserved_guests
    walk_ins_by_weekday: dict[int, float]   # mean walk-ins
    pickup_by_days_ahead: dict[int, float]  # sum booked_guests_so_far / sum reserved_guests
    @classmethod
    def fit(cls, frame: pd.DataFrame) -> "Baseline"
    def predict(self, frame: pd.DataFrame) -> np.ndarray
    # booked_guests_so_far / pickup * show_up_rate + walk_ins_by_weekday[weekday]
```

At 0 days ahead this is the plan's baseline. For other days the bookings are first scaled up by the
usual pickup. Values of `days_ahead` between the known ones are interpolated; above 7 uses 7.

## `src/model.py`

```python
QUANTILES = {"low": 0.1, "high": 0.9}

def train_models(train: pd.DataFrame, valid: pd.DataFrame) -> dict[str, lgb.Booster]
    # keys "guests" (MAE objective), "low", "high" (quantile); early stopping on valid;
    # deterministic, seeded with config.RANDOM_SEED
def train_final(frame: pd.DataFrame, rounds: dict[str, int]) -> dict[str, lgb.Booster]
    # all rows, a fixed number of rounds per model, no early stopping
def predict_frame(models, frame: pd.DataFrame) -> pd.DataFrame
    # integer columns guests, low, high; 0 <= low <= guests <= high <= config.MAX_GUESTS_PER_DAY
def save_models(models, directory: Path = MODELS_DIR) -> None   # LightGBM text files, no pickle
def load_models(directory: Path = MODELS_DIR) -> dict[str, lgb.Booster]
    # FileNotFoundError that says to run: python -m src.evaluate
def predict(day: date, reserved_guests: int, local_event: bool = False,
            days_ahead: int | None = None, weather: dict | None = None) -> dict[str, int]
    # {"guests", "low", "high"}. days_ahead defaults to max(0, day - today).
    # days_ahead outside 0..7 raises ValueError, as does reserved_guests above MAX_GUESTS_PER_DAY.
def forecast_warnings(day: date, reserved_guests: int, days_ahead: int | None = None) -> list[str]
    # warns when bookings exceed the 99th percentile of guests_so_far for days_ahead, or when
    # the day is more than 8 days after the last day of the guest history
    # weather defaults to get_weather(day). Negative reserved_guests raises ValueError.
def forecast_week(start: date, reserved_by_day: dict[date, int]) -> dict[date, dict[str, int]]
    # the 7 days from start, days_ahead = 0..6 counted from start. A missing day raises
    # ValueError. local_event is False for all days. A start after today raises ValueError.
```

`MODELS_DIR` is `config.ROOT / "models"`.

## `src/evaluate.py` (`python -m src.evaluate`)

```python
def time_split(frame, test_months: int = 6, valid_months: int = 3)
    # -> (train, valid, test), split by date, no shuffling, a date is in exactly one part
def mae(actual, predicted) -> float
def coverage(actual, low, high) -> float   # share of actual values inside [low, high]
```

- Test is the most recent 6 months. Early stopping uses the 3 months before. The test months must
  not influence training or any model setting.
- The baseline is fitted on train plus valid, so it sees as much past data as the model.
- Reports MAE for baseline and model, overall and per `days_ahead`, range coverage per
  `days_ahead`, and feature importance by gain. Writes `docs/evaluation.md`, stating that the data
  is synthetic and that test weather is observed weather, not a forecast.
- Report the results as they come out, including where the model does not beat the baseline.
- Then saves final models retrained on all data to `models/`, using `train_final` with the
  rounds that early stopping chose in the evaluation.
