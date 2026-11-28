"""Phase 2: compare the model with the baseline on the latest months, then save final models.

Run from the project root: python -m src.evaluate
"""
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from src.baseline import Baseline
from src.config import ROOT
from src.data_loader import load_booking_curve, load_history

REPORT_PATH = ROOT / "docs" / "evaluation.md"
TEST_MONTHS = 6
VALID_MONTHS = 3


def _split_latest(frame: pd.DataFrame, months: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split into (older rows, rows in the most recent months), by date."""
    is_latest = frame["date"] > frame["date"].max() - pd.DateOffset(months=months)
    older, latest = frame[~is_latest], frame[is_latest]
    if older.empty or latest.empty:
        raise ValueError(f"Not enough history to set aside the latest {months} months.")
    return older, latest


def time_split(
    frame: pd.DataFrame, test_months: int = TEST_MONTHS, valid_months: int = VALID_MONTHS
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (train, valid, test). No shuffling; a date is in exactly one part."""
    rest, test = _split_latest(frame, test_months)
    train, valid = _split_latest(rest, valid_months)
    return train, valid, test


def mae(actual: Sequence[float], predicted: Sequence[float]) -> float:
    return float(np.mean(np.abs(np.asarray(actual) - np.asarray(predicted))))


def coverage(actual: Sequence[float], low: Sequence[float], high: Sequence[float]) -> float:
    """Share of actual values inside [low, high]."""
    values = np.asarray(actual)
    return float(np.mean((values >= np.asarray(low)) & (values <= np.asarray(high))))


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return [f"| {' | '.join(cells)} |" for cells in lines]


def _mae_row(label: str, rows: pd.DataFrame) -> list[str]:
    baseline = mae(rows["total_guests"], rows["baseline"])
    model = mae(rows["total_guests"], rows["guests"])
    return [label, str(len(rows)), f"{baseline:.2f}", f"{model:.2f}", f"{model - baseline:+.2f}"]


def _result_tables(scored: pd.DataFrame, nominal: float) -> list[str]:
    groups = [(str(ahead), rows) for ahead, rows in scored.groupby("days_ahead")]
    mae_rows = [_mae_row(label, rows) for label, rows in [("overall", scored), *groups]]
    coverage_rows = [
        [label, str(len(rows)), f"{coverage(rows['total_guests'], rows['low'], rows['high']):.1%}"]
        for label, rows in groups
    ]
    return [
        "## Mean absolute error (guests, lower is better)",
        "",
        *_table(["days_ahead", "rows", "Baseline", "Model", "Model minus baseline"], mae_rows),
        "",
        "## Range coverage",
        "",
        f"Share of test rows with actual guests inside low to high. The nominal share is {nominal:.0%}.",
        "",
        *_table(["days_ahead", "rows", "Coverage"], coverage_rows),
    ]


def _importance_table(gain: pd.Series) -> list[str]:
    total = gain.sum()
    rows = [
        [name, f"{value:.0f}", f"{value / total if total else 0:.1%}"]
        for name, value in gain.sort_values(ascending=False).items()
    ]
    return ["## Feature importance (guests model, by gain)", "", *_table(["Feature", "Gain", "Share"], rows)]


def _intro(test: pd.DataFrame) -> list[str]:
    first, last = test["date"].min(), test["date"].max()
    return [
        "# Guest forecast evaluation",
        "",
        "Written by `python -m src.evaluate`. Do not edit by hand.",
        "",
        "**The restaurant data is synthetic.** The weather and holidays are real. These numbers say "
        "nothing about accuracy in a real restaurant.",
        "",
        f"- Test period: {first:%Y-%m-%d} to {last:%Y-%m-%d} ({test['date'].nunique()} days), the "
        f"latest {TEST_MONTHS} months. Each `days_ahead` value of a day is one row.",
        f"- The {VALID_MONTHS} months before the test period are used for early stopping. The model "
        "trains on the data before them. No test row is used for training or early stopping.",
        "- The baseline is fitted on all data before the test period, including those "
        f"{VALID_MONTHS} months.",
        "- Test weather is observed weather, not a forecast. Errors with a weather forecast are "
        "likely to be larger.",
        "- Booked guests so far are estimated from booking counts and the final reserved guests, "
        "assuming early and late bookings have the same average party size.",
        "- Lag features of a test day may use actual guest totals of earlier test days, at least "
        "8 days before it.",
    ]


def _final_models_note() -> list[str]:
    return [
        "## Saved models",
        "",
        "The results above come from models that never trained on the test period. The models saved "
        "to `models/` are trained again afterwards, so these results do not measure them directly. "
        f"Their trees are fitted on all data except the most recent {VALID_MONTHS} months. Those "
        "months are the early-stopping set: they choose the number of trees and are not fitted.",
    ]


def build_report(
    test: pd.DataFrame, baseline: Sequence[float], forecast: pd.DataFrame, gain: pd.Series,
    nominal_coverage: float,
) -> str:
    """Markdown report. forecast has the columns guests, low, high in the row order of test."""
    scored = test[["days_ahead", "total_guests"]].assign(
        baseline=np.asarray(baseline), **{c: forecast[c].to_numpy() for c in ("guests", "low", "high")}
    )
    sections = [
        _intro(test),
        _result_tables(scored, nominal_coverage),
        _importance_table(gain),
        _final_models_note(),
    ]
    return "\n\n".join("\n".join(section) for section in sections) + "\n"


def _evaluate(frame: pd.DataFrame) -> str:
    from src.model import QUANTILES, predict_frame, train_models

    train, valid, test = time_split(frame)
    models = train_models(train, valid)
    baseline = Baseline.fit(pd.concat([train, valid])).predict(test)
    booster = models["guests"]
    gain = pd.Series(booster.feature_importance(importance_type="gain"), index=booster.feature_name())
    nominal = QUANTILES["high"] - QUANTILES["low"]
    return build_report(test, baseline, predict_frame(models, test), gain, nominal)


def _save_final_models(frame: pd.DataFrame) -> None:
    from src.model import save_models, train_models

    # shortcut: the latest months only pick the tree count; to fit them too, train_models
    # needs a fixed number of rounds taken from the evaluation run.
    save_models(train_models(*_split_latest(frame, VALID_MONTHS)))


def run(report_path: Path = REPORT_PATH) -> None:
    """Write the report, then save the final models."""
    from src.features import training_frame

    frame = training_frame(load_history(), load_booking_curve())
    report_path.write_text(_evaluate(frame), encoding="utf-8")
    _save_final_models(frame)


if __name__ == "__main__":
    run()
