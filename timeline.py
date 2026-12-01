"""Time sliders. Months are plain `datetime.date` (first day of the month), as stored in the `edges` table."""
import streamlit as st


def _label(d):
    return d.strftime("%Y-%m")


def period_slider(months):
    """Range slider: returns (first month, last month) of the period to look at."""
    return st.select_slider("Period", options=months, value=(months[0], months[-1]), format_func=_label, key="period")


def evolution_slider(months_in_period):
    """Optional second slider to see the network grow month after month.
    Returns the last month to show (the whole period if the box is not ticked)."""
    if len(months_in_period) > 1 and st.checkbox("Step through time (evolution of the network)"):
        return st.select_slider("Show the network up to", options=months_in_period,
                                value=months_in_period[0], format_func=_label, key="upto")
    return months_in_period[-1]
