"""Run from the project root: streamlit run app/streamlit_app.py"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.model import predict  # noqa: E402

st.title("Demand and inventory planner")

with st.form("day"):
    day = st.date_input("Date")
    reserved_guests = st.number_input("Reserved guests", min_value=0, step=1)
    local_event = st.checkbox("Local event")
    submitted = st.form_submit_button("Plan this day")

if submitted:
    try:
        forecast = predict(day, int(reserved_guests), local_event)
    except NotImplementedError:
        st.info("The guest forecast is not built yet, so there are no numbers to show.")
    else:
        st.metric("Expected guests", forecast["guests"])
        st.caption(f"Range: {forecast['low']} to {forecast['high']}")

for heading in ("Staff plan", "Prep list", "Inventory status", "Orders and email draft", "7-day overview"):
    st.subheader(heading)
    st.write("Not built yet.")
