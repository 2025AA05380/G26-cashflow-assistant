"""Streamlit chat UI with forecast chart (M4).
Run from the repo root:  streamlit run src/cashflow/ui/streamlit_app.py
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from cashflow.app import build_app  # noqa: E402
from cashflow.config import Settings  # noqa: E402

st.set_page_config(page_title="Cash-Flow Assistant", page_icon="💰", layout="wide")
settings = Settings.from_env()
if "app" not in st.session_state:
    st.session_state.app = build_app(settings)
    st.session_state.messages = []
    st.session_state.last_forecast = None
app = st.session_state.app
SID = "streamlit"

with st.sidebar:
    st.header("Cash-Flow Assistant")
    st.caption(f"Business: Chai & Crumbs Bakery (synthetic data)\n\nDemo date (fixed): "
               f"{settings.reference_date:%d %b %Y}\n\nNLU mode: {settings.llm_mode}"
               + (f" · model {settings.llm_model}" if settings.llm_mode != "rules" else ""))
    if st.button("Reset demo data"):
        app.repo.reset()
        st.session_state.messages, st.session_state.last_forecast = [], None
        st.rerun()
    st.markdown("**Try:**\n- Forecast my cash for the next 8 weeks\n- 2.4 lakh\n"
                "- Add a payment to Packwell Packaging\n- Hotel Lumbini will pay on 4 Jan, not 8 Jan\n"
                "- Move the Sharma invoice to 22 December\n- Can I pay salaries on the 30th?")

left, right = st.columns([3, 2])
with left:
    st.title("💬 Chat")
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.text(m["text"])
    if prompt := st.chat_input("Ask about your cash flow…"):
        st.session_state.messages.append({"role": "user", "text": prompt})
        reply = app.chat(prompt, SID)
        st.session_state.messages.append({"role": "assistant", "text": reply.text})
        if reply.plan.forecast:
            st.session_state.last_forecast = reply.plan.forecast
        st.rerun()
with right:
    st.title("📈 Forecast")
    f = st.session_state.last_forecast
    if f:
        df = pd.DataFrame([{"Week": f"W{w.week_index}", "Closing (₹)": w.closing_inr,
                            "Lowest (₹)": w.lowest_daily_inr, "Minimum (₹)": f.request.min_balance_inr}
                           for w in f.weeks]).set_index("Week")
        st.line_chart(df)
        st.dataframe(df, use_container_width=True)
        if f.first_breach_date:
            st.warning(f"Below minimum from {f.first_breach_date:%d %b %Y}; lowest "
                       f"₹{f.lowest_balance_inr:,} on {f.lowest_balance_date:%d %b %Y}")
    else:
        st.info("Ask for a forecast to see the chart.")
