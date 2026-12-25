"""Start studying directly from home, with optional source attachment."""

from datetime import date

import streamlit as st

from ui.client import upload
from ui.navigation import go, open_chat
from ui.theme import icon


def render_dashboard(workspace):
    st.html(f"""<div class="topline"><h2>Study space</h2>
            <span>{date.today():%A, %d %B}</span></div>""")
    with st.container(key="sky"):
        st.html("""<div class="hero"><div class="kicker">ORBIT &nbsp; / &nbsp; AI TUTOR</div>
                <h1>What will you<br>study today?</h1></div>""")
        entry = st.chat_input("Ask your tutor…", accept_file=True,
                              file_type=["pdf", "docx", "txt"], max_chars=16000, key="home_query")
        if entry:
            docs = [upload(file)["id"] for file in entry.files]
            open_chat(docs=docs, prompt=entry.text)
    with st.container(key="shortcuts"):
        left, mid, right = st.columns(3)
        if left.button("Upload notes", icon=icon("upload_file"), key="action_doc", width="stretch"):
            go("Documents")
        if mid.button("Create quiz", icon=icon("quiz"), key="action_quiz", width="stretch"):
            go("Quizzes")
        if right.button("Revise", icon=icon("style"), key="action_revision", width="stretch"):
            open_chat(mode="REVISION")
    if not workspace["provider"]:
        if st.button("Connect a model in Settings to enable chat and quizzes", icon=icon("key"), type="tertiary"):
            go("Settings")
    left, right = st.columns(2)
    with left, st.container(key="pane_conversations"):
        st.subheader("Recent chats", anchor=False)
        chats = workspace["sessions"]
        for item in chats[:4]:
            if st.button(item["title"], key="resume_" + item["id"], icon=icon("forum"),
                         type="tertiary", width="stretch", help=item["time"]):
                open_chat(item)
        if not chats:
            st.caption("Your conversations will appear here.")
        if st.button("Start a conversation", icon=icon("add"), type="tertiary"):
            open_chat()
    with right, st.container(key="pane_library"):
        st.subheader("Study materials", anchor=False)
        docs = workspace["documents"]
        for doc in docs[:4]:
            if st.button(doc["name"], key="study_" + doc["id"], icon=icon("description"),
                         type="tertiary", width="stretch", help=f"{doc['pages']} pages · {doc['status']}"):
                if doc["status"] == "ready":
                    open_chat(docs=[doc["id"]])
                go("Documents")
        if not docs:
            st.caption("Add a PDF, Word document or text file.")
        if st.button("Open library", icon=icon("arrow_forward"), type="tertiary"):
            go("Documents")
