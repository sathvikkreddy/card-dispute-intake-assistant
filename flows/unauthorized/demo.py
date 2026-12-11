"""Standalone Streamlit demo for Member 1."""

from pathlib import Path

import streamlit as st

from flows.unauthorized.flow import handle_turn

STORAGE_DIR = Path(__file__).resolve().parents[2] / ".local-data"


def reset_intake():
    st.session_state.intake = {}
    st.session_state.messages = []


st.set_page_config(page_title="Unauthorized charge dispute")
st.title("Unauthorized charge dispute")
st.caption("Synthetic transactions and mock cases")

customer_id = st.sidebar.selectbox("Demo customer", ["CUST001", "CUST002"], on_change=reset_intake)
st.sidebar.button("Start new intake", on_click=reset_intake)
if "intake" not in st.session_state:
    reset_intake()

if not st.session_state.messages:
    with st.chat_message("assistant"):
        st.text("Which charge do you dispute? Share a transaction ID, merchant and amount, or case reference.")

for role, message in st.session_state.messages:
    with st.chat_message(role):
        st.text(message)

message = st.chat_input("Enter a message", max_chars=1000)
if message:
    response = handle_turn(
        message, st.session_state.intake, customer_id=customer_id, storage_dir=STORAGE_DIR
    )
    st.session_state.intake = response["state"]
    st.session_state.messages.extend([("user", message), ("assistant", response["reply"])])
    with st.chat_message("user"):
        st.text(message)
    with st.chat_message("assistant"):
        st.text(response["reply"])
