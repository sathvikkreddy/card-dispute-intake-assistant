"""Standalone Streamlit demo for the Duplicate Charge dispute flow."""

from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flows.duplicate.flow import handle_turn

st.set_page_config(page_title="Duplicate Charge Dispute Demo")
st.title("Duplicate Charge Dispute Assistant")
st.caption("Standalone demo · Member 2 · Synthetic transactions and mock cases")

customer_id = st.sidebar.selectbox("Demo customer", ["CUST001", "CUST002"])
if st.sidebar.button("Start new intake"):
    st.session_state.pop("duplicate_demo_state", None)
    st.session_state.pop("duplicate_demo_messages", None)

state = st.session_state.setdefault("duplicate_demo_state", {})
messages = st.session_state.setdefault("duplicate_demo_messages", [])

if not messages:
    with st.chat_message("assistant"):
        st.text("Tell me about the duplicate charge you want to dispute (e.g., 'The café charged me twice.').")

for role, msg in messages:
    with st.chat_message(role):
        st.text(msg)

user_input = st.chat_input("Enter a message", max_chars=1000)
if user_input:
    result = handle_turn(
        user_input,
        state,
        customer_id=customer_id,
        storage_dir=ROOT / ".local-data",
    )
    st.session_state["duplicate_demo_state"] = result["state"]
    messages.extend([("user", user_input), ("assistant", result["reply"])])
    with st.chat_message("user"):
        st.text(user_input)
    with st.chat_message("assistant"):
        st.text(result["reply"])
