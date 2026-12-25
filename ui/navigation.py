"""Centralize navigation so new chats never inherit another conversation's sources."""

import streamlit as st


def go(page):
    st.session_state.current_page = page
    st.rerun()


def open_chat(chat=None, *, docs=None, mode="NORMAL", prompt=None):
    state = st.session_state
    state.active_session_id = chat["id"] if chat else None
    state.chat_mode = chat["mode"] if chat else mode
    state.selected_doc_ids = chat["selected_doc_ids"] if chat else (docs or [])
    state.receipt = {}
    state.queued_prompt = prompt
    state.pop("source_picker", None)
    state.pop("mode_picker", None)
    go("Chat")
