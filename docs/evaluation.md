# Guest forecast evaluation

Written by `python -m src.evaluate`. Do not edit by hand.

**The restaurant data is synthetic.** The weather and holidays are real. These numbers say nothing about accuracy in a real restaurant.

- Test period: 2026-05-28 to 2026-11-27 (184 days), the latest 6 months. Each `days_ahead` value of a day is one row.
- The 3 months before the test period are used for early stopping. The model trains on the data before them. No test row is used for training or early stopping.
- The baseline is fitted on all data before the test period, including those 3 months.
- Test weather is observed weather, not a forecast. Errors with a weather forecast are likely to be larger.
- Booked guests so far are estimated from booking counts and the final reserved guests, assuming early and late bookings have the same average party size.
- Lag features of a test day may use actual guest totals of earlier test days, at least 8 days before it.

## Mean absolute error (guests, lower is better)

| days_ahead | rows | Baseline | Model | Model minus baseline |
| --- | --- | --- | --- | --- |
| overall | 736 | 12.57 | 11.03 | -1.53 |
| 0 | 184 | 11.88 | 9.95 | -1.93 |
| 1 | 184 | 12.18 | 10.49 | -1.68 |
| 3 | 184 | 12.79 | 11.40 | -1.39 |
| 7 | 184 | 13.42 | 12.29 | -1.13 |

## Range coverage

Share of test rows with actual guests inside low to high. The nominal share is 80%.

| days_ahead | rows | Coverage |
| --- | --- | --- |
| 0 | 184 | 73.9% |
| 1 | 184 | 75.5% |
| 3 | 184 | 70.1% |
| 7 | 184 | 78.3% |

## Feature importance (guests model, by gain)

| Feature | Gain | Share |
| --- | --- | --- |
| weekday | 20184 | 22.5% |
| booked_guests_so_far | 14966 | 16.7% |
| same_weekday_mean | 14447 | 16.1% |
| rain_mm | 11161 | 12.5% |
| day_of_year | 8011 | 8.9% |
| temp_c | 6037 | 6.7% |
| days_ahead | 5032 | 5.6% |
| recent_mean | 3386 | 3.8% |
| is_event | 3341 | 3.7% |
| month | 1510 | 1.7% |
| is_public_holiday | 655 | 0.7% |
| is_school_holiday | 642 | 0.7% |
| is_day_before_holiday | 188 | 0.2% |

## Saved models

The results above come from models that never trained on the test period. The models saved to `models/` are trained again afterwards, so these results do not measure them directly. Their trees are fitted on all data except the most recent 3 months. Those months are the early-stopping set: they choose the number of trees and are not fitted.
