"""Phase 2: the baseline the model has to be compared with.

At 0 days ahead: reservations x show-up rate + average walk-ins for that weekday.
Earlier bookings are first scaled up by the usual pickup.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Baseline:
    show_up_rate: float
    walk_ins_by_weekday: dict[int, float]
    pickup_by_days_ahead: dict[int, float]

    @classmethod
    def fit(cls, frame: pd.DataFrame) -> "Baseline":
        """Fit on rows shaped like src.features.training_frame()."""
        sums = frame.groupby("days_ahead")[["booked_guests_so_far", "reserved_guests"]].sum()
        pickup = sums["booked_guests_so_far"] / sums["reserved_guests"]
        if not (np.isfinite(pickup) & (pickup > 0)).all():
            raise ValueError("Every days_ahead needs reserved guests and bookings so far.")
        walk_ins = frame.groupby("weekday")["walk_ins"].mean()
        return cls(
            show_up_rate=float(frame["showed_up"].sum() / frame["reserved_guests"].sum()),
            walk_ins_by_weekday={int(day): float(mean) for day, mean in walk_ins.items()},
            pickup_by_days_ahead={int(ahead): float(share) for ahead, share in pickup.items()},
        )

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        """Expected total guests, one value per row, in input order."""
        walk_ins = frame["weekday"].map(self.walk_ins_by_weekday)
        if walk_ins.isna().any():
            raise ValueError("The baseline was not fitted on every weekday in this frame.")
        known = sorted(self.pickup_by_days_ahead)
        # np.interp holds the end values, so more than 7 days ahead uses 7
        pickup = np.interp(frame["days_ahead"], known, [self.pickup_by_days_ahead[k] for k in known])
        booked = frame["booked_guests_so_far"].to_numpy(dtype=float)
        return booked / pickup * self.show_up_rate + walk_ins.to_numpy(dtype=float)
