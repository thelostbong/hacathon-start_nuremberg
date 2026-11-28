# Phase 3 test results

Written by `python -m src.phase3_report`. Do not edit by hand.

**Restaurant history, menu, stock and suppliers are synthetic or made-up demo data.** Scenario weather and bookings are chosen inputs. Staffing ratios and the shift split are unconfirmed demo values.

These results show that the parts work together and keep basic relations. They are not evidence of forecast accuracy (see [evaluation.md](evaluation.md)).

## Busy Saturday

Inputs: Saturday 05 December 2026, 120 guests booked, 0 mm rain, local event: yes.

- Forecast: 176 guests (range 165 to 202)
- Prep: Make 127 dough balls, prep 9.7 kg mozzarella
- Saturday lunch: 4 service, 1 kitchen, 1 bar
- Saturday dinner: 6 service, 2 kitchen, 2 bar
- Stock over 7 days: 0 red, 20 yellow, 5 green; 7 shortages before delivery
- Orders: 20 lines to 4 suppliers

| Check | Result |
| --- | --- |
| every forecast keeps low <= expected <= upper | pass |
| dough balls match guests x pizzas per guest (within 1) | pass |
| prep lists only menu pizzas | pass |
| a busy day never needs fewer staff | pass |
| every order covers its shortfall and the supplier minimum | pass |
| no order is needed before it can arrive | pass |
| one email draft per ordering supplier | pass |

## Rainy Monday

Inputs: Monday 30 November 2026, 25 guests booked, 12 mm rain, local event: no.

- Forecast: 53 guests (range 51 to 62)
- Prep: Make 39 dough balls, prep 3.0 kg mozzarella
- Monday lunch: 1 service, 1 kitchen, 1 bar
- Monday dinner: 2 service, 1 kitchen, 1 bar
- Stock over 7 days: 0 red, 18 yellow, 7 green; 0 shortages before delivery
- Orders: 18 lines to 4 suppliers

| Check | Result |
| --- | --- |
| every forecast keeps low <= expected <= upper | pass |
| dough balls match guests x pizzas per guest (within 1) | pass |
| prep lists only menu pizzas | pass |
| a busy day never needs fewer staff | pass |
| every order covers its shortfall and the supplier minimum | pass |
| no order is needed before it can arrive | pass |
| one email draft per ordering supplier | pass |

## Public holiday (25 December)

Inputs: Friday 25 December 2026, 60 guests booked, 0 mm rain, local event: no.

- Forecast: 134 guests (range 106 to 139)
- Prep: Make 97 dough balls, prep 7.4 kg mozzarella
- Friday lunch: 3 service, 1 kitchen, 1 bar
- Friday dinner: 5 service, 1 kitchen, 2 bar
- Stock over 7 days: 0 red, 20 yellow, 5 green; 3 shortages before delivery
- Orders: 20 lines to 4 suppliers

| Check | Result |
| --- | --- |
| every forecast keeps low <= expected <= upper | pass |
| dough balls match guests x pizzas per guest (within 1) | pass |
| prep lists only menu pizzas | pass |
| a busy day never needs fewer staff | pass |
| every order covers its shortfall and the supplier minimum | pass |
| no order is needed before it can arrive | pass |
| one email draft per ordering supplier | pass |

## Empty stock

Inputs: Monday 30 November 2026, 60 guests booked, 0 mm rain, local event: no, all stock set to zero.

- Forecast: 81 guests (range 76 to 94)
- Prep: Make 59 dough balls, prep 4.5 kg mozzarella
- Monday lunch: 2 service, 1 kitchen, 1 bar
- Monday dinner: 3 service, 1 kitchen, 1 bar
- Stock over 7 days: 25 red, 0 yellow, 0 green; 25 shortages before delivery
- Orders: 25 lines to 4 suppliers

| Check | Result |
| --- | --- |
| every forecast keeps low <= expected <= upper | pass |
| dough balls match guests x pizzas per guest (within 1) | pass |
| prep lists only menu pizzas | pass |
| a busy day never needs fewer staff | pass |
| every order covers its shortfall and the supplier minimum | pass |
| no order is needed before it can arrive | pass |
| one email draft per ordering supplier | pass |
