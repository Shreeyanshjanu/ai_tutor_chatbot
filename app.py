"""Streamlit entry point. Start both services with python run.py."""

import httpx
import streamlit as st

from ui.chat import render_chat
from ui.client import ApiError, request
from ui.dashboard import render_dashboard
from ui.documents import render_documents
from ui.navigation import go, open_chat
from ui.progress import render_progress
from ui.quiz import render_quiz
from ui.settings import render_settings
from ui.theme import brand, icon, label, styles

PAGES = {
    "Dashboard": ("Home", "space_dashboard", render_dashboard),
    "Chat": ("Tutor chat", "forum", render_chat),
    "Documents": ("Documents", "folder_open", render_documents),
    "Quizzes": ("Quizzes", "quiz", render_quiz),
    "Progress": ("Progress", "monitoring", render_progress),
    "Settings": ("Settings", "tune", render_settings),
}


def session_row(item):
    sid = item["id"]
    with st.container(horizontal=True, wrap=False, vertical_alignment="center", gap="xxsmall"):
        if st.button(item["title"], icon=icon("chat_bubble"), key=f"open_{sid}",
                     width="stretch", help=item["title"]):
            open_chat(item)
        with st.popover("", icon=icon("more_horiz"), help="Manage conversation", key=f"menu_{sid}"):
            if st.button("Unpin" if item["is_pinned"] else "Pin", icon=icon("push_pin"), key=f"pin_{sid}"):
                request(f"/sessions/{sid}", "PATCH", json={"is_pinned": not item["is_pinned"]})
                st.rerun()
            with st.form(f"rename_{sid}", border=False):
                title = st.text_input("Chat title", value=item["title"], max_chars=100)
                if st.form_submit_button("Rename") and title.strip():
                    request(f"/sessions/{sid}", "PATCH", json={"title": title.strip()})
                    st.rerun()
            confirm = st.checkbox("Delete this conversation", key=f"confirm_{sid}")
            if st.button("Delete chat", key=f"delete_{sid}", disabled=not confirm, icon=icon("delete")):
                request(f"/sessions/{sid}", "DELETE")
                if st.session_state.get("active_session_id") == sid:
                    open_chat()
                st.rerun()


def sidebar(page, sessions):
    with st.sidebar:
        brand()
        if st.button("New chat", type="primary", icon=icon("add"), width="stretch"):
            open_chat()
        label("Workspace")
        for name, (title, symbol, _) in PAGES.items():
            key = ("current_" if name == page else "nav_") + name
            if st.button(title, key=key, icon=icon(symbol), width="stretch"):
                go(name)
        for pinned, group in [(True, "Pinned"), (False, "Recent chats")]:
            rows = [item for item in sessions if item["is_pinned"] == pinned]
            if rows:
                label(group)
                for item in rows[:15]:
                    session_row(item)
                if len(rows) > 15:
                    with st.expander("Older " + group.lower()):
                        for item in rows[15:]:
                            session_row(item)


def main():
    st.set_page_config(page_title="Orbit | AI Tutor", page_icon=icon("planet"),
                       layout="wide", initial_sidebar_state="auto")
    styles()
    page = st.session_state.get("current_page", "Dashboard")
    try:
        with st.spinner("Opening your study space…"):
            workspace = request("/workspace")
        sidebar(page, workspace["sessions"])
        if notice := st.session_state.pop("notice", None):
            st.toast(notice, icon=icon("check_circle"))
        PAGES[page][2](workspace)
    except (ApiError, httpx.HTTPError) as exc:
        st.error(str(exc) if isinstance(exc, ApiError) else
                 "Can't reach the tutor service. If the server is waking up, try again shortly.")
        if st.button("Retry", icon=icon("refresh")):
            st.rerun()


if __name__ == "__main__":
    main()
