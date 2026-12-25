<p align="center">
  <img src="docs/orbit.svg" width="82" alt="Orbit logo">
</p>

<h1 align="center">Orbit · AI Tutor</h1>

<p align="center">Ask a question about your notes, open the page behind the answer, and turn the same material into a quiz.</p>

<p align="center">
  <a href="https://orbit-ai-tutor-shreeyansh.streamlit.app/"><img src="https://img.shields.io/badge/Launch_Orbit-137765?style=for-the-badge&logo=streamlit&logoColor=white" alt="Open the private Streamlit app"></a>
  <a href="https://orbit-ai-tutor-api.onrender.com/docs"><img src="https://img.shields.io/badge/Open_API_docs-08776b?style=for-the-badge&logo=fastapi&logoColor=white" alt="Open the live FastAPI documentation"></a>
  <a href="https://orbit-ai-tutor-api.onrender.com/health"><img src="https://img.shields.io/badge/API_health-16354a?style=for-the-badge&logo=render&logoColor=84ecd3" alt="Check the live service"></a>
</p>

<p align="center">
  <a href="#screen-tour"><img alt="Screen tour" src="https://img.shields.io/badge/Screen_tour-16354a?style=for-the-badge&logo=streamlit&logoColor=84ecd3"></a>
  <a href="#how-it-works"><img alt="Architecture" src="https://img.shields.io/badge/Architecture-16354a?style=for-the-badge&logo=mermaid&logoColor=84ecd3"></a>
  <a href="#run-locally"><img alt="Run locally" src="https://img.shields.io/badge/Run_locally-16354a?style=for-the-badge&logo=python&logoColor=84ecd3"></a>
  <a href="#cloud-setup"><img alt="Cloud setup" src="https://img.shields.io/badge/Cloud_setup-16354a?style=for-the-badge&logo=render&logoColor=84ecd3"></a>
</p>

[![Orbit workspace with a chat composer, shortcuts and recent study materials](docs/screens/home.png)](docs/screens/home.png)

## Live workspace

| Destination | Access |
| --- | --- |
| [Open Orbit on Streamlit](https://orbit-ai-tutor-shreeyansh.streamlit.app/) | Private. Sign in with an account invited to the app. |
| [Explore the FastAPI routes](https://orbit-ai-tutor-api.onrender.com/docs) | Public reference. Study data and actions require authentication. |
| [Check API health](https://orbit-ai-tutor-api.onrender.com/health) | Public. A ready service returns `{"status":"ok"}`. |

The API can take a few minutes to wake up. If the app is still connecting, wait for the health check to pass and select **Retry**. A signed-out visitor may see a “not found” page until they sign in.

## Screen tour

Select a screenshot to open the full-size image. The examples use a short biology note and simulated model replies, not a student's private records.

| [Tutor chat](docs/screens/chat.png) | [Practice quiz](docs/screens/quiz.png) |
| --- | --- |
| [![A question about cellular respiration with a page citation](docs/screens/chat.png)](docs/screens/chat.png) | [![Question, selected answer and explanation](docs/screens/quiz.png)](docs/screens/quiz.png) |
| Choose the material, ask a question, then open a source page. | Check each answer and review the explanation before moving on. |

<details>
<summary><b>Progress and mobile screenshots</b></summary>

<p align="center">
<a href="docs/screens/progress.png"><img src="docs/screens/progress.png" width="72%" alt="Quiz performance and topic confidence"></a>
<a href="docs/screens/mobile.png"><img src="docs/screens/mobile.png" width="21%" alt="Phone layout"></a>
</p>
</details>

### Pick a study mode

| Mode | Try asking | Scope |
| --- | --- | --- |
| Normal | “Plan a 45-minute study session.” | Add sources explicitly for document questions. |
| Teacher | “Explain ATP synthase with a worked example.” | Guided explanation and follow-up questions. |
| Revision | “Turn this chapter into a one-page fact sheet.” | Concise review and recall cues. |
| Exam | “Ask one application question and wait for my answer.” | Feedback that adapts to recent answers. |

Teacher, Revision and Exam use all indexed materials if no documents are selected. Use **Documents** to add PDF, DOCX or TXT files. Image-only scans need OCR first.

## How it works

```mermaid
flowchart LR
    A["Student"] --> U["Streamlit UI"]
    U -->|"Server-side HTTP"| F["FastAPI"]
    F --> G["Tutor and quiz workflows"]
    G --> M["OpenRouter or Groq"]
    F --> S[("Supabase PostgreSQL")]
    S -->|"Ranked passages"| G
    G -->|"Text and citations"| F
    F -->|"NDJSON stream"| U
    classDef mint fill:#173e44,stroke:#84ecd3,color:#ffffff
    class U,F,S mint
```

<details>
<summary><b>Follow one document question through the API</b></summary>

```mermaid
sequenceDiagram
    actor Student
    participant UI as Streamlit
    participant API as FastAPI
    participant DB as Study database
    participant Model as Model provider
    Student->>UI: Attach notes and ask a question
    UI->>API: POST /documents
    API->>DB: Save page-numbered passages
    UI->>API: POST /chat with selected document IDs
    API->>DB: Retrieve passages and recent context
    DB-->>API: Text, file names and page numbers
    API->>Model: Prompt with relevant excerpts
    Model-->>API: Response tokens
    API-->>UI: Stream text deltas
    API->>DB: Save completed turn and citations
    Student->>UI: Open a page citation
    UI->>API: GET /documents/{id}/pages/{page}
    API-->>UI: Indexed page text
```
</details>

| Component | Local workstation | Hosted configuration |
| --- | --- | --- |
| [Interface](app.py) | Streamlit | [Community Cloud entry point](frontend/streamlit_app.py) |
| [Service](api.py) | Loopback FastAPI | Render Web Service with bearer authentication |
| [Storage](tutor/database.py) | SQLite and local uploads | Private `orbit` schema on Supabase PostgreSQL |
| [Retrieval](tutor/rag_graph.py) | Qdrant vector similarity | PostgreSQL full-text ranking, exact course lookups and sequential pages |
| [Quizzes](tutor/quiz_graph.py) | Generated from selected passages | Same quiz and scoring workflow |

## Run locally

Use Python 3.11 or newer. The local environment was tested with Python 3.13.1. Open a terminal at the repo root.

<details open>
<summary><b>Windows · PowerShell</b></summary>

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe run.py
```
</details>

<details>
<summary><b>macOS or Linux</b></summary>

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
.venv/bin/python run.py
```
</details>

Open [the local workspace](http://127.0.0.1:8501) or [the local API docs](http://127.0.0.1:8000/docs). Add an OpenRouter or Groq key in **Settings** or your private `.env`. Auto mode prefers OpenRouter. The first local upload may download the embedding model. Press Ctrl+C to stop both services.

## Cloud setup

This is a **single private workspace**. Keep the Streamlit app private and restrict its viewers. The server token authenticates the frontend to the API, not individual students.

1. **Supabase:** Create an isolated PostgreSQL project. Provision a role with usage and create privileges in the private `orbit` schema. Use the session pooler with TLS. Do not expose the schema through the public Data API.
2. **Render:** Set `DATABASE_URL`, `ORBIT_API_TOKEN` (at least 32 random characters), a provider key, and `EMBEDDING_PROVIDER=database`. Use `/health` as the health check. The existing-image route below works without giving Render repository access. If Git access is available, the [Blueprint](render.yaml) is an alternative.
3. **Streamlit:** Select `main` and `frontend/streamlit_app.py`. In the app's private secrets, set `ORBIT_API_URL` to the verified Render HTTPS origin and `ORBIT_API_TOKEN` to the same service token. Database credentials and provider keys belong only on Render.
4. **Verify:** Check that `/health` returns 200, that unauthenticated `/workspace` returns 401, and that the private UI can open the library and follow a citation.

Cloud uploads are parsed and removed from the worker after indexing. Extracted text, chat history, quiz results and topic progress persist in PostgreSQL. Provider requests can include prompts and related excerpts. Local data is not migrated automatically.

<details>
<summary><b>Release a backend update without connecting GitHub to Render</b></summary>

This path uses the official `docker.io/library/python:3.13-slim` image. The private database contains a compressed archive of the committed API source, not the Git history or any local user data.

1. Run the tests and commit the backend changes. Set `DATABASE_URL` securely in your local shell for a role with access to the `orbit` schema.
2. Install `psycopg[binary]` and run `python deploy/release.py`. The [release helper](deploy/release.py) includes only `api.py`, `tutor/*.py` and `requirements-render.txt`. It verifies the bytes read back from PostgreSQL.
3. Mount [orbit_boot.py](deploy/orbit_boot.py) on Render as a secret file named `orbit_boot.py`. Set the Docker command to the command printed by the release helper. Keep the release digest in Render, not in the database connection string.
4. Deploy and check the health and authentication responses. The startup script verifies the pinned checksum before unpacking. A cold start includes dependency installation. A GitHub push alone does not change the running API.

To roll back, select the previous verified release digest and redeploy. Do not use this to roll back database changes.
</details>

## Tests

Run `python -m pytest -q` in the activated local environment. The [test suite](tests/) covers isolated databases, retrieval, chat streaming, citations, quiz grading, settings validation, protected routes and Streamlit navigation without using a live model.

## Project origin

Adapted from [agentic_ai_pdf_rag](https://github.com/Shreeyanshjanu/agentic_ai_pdf_rag), based on [adaptive-ai-tutor](https://github.com/Harshit1676/adaptive-ai-tutor). The Streamlit and FastAPI layers use separate dependencies for cloud deployment and a shared Python launcher locally.
