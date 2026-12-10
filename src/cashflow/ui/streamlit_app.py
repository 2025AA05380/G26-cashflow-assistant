"""Streamlit chat UI with forecast chart (M4).
Run: streamlit run src/cashflow/ui/streamlit_app.py
"""
import streamlit as st

from cashflow.app import build_app

st.set_page_config(page_title="Cash-Flow Assistant", page_icon="💰")
st.title("Cash-Flow Assistant — Chai & Crumbs Bakery (synthetic)")
st.caption("Demo date is fixed by REFERENCE_DATE so results are reproducible.")
st.info("M4: build chat history, input box, forecast table/chart and diff view here.")
_ = build_app  # wired once M2–M4 land
