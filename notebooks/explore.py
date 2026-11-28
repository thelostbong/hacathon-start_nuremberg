"""Check that the synthetic data looks realistic.

Run from the project root: python notebooks/explore.py
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data_loader import load_history  # noqa: E402

OUTPUT = Path(__file__).with_name("data_overview.png")


def main() -> None:
    history = load_history()
    history["rain"] = pd.cut(history["rain_mm"], [-1, 0, 1, 5, 1000], labels=["dry", "to 1 mm", "1-5 mm", "over 5 mm"])
    weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    views = {
        "Guests by weekday": history.groupby("weekday")["total_guests"].mean().reindex(weekdays),
        "Guests by month": history.groupby("month")["total_guests"].mean(),
        "Walk-ins by daily rain": history.groupby("rain", observed=True)["walk_ins"].mean(),
        "Guests by event": history.groupby(history["local_event"].replace("", "none"))["total_guests"].mean(),
    }
    figure, axes = plt.subplots(2, 2, figsize=(12, 8))
    for axis, (title, values) in zip(axes.flat, views.items()):
        values.plot.bar(ax=axis, title=title, xlabel="", ylabel="daily average")
        print(f"\n{title} (daily average)\n{values.round(1).to_string()}")
    figure.suptitle("Synthetic restaurant data (not real sales)")
    figure.tight_layout()
    figure.savefig(OUTPUT, dpi=90)
    print(f"\nNo-show share: {history['no_shows'].sum() / history['reserved_guests'].sum():.1%}")
    print(f"Guests per day: min {history['total_guests'].min()}, max {history['total_guests'].max()}")


if __name__ == "__main__":
    main()
