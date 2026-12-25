"""Connection and search preferences. Stored provider keys are never sent to the UI."""

import streamlit as st

from ui.client import request
from ui.navigation import go
from ui.theme import heading, icon


def render_settings(workspace):
    active = workspace["provider"]
    heading("Settings", f"Configured provider: {active.title()}" if active else "Choose a provider to enable tutoring.")
    cfg = request("/settings")
    if workspace.get("hosted"):
        st.caption("The hosted workspace is managed through Render. Provider keys never appear here.")
        with st.container(key="pane_hosted"):
            st.subheader("Study service", anchor=False)
            if active:
                st.write("Model: " + cfg[active.upper() + "_MODEL"])
            st.write("Document search: " + ("PostgreSQL full-text" if cfg["EMBEDDING_PROVIDER"] == "database"
                                             else cfg["EMBEDDING_PROVIDER"]))
            st.write(f"Upload limit: {workspace['max_mb']} MB")
        return
    values = {}

    def select(field, title, options):
        values[field] = st.selectbox(title, options, index=options.index(cfg[field]))

    def number(field, title, low, high):
        values[field] = st.number_input(title, low, high, cfg[field])

    with st.form("preferences", clear_on_submit=True):
        st.subheader("AI provider", anchor=False)
        select("LLM_PROVIDER", "Provider", ["auto", "openrouter", "groq"])
        st.caption("Auto prefers OpenRouter, then Groq. Leave a key blank to keep its saved value.")
        for col, provider in zip(st.columns(2), ["OpenRouter", "Groq"]):
            with col:
                model = provider.upper() + "_MODEL"
                values[model] = st.text_input(provider + " model", cfg[model])
                key = st.text_input(provider + " API key", type="password", placeholder="Enter a new key")
                if key.strip():
                    values[provider.upper() + "_API_KEY"] = key.strip()
        with st.expander("Document search and answer length", icon=icon("tune")):
            left, right = st.columns(2)
            with left:
                select("EMBEDDING_PROVIDER", "Embeddings for new files", ["local", "openrouter"])
                number("VECTOR_SEARCH_TOP_K", "Passages retrieved", 1, 50)
                number("CHUNK_SIZE", "Passage length in characters", 100, 4000)
                values["ENABLE_RERANKING"] = st.checkbox("Rerank passages", cfg["ENABLE_RERANKING"])
            with right:
                number("CHAT_MAX_OUTPUT_TOKENS", "Max answer tokens", 256, 16384)
                number("RERANK_TOP_K", "Passages after reranking", 1, 20)
                number("CHUNK_OVERLAP", "Overlap in characters", 0, 1000)
                values["ENABLE_QUERY_REWRITE"] = st.checkbox("Rewrite search queries", cfg["ENABLE_QUERY_REWRITE"])
        if st.form_submit_button("Save settings", icon=icon("save"), type="primary"):
            request("/settings", "PUT", json=values)
            st.session_state.notice = "Settings saved locally."
            go("Chat" if st.session_state.get("queued_prompt") else "Settings")
