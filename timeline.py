"""The two time controls of the sidebar. Months are plain `datetime.date` (first day of the month), as in the `edges` table.

1. sample_buttons(): "Sample" (last month only: the only month that went through sampling) or "All transactions"
2. window_slider():  shown only with "All transactions": time window with two handles, starts on the last month only
"""
import streamlit as st

SAMPLE, ALL = "Sample", "All transactions"


def _keep_a_choice():
    """Clicking the selected button would leave none selected: put the previous choice back."""
    if st.session_state["sample_mode"] is None:
        st.session_state["sample_mode"] = st.session_state.get("_sample_prev", SAMPLE)
    st.session_state["_sample_prev"] = st.session_state["sample_mode"]


def sample_buttons(last_month):
    """Returns True for sample transactions only."""
    st.session_state.setdefault("sample_mode", SAMPLE)   # starts on Sample
    choice = st.segmented_control("Transactions", [SAMPLE, ALL], key="sample_mode", on_change=_keep_a_choice, width="stretch")
    sample_only = (choice or SAMPLE) == SAMPLE
    if sample_only:
        st.caption(f"Sample of {last_month:%b %Y} (the only sampled month). Choose \"{ALL}\" to use the time window.")
    return sample_only


def window_slider(months):
    """Returns (first month, last month) of the window. Both handles move; it starts on the last month only."""
    if len(months) == 1:
        return months[0], months[0]
    with st.container(key="window_box"):
        first, end = st.select_slider(f"{len(months)} month time window", options=months, value=(months[-1], months[-1]),
                                      key="window", format_func=lambda m: f"{m:%b %Y}")
    if first == end == months[-1]:
        # both handles sit on the last month and cannot cross: put the start handle on top so it can be dragged left
        st.markdown('<style>.st-key-window_box [role="slider"]:nth-of-type(1) { z-index: 2 !important; }</style>',
                    unsafe_allow_html=True)
    st.caption(f"Showing {first:%b %Y} to {end:%b %Y}." if first < end else
               f"Showing {first:%b %Y} only. Drag the handles to widen the window.")
    return first, end
