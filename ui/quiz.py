"""Active Recall Quiz Generator, interactive test runner, and history view."""

from __future__ import annotations

import streamlit as st

from ui.client import request
from ui.navigation import go
from ui.theme import heading, icon


def render_quiz(workspace: dict) -> None:
    """Render quiz setup, interactive active-recall quiz runner, and quiz history."""
    heading("Quizzes", "Test yourself on your notes and review each answer as you go.")
    ready_docs = [d for d in workspace["documents"] if d["status"] == "ready"]
    history = request("/quizzes")

    doc_name_map = {d["id"]: d["name"] for d in ready_docs}

    if not workspace["provider"]:
        st.info("Connect a model in Settings before generating a quiz.")

    active_quiz = st.session_state.get("active_quiz")
    quiz_result = st.session_state.get("quiz_result")

    with st.expander("New quiz", expanded=(active_quiz is None and quiz_result is None), icon=icon("quiz")):
        if not ready_docs:
            st.caption("Add a document to create your first quiz.")
            if st.button("Upload notes", icon=icon("upload_file")):
                go("Documents")
        else:
            selected_docs = st.multiselect(
                "Documents to include (leave empty for all ready documents)",
                options=[d["id"] for d in ready_docs],
                format_func=lambda doc_id: doc_name_map.get(doc_id, doc_id),
                key="quiz_doc_select",
            )
            num_q = st.slider("Number of questions", min_value=3, max_value=10, value=5, key="quiz_num_q")
            if st.button("Generate quiz", type="primary", icon=icon("auto_awesome"), disabled=not workspace["provider"]):
                with st.spinner("Writing questions from your notes…"):
                    generated = request("/quizzes", "POST", json={"document_ids": selected_docs, "num_questions": num_q})
                st.session_state.update(active_quiz=generated, quiz_idx=0, quiz_answers=[],
                                        quiz_answered=False, quiz_selected_opt=None, quiz_result=None)
                st.rerun()

    if quiz_result:
        with st.container(key="pane_result"):
            st.subheader("Quiz complete", anchor=False)
            st.metric(
                "Your Score",
                f"{quiz_result['correctCount']} / {quiz_result['totalQuestions']}",
                f"{round(quiz_result['accuracy'])}% accuracy",
            )
            if st.button("Start Another Quiz", type="primary"):
                st.session_state["quiz_result"] = None
                st.session_state["active_quiz"] = None
                st.rerun()

    elif active_quiz and active_quiz.get("questions"):
        questions = active_quiz["questions"]
        idx = int(st.session_state.get("quiz_idx", 0))
        q = questions[idx]
        answered = bool(st.session_state.get("quiz_answered", False))

        with st.container(key="pane_question"):
            st.subheader(active_quiz.get("title", "Study Quiz"))
            st.caption(f"Question {idx + 1} of {len(questions)}")
            st.progress((idx + 1) / len(questions))

            st.markdown(f"### {q['question']}")
            options = q["options"]

            choice = st.radio(
                "Choose one answer:",
                options=list(range(len(options))),
                format_func=lambda i: options[i],
                disabled=answered,
                key=f"quiz_radio_{active_quiz['quizId']}_{idx}",
            )

            if not answered:
                if st.button("Check Answer", type="primary"):
                    st.session_state["quiz_selected_opt"] = choice
                    st.session_state["quiz_answered"] = True
                    st.session_state["quiz_answers"].append(int(choice))
                    st.rerun()
            else:
                selected_opt = st.session_state.get("quiz_selected_opt")
                correct_idx = q["correctAnswer"]
                if selected_opt == correct_idx:
                    st.success(f"Correct! **{options[correct_idx]}**")
                else:
                    st.error(f"Incorrect. Correct answer: **{options[correct_idx]}**")

                if q.get("explanation"):
                    st.info(f"**Explanation:** {q['explanation']}")

                btn_label = "Next Question →" if idx < len(questions) - 1 else "Finish & Grade Quiz"
                if st.button(btn_label, type="primary"):
                    if idx < len(questions) - 1:
                        st.session_state["quiz_idx"] = idx + 1
                        st.session_state["quiz_answered"] = False
                        st.session_state["quiz_selected_opt"] = None
                        st.rerun()
                    else:
                        res = request(f"/quizzes/{active_quiz['quizId']}/submit", "POST",
                                      json={"answers": st.session_state["quiz_answers"]})
                        st.session_state["quiz_result"] = res
                        st.session_state["active_quiz"] = None
                        st.rerun()

    st.divider()
    st.subheader("Quiz history", anchor=False)
    if not history:
        st.caption("No completed quizzes yet.")
    else:
        for item in history[:10]:
            st.write(f"{item['title']} · {item['accuracy']}% "
                     f"({item['correctCount']}/{item['totalQuestions']}) · {item['completedAt']}")
