# Guest forecast evaluation

Written by `python -m src.evaluate`. Do not edit by hand.

**The restaurant data is synthetic.** The weather and holidays are real. These numbers say nothing about accuracy in a real restaurant.

- Test period: 2026-05-28 to 2026-11-27 (184 days), the latest 6 months. Each `days_ahead` value of a day is one row.
- The 3 months before the test period are used for early stopping. The model trains on the data before them. No test row is used for training or early stopping.
- The baseline is fitted on all data before the test period, including those 3 months.
- Test weather is observed weather, not a forecast. Errors with a weather forecast are likely to be larger.
- Guests booked so far are simulated: each synthetic booking has a random party size, and only bookings made by then are counted. Real booking behaviour, such as large groups booking early or late, is not simulated.
- Lag features of a test day may use actual guest totals of earlier test days, at least 8 days before it.

## Mean absolute error (guests, lower is better)

| days_ahead | rows | Baseline | Model | Model minus baseline |
| --- | --- | --- | --- | --- |
| overall | 736 | 12.91 | 11.34 | -1.57 |
| 0 | 184 | 11.88 | 10.18 | -1.69 |
| 1 | 184 | 12.26 | 10.69 | -1.57 |
| 3 | 184 | 13.44 | 11.86 | -1.59 |
| 7 | 184 | 14.07 | 12.62 | -1.44 |

## Range coverage

Share of test rows with actual guests inside low to high. The nominal share is 80%.

| days_ahead | rows | Coverage |
| --- | --- | --- |
| 0 | 184 | 73.4% |
| 1 | 184 | 72.8% |
| 3 | 184 | 71.7% |
| 7 | 184 | 78.3% |

## Feature importance (guests model, by gain)

| Feature | Gain | Share |
| --- | --- | --- |
| weekday | 20456 | 24.0% |
| same_weekday_mean | 13640 | 16.0% |
| booked_guests_so_far | 12767 | 15.0% |
| rain_mm | 10722 | 12.6% |
| day_of_year | 8272 | 9.7% |
| temp_c | 5854 | 6.9% |
| days_ahead | 3982 | 4.7% |
| is_event | 3674 | 4.3% |
| recent_mean | 3334 | 3.9% |
| month | 1228 | 1.4% |
| is_school_holiday | 723 | 0.8% |
| is_public_holiday | 674 | 0.8% |
| is_day_before_holiday | 51 | 0.1% |

## Saved models

The results above come from models that never trained on the test period. The models saved to `models/` are then trained on all data, with the number of trees that early stopping chose during the evaluation. These results do not measure the saved models directly.
