"""Study library and the page excerpts linked from tutor responses."""

import streamlit as st

from ui.client import request, upload
from ui.navigation import go, open_chat
from ui.theme import heading, icon


def render_documents(workspace):
    heading("Documents", f"Upload a PDF, DOCX or TXT file up to {min(workspace['max_mb'], 50)} MB.")
    docs = workspace["documents"]
    preview = st.session_state.get("preview")
    if preview:
        with st.container(key="pane_source"):
            doc_id, page = preview
            if any(d["id"] == doc_id for d in docs):
                data = request(f"/documents/{doc_id}/pages/{page}")
                st.subheader(f"{data['doc_name']} · Page {page}", anchor=False)
                st.text_area("Indexed text", data["content"], height=220, disabled=True)
            else:
                st.caption("This source is no longer in your library.")
            if st.button("Back to chat", icon=icon("arrow_back")):
                st.session_state.pop("preview")
                go("Chat")
    with st.form("upload_notes", clear_on_submit=True):
        file = st.file_uploader("Study materials", type=["pdf", "docx", "txt"])
        if st.form_submit_button("Upload and index", type="primary", icon=icon("upload_file")):
            if file:
                result = upload(file)
                st.session_state.notice = f"{result['name']} is ready to study."
                st.rerun()
            st.warning("Choose a file first.")
    st.subheader(f"Library ({len(docs)})", anchor=False)
    if not docs:
        st.caption("Your indexed documents will appear here.")
    for doc in docs:
        did = doc["id"]
        with st.container(key=f"pane_doc_{did}"):
            st.text(doc["name"])
            search = "Full-text search" if doc["embedding_provider"] == "database" else doc["embedding_provider"] + " embeddings"
            st.caption(f"{doc['status'].title()} · {doc['pages']} pages · {doc['size']} · "
                       f"{doc['date_added']} · {search}")
            with st.container(horizontal=True):
                if doc["status"] == "ready":
                    if st.button("Chat", key="ask_" + did, icon=icon("chat")):
                        open_chat(docs=[did])
                    if st.button("Preview", key="preview_" + did, icon=icon("menu_book")):
                        st.session_state.preview = (did, 1)
                        st.rerun()
                with st.popover("Delete", key="del_" + did, icon=icon("delete"),
                                disabled=doc["status"] in {"pending", "processing"}):
                    st.write("Remove this file and its search index?")
                    if st.button("Confirm deletion", key="confirm_doc_" + did):
                        request(f"/documents/{did}", "DELETE")
                        if preview and preview[0] == did:
                            st.session_state.pop("preview")
                        st.session_state.reset_sources = True
                        st.rerun()
