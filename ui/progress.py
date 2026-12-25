"""Show only measured quiz results and tracked topic confidence."""

import streamlit as st

from ui.client import request
from ui.navigation import go
from ui.theme import heading, icon


def render_progress(workspace):
    stats = request("/progress")
    heading("Progress", "See your quiz results and choose what to review next.")
    count = stats["quizzes_completed"]
    topics = stats["topic_states"]
    a, b, c = st.columns(3)
    a.metric("Quiz accuracy", stats["overall_accuracy"] if count else "N/A")
    b.metric("Completed quizzes", count)
    c.metric("Topics at 80% confidence", f"{stats['confident_topics']} of {len(topics)}" if topics else "N/A")
    left, right = st.columns([1.4, 1])
    with left, st.container(key="pane_scores"):
        st.subheader("Recent scores", anchor=False)
        trend = stats["accuracy_trend"]
        if trend:
            st.bar_chart({"Quiz": [str(i + 1) for i in range(count - len(trend), count)],
                          "Accuracy (%)": trend}, x="Quiz", y="Accuracy (%)", color="#75e8ce", height=210)
        else:
            st.caption("Your last seven results will appear here once you finish a quiz.")
        st.subheader("Topic confidence", anchor=False)
        if not topics:
            st.caption("Answer questions in Teacher or Exam mode to track topics.")
        for item in topics:
            st.write(f"{item['topic'].replace('_', ' ').title()} · {item['confidence']:.0f}%")
            st.progress(min(1.0, max(0.0, item["confidence"] / 100)))
            st.caption(f"{item['mistakes']} mistakes · {item['last_interaction']}")
    with right, st.container(key="pane_review"):
        st.subheader("Review next", anchor=False)
        if not stats["weak_topics"]:
            st.caption("Quizzes below 80% appear here.")
        for item in stats["weak_topics"]:
            st.write(f"{item['topic']} · {item['score']}%")
        if st.button("Create a quiz", icon=icon("quiz"), type="primary"):
            go("Quizzes")
    st.subheader("Recent activity", anchor=False)
    quizzes, chats = st.tabs(["Quizzes", "Chats"])
    with quizzes:
        if not stats["activity"]["quizzes"]:
            st.caption("No completed quizzes yet.")
        for q in stats["activity"]["quizzes"]:
            st.write(f"{q['title']} · {q['accuracy']}% ({q['correct']}/{q['total']}) · {q['time']}")
    with chats:
        if not stats["activity"]["chats"]:
            st.caption("No recent messages.")
        for msg in stats["activity"]["chats"]:
            st.caption(f"{'You' if msg['role'] == 'user' else 'Orbit'} · {msg['time']}")
            st.text(msg["preview"])
