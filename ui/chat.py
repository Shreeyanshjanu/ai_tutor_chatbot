"""Document-aware streaming conversation, backed exclusively by FastAPI."""

import streamlit as st

from ui.client import answer, request, upload
from ui.navigation import go
from ui.theme import heading, icon

MODES = {
    "NORMAL": ("Normal", "Plan a study session or select notes for a specific question."),
    "TEACHER": ("Teacher", "Explore a topic step by step, with examples from your notes."),
    "REVISION": ("Revision", "Turn your notes into concise summaries and memory cues."),
    "EXAM": ("Exam", "Answer practice questions and get feedback on your reasoning."),
}
PROMPTS = {
    "NORMAL": ("Plan my study day", "Build a study routine", "How do the modes work?"),
    "TEACHER": ("Explain the main idea", "Show a worked example", "Common mistakes"),
    "REVISION": ("Summarize my notes", "Build a fact sheet", "Give me memory tricks"),
    "EXAM": ("Ask a practice question", "Show solution steps", "Spot exam traps"),
}


def render_sources(msg):
    with st.container(horizontal=True):
        for i, src in enumerate(msg["sources"]):
            if st.button(f"{src['docName']} · p. {src['page']}", key=f"src_{msg['id']}_{i}",
                         icon=icon("menu_book")):
                st.session_state.preview = (src["docId"], src["page"])
                go("Documents")


def render_chat(workspace):
    state = st.session_state
    if state.pop("reset_mode", False):
        state.pop("mode_picker", None)
    if state.pop("reset_sources", False):
        state.pop("source_picker", None)
    sid = state.get("active_session_id")
    docs = {d["id"]: d["name"] for d in workspace["documents"] if d["status"] == "ready"}
    selected = [d for d in state.get("selected_doc_ids", []) if d in docs]
    mode = state.get("chat_mode", "NORMAL")
    chat = next((s for s in workspace["sessions"] if s["id"] == sid), None)
    if not chat:
        state.active_session_id = sid = None
    heading(chat["title"] if chat else "Tutor chat", MODES[mode][1])
    with st.container(key="pane_context"):
        a, b = st.columns([1, 2.3])
        chosen = a.selectbox("Tutoring mode", list(MODES), index=list(MODES).index(mode),
                             format_func=lambda m: MODES[m][0], key="mode_picker")
        sources = b.multiselect("Study materials", list(docs), default=selected,
                                format_func=docs.get, key="source_picker",
                                placeholder="No notes selected" if chosen == "NORMAL" else "All indexed notes")
        if chosen != mode or sources != selected:
            state.chat_mode, state.selected_doc_ids = chosen, sources
            if sid:
                request(f"/sessions/{sid}", "PATCH", json={"mode": chosen, "selected_doc_ids": sources})
            st.rerun()
    if not workspace["provider"]:
        st.info("Add an API key in Settings to chat. You can still browse earlier conversations.")
        if st.button("Open settings", icon=icon("tune")):
            go("Settings")
    messages = request(f"/sessions/{sid}") if sid else []
    for msg in messages:
        with st.chat_message(msg["role"], avatar=icon("school" if msg["role"] == "assistant" else "person")):
            st.markdown(msg["content"])
            if msg.get("sources"):
                render_sources(msg)
    receipt = state.get("receipt", {})
    topic = receipt.get("detected_topic") or (chat or {}).get("topic")
    if topic:
        confidence = receipt.get("confidence_score")
        st.caption(topic.replace("_", " ").title() +
                   (f" · {confidence:.0%} confidence" if confidence is not None else ""))
    suggestion = receipt.get("suggested_mode")
    if suggestion in MODES and suggestion != mode:
        if st.button("Try " + MODES[suggestion][0] + " mode", icon=icon("sync_alt")):
            state.chat_mode = suggestion
            if sid:
                request(f"/sessions/{sid}", "PATCH", json={"mode": suggestion})
            state.reset_mode = True
            st.rerun()
    prompt = state.get("queued_prompt") if workspace["provider"] else None
    if receipt.get("finish_reason") == "length" and st.button("Continue reply", icon=icon("play_arrow")):
        prompt = "Continue from where your last answer stopped, without repeating it."
    if workspace["provider"]:
        with st.container(horizontal=True):
            for text in PROMPTS[mode]:
                if st.button(text, key="prompt_" + text, icon=icon("auto_awesome")):
                    prompt = text
    entry = st.chat_input("Ask a question…", max_chars=16000, accept_file=True,
                          file_type=["pdf", "docx", "txt"], disabled=not workspace["provider"])
    if entry:
        prompt = entry.text
        if entry.files:
            sources = sources + [upload(file)["id"] for file in entry.files]
            state.selected_doc_ids = sources
            state.reset_sources = True
            if sid:
                request(f"/sessions/{sid}", "PATCH", json={"selected_doc_ids": sources})
            if not prompt:
                st.rerun()
    if not prompt or not prompt.strip():
        return
    state.queued_prompt = None
    with st.chat_message("user", avatar=icon("person")):
        st.markdown(prompt)
    receipt = {}
    with st.chat_message("assistant", avatar=icon("school")):
        st.write_stream(answer({"query": prompt, "mode": mode, "session_id": sid,
                                "selected_doc_ids": sources}, receipt))
    state.active_session_id = receipt["session_id"]
    state.receipt = receipt
    st.rerun()
