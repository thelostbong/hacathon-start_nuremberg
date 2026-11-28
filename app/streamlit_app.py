"""Run from the project root: streamlit run app/streamlit_app.py"""
import hashlib
import sys
from datetime import date, timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import MAX_GUESTS_PER_DAY  # noqa: E402
from src.inventory import load_inventory  # noqa: E402
from src.master import MissingDataError  # noqa: E402
from src.pending import add_order, load_pending, save_pending  # noqa: E402
from src.planner import (  # noqa: E402
    plan_week, prep_summary, staff_lines, stock_table, typical_bookings, week_dates,
)

WEATHER_SOURCES = {
    "history": "observed weather",
    "forecast": "Open-Meteo forecast",
    "typical": "typical weather for this month, because no forecast is available",
}
BOOKED, EVENT = "Guests booked so far", "Local event"
STYLE = """<style>
[data-testid="stMetric"] { background: #fff; border: 1px solid #e1ddd3; border-radius: 10px; padding: 12px 16px; }
[data-testid="stMetricValue"], [data-testid="stDataFrame"] { font-variant-numeric: tabular-nums; }
h1, h2, h3 { text-wrap: balance; letter-spacing: -0.01em; }
button:focus-visible, [role="tab"]:focus-visible { outline: 2px solid #c2410c; outline-offset: 2px; }
.block-container { padding-top: 2rem; max-width: 1280px; }
</style>"""
APPROVED = "approved_orders"  # session: {supplier: {"draft", "lines", "today"}}


def bookings_form(today: date) -> None:
    """Keep the submitted week in the session, so later clicks do not lose it."""
    shown_for = st.session_state.get("form_date")  # the day of the table that was on screen
    st.session_state["form_date"] = today
    typical = typical_bookings(today)
    table = pd.DataFrame({"Date": [f"{day:%a %d %b}" for day in typical],
                          BOOKED: list(typical.values()), EVENT: False})
    with st.sidebar, st.form("week"):
        st.markdown("**Bookings for the next 7 days**")
        st.caption("The booked guests are prefilled with typical numbers from the synthetic history. "
                   "Replace them with your bookings.")
        edited = st.data_editor(
            table, hide_index=True, disabled=["Date"], key="bookings", use_container_width=True,
            column_config={BOOKED: st.column_config.NumberColumn(
                min_value=0, max_value=MAX_GUESTS_PER_DAY, step=1, required=True)})
        if st.form_submit_button("Plan the week"):
            if shown_for not in (None, today):
                st.session_state.pop("week_inputs", None)
                st.error("The date changed while this page was open. Check the bookings for the dates "
                         "now shown, then choose Plan the week again.")
                return
            if edited[BOOKED].isna().any():
                st.session_state.pop("week_inputs", None)  # an old plan would not match the table
                st.error("Enter the booked guests for every day (0 if there are none).")
                return
            days = week_dates(today)
            st.session_state["week_inputs"] = {
                "today": today,
                "bookings": {day: int(n) for day, n in zip(days, edited[BOOKED])},
                "events": {day for day, ticked in zip(days, edited[EVENT]) if ticked},
            }


def show_kpis(plan: dict) -> None:
    days = plan["days"]
    busiest = max(days, key=lambda d: d["forecast"]["guests"])
    lines = sum(len(group) for group in plan["orders"].values())
    today = days[0]["forecast"]
    cols = st.columns(4)
    cols[0].metric("Guests, next 7 days", sum(d["forecast"]["guests"] for d in days),
                   help=f"Busiest: {busiest['date']:%a %d %b} with {busiest['forecast']['guests']}")
    cols[1].metric("Expected today", today["guests"], help=f"Likely range {today['low']} to {today['high']}")
    cols[2].metric("Short before delivery", len(plan["late"]), help="Ingredients no new order can reach in time")
    cols[3].metric("Order lines", lines, help=f"To {len(plan['orders'])} suppliers")


def week_chart(plan: dict) -> None:
    data = pd.DataFrame([{"Day": f"{d['date']:%a %d}", "Order": i, "Expected": d["forecast"]["guests"],
                          "Low": d["forecast"]["low"], "High": d["forecast"]["high"]}
                         for i, d in enumerate(plan["days"])])
    x = alt.X("Day:N", sort=alt.SortField("Order"), title=None)
    band = alt.Chart(data).mark_bar(color="#fbd5b5", size=34).encode(
        x=x, y=alt.Y("Low:Q", title="Guests"), y2="High:Q")
    bars = alt.Chart(data).mark_bar(color="#c2410c", size=14).encode(
        x=x, y="Expected:Q", tooltip=["Day", "Expected", "Low", "High"])
    labels = bars.mark_text(dy=-8, color="#1d2228").encode(text="Expected:Q")
    st.altair_chart((band + bars + labels).properties(height=260), use_container_width=True)
    st.caption("Bar: expected guests. Shaded: likely range, which was too narrow in testing.")


def show_overview(plan: dict) -> None:
    st.subheader("7-day overview")
    ratios = "your confirmed ratios" if plan["assumptions"].ratios_confirmed else "DEMO ratios"
    st.caption(f"Staff numbers use {ratios}, and a demo lunch, dinner and busiest-hour split "
               "that no business has confirmed.")
    st.dataframe(pd.DataFrame([{
        "Day": f"{d['date']:%a %d %b}",
        "Expected guests": d["forecast"]["guests"],
        "Range": f"{d['forecast']['low']} to {d['forecast']['high']}",
        "Dough balls": sum(d["expected"]["pizzas"].values()),
        "Staff lunch / dinner (demo)": " / ".join(str(sum(s.values())) for s in d["expected"]["staff"].values()),
        "Check": "⚠️ see day" if d["warnings"] else "",
    } for d in plan["days"]]), hide_index=True, use_container_width=True)


def show_forecast(day: dict) -> None:
    for warning in day["warnings"]:
        st.warning(warning)
    st.metric("Expected guests", day["forecast"]["guests"])
    st.caption(f"Likely range: {day['forecast']['low']} to {day['forecast']['high']}. "
               "Ranges can be too narrow; see docs/evaluation.md.")
    weather = day["weather"]
    st.caption(f"Weather: {weather['temp_c']:.0f} °C, {weather['rain_mm']:.1f} mm rain "
               f"({WEATHER_SOURCES.get(weather['source'], weather['source'])}).")


def show_staff(day: dict, confirmed: bool, lunch_share: float, peak_share: float) -> None:
    st.subheader("Staff plan")
    source = ("Staffing ratios come from your confirmed rules." if confirmed
              else "Staffing ratios are DEMO values that no business has confirmed.")
    st.info(f"{source} The split ({lunch_share:.0%} lunch, {1 - lunch_share:.0%} dinner) and the busiest "
            f"hour ({peak_share:.0%} of a shift) are demo assumptions.")
    for line in staff_lines(day):
        st.markdown(f"**{line}**")
    st.caption(f"If it is a busy day ({day['busy']['guests']} guests): "
               + "; ".join(staff_lines(day, "busy")))


def show_prep(day: dict) -> None:
    st.subheader("Prep list")
    st.caption("Demo menu and recipes; pizzas per guest come from the synthetic history.")
    st.markdown(f"**{prep_summary(day)}**")
    pizzas, ingredients = st.columns(2)
    pizzas.dataframe(pd.DataFrame(
        [{"Pizza": name, "Prep": count, "If busy": day["busy"]["pizzas"][name]}
         for name, count in day["expected"]["pizzas"].items()]), hide_index=True, use_container_width=True)
    ingredients.dataframe(pd.DataFrame(
        [{"Ingredient": name, "Quantity": f"{quantity:,.0f} {unit}"}
         for name, (quantity, unit) in day["ingredients"].items()]),
        hide_index=True, use_container_width=True)


def show_inventory(plan: dict) -> None:
    st.subheader("Inventory status")
    st.caption("Next 7 days with the upper forecast. Stock levels are demo values from "
               "data/master/inventory.csv, taken as the stock before today's service. Colours also count "
               "the orders recorded as waiting for delivery.")
    if plan["late"]:
        names = ", ".join(item["ingredient"] for item in plan["late"])
        st.error(f"Shortage before delivery: {names}. A new order cannot arrive in time, "
                 "whatever the colour below says.")
    st.dataframe(pd.DataFrame(stock_table(plan)), hide_index=True, use_container_width=True)


def show_orders(plan: dict) -> None:
    st.subheader("Orders and email draft")
    st.caption("Suppliers are made up. Nothing is ever sent from this app.")
    if plan["warnings"]:
        st.warning("\n".join(f"- {warning}" for warning in plan["warnings"]))
    if not plan["orders"]:
        st.success("Nothing new to order. Check the warnings and shortages above.")
    for supplier, lines in plan["orders"].items():
        with st.expander(f"{supplier}: {len(lines)} item(s)"):
            show_supplier(supplier, lines, plan["emails"][supplier], plan["today"])


def show_supplier(supplier: str, lines: list[dict], draft: str, today: date) -> None:
    st.dataframe(pd.DataFrame(
        [{"Ingredient": line["ingredient"], "Order": f"{line['quantity']:g} {line['unit']}",
          "Raised to supplier minimum": "yes" if line["minimum_applied"] else ""} for line in lines]),
        hide_index=True, use_container_width=True)
    st.code(draft, language=None)
    # A click approves what was on screen, even if this rerun has just recalculated the plan.
    current = {"draft": draft, "lines": lines, "today": today}
    shown = st.session_state.get(f"shown-{supplier}", current)
    st.session_state[f"shown-{supplier}"] = current
    if supplier in st.session_state.get(APPROVED, {}):
        st.caption("You approved a draft for this supplier. Record or withdraw it under "
                   "Approved orders below.")
    elif st.button(f"I checked this order. Approve the draft for {supplier}", key=f"approve-{supplier}"):
        st.session_state.setdefault(APPROVED, {})[supplier] = shown
        st.rerun()


def show_approved(plan: dict | None) -> None:
    """Approved drafts stay exactly as approved, whatever the plan does afterwards."""
    approved = st.session_state.get(APPROVED, {})
    if not approved:
        return
    st.subheader("Approved orders, not yet recorded")
    st.caption("Kept exactly as you approved them until you record or withdraw them. "
               "They are lost if you reload the page.")
    for supplier, order in list(approved.items()):
        st.markdown(f"**{supplier}**")
        if plan is not None and plan["emails"].get(supplier) != order["draft"]:
            st.warning(f"The plan for {supplier} now differs from this approved draft. Record this one "
                       "only if it is what you sent. Otherwise withdraw the approval.")
        show_approved_order(supplier, order)


def show_approved_order(supplier: str, order: dict) -> None:
    st.code(order["draft"], language=None)
    st.download_button("Download approved draft", order["draft"], file_name=f"order-{supplier}.txt",
                       key=f"download-{supplier}")
    arrivals = sorted({order["today"] + timedelta(line["lead_time_days"]) for line in order["lines"]})
    st.caption("Send it yourself. Then record it here, so it is not ordered again. Recording assumes "
               f"arrival on {', '.join(f'{day:%a %d %b}' for day in arrivals)} (supplier lead time). "
               "If the supplier confirms another date, change it below.")
    if st.button("I placed this order: record it", key=f"placed-{supplier}"):
        try:
            add_order(order["lines"], order["today"])
        except (OSError, ValueError) as error:
            st.error(f"The order was not recorded: {error}")
        else:
            del st.session_state[APPROVED][supplier]  # at once, so it cannot be recorded twice
            st.rerun()
    if st.button("Withdraw approval", key=f"withdraw-{supplier}"):
        del st.session_state[APPROVED][supplier]
        st.rerun()


def show_pending() -> None:
    st.subheader("Orders waiting for delivery")
    st.caption("Saved on this computer. When a delivery arrives, add it to data/master/inventory.csv "
               "and delete its row here. If it is late, change the date.")
    st.caption("Type quantities in the ingredient's stock unit (g, ml or pcs, as in inventory.csv): "
               "25 kg of flour is 25000.")
    rows = load_pending()
    table = pd.DataFrame(rows, columns=["ingredient", "quantity", "arrival_date"])
    version = hashlib.sha256(table.to_csv().encode()).hexdigest()[:12]
    edited = st.data_editor(
        table, num_rows="dynamic", hide_index=True, key=f"pending-{version}", use_container_width=True,
        column_config={
            "ingredient": st.column_config.SelectboxColumn(options=sorted(load_inventory()), required=True),
            "quantity": st.column_config.NumberColumn("quantity (g, ml or pcs)", min_value=0.0, required=True),
            "arrival_date": st.column_config.DateColumn(required=True),
        })
    shown = st.session_state.get("pending_version")  # the table the edits were made on
    st.session_state["pending_version"] = version
    if st.button("Save waiting orders"):
        if shown not in (None, version):
            st.error("The waiting orders changed since this table was shown, so nothing was saved. "
                     "Check them and edit again.")
            return
        try:
            save_pending([
                {"ingredient": r["ingredient"], "quantity": r["quantity"],
                 "arrival_date": None if pd.isna(r["arrival_date"]) else pd.Timestamp(r["arrival_date"]).date()}
                for r in edited.to_dict("records")])
        except (OSError, ValueError) as error:
            st.error(f"Not saved: {error}")
        else:
            st.rerun()


def main() -> None:
    st.set_page_config(page_title="Pizzeria Demand Planner", page_icon="🍕", layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    st.title("Pizzeria Demand Planner")
    st.caption("Nuremberg. The forecast is trained on synthetic restaurant data, not real sales. "
               "Staffing uses demo values. Nothing is ever sent.")
    today = date.today()
    try:
        bookings_form(today)
        week = st.session_state.get("week_inputs")
        plan = None
        if week and week["today"] == today:
            plan = plan_week(today, week["bookings"], week["events"], load_pending())
            show_kpis(plan)
            week_tab, day_tab, stock_tab, orders_tab, waiting_tab = st.tabs(
                ["Week", "Day Plan", "Inventory", "Orders", "Waiting Orders"])
            with week_tab:
                week_chart(plan)
                show_overview(plan)
            with day_tab:
                labels = {f"{d['date']:%A %d %B}": d for d in plan["days"]}
                day = labels[st.selectbox("Show day", list(labels))]
                left, right = st.columns(2)
                with left:
                    show_forecast(day)
                    rules = plan["assumptions"]
                    show_staff(day, rules.ratios_confirmed, rules.lunch_share, rules.peak_hour_share)
                with right:
                    show_prep(day)
            with stock_tab:
                show_inventory(plan)
            with orders_tab:
                show_orders(plan)
                show_approved(plan)
            with waiting_tab:
                show_pending()
        else:
            st.info("Check the booked guests in the sidebar, then choose Plan the week.")
            show_approved(plan)
            show_pending()
    except (OSError, ValueError, MissingDataError) as error:
        st.error(str(error))

main()
