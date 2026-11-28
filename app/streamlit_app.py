"""Run from the project root: streamlit run app/streamlit_app.py"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.model import predict  # noqa: E402
from src.weather import get_weather  # noqa: E402

WEATHER_SOURCES = {
    "history": "observed weather",
    "forecast": "Open-Meteo forecast",
    "typical": "typical weather for this month, because no forecast is available",
}

st.title("Demand and inventory planner")
st.caption("The forecast is trained on synthetic restaurant data, not real sales.")

with st.form("day"):
    day = st.date_input("Date")
    reserved_guests = st.number_input("Guests booked so far", min_value=0, step=1)
    local_event = st.checkbox("Local event")
    submitted = st.form_submit_button("Plan this day")

if submitted:
    try:
        weather = get_weather(day)
        forecast = predict(day, int(reserved_guests), local_event, weather=weather)
    except (FileNotFoundError, ValueError) as error:
        st.error(str(error))
    else:
        st.metric("Expected guests", forecast["guests"])
        st.caption(f"Likely range: {forecast['low']} to {forecast['high']}. Ranges can be too narrow; see docs/evaluation.md.")
        st.caption(
            f"Weather: {weather['temp_c']:.0f} °C, {weather['rain_mm']:.1f} mm rain "
            f"({WEATHER_SOURCES[weather['source']]})."
        )

for heading in ("Staff plan", "Prep list", "Inventory status", "Orders and email draft", "7-day overview"):
    st.subheader(heading)
    st.write("Not built yet.")
